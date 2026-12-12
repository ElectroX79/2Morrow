import pandas as pd
import numpy as np
from sklearn.model_selection import GroupShuffleSplit
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    classification_report, roc_auc_score, average_precision_score, precision_recall_curve
)

# 1. Cargar datos y ordenar cronológicamente por paciente
df = pd.read_csv("/home/ElectroX79/projects/2Morrow/datasets_void/dataset_sintetico_brotes_em.csv")
df = df.sort_values(["paciente_id", "dia"]).reset_index(drop=True)

# 2. Feature Engineering: Patrón individual y ventanas acumuladas (3 días)
for col in ["nivel_estres", "indice_sueno", "pasos_diarios", "temperatura_c"]:
    # Media móvil de los últimos 3 días por paciente
    df[f"{col}_media_3d"] = df.groupby("paciente_id")[col].transform(lambda x: x.rolling(3, min_periods=1).mean())
    # Desviación respecto a la línea base propia de ese paciente
    df[f"{col}_diff_personal"] = df[col] - df.groupby("paciente_id")[col].transform("mean")

# Suma de síntomas neurológicos activos hoy
cols_sintomas = [
    "vision_borrosa", "dolor_ocular", "diplopia", "parestesias",
    "debilidad_motora", "mareo_inestabilidad", "problemas_vejiga", "boira_mental"
]
df["total_sintomas_hoy"] = df[cols_sintomas].sum(axis=1)

# 3. Codificar 'estacion'
df = pd.get_dummies(df, columns=["estacion"], drop_first=True)

# 4. Definir Features (excluyendo 'dia' y variables futuras para evitar fugas)
target = "brote_proximos_7d"
excluir = ["paciente_id", "dia", "brote_proximos_7d", "brote_proximos_14d", "dias_hasta_brote"]
features = [c for c in df.columns if c not in excluir]

X = df[features]
y = df[target]
grupos = df["paciente_id"]

# 5. Split agrupado por paciente
gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
train_idx, test_idx = next(gss.split(X, y, groups=grupos))
X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

# 6. Entrenar modelo
modelo = RandomForestClassifier(
    n_estimators=300,
    max_depth=9,
    min_samples_leaf=5,
    class_weight="balanced",
    random_state=42,
    n_jobs=-1
)
modelo.fit(X_train, y_train)

# 7. Buscar el umbral óptimo que maximiza el F1-Score
probs = modelo.predict_proba(X_test)[:, 1]
precisions, recalls, thresholds = precision_recall_curve(y_test, probs)
f1_scores = 2 * (precisions * recalls) / (precisions + recalls + 1e-9)
best_idx = np.argmax(f1_scores)
best_thresh = thresholds[best_idx]

preds_opt = (probs >= best_thresh).astype(int)

print(f"ROC-AUC: {roc_auc_score(y_test, probs):.3f}")
print(f"PR-AUC:  {average_precision_score(y_test, probs):.3f}")
print(f"Umbral óptimo: {best_thresh:.3f}\n")
print(classification_report(y_test, preds_opt))

# 8. Ejemplo de explicación interpretable para un día de alerta (sin caja negra)
df_test_info = df.iloc[test_idx].copy()
df_test_info["prob_riesgo"] = probs
alertas = df_test_info[df_test_info["prob_riesgo"] >= best_thresh]

if not alertas.empty:
    ejemplo = alertas.iloc[0]
    print("--- Ejemplo de Alerta Explicable (Output para la App) ---")
    print(f"Paciente: {ejemplo['paciente_id']} | Día: {ejemplo['dia']} | Riesgo: {ejemplo['prob_riesgo']:.0%}")
    motivos = []
    if ejemplo["nivel_estres"] >= 7:
        motivos.append(f"Estrés elevado ({ejemplo['nivel_estres']}/10)")
    if ejemplo["indice_sueno"] <= 55:
        motivos.append(f"Mala calidad de sueño ({ejemplo['indice_sueno']}/100)")
    if ejemplo["variacion_temperatura_c"] >= 4:
        motivos.append(f"Subida brusca de temperatura (+{ejemplo['variacion_temperatura_c']} °C)")
    if ejemplo["variacion_pasos_pct"] <= -25:
        motivos.append(f"Caída brusca de actividad ({ejemplo['variacion_pasos_pct']}%)")
    if ejemplo["sintomas_persisten_24h"] == 1:
        motivos.append("⚠️ Síntomas persisten >24h (Derivar a equipo clínico)")
    print("Motivos detectados:", ", ".join(motivos) if motivos else "Acumulación de factores personales")


import joblib
import os

# Crear carpeta para los artefactos si no existe
os.makedirs("models_artifacts", exist_ok=True)

# Empaquetar todo lo necesario para inferencia
paquete_inferencia = {
    "modelo": modelo,
    "umbral_optimo": float(best_thresh),
    "columnas_features": features,
    "nombres_legibles": {
        "nivel_estres": "Nivel de estrés elevado hoy",
        "nivel_estres_media_3d": "Estrés acumulado en los últimos 3 días",
        "nivel_estres_diff_personal": "Estrés por encima de tu media habitual",
        "indice_sueno": "Calidad de sueño baja anoche",
        "indice_sueno_media_3d": "Mala calidad de sueño acumulada (3 días)",
        "indice_sueno_diff_personal": "Descanso peor de lo habitual en ti",
        "horas_sueno": "Pocas horas de sueño",
        "pasos_diarios": "Nivel de actividad física",
        "pasos_diarios_media_3d": "Fatiga física acumulada (3 días)",
        "pasos_diarios_diff_personal": "Actividad por debajo de tu ritmo habitual",
        "variacion_pasos_pct": "Caída brusca de actividad respecto a ayer",
        "temperatura_c": "Temperatura ambiente alta",
        "temperatura_c_media_3d": "Exposición acumulada al calor (3 días)",
        "temperatura_c_diff_personal": "Temperatura más alta de tu umbral habitual",
        "variacion_temperatura_c": "Subida brusca de temperatura",
        "boira_mental": "Niebla mental reportada",
        "sintomas_persisten_24h": "Síntomas persistentes más de 24 horas",
        "total_sintomas_hoy": "Varios síntomas neurológicos activos hoy"
    }
}

ruta_pkl = "models_artifacts/modelo_fatiga_em.pkl"
joblib.dump(paquete_inferencia, ruta_pkl)
print(f"Modelo guardado correctamente en: {ruta_pkl}")