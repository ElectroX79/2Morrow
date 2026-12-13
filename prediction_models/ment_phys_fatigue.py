import pandas as pd
import numpy as np
from sklearn.model_selection import GroupShuffleSplit
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    classification_report, roc_auc_score, average_precision_score, precision_recall_curve
)

# 1. Load data and sort chronologically per patient
df = pd.read_csv("/home/ElectroX79/projects/2Morrow/datasets_void/dataset_sintetico_brotes_em.csv")
df = df.sort_values(["paciente_id", "dia"]).reset_index(drop=True)

# 2. Feature engineering: individual pattern and rolling windows (3 days)
for col in ["nivel_estres", "indice_sueno", "pasos_diarios", "temperatura_c"]:
    # Moving average of the last 3 days per patient
    df[f"{col}_media_3d"] = df.groupby("paciente_id")[col].transform(lambda x: x.rolling(3, min_periods=1).mean())
    # Deviation from that patient's own baseline
    df[f"{col}_diff_personal"] = df[col] - df.groupby("paciente_id")[col].transform("mean")

# Sum of active neurological symptoms today
symptom_cols = [
    "vision_borrosa", "dolor_ocular", "diplopia", "parestesias",
    "debilidad_motora", "mareo_inestabilidad", "problemas_vejiga", "boira_mental"
]
df["total_sintomas_hoy"] = df[symptom_cols].sum(axis=1)

# 3. Encode 'estacion'
df = pd.get_dummies(df, columns=["estacion"], drop_first=True)

# 4. Define features (excluding 'dia' and future variables to avoid leakage)
target = "brote_proximos_7d"
exclude = ["paciente_id", "dia", "brote_proximos_7d", "brote_proximos_14d", "dias_hasta_brote"]
features = [c for c in df.columns if c not in exclude]

X = df[features]
y = df[target]
groups = df["paciente_id"]

# 5. Grouped split by patient
splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
train_idx, test_idx = next(splitter.split(X, y, groups=groups))
X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

# 6. Train model
model = RandomForestClassifier(
    n_estimators=300,
    max_depth=9,
    min_samples_leaf=5,
    class_weight="balanced",
    random_state=42,
    n_jobs=-1
)
model.fit(X_train, y_train)

# 7. Find the optimal threshold that maximizes F1-Score
probs = model.predict_proba(X_test)[:, 1]
precisions, recalls, thresholds = precision_recall_curve(y_test, probs)
f1_scores = 2 * (precisions * recalls) / (precisions + recalls + 1e-9)
best_idx = np.argmax(f1_scores)
best_thresh = thresholds[best_idx]

preds_opt = (probs >= best_thresh).astype(int)

print(f"ROC-AUC: {roc_auc_score(y_test, probs):.3f}")
print(f"PR-AUC:  {average_precision_score(y_test, probs):.3f}")
print(f"Optimal threshold: {best_thresh:.3f}\n")
print(classification_report(y_test, preds_opt))

# 8. Example of an interpretable explanation for an alert day (no black box)
test_info = df.iloc[test_idx].copy()
test_info["prob_riesgo"] = probs
alerts = test_info[test_info["prob_riesgo"] >= best_thresh]

if not alerts.empty:
    example = alerts.iloc[0]
    print("--- Example of Explainable Alert (App Output) ---")
    print(f"Patient: {example['paciente_id']} | Day: {example['dia']} | Risk: {example['prob_riesgo']:.0%}")
    reasons = []
    if example["nivel_estres"] >= 7:
        reasons.append(f"High stress ({example['nivel_estres']}/10)")
    if example["indice_sueno"] <= 55:
        reasons.append(f"Poor sleep quality ({example['indice_sueno']}/100)")
    if example["variacion_temperatura_c"] >= 4:
        reasons.append(f"Sudden temperature rise (+{example['variacion_temperatura_c']} °C)")
    if example["variacion_pasos_pct"] <= -25:
        reasons.append(f"Sudden drop in activity ({example['variacion_pasos_pct']}%)")
    if example["sintomas_persisten_24h"] == 1:
        reasons.append("⚠️ Symptoms persist >24h (refer to clinical team)")
    print("Detected reasons:", ", ".join(reasons) if reasons else "Accumulation of personal factors")


import joblib
import os

# Create the folder for artifacts if it does not exist
os.makedirs("models_artifacts", exist_ok=True)

# Package everything needed for inference
inference_bundle = {
    "modelo": model,
    "umbral_optimo": float(best_thresh),
    "columnas_features": features,
    "nombres_legibles": {
        "nivel_estres": "Nivell d'estrès elevat avui",
        "nivel_estres_media_3d": "Estrès acumulat en els últims 3 dies",
        "nivel_estres_diff_personal": "Estrès per sobre de la teva mitjana habitual",
        "indice_sueno": "Qualitat de son baixa anit",
        "indice_sueno_media_3d": "Mala qualitat de son acumulada (3 dies)",
        "indice_sueno_diff_personal": "Descans pitjor del que és habitual en tu",
        "horas_sueno": "Poques hores de son",
        "pasos_diarios": "Nivell d'activitat física",
        "pasos_diarios_media_3d": "Fatiga física acumulada (3 dies)",
        "pasos_diarios_diff_personal": "Activitat per sota del teu ritme habitual",
        "variacion_pasos_pct": "Caiguda brusca d'activitat respecte a ahir",
        "temperatura_c": "Temperatura ambiental alta",
        "temperatura_c_media_3d": "Exposició acumulada a la calor (3 dies)",
        "temperatura_c_diff_personal": "Temperatura més alta del teu llindar habitual",
        "variacion_temperatura_c": "Pujada brusca de temperatura",
        "boira_mental": "Boira mental reportada",
        "sintomas_persisten_24h": "Símptomes persistents més de 24 hores",
        "total_sintomas_hoy": "Diversos símptomes neurològics actius avui"
    }
}

pkl_path = "models_artifacts/modelo_fatiga_em.pkl"
joblib.dump(inference_bundle, pkl_path)
print(f"Model successfully saved to: {pkl_path}")
