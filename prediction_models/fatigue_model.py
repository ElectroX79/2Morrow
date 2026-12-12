"""
Propósito:
    Modelo de Kairos: predice el cansancio de MAÑANA (0-10) de un paciente con lo que sabemos HOY por la noche
    (su registro de hoy + la previsión del tiempo de mañana) y explica qué lo sube o lo baja.
    Los brotes NO se predicen aquí: se detectan con la regla clínica (síntomas que duran > 24 h).

Dependencias / Tablas:
    numpy, pandas, scikit-learn. No importa flet ni supabase (ARCHITECTURE.md §5.4).
    Entrada: filas diarias con las columnas de dataset_kairos.csv (dataset del equipo + cansancio).
    En Supabase es LogPatient con event_type="registro_diario" y data = esas mismas columnas
    (ver prediction_models/EVENTS.md); rows_from_logpatient() las convierte.

Contrato de Entrada/Salida:
    rows_from_logpatient(rows: list[dict]) -> list[dict]     filas de LogPatient -> filas diarias
    build_dataset(rows: list[dict]) -> pd.DataFrame          añade variables y el objetivo
    train(rows: list[dict], seed: int = 0) -> dict           {"model", "features", "threshold", "metrics", "medians"}
    predict(bundle: dict, day: dict) -> dict                 {"fatigue", "energy", "risk", "reasons"}
    predict_risks(bundle: dict, df: pd.DataFrame) -> list[str]   riesgo ("bajo"/"medio"/"alto") por fila, en lote
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

SYMPTOMS: list[str] = ["vision_borrosa", "dolor_ocular", "diplopia", "parestesias", "debilidad_motora",
                       "mareo_inestabilidad", "problemas_vejiga", "boira_mental"]
FEATURES: list[str] = ["cansancio", "cansancio_3d", "horas_sueno", "indice_sueno", "nivel_estres", "variacion_pasos_pct",
                       "n_sintomas", "sintomas_persisten_24h", "temperatura_manana", "subida_temp_manana"]
LABELS_ES: dict[str, str] = {
    "cansancio": "Cansancio de hoy", "cansancio_3d": "Cansancio de los últimos días", "horas_sueno": "Horas de sueño",
    "indice_sueno": "Calidad del sueño", "nivel_estres": "Estrés", "variacion_pasos_pct": "Actividad respecto a lo habitual",
    "n_sintomas": "Síntomas de hoy", "sintomas_persisten_24h": "Síntomas que duran más de 24 h",
    "temperatura_manana": "Calor mañana", "subida_temp_manana": "Subida brusca de temperatura"}
BAD_DAY: float = 7.0  # criterio del mentor


def rows_from_logpatient(rows: list[dict]) -> list[dict]:
    """LogPatient (event_type="registro_diario") -> una fila diaria con paciente_id y fecha."""
    return [{"paciente_id": r["UUID"], "fecha": str(r["datetime"])[:10], **(r.get("data") or {})}
            for r in rows if r.get("event_type") == "registro_diario"]


def build_dataset(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values(["paciente_id", "fecha"]).reset_index(drop=True)
    g = df.groupby("paciente_id")
    d = pd.to_datetime(df.fecha)
    seguido = (pd.to_datetime(g.fecha.shift(-1)) - d) == pd.Timedelta(days=1)
    df["n_sintomas"] = df[[s for s in SYMPTOMS if s in df]].sum(axis=1)
    df["cansancio_3d"] = g.cansancio.transform(lambda s: s.rolling(3, min_periods=1).mean())
    # la temperatura de mañana se conoce hoy (previsión de Open-Meteo)
    df["temperatura_manana"] = np.where(seguido, g.temperatura_c.shift(-1), np.nan)
    df["subida_temp_manana"] = df.temperatura_manana - df.temperatura_c
    df["cansancio_manana"] = np.where(seguido, g.cansancio.shift(-1), np.nan)
    return df


def train(rows: list[dict], seed: int = 0) -> dict:
    """Entrena y valida con pacientes que el modelo no ha visto. Umbral del aviso: detectar >= 80 % de días malos."""
    df = build_dataset(rows).dropna(subset=["cansancio_manana"])
    X, y, grp = df[FEATURES], df.cansancio_manana, df.paciente_id
    tr, te = next(GroupShuffleSplit(test_size=0.2, random_state=seed).split(X, y, grp))
    model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=4, random_state=seed)
    model.fit(X.iloc[tr], y.iloc[tr])
    p, yt = model.predict(X.iloc[te]), y.iloc[te]
    bad = yt >= BAD_DAY
    thr = max([t for t in np.arange(4.0, 8.01, 0.1) if ((p >= t) & bad).sum() / max(1, bad.sum()) >= 0.8], default=6.0)
    hit = p >= thr
    metrics = {"mae": round(float(mean_absolute_error(yt, p)), 2),
               "baseline_mae_igual_que_hoy": round(float(mean_absolute_error(yt, X.iloc[te].cansancio)), 2),
               "recall": round(float((bad & hit).sum() / max(1, bad.sum())), 2),
               "precision": round(float((bad & hit).sum() / max(1, hit.sum())), 2),
               "auc": round(float(roc_auc_score(bad, p)), 2) if bad.any() and (~bad).any() else None}
    model.fit(X, y)
    return {"model": model, "features": FEATURES, "threshold": round(float(thr), 1), "metrics": metrics,
            "medians": X.median(numeric_only=True).to_dict()}


def predict(bundle: dict, day: dict) -> dict:
    """Predicción para mañana + motivos (cuánto cambia si esa variable fuera la típica)."""
    feats, med, m = bundle["features"], bundle["medians"], bundle["model"]
    x = pd.DataFrame([{f: day.get(f, np.nan) for f in feats}])
    fat = float(np.clip(m.predict(x)[0], 0, 10))
    reasons = []
    for f in feats:
        if pd.isna(x.at[0, f]):
            continue
        x2 = x.copy()
        x2.at[0, f] = med.get(f, x.at[0, f])
        impact = fat - float(m.predict(x2)[0])
        if abs(impact) > 0.1:
            reasons.append({"feature": f, "label": LABELS_ES[f], "impact": round(impact, 2)})
    reasons.sort(key=lambda r: -abs(r["impact"]))
    return {"fatigue": round(fat, 1), "energy": int(round(100 - fat * 10)), "risk": risk_level(bundle, fat), "reasons": reasons[:3]}


def risk_level(bundle: dict, fatigue: float) -> str:
    thr = bundle.get("threshold", 6.0)
    return "alto" if fatigue >= thr else "medio" if fatigue >= thr - 1.5 else "bajo"


def predict_risks(bundle: dict, df: pd.DataFrame) -> list[str]:
    """Riesgo de mañana para muchas filas a la vez (sin motivos): para el histórico de avisos."""
    if df.empty:
        return []
    fats = np.clip(bundle["model"].predict(df.reindex(columns=bundle["features"])), 0, 10)
    return [risk_level(bundle, float(f)) for f in fats]
