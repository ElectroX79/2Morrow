"""Flows that combine data and model: prediction, daily check-in and alerts."""
from __future__ import annotations

from datetime import date, timedelta

from data_base import DatabaseManager
from kairos_data import patient_profile, read_records, save_event
from kairos_service import FAMILY_TIPS, SYMPTOMS, symptoms_24h, tomorrow_prediction
from weather_service import today_tomorrow_tmax


def prediction_for(db: DatabaseManager, uuid: str) -> dict:
    rows = read_records(db, uuid)
    profile = patient_profile(db, uuid) or {}
    province = profile.get("provincia", "Barcelona")
    today_temp, tomorrow_temp = today_tomorrow_tmax(province)
    try:
        prediction = tomorrow_prediction(rows, tomorrow_temp)
    except Exception as e:  # noqa: BLE001 - never break the UI
        print(f"Error building the prediction: {e}")
        prediction = tomorrow_prediction([])
    return {"pred": prediction, "filas": rows, "perfil": profile, "t_hoy": today_temp, "t_man": tomorrow_temp, "provincia": province}


def publish_prediction(db: DatabaseManager, uuid: str, prediction: dict) -> bool:
    """The only thing the family sees: risk in words, a sentence and how to help (no symptoms, expenses or figures)."""
    if not prediction.get("riesgo"):
        return False
    return save_event(db, uuid, "prevision", {
        "fecha": (date.today() + timedelta(days=1)).isoformat(), "riesgo": prediction["riesgo"], "titulo": prediction["titulo"],
        "aviso_24h": bool(prediction.get("aviso_24h")), "ayuda": FAMILY_TIPS.get(prediction["riesgo"], [])})


def save_day(db: DatabaseManager, uuid: str, data: dict) -> dict:
    rows = read_records(db, uuid)
    today = date.today()
    yesterday = next((row for row in reversed(rows) if row.get("fecha") == (today - timedelta(days=1)).isoformat()), None)
    data = {**data, "fecha": today.isoformat()}
    data["sintomas_persisten_24h"] = symptoms_24h(data, yesterday)
    ok = save_event(db, uuid, "registro_diario", data)
    urgent = bool(data.get("urgencia"))
    if ok and (data["sintomas_persisten_24h"] or urgent):
        save_event(db, uuid, "aviso", {"fecha": today.isoformat(), "tipo": "urgencia" if urgent else "sintomas_24h",
                                       "sintomas": [s for s in SYMPTOMS if int(data.get(s) or 0)]})
    prediction = prediction_for(db, uuid)["pred"] if ok else {}
    if ok:
        publish_prediction(db, uuid, prediction)
    return {"ok": ok, "aviso_24h": bool(data["sintomas_persisten_24h"]), "urgente": urgent, "pred": prediction}
