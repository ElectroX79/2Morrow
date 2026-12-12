"""
Propósito:
    Servicio puro de Kairos para las vistas: predicción del cansancio de MAÑANA en palabras para el paciente,
    histórico de avisos, informe de visita (KPIs del mentor) y regla clínica de síntomas > 24 h.
    Convive con predict_service.py (modelo de brotes/pseudobrotes a 7 días del equipo).

Dependencias / Tablas:
    joblib, pandas, prediction_models.fatigue_model, prediction_models.kpis. Sin flet ni supabase (regla 5.4).
    Lee models_artifacts/modelo_cansancio_manana.pkl (lo crea prediction_models/train_fatigue.py)
    y datasets_void/dataset_kairos.csv para el modo demostración y el historial de ejemplo.

Contrato de Entrada/Salida:
    prediccion_manana(rows: list[dict], temp_manana: float | None = None) -> dict
        {"cansancio", "energia", "riesgo", "titulo", "frase", "motivos": [{"texto", "sube"}], "consejos": [str], "aviso_24h": bool}
    historico_avisos(rows: list[dict]) -> list[dict]          [{"fecha": día predicho, "risk"}]
    informe_visita(rows: list[dict], period_days: int = 90) -> dict   salida de kpis.visit_kpis
    sintomas_24h(hoy: dict, ayer: dict | None) -> int
    filas_demo(paciente_id: str, hasta: str | None) -> list[dict];  pacientes_demo(n: int) -> list[str]
    resumen_visita(inf: dict, nombre: str) -> list[str];  responder_pregunta(inf: dict, pregunta: str) -> str
    CONSEJOS_FAMILIA: dict[riesgo, list[str]]
    rows = filas diarias con las columnas de dataset_kairos.csv (fecha, cansancio, horas_sueno, nivel_estres, síntomas...).
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")  # predicciones pequeñas: evita que OpenMP sature la CPU con los hilos de Flet
import joblib  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from prediction_models import fatigue_model, kpis  # noqa: E402

PKL = ROOT / "models_artifacts" / "modelo_cansancio_manana.pkl"
DEMO_CSV = ROOT / "datasets_void" / "dataset_kairos.csv"
SINTOMAS = fatigue_model.SYMPTOMS
SINTOMAS_ES = {"vision_borrosa": "Visión borrosa", "dolor_ocular": "Dolor en el ojo", "diplopia": "Visión doble",
               "parestesias": "Hormigueo", "debilidad_motora": "Debilidad", "mareo_inestabilidad": "Mareo",
               "problemas_vejiga": "Vejiga", "boira_mental": "Niebla mental"}
FRASES_MOTIVO = {  # (si sube el cansancio, si lo baja)
    "cansancio": ("Hoy has tenido mucho cansancio", "Hoy has tenido buen día"),
    "cansancio_3d": ("Arrastras cansancio de estos días", "Estos días has ido bien"),
    "horas_sueno": ("Has dormido poco", "Has dormido bien"),
    "indice_sueno": ("El sueño no ha sido reparador", "Has descansado bien"),
    "nivel_estres": ("Hoy has tenido estrés", "Hoy has tenido un día tranquilo"),
    "variacion_pasos_pct": ("Te has movido más de lo habitual", "Has dosificado la actividad"),
    "n_sintomas": ("Hoy has notado síntomas", "Sin síntomas hoy"),
    "sintomas_persisten_24h": ("Hay síntomas que duran más de un día", ""),
    "temperatura_manana": ("Mañana hará calor", "Mañana hará fresco"),
    "subida_temp_manana": ("Mañana sube mucho la temperatura", "Mañana baja la temperatura"),
}
CONSEJOS = {
    "horas_sueno": "Intenta acostarte un poco antes esta noche.",
    "indice_sueno": "Una rutina tranquila antes de dormir ayuda a descansar.",
    "nivel_estres": "Reserva un rato para ti y deja lo que no sea urgente.",
    "variacion_pasos_pct": "Mañana dosifica: alterna actividad y descanso.",
    "temperatura_manana": "Haz lo importante a primera hora y busca sitios frescos.",
    "subida_temp_manana": "Ten agua fresca a mano y evita las horas de más calor.",
    "cansancio_3d": "Planifica un día más suave y pide ayuda si la necesitas.",
    "n_sintomas": "Apunta cómo evolucionan los síntomas; si duran más de 24 h, llama a tu enfermera.",
}


@lru_cache(maxsize=1)
def _bundle() -> dict:
    """Carga el .pkl; si falta o no se puede leer (p. ej. otra versión de scikit-learn), reentrena en memoria."""
    try:
        return joblib.load(PKL)
    except Exception as e:  # noqa: BLE001 - OSError, EOFError o incompatibilidad de versión al deserializar
        print(f"No se pudo cargar {PKL.name} ({e}); reentrenando con {DEMO_CSV.name}…")
        try:
            return fatigue_model.train(pd.read_csv(DEMO_CSV).to_dict("records"))
        except (OSError, pd.errors.ParserError) as e2:
            raise RuntimeError(f"Falta el modelo {PKL.name}: ejecuta python prediction_models/train_fatigue.py") from e2


def sintomas_24h(hoy: dict, ayer: dict | None) -> int:
    """Regla clínica: algún síntoma presente hoy y ayer (> 24 h) -> posible brote, avisar a la unidad."""
    if not ayer:
        return 0
    return int(any(int(hoy.get(s, 0) or 0) and int(ayer.get(s, 0) or 0) for s in SINTOMAS))


def prediccion_manana(rows: list[dict], temp_manana: float | None = None) -> dict:
    """Predicción para el paciente: palabras, no números (la energía solo se usa para dibujar la barra)."""
    if not rows:
        return {"titulo": "Aún no hay registros", "frase": "Registra cómo estás hoy y mañana te diremos cómo pinta.",
                "riesgo": None, "energia": None, "cansancio": None, "motivos": [], "consejos": [], "aviso_24h": False}
    df = fatigue_model.build_dataset(rows)
    day = df.iloc[-1].to_dict()
    if temp_manana is not None:
        day["temperatura_manana"] = float(temp_manana)
        day["subida_temp_manana"] = float(temp_manana) - float(day.get("temperatura_c") or temp_manana)
    elif pd.isna(day.get("temperatura_manana")):
        day["temperatura_manana"] = day.get("temperatura_c")
        day["subida_temp_manana"] = 0.0
    p = fatigue_model.predict(_bundle(), day)
    titulo = {"alto": "Mañana puede ser un día duro", "medio": "Mañana, energía justa", "bajo": "Mañana pinta bien"}[p["risk"]]
    motivos, consejos = [], []
    for r in p["reasons"]:
        sube = r["impact"] > 0
        txt = FRASES_MOTIVO.get(r["feature"], (r["label"], r["label"]))[0 if sube else 1]
        if txt:
            motivos.append({"texto": txt, "sube": sube})
        if sube and r["feature"] in CONSEJOS:
            consejos.append(CONSEJOS[r["feature"]])
    if not consejos:
        consejos = ["Sigue con tu rutina: lo estás haciendo bien."]
    aviso = bool(int(day.get("sintomas_persisten_24h") or 0))
    frase = "Tienes síntomas que duran más de 24 horas: llama a tu enfermera de referencia." if aviso else \
        ("Por lo que nos has contado: " + " y ".join(m["texto"].lower() for m in ([m for m in motivos if m["sube"]] or motivos)[:2]) + ".") if motivos else ""
    return {"cansancio": p["fatigue"], "energia": p["energy"], "riesgo": p["risk"], "titulo": titulo, "frase": frase,
            "motivos": motivos, "consejos": consejos[:3], "aviso_24h": aviso}


def historico_avisos(rows: list[dict]) -> list[dict]:
    """Lo que el modelo habría avisado cada día (para medir si los avisos aciertan en la visita)."""
    df = fatigue_model.build_dataset(rows)
    if df.empty:
        return []
    df = df.dropna(subset=["temperatura_manana"])
    nxt = (pd.to_datetime(df.fecha) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    return [{"fecha": f, "risk": r} for f, r in zip(nxt, fatigue_model.predict_risks(_bundle(), df))]


def informe_visita(rows: list[dict], period_days: int = 90, **extra) -> dict:
    return kpis.visit_kpis(rows, period_days=period_days, predictions=historico_avisos(rows), **extra)


@lru_cache(maxsize=1)
def _demo() -> pd.DataFrame:
    try:
        return pd.read_csv(DEMO_CSV)
    except (OSError, pd.errors.ParserError):
        return pd.DataFrame()


def pacientes_demo(n: int = 8) -> list[str]:
    d = _demo()
    return [] if d.empty else list(d.paciente_id.drop_duplicates()[:n])


def filas_demo(paciente_id: str = "PAC_002", hasta: str | None = None) -> list[dict]:
    """Historial de ejemplo del dataset; las fechas se desplazan para que el último día sea `hasta` (por defecto, ayer)."""
    d = _demo()
    if d.empty:
        return []
    cols = [c for c in d.columns if c not in ("cansancio_manana", "dia_malo_manana", "brote_proximos_7d", "brote_proximos_14d", "dias_hasta_brote")]
    sub = d[d.paciente_id == paciente_id][cols].copy()
    if sub.empty:
        return []
    fin = pd.Timestamp(hasta) if hasta else pd.Timestamp.today().normalize() - pd.Timedelta(days=1)
    f = pd.to_datetime(sub.fecha)
    sub["fecha"] = (f + (fin - f.max())).dt.strftime("%Y-%m-%d")
    return sub.to_dict("records")


CONSEJOS_FAMILIA = {
    "alto": ["Ofrécete a hacer la compra o los recados de la tarde.", "Si salís, mejor a primera hora o al atardecer.",
             "Pregúntale qué le vendría bien, sin insistir."],
    "medio": ["Un plan tranquilo y corto le sentará mejor que uno largo.", "Ayuda con alguna tarea pesada de casa."],
    "bajo": ["Mañana es un buen día para hacer algo juntos.", "Recuérdale que no se pase: lo pagaría pasado mañana."],
}


def resumen_visita(inf: dict, nombre: str = "El paciente") -> list[str]:
    """Resumen automático del informe (por reglas, sin IA externa): 3-5 frases para preparar la consulta."""
    k = inf.get("kpis") or {}
    if not k:
        return [f"{nombre} aún no tiene registros suficientes en este periodo."]
    out = []
    tend = {"mejor": "mejorando", "peor": "empeorando", "igual": "estable"}.get(k.get("tendencia") or "", "sin periodo previo para comparar")
    out.append(f"{nombre} ha tenido {k.get('dias_malos', 0)} días malos (cansancio ≥ 7), {k.get('dias_malos_mes', 0):.1f} al mes; tendencia {tend}.")
    if k.get("cansancio_media") is not None:
        sd = k.get("cansancio_sd") or 0
        out.append(f"Cansancio medio {k['cansancio_media']:.1f}/10, {'muy fluctuante' if sd >= 2 else 'bastante estable'} (DE {sd:.1f}); racha más larga de días malos: {k.get('racha_mas_larga', 0)}.")
    trig = k.get("disparador_principal")
    if trig:
        out.append(f"Su principal desencadenante es «{trig['label']}» (+{trig['delta']:.1f} puntos).")
    if (k.get("sensibilidad_calor") or 0) > 0.7:
        out.append(f"Sensible al calor (efecto Uhthoff): +{k['sensibilidad_calor']:.1f} puntos en días > 28 °C o con saltos > 6 °C.")
    if k.get("avisos_acertados_pct") is not None:
        out.append(f"Fiabilidad: {k['avisos_acertados_pct']:.0f} % de los avisos acabaron en día malo; adherencia {k.get('adherencia_pct') or 0:.0f} %"
                   + (" (baja: leer con cautela)." if (k.get("adherencia_pct") or 0) < 60 else "."))
    if k.get("gasto_eur_mes"):
        out.append(f"Gasto de bolsillo: {k['gasto_eur_mes']:.0f} €/mes (referencia SEN 583-1.500 €/mes).")
    return out


def responder_pregunta(inf: dict, pregunta: str) -> str:
    """Asistente del informe por palabras clave (sin IA externa): contesta con los datos del periodo."""
    k, q = inf.get("kpis") or {}, (pregunta or "").lower()
    if not k:
        return "No hay datos en este periodo."
    f = lambda v, d=1: "—" if v is None else f"{v:.{d}f}"  # noqa: E731
    temas = [
        (("sueñ", "dorm", "duerm", "noche"), f"Duerme {f(k.get('sueno_media_h'))} h de media; {f(k.get('noches_menos_6h_pct'), 0)} % de noches < 6 h. "
                                    + (f"Cansancio al día siguiente: {f(k.get('cansancio_tras_dormir_poco'))} tras dormir poco frente a "
                                       f"{f(k.get('cansancio_tras_dormir_bien'))} tras dormir bien."
                                       if k.get("cansancio_tras_dormir_poco") is not None else
                                       "En este periodo no hay noches cortas suficientes para comparar.")),
        (("calor", "temperat", "uhthoff", "frío", "frio"), f"Sensibilidad al calor: {f(k.get('sensibilidad_calor'))} puntos más de cansancio en días > 28 °C o con saltos > 6 °C."),
        (("aviso", "alerta", "fiab", "acier"), f"{f(k.get('avisos_acertados_pct'), 0)} % de los avisos de riesgo alto acabaron en día malo y "
                                               f"{f(k.get('dias_malos_sin_aviso_pct'), 0)} % de los días malos no tuvieron aviso."),
        (("adher", "registr"), f"Ha registrado el {f(k.get('adherencia_pct'), 0)} % de los días del periodo."),
        (("gasto", "coste", "dinero", "euro", "€"), f"Gasto de bolsillo: {f(k.get('gasto_eur_mes'), 0)} €/mes. Por categoría: "
                                                     + (", ".join(f"{c} {v:.0f} €" for c, v in (k.get('gasto_por_categoria') or {}).items()) or "sin datos") + "."),
        (("trabaj", "plan", "funcional"), f"Días de trabajo perdidos: {k.get('dias_trabajo_perdidos') if k.get('dias_trabajo_perdidos') is not None else '—'}; "
                                          f"planes cancelados: {k.get('planes_cancelados') if k.get('planes_cancelados') is not None else '—'}."),
        (("desencaden", "disparad", "causa", "estrés", "estres"), "Desencadenantes: " + (", ".join(f"{b['label']} {b['delta']:+.1f}" for b in (inf.get('charts') or {}).get('disparadores', [])) or "sin datos") + "."),
        (("brote", "racha", "pseudo"), f"Racha más larga de días malos: {k.get('racha_mas_larga', 0)} días. Los brotes se vigilan con la regla de síntomas > 24 h y los confirma la unidad."),
        (("tendenc", "evoluc", "mejor", "peor", "malo"), f"Días malos: {f(k.get('dias_malos_mes'))} al mes (antes {f(k.get('dias_malos_mes_antes'))}); tendencia {k.get('tendencia') or '—'}."),
        (("cuestion", "mfis", "eq", "barthel", "hads", "fss"), "Cuestionarios: " + (", ".join(f"{c} {v['valor']}" for c, v in (k.get('cuestionarios') or {}).items()) or "aún no hay") + "."),
    ]
    for claves, resp in temas:
        if any(c in q for c in claves):
            return resp
    return "Puedo responder sobre: sueño, calor, avisos, adherencia, gastos, trabajo, desencadenantes, brotes, tendencia y cuestionarios."
