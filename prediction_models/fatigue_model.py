"""Tomorrow's fatigue model (0-10) using today's log and the weather."""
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
FEATURE_LABELS: dict[str, str] = {
    "cansancio": "Cansament d'avui", "cansancio_3d": "Cansament dels últims dies", "horas_sueno": "Hores de son",
    "indice_sueno": "Qualitat del son", "nivel_estres": "Estrès", "variacion_pasos_pct": "Activitat respecte a l'habitual",
    "n_sintomas": "Símptomes d'avui", "sintomas_persisten_24h": "Símptomes que duren més de 24 h",
    "temperatura_manana": "Calor demà", "subida_temp_manana": "Pujada brusca de temperatura"}
BAD_DAY: float = 7.0  # mentor's criterion


def rows_from_log_patient(rows: list[dict]) -> list[dict]:
    """LogPatient (event_type="registro_diario") -> one daily row with patient_id and date."""
    return [{"paciente_id": r["UUID"], "fecha": str(r["datetime"])[:10], **(r.get("data") or {})}
            for r in rows if r.get("event_type") == "registro_diario"]


def build_dataset(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values(["paciente_id", "fecha"]).reset_index(drop=True)
    g = df.groupby("paciente_id")
    d = pd.to_datetime(df.fecha)
    consecutive = (pd.to_datetime(g.fecha.shift(-1)) - d) == pd.Timedelta(days=1)
    df["n_sintomas"] = df[[s for s in SYMPTOMS if s in df]].sum(axis=1)
    df["cansancio_3d"] = g.cansancio.transform(lambda s: s.rolling(3, min_periods=1).mean())
    # tomorrow's temperature is known today (Open-Meteo forecast)
    df["temperatura_manana"] = np.where(consecutive, g.temperatura_c.shift(-1), np.nan)
    df["subida_temp_manana"] = df.temperatura_manana - df.temperatura_c
    df["cansancio_manana"] = np.where(consecutive, g.cansancio.shift(-1), np.nan)
    return df


def train(rows: list[dict], seed: int = 0) -> dict:
    """Train and validate on held-out patients. Alert threshold: catch >= 80% of bad days."""
    df = build_dataset(rows).dropna(subset=["cansancio_manana"])
    X, y, grp = df[FEATURES], df.cansancio_manana, df.paciente_id
    train_idx, test_idx = next(GroupShuffleSplit(test_size=0.2, random_state=seed).split(X, y, grp))
    model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=4, random_state=seed)
    model.fit(X.iloc[train_idx], y.iloc[train_idx])
    p, yt = model.predict(X.iloc[test_idx]), y.iloc[test_idx]
    bad = yt >= BAD_DAY
    threshold = max([t for t in np.arange(4.0, 8.01, 0.1) if ((p >= t) & bad).sum() / max(1, bad.sum()) >= 0.8], default=6.0)
    hit = p >= threshold
    metrics = {"mae": round(float(mean_absolute_error(yt, p)), 2),
               "baseline_mae_same_as_today": round(float(mean_absolute_error(yt, X.iloc[test_idx].cansancio)), 2),
               "recall": round(float((bad & hit).sum() / max(1, bad.sum())), 2),
               "precision": round(float((bad & hit).sum() / max(1, hit.sum())), 2),
               "auc": round(float(roc_auc_score(bad, p)), 2) if bad.any() and (~bad).any() else None}
    model.fit(X, y)
    return {"model": model, "features": FEATURES, "threshold": round(float(threshold), 1), "metrics": metrics,
            "medians": X.median(numeric_only=True).to_dict()}


def predict(bundle: dict, day: dict) -> dict:
    """Tomorrow's prediction plus reasons (how much it changes if that variable were typical)."""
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
            reasons.append({"feature": f, "label": FEATURE_LABELS[f], "impact": round(impact, 2)})
    reasons.sort(key=lambda r: -abs(r["impact"]))
    return {"fatigue": round(fat, 1), "energy": int(round(100 - fat * 10)), "risk": risk_level(bundle, fat), "reasons": reasons[:3]}


def risk_level(bundle: dict, fatigue: float) -> str:
    threshold = bundle.get("threshold", 6.0)
    return "alto" if fatigue >= threshold else "medio" if fatigue >= threshold - 1.5 else "bajo"


def predict_risks(bundle: dict, df: pd.DataFrame) -> list[str]:
    """Tomorrow's risk for many rows at once (without reasons): for the alert history."""
    if df.empty:
        return []
    fats = np.clip(bundle["model"].predict(df.reindex(columns=bundle["features"])), 0, 10)
    return [risk_level(bundle, float(f)) for f in fats]
