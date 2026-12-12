"""
Propósito:
    Flujos de Kairos que combinan datos + modelo: calcular la previsión de mañana de un paciente, guardar el registro
    diario y publicar lo que ve la familia (evento "prevision") y los avisos (evento "aviso").

Dependencias / Tablas:
    kairos_data (LogPatient), kairos_service (modelo de cansancio de mañana), weather_service (Open-Meteo por provincia).

Contrato de Entrada/Salida:
    prevision_de(db, uuid) -> dict      {"pred", "filas", "perfil", "t_hoy", "t_man", "provincia"}
    guardar_dia(db, uuid, data) -> dict {"ok", "aviso_24h", "urgente", "pred"}
    publicar_prevision(db, uuid, pred) -> bool
"""
from __future__ import annotations

from datetime import date, timedelta

from data_base import DatabaseManager
from kairos_data import guardar_evento, leer_registros, perfil_paciente
from kairos_service import CONSEJOS_FAMILIA, SINTOMAS, prediccion_manana, sintomas_24h
from weather_service import tmax_hoy_manana


def prevision_de(db: DatabaseManager, uuid: str) -> dict:
    filas = leer_registros(db, uuid)
    perfil = perfil_paciente(db, uuid) or {}
    provincia = perfil.get("provincia", "Barcelona")
    t_hoy, t_man = tmax_hoy_manana(provincia)
    try:
        pred = prediccion_manana(filas, t_man)
    except Exception as e:  # noqa: BLE001 - nunca romper la UI
        print(f"Error en la previsión: {e}")
        pred = prediccion_manana([])
    return {"pred": pred, "filas": filas, "perfil": perfil, "t_hoy": t_hoy, "t_man": t_man, "provincia": provincia}


def publicar_prevision(db: DatabaseManager, uuid: str, pred: dict) -> bool:
    """Lo único que ve la familia: riesgo en palabras, frase y cómo ayudar (sin síntomas, ni gastos, ni cifras)."""
    if not pred.get("riesgo"):
        return False
    return guardar_evento(db, uuid, "prevision", {
        "fecha": (date.today() + timedelta(days=1)).isoformat(), "riesgo": pred["riesgo"], "titulo": pred["titulo"],
        "aviso_24h": bool(pred.get("aviso_24h")), "ayuda": CONSEJOS_FAMILIA.get(pred["riesgo"], [])})


def guardar_dia(db: DatabaseManager, uuid: str, data: dict) -> dict:
    filas = leer_registros(db, uuid)
    hoy = date.today()
    ayer = next((f for f in reversed(filas) if f.get("fecha") == (hoy - timedelta(days=1)).isoformat()), None)
    data = {**data, "fecha": hoy.isoformat()}
    data["sintomas_persisten_24h"] = sintomas_24h(data, ayer)
    ok = guardar_evento(db, uuid, "registro_diario", data)
    urgente = bool(data.get("urgencia"))
    if ok and (data["sintomas_persisten_24h"] or urgente):
        guardar_evento(db, uuid, "aviso", {"fecha": hoy.isoformat(), "tipo": "urgencia" if urgente else "sintomas_24h",
                                           "sintomas": [s for s in SINTOMAS if int(data.get(s) or 0)]})
    pred = prevision_de(db, uuid)["pred"] if ok else {}
    if ok:
        publicar_prevision(db, uuid, pred)
    return {"ok": ok, "aviso_24h": bool(data["sintomas_persisten_24h"]), "urgente": urgente, "pred": pred}
