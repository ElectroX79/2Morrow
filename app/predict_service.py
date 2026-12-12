"""
Propósito: Servicio puro de inferencia clínica para predicción de riesgo de fatiga/pseudobrot en 7 días.
Dependencias / Tablas: joblib, pandas. Consume registros estándar extraídos de LogPatient (sin acoplamiento a Supabase/Flet).
Contrato de Entrada/Salida: predecir_desde_registros(registros: list[dict] | dict) -> dict
"""

from pathlib import Path
import joblib
import pandas as pd

# Ruta robusta relativa a la raíz del repositorio
_RUTA_PKL = Path(__file__).resolve().parent.parent / "models_artifacts" / "modelo_fatiga_em.pkl"

_PAQUETE = joblib.load(_RUTA_PKL)
_MODELO = _PAQUETE["modelo"]
_UMBRAL = _PAQUETE["umbral_optimo"]
_COLUMNAS_ESPERADAS = _PAQUETE["columnas_features"]
_NOMBRES_LEGIBLES = _PAQUETE["nombres_legibles"]

_COLS_SINTOMAS = [
    "vision_borrosa",
    "dolor_ocular",
    "diplopia",
    "parestesias",
    "debilidad_motora",
    "mareo_inestabilidad",
    "problemas_vejiga",
    "boira_mental",
]


def _normalizar_registro(reg: dict, idx: int) -> dict:
    """
    Aplana un registro (tanto si viene plano como si trae sub-diccionario 'data' de LogPatient)
    aplicando lecturas defensivas (.get) con valores fisiológicos neutros por defecto.
    """
    payload = reg.get("data", reg) if isinstance(reg.get("data"), dict) else reg

    fila = {
        "paciente_id": str(reg.get("paciente_id") or reg.get("UUID") or "PAC_ANON"),
        "dia": int(payload.get("dia", idx + 1)),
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

    for sintoma in _COLS_SINTOMAS:
        fila[sintoma] = int(bool(payload.get(sintoma, 0)))

    return fila


def predecir_desde_registros(registros: list[dict] | dict) -> dict:
    """
    Recibe el historial reciente de un paciente en formato list[dict] (o un único dict del día)
    y retorna un diccionario JSON-serializable con la predicción y su explicación clínica.
    """
    if isinstance(registros, dict):
        registros = [registros]

    if not registros:
        raise ValueError("Se requiere al menos un diccionario de registro diario para realizar la inferencia.")

    filas_limpias = [_normalizar_registro(r, i) for i, r in enumerate(registros)]
    df = pd.DataFrame(filas_limpias).sort_values("dia").reset_index(drop=True)

    # Ingeniería de características idéntica al entrenamiento
    for col in ["nivel_estres", "indice_sueno", "pasos_diarios", "temperatura_c"]:
        df[f"{col}_media_3d"] = df[col].rolling(3, min_periods=1).mean()
        df[f"{col}_diff_personal"] = df[col] - df[col].mean()

    df["total_sintomas_hoy"] = df[_COLS_SINTOMAS].sum(axis=1)
    df = pd.get_dummies(df, columns=["estacion"])

    # Alinear columnas exactas con el modelo entrenado
    X_inf = df.reindex(columns=_COLUMNAS_ESPERADAS, fill_value=0)
    hoy_X = X_inf.iloc[[-1]]
    hoy_raw = df.iloc[-1]

    # Predicción probabilística
    probabilidad = float(_MODELO.predict_proba(hoy_X)[0, 1])
    alerta_activa = probabilidad >= _UMBRAL

    # Explicabilidad local basada en importancia del árbol y magnitud activa
    importancias = _MODELO.feature_importances_
    contribuciones = {}
    for idx, col in enumerate(_COLUMNAS_ESPERADAS):
        val = float(hoy_X[col].values[0])
        if col in _NOMBRES_LEGIBLES and val != 0:
            contribuciones[col] = importancias[idx] * abs(val)

    top_cols = sorted(contribuciones, key=contribuciones.get, reverse=True)[:3]
    motivos = [_NOMBRES_LEGIBLES[c] for c in top_cols]

    # Salvaguarda clínica (>24h -> posible brote real)
    posible_brote_real = bool(hoy_raw["sintomas_persisten_24h"] == 1)

    if posible_brote_real:
        recomendacion = "Tus síntomas persisten más de 24h. Contacta con tu equipo médico para valorar un posible brote."
    elif alerta_activa:
        recomendacion = "Riesgo elevado de fatiga/pseudobrot en los próximos días. Prioriza descanso, hidratación y ambientes frescos."
    else:
        recomendacion = "Parámetros estables dentro de tu línea base habitual."

    return {
        "paciente_id": str(hoy_raw["paciente_id"]),
        "dia": int(hoy_raw["dia"]),
        "probabilidad_riesgo": round(probabilidad, 3),
        "nivel_riesgo": "ALTO" if alerta_activa else ("MODERADO" if probabilidad >= 0.40 else "BAJO"),
        "alerta_fatiga_pseudobrot": alerta_activa,
        "motivos_principales": motivos,
        "aviso_clinico_brote_real": posible_brote_real,
        "recomendacion": recomendacion,
    }