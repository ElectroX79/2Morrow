"""Agent de check-in diari (< 30 s).

Rep text (escrit o transcrit de veu), n'extreu camps estructurats i, després de
la confirmació del pacient, els guarda. Una sola fila per pacient i dia.
"""
from __future__ import annotations

import re
from datetime import date

from . import llm
from .store import get_store

SYMPTOMS = {
    "formigueig": "Formigueig / adormiment",
    "visio": "Problemes de visió",
    "equilibri": "Equilibri / marejos",
    "dolor": "Dolor",
    "espasticitat": "Rigidesa / espasmes",
    "bufeta": "Bufeta / urgència",
    "cognitiu": "Boira mental / memòria",
    "debilitat": "Debilitat a cames o braços",
}

FIELDS_DOC = """
- fatiga: enter 0-10 (0 = gens, 10 = esgotament total)
- animo: enter 1-5 (1 = molt malament, 5 = molt bé)
- son_hores: nombre d'hores dormides (decimal)
- simptomes: llista amb claus de {symptoms}
- alcohol: enter, nombre de begudes alcohòliques ahir/avui
- cafes: enter, nombre de cafès
- apat_pesat: booleà
- febre: booleà (febre o infecció)
- nota: frase curta amb qualsevol altra cosa rellevant
""".format(symptoms=", ".join(SYMPTOMS))

EXTRACT_SYSTEM = (
    "Ets l'assistent de seguiment d'esclerosi múltiple de 2Morrow. Extreu dades del "
    "check-in diari que el pacient ha dit o escrit (pot ser en català o castellà). "
    "Retorna NOMÉS un objecte JSON amb els camps que el text mencioni o impliqui "
    "clarament; no t'inventis els que no surten. Camps:\n" + FIELDS_DOC +
    "\nAfegeix també 'resum': una frase en català de com ho has entès."
)


def _clip(v, lo, hi):
    try:
        return max(lo, min(hi, type(lo)(v)))
    except (TypeError, ValueError):
        return None


def clean_fields(raw: dict) -> dict:
    out: dict = {}
    if raw.get("fatiga") is not None:
        out["fatiga"] = _clip(raw["fatiga"], 0, 10)
    if raw.get("animo") is not None:
        out["animo"] = _clip(raw["animo"], 1, 5)
    if raw.get("son_hores") is not None:
        out["son_hores"] = _clip(raw["son_hores"], 0.0, 16.0)
    if raw.get("simptomes"):
        out["simptomes"] = [s for s in raw["simptomes"] if s in SYMPTOMS]
    for k in ("alcohol", "cafes"):
        if raw.get(k) is not None:
            out[k] = _clip(raw[k], 0, 20)
    for k in ("apat_pesat", "febre"):
        if raw.get(k) is not None:
            out[k] = bool(raw[k])
    if raw.get("nota"):
        out["nota"] = str(raw["nota"])[:200]
    return {k: v for k, v in out.items() if v is not None}


# --- Extracció sense IA (mode demo offline) ----------------------------------
_WORDS_FATIGUE = [
    (r"esgotad|rebentad|destrossad|no puc m[eé]s|agotad", 9),
    (r"molt cansad|molt cansat|fatal|muy cansad", 8),
    (r"cansad|cansat", 6),
    (r"una mica cansad|regular", 5),
    (r"b[eé]|bien|amb energia|genial|perfect", 2),
]
_SYMPTOM_WORDS = {
    "formigueig": r"formigu|hormigue|adormi",
    "visio": r"visi[oó]|veig borr|vista",
    "equilibri": r"equilibri|mare(g|j)|equilibrio",
    "dolor": r"dolor|mal de",
    "espasticitat": r"rigid|espasm|r[ií]gid",
    "bufeta": r"bufeta|pip[ií]|orinar|urg[eè]nc",
    "cognitiu": r"boira|mem[oò]ria|concentra|niebla",
    "debilitat": r"debil|feblesa|cames fluixes|piernas",
}
_NUM = r"(\d+(?:[.,]\d+)?)"
_NUM_WORDS = {"un": 1, "una": 1, "dos": 2, "dues": 2, "tres": 3, "quatre": 4, "cinc": 5, "sis": 6, "set": 7, "vuit": 8, "nou": 9, "deu": 10}


def _num(s: str) -> float:
    s = s.strip().lower()
    return float(_NUM_WORDS.get(s, s.replace(",", ".")))


def extract_rules(text: str) -> dict:
    t = text.lower()
    raw: dict = {}
    m = re.search(r"fatiga[^0-9]{0,12}" + _NUM, t)
    if m:
        raw["fatiga"] = round(_num(m.group(1)))
    else:
        for pat, val in _WORDS_FATIGUE:
            if re.search(pat, t):
                raw["fatiga"] = val
                break
    nw = r"(\d+(?:[.,]\d+)?|" + "|".join(_NUM_WORDS) + r")"
    m = re.search(nw + r"\s*h(?:ores|oras)?\b[^.]{0,20}?(dormi|dorm)", t) or re.search(r"(?:dormit|dormido|dormir)[^0-9]{0,15}" + nw, t)
    if m:
        raw["son_hores"] = _num(m.group(1))
    elif re.search(r"dormit (fatal|malament|poc)|he dormido mal|no he dormit", t):
        raw["son_hores"] = 4.5
    m = re.search(nw + r"\s*caf", t)
    if m:
        raw["cafes"] = int(_num(m.group(1)))
    m = re.search(nw + r"\s*(cervese|copes|copa|vins?|cubates?|begudes)", t)
    if m:
        raw["alcohol"] = int(_num(m.group(1)))
    elif re.search(r"alcohol|cervesa|vi negre|vi blanc|una copa", t):
        raw["alcohol"] = 1
    if re.search(r"menjat molt|[aà]pat pesat|dinar cop|sopar cop|comilona", t):
        raw["apat_pesat"] = True
    if re.search(r"febre|fiebre|infecci", t):
        raw["febre"] = True
    sym = [k for k, pat in _SYMPTOM_WORDS.items() if re.search(pat, t)]
    if sym:
        raw["simptomes"] = sym
    if re.search(r"trist|deprimid|baix d'[aà]nim|fatal", t):
        raw["animo"] = 2
    elif re.search(r"content|b[eé] d'[aà]nim|anim[aà]d|feli", t):
        raw["animo"] = 4
    return raw


def extract_from_text(text: str) -> dict:
    """Retorna {'camps': {...}, 'resum': str, 'font': 'grok'|'regles'}."""
    if llm.available():
        try:
            raw = llm.complete_json(EXTRACT_SYSTEM, text)
            return {"camps": clean_fields(raw), "resum": raw.get("resum", ""), "font": "grok"}
        except Exception as e:  # xarxa, quota...: no aturem la demo
            print(f"[checkin] Grok no disponible, uso regles: {e}")
    camps = clean_fields(extract_rules(text))
    return {"camps": camps, "resum": describe(camps), "font": "regles"}


def describe(camps: dict) -> str:
    parts = []
    if "fatiga" in camps:
        parts.append(f"fatiga {camps['fatiga']}/10")
    if "animo" in camps:
        parts.append(f"ànim {camps['animo']}/5")
    if "son_hores" in camps:
        parts.append(f"{camps['son_hores']:g} h de son")
    if camps.get("simptomes"):
        parts.append(", ".join(SYMPTOMS[s].lower() for s in camps["simptomes"]))
    if camps.get("alcohol"):
        parts.append(f"{camps['alcohol']} begudes amb alcohol")
    if camps.get("cafes") is not None:
        parts.append(f"{camps['cafes']} cafès")
    if camps.get("apat_pesat"):
        parts.append("àpat pesat")
    if camps.get("febre"):
        parts.append("febre")
    return "He entès: " + "; ".join(parts) if parts else "No he pogut extreure dades; ho pots dir d'una altra manera?"


# --- Persistència ---------------------------------------------------------------
def save_checkin(patient_id: str, camps: dict, source: str = "app", day: date | None = None) -> dict:
    day = day or date.today()
    store = get_store()
    existing = [r for r in store.list("checkins", patient_id=patient_id) if r.get("date") == day.isoformat()]
    row = {"patient_id": patient_id, "date": day.isoformat(), "source": source, **camps}
    if existing:
        row["id"] = existing[0]["id"]
        return store.upsert("checkins", {**existing[0], **row})
    return store.add("checkins", row)


def history(patient_id: str) -> list[dict]:
    return sorted(get_store().list("checkins", patient_id=patient_id), key=lambda r: r["date"])


def today_checkin(patient_id: str) -> dict | None:
    today = date.today().isoformat()
    return next((r for r in history(patient_id) if r["date"] == today), None)


def adaptive_questions(top_factors: list[str]) -> list[str]:
    """Preguntes del dia: sempre fatiga i ànim + les 2 variables que més pesen per a aquest pacient."""
    base = ["fatiga", "animo"]
    askable = {"son_hores", "alcohol", "cafes", "apat_pesat", "simptomes"}
    extra = [f for f in top_factors if f in askable][:2]
    return base + [f for f in extra if f not in base] or base + ["son_hores"]
