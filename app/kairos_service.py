"""Pure service: prediction in words, alert history and visit report."""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")  # tiny predictions: keep OpenMP from saturating the CPU with Flet threads
import joblib  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from prediction_models import fatigue_model, kpis  # noqa: E402

PKL = ROOT / "models_artifacts" / "modelo_cansancio_manana.pkl"
DEMO_CSV = ROOT / "datasets_void" / "dataset_kairos.csv"
MODEL_VERSION = "fatigue-1d-v1"
SYMPTOMS = fatigue_model.SYMPTOMS
SYMPTOM_LABELS = {"vision_borrosa": "Visió borrosa", "dolor_ocular": "Dolor a l'ull", "diplopia": "Visió doble",
                  "parestesias": "Formigueig", "debilidad_motora": "Debilitat", "mareo_inestabilidad": "Mareig",
                  "problemas_vejiga": "Bufeta", "boira_mental": "Boira mental"}
REASON_PHRASES = {  # (if fatigue rises, if it drops)
    "cansancio": ("Avui has tingut molt cansament", "Avui has tingut un bon dia"),
    "cansancio_3d": ("Arrossegues cansament d'aquests dies", "Aquests dies has anat bé"),
    "horas_sueno": ("Has dormit poc", "Has dormit bé"),
    "indice_sueno": ("El son no ha estat reparador", "Has descansat bé"),
    "nivel_estres": ("Avui has tingut estrès", "Avui has tingut un dia tranquil"),
    "variacion_pasos_pct": ("T'has mogut més del que és habitual", "Has dosificat l'activitat"),
    "n_sintomas": ("Avui has notat símptomes", "Sense símptomes avui"),
    "sintomas_persisten_24h": ("Hi ha símptomes que duren més d'un dia", ""),
    "temperatura_manana": ("Demà farà calor", "Demà farà fresc"),
    "subida_temp_manana": ("Demà puja molt la temperatura", "Demà baixa la temperatura"),
}
TIPS = {
    "horas_sueno": "Intenta anar a dormir una mica abans aquesta nit.",
    "indice_sueno": "Una rutina tranquil·la abans de dormir ajuda a descansar.",
    "nivel_estres": "Reserva una estona per a tu i deixa el que no sigui urgent.",
    "variacion_pasos_pct": "Demà dosifica: alterna activitat i descans.",
    "temperatura_manana": "Fes el que és important a primera hora i busca llocs frescos.",
    "subida_temp_manana": "Tingues aigua fresca a mà i evita les hores de més calor.",
    "cansancio_3d": "Planifica un dia més suau i demana ajuda si la necessites.",
    "n_sintomas": "Apunta com evolucionen els símptomes; si duren més de 24 h, truca a la teva infermera.",
}


@lru_cache(maxsize=1)
def _bundle() -> dict:
    """Loads the .pkl; if missing or unreadable (e.g. another scikit-learn version), retrains in memory."""
    try:
        return joblib.load(PKL)
    except Exception as e:  # noqa: BLE001 - OSError, EOFError or version incompatibility while deserializing
        print(f"Could not load {PKL.name} ({e}); retraining with {DEMO_CSV.name}...")
        try:
            return fatigue_model.train(pd.read_csv(DEMO_CSV).to_dict("records"))
        except (OSError, pd.errors.ParserError) as e2:
            raise RuntimeError(f"Missing model {PKL.name}: run python prediction_models/train_fatigue.py") from e2


def symptoms_24h(today: dict, yesterday: dict | None) -> int:
    """Clinical rule: a symptom present today and yesterday (> 24 h) -> possible relapse, alert the unit."""
    if not yesterday:
        return 0
    return int(any(int(today.get(s, 0) or 0) and int(yesterday.get(s, 0) or 0) for s in SYMPTOMS))


def tomorrow_prediction(rows: list[dict], tomorrow_temp: float | None = None) -> dict:
    """Prediction for the patient: words, not numbers (energy is only used to draw the bar)."""
    if not rows:
        return {"titulo": "Encara no hi ha registres", "frase": "Registra com estàs avui i demà et direm com pinta.",
                "riesgo": None, "energia": None, "cansancio": None, "motivos": [], "consejos": [], "aviso_24h": False,
                "modelo": MODEL_VERSION, "dias_base": 0, "confianza": "baixa", "margen": None,
                "disclaimer": "És una estimació orientativa, no un diagnòstic."}
    df = fatigue_model.build_dataset(rows)
    day = df.iloc[-1].to_dict()
    if tomorrow_temp is not None:
        day["temperatura_manana"] = float(tomorrow_temp)
        day["subida_temp_manana"] = float(tomorrow_temp) - float(day.get("temperatura_c") or tomorrow_temp)
    elif pd.isna(day.get("temperatura_manana")):
        day["temperatura_manana"] = day.get("temperatura_c")
        day["subida_temp_manana"] = 0.0
    bundle = _bundle()
    p = fatigue_model.predict(bundle, day)
    days = len(rows)
    confidence = "baixa" if days < 7 else "mitjana" if days < 21 else "alta"
    margin = (bundle.get("metrics") or {}).get("mae")
    headline = {"alto": "Demà pot ser un dia dur", "medio": "Demà, energia justa", "bajo": "Demà pinta bé"}[p["risk"]]
    reasons, tips = [], []
    for r in p["reasons"]:
        rises = r["impact"] > 0
        label = REASON_PHRASES.get(r["feature"], (r["label"], r["label"]))[0 if rises else 1]
        if label:
            reasons.append({"texto": label, "sube": rises})
        if rises and r["feature"] in TIPS:
            tips.append(TIPS[r["feature"]])
    if not tips:
        tips = ["Segueix amb la teva rutina: ho estàs fent bé."]
    alert = bool(int(day.get("sintomas_persisten_24h") or 0))
    phrase = "Tens símptomes que duren més de 24 hores: truca a la teva infermera de referència." if alert else \
        ("Pel que ens has explicat: " + " i ".join(m["texto"].lower() for m in ([m for m in reasons if m["sube"]] or reasons)[:2]) + ".") if reasons else ""
    return {"cansancio": p["fatigue"], "energia": p["energy"], "riesgo": p["risk"], "titulo": headline, "frase": phrase,
            "motivos": reasons, "consejos": tips[:3], "aviso_24h": alert,
            "modelo": MODEL_VERSION, "dias_base": days, "confianza": confidence, "margen": margin,
            "disclaimer": "És una estimació orientativa, no un diagnòstic."}


def alert_history(rows: list[dict]) -> list[dict]:
    """What the model would have alerted on each day (to measure whether alerts are right during the visit)."""
    df = fatigue_model.build_dataset(rows)
    if df.empty:
        return []
    df = df.dropna(subset=["temperatura_manana"])
    nxt = (pd.to_datetime(df.fecha) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    return [{"fecha": f, "risk": r} for f, r in zip(nxt, fatigue_model.predict_risks(_bundle(), df))]


def visit_report(rows: list[dict], period_days: int = 90, **extra) -> dict:
    return kpis.visit_kpis(rows, period_days=period_days, predictions=alert_history(rows), **extra)


@lru_cache(maxsize=1)
def _demo() -> pd.DataFrame:
    try:
        return pd.read_csv(DEMO_CSV)
    except (OSError, pd.errors.ParserError):
        return pd.DataFrame()


def demo_patients(limit: int = 8) -> list[str]:
    d = _demo()
    return [] if d.empty else list(d.paciente_id.drop_duplicates()[:limit])


def demo_rows(patient_id: str = "PAC_002", until: str | None = None) -> list[dict]:
    """Sample history from the dataset; dates are shifted so the last day is `until` (yesterday by default)."""
    d = _demo()
    if d.empty:
        return []
    cols = [c for c in d.columns if c not in ("cansancio_manana", "dia_malo_manana", "brote_proximos_7d", "brote_proximos_14d", "dias_hasta_brote")]
    sub = d[d.paciente_id == patient_id][cols].copy()
    if sub.empty:
        return []
    end = pd.Timestamp(until) if until else pd.Timestamp.today().normalize() - pd.Timedelta(days=1)
    dates = pd.to_datetime(sub.fecha)
    sub["fecha"] = (dates + (end - dates.max())).dt.strftime("%Y-%m-%d")
    return sub.to_dict("records")


FAMILY_TIPS = {
    "alto": ["Ofereix-te a fer la compra o els encàrrecs de la tarda.", "Si sortiu, millor a primera hora o al capvespre.",
             "Pregunta-li què li aniria bé, sense insistir."],
    "medio": ["Un pla tranquil i curt li sentarà millor que un de llarg.", "Ajuda amb alguna tasca pesada de casa."],
    "bajo": ["Demà és un bon dia per fer alguna cosa junts.", "Recorda-li que no es passi: ho pagaria demà passat."],
}


def visit_summary(report: dict, name: str = "El pacient") -> list[str]:
    """Automatic report summary (rule-based, no external AI): 3-5 sentences to prepare the consultation."""
    k = report.get("kpis") or {}
    if not k:
        return [f"{name} encara no té registres suficients en aquest període."]
    out = []
    trend = {"mejor": "millorant", "peor": "empitjorant", "igual": "estable"}.get(k.get("tendencia") or "", "sense període previ per comparar")
    out.append(f"{name} ha tingut {k.get('dias_malos', 0)} dies dolents (cansament ≥ 7), {k.get('dias_malos_mes', 0):.1f} al mes; tendència {trend}.")
    if k.get("cansancio_media") is not None:
        sd = k.get("cansancio_sd") or 0
        out.append(f"Cansament mitjà {k['cansancio_media']:.1f}/10, {'molt fluctuant' if sd >= 2 else 'força estable'} (DE {sd:.1f}); ratxa més llarga de dies dolents: {k.get('racha_mas_larga', 0)}.")
    trigger = k.get("disparador_principal")
    if trigger:
        out.append(f"El seu principal desencadenant és «{trigger['label']}» (+{trigger['delta']:.1f} punts).")
    if (k.get("sensibilidad_calor") or 0) > 0.7:
        out.append(f"Sensible a la calor (efecte Uhthoff): +{k['sensibilidad_calor']:.1f} punts en dies > 28 °C o amb salts > 6 °C.")
    if k.get("avisos_acertados_pct") is not None:
        out.append(f"Fiabilitat: {k['avisos_acertados_pct']:.0f} % dels avisos van acabar en dia dolent; dies registrats {k.get('adherencia_pct') or 0:.0f} %"
                   + (" (baixa: llegeix-ho amb cautela)." if (k.get("adherencia_pct") or 0) < 60 else "."))
    if k.get("gasto_eur_mes"):
        out.append(f"Despesa de butxaca (últim mes): {k['gasto_eur_mes']:.0f} €/mes (referència SEN 583-1.500 €/mes).")
    return out


def answer_question(report: dict, question: str) -> str:
    """Report assistant based on keywords (no external AI): answers with the period's data."""
    k, q = report.get("kpis") or {}, (question or "").lower()
    if not k:
        return "No hi ha dades en aquest període."
    f = lambda v, d=1: "—" if v is None else f"{v:.{d}f}"  # noqa: E731
    topics = [
        (("son", "dorm", "duerm", "nit"), f"Dorm {f(k.get('sueno_media_h'))} h de mitjana; {f(k.get('noches_menos_6h_pct'), 0)} % de nits < 6 h. "
                                       + (f"Cansament l'endemà: {f(k.get('cansancio_tras_dormir_poco'))} després de dormir poc enfront de "
                                          f"{f(k.get('cansancio_tras_dormir_bien'))} després de dormir bé."
                                          if k.get("cansancio_tras_dormir_poco") is not None else
                                          "En aquest període no hi ha nits curtes suficients per comparar.")),
        (("calor", "temperat", "uhthoff", "fred"), f"Sensibilitat a la calor: {f(k.get('sensibilidad_calor'))} punts més de cansament en dies > 28 °C o amb salts > 6 °C."),
        (("avís", "avis", "alerta", "fiab", "encert"), f"{f(k.get('avisos_acertados_pct'), 0)} % dels avisos de risc alt van acabar en dia dolent i "
                                                       f"{f(k.get('dias_malos_sin_aviso_pct'), 0)} % dels dies dolents no van tenir avís."),
        (("adher", "registr"), f"Ha registrat el {f(k.get('adherencia_pct'), 0)} % dels dies del període."),
        (("despesa", "despes", "gast", "cost", "diners", "euro", "€"), f"Despesa de butxaca (últim mes): {f(k.get('gasto_eur_mes'), 0)} €/mes. Per categoria: "
                                                     + (", ".join(f"{c} {v:.0f} €" for c, v in (k.get('gasto_por_categoria') or {}).items()) or "sense dades") + "."),
        (("treball", "feina", "pla", "funcional"), f"Dies de feina perduts: {k.get('dias_trabajo_perdidos') if k.get('dias_trabajo_perdidos') is not None else '—'}; "
                                                    f"plans cancel·lats: {k.get('planes_cancelados') if k.get('planes_cancelados') is not None else '—'}."),
        (("desencaden", "disparad", "causa", "estrès", "estres"), "Desencadenants: " + (", ".join(f"{b['label']} {b['delta']:+.1f}" for b in (report.get('charts') or {}).get('disparadores', [])) or "sense dades") + "."),
        (("brot", "ratxa", "pseudo"), f"Ratxa més llarga de dies dolents: {k.get('racha_mas_larga', 0)} dies. Els brots es vigilen amb la regla de símptomes > 24 h i els confirma la unitat."),
        (("tendènc", "tendenc", "evolu", "millor", "pitjor", "dolent"), f"Dies dolents: {f(k.get('dias_malos_mes'))} al mes (abans {f(k.get('dias_malos_mes_antes'))}); tendència {k.get('tendencia') or '—'}."),
        (("qüestion", "question", "mfis", "eq", "barthel", "hads", "fss"), "Qüestionaris: " + (", ".join(f"{c} {v['valor']}" for c, v in (k.get('cuestionarios') or {}).items()) or "encara no n'hi ha") + "."),
    ]
    for keywords, response in topics:
        if any(c in q for c in keywords):
            return response
    return "Puc respondre sobre: son, calor, avisos, registre, despeses, feina, desencadenants, brots, tendència i qüestionaris."
