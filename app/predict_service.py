"""Pure inference service: 7-day fatigue/pseudo-relapse risk."""

from pathlib import Path
import joblib
import pandas as pd

# Robust path relative to the repository root
_PKL_PATH = Path(__file__).resolve().parent.parent / "models_artifacts" / "modelo_fatiga_em.pkl"

_BUNDLE = joblib.load(_PKL_PATH)
_MODEL = _BUNDLE["modelo"]
_THRESHOLD = _BUNDLE["umbral_optimo"]
_EXPECTED_COLUMNS = _BUNDLE["columnas_features"]
_READABLE_NAMES = _BUNDLE["nombres_legibles"]

_SYMPTOM_COLS = [
    "vision_borrosa",
    "dolor_ocular",
    "diplopia",
    "parestesias",
    "debilidad_motora",
    "mareo_inestabilidad",
    "problemas_vejiga",
    "boira_mental",
]


def _normalize_record(record: dict, index: int) -> dict:
    """
    Flattens a record (whether it comes flat or with a 'data' sub-dict from LogPatient)
    using defensive reads (.get) with neutral physiological default values.
    """
    payload = record.get("data", record) if isinstance(record.get("data"), dict) else record

    row = {
        "paciente_id": str(record.get("paciente_id") or record.get("UUID") or "PAC_ANON"),
        "dia": int(payload.get("dia", index + 1)),
        "estacion": str(payload.get("estacion", "Primavera")),
        "horas_sueno": float(payload.get("horas_sueno", 7.3)),
        "indice_sueno": float(payload.get("indice_sueno", 72.0)),
        "nivel_estres": float(payload.get("nivel_estres", 4.0)),
        "pasos_diarios": float(payload.get("pasos_diarios", 6000.0)),
        "variacion_pasos_pct": float(payload.get("variacion_pasos_pct", 0.0)),
        "temperatura_c": float(payload.get("temperatura_c", 20.0)),
        "variacion_temperatura_c": float(payload.get("variacion_temperatura_c", 0.0)),
        "sintomas_persisten_24h": int(bool(payload.get("sintomas_persisten_24h", 0))),
    }

    for symptom in _SYMPTOM_COLS:
        row[symptom] = int(bool(payload.get(symptom, 0)))

    return row


def predict_from_records(records: list[dict] | dict) -> dict:
    """
    Receives a patient's recent history as list[dict] (or a single day dict)
    and returns a JSON-serializable dict with the prediction and its clinical explanation.
    """
    if isinstance(records, dict):
        records = [records]

    if not records:
        raise ValueError("At least one daily record dict is required to run inference.")

    clean_rows = [_normalize_record(r, i) for i, r in enumerate(records)]
    df = pd.DataFrame(clean_rows).sort_values("dia").reset_index(drop=True)

    # Feature engineering identical to training
    for col in ["nivel_estres", "indice_sueno", "pasos_diarios", "temperatura_c"]:
        df[f"{col}_media_3d"] = df[col].rolling(3, min_periods=1).mean()
        df[f"{col}_diff_personal"] = df[col] - df[col].mean()

    df["total_sintomas_hoy"] = df[_SYMPTOM_COLS].sum(axis=1)
    df = pd.get_dummies(df, columns=["estacion"])

    # Align exact columns with the trained model
    X_inf = df.reindex(columns=_EXPECTED_COLUMNS, fill_value=0)
    today_X = X_inf.iloc[[-1]]
    today_raw = df.iloc[-1]

    probability = float(_MODEL.predict_proba(today_X)[0, 1])
    alert_active = probability >= _THRESHOLD

    # Local explainability based on tree importance and active magnitude
    importances = _MODEL.feature_importances_
    contributions = {}
    for index, col in enumerate(_EXPECTED_COLUMNS):
        value = float(today_X[col].values[0])
        if col in _READABLE_NAMES and value != 0:
            contributions[col] = importances[index] * abs(value)

    top_cols = sorted(contributions, key=contributions.get, reverse=True)[:3]
    reasons = [_READABLE_NAMES[c] for c in top_cols]

    # Clinical safeguard (>24h -> possible real relapse)
    possible_real_relapse = bool(today_raw["sintomas_persisten_24h"] == 1)

    if possible_real_relapse:
        recommendation = "Els teus símptomes persisteixen més de 24 h. Contacta amb el teu equip mèdic per valorar un possible brot."
    elif alert_active:
        recommendation = "Risc elevat de fatiga/pseudobrot en els pròxims dies. Prioritza el descans, la hidratació i ambients frescos."
    else:
        recommendation = "Paràmetres estables dins de la teva línia base habitual."

    return {
        "paciente_id": str(today_raw["paciente_id"]),
        "dia": int(today_raw["dia"]),
        "probabilidad_riesgo": round(probability, 3),
        "nivel_riesgo": "ALTO" if alert_active else ("MODERADO" if probability >= 0.40 else "BAJO"),
        "alerta_fatiga_pseudobrot": alert_active,
        "motivos_principales": reasons,
        "aviso_clinico_brote_real": possible_real_relapse,
        "recomendacion": recommendation,
    }
