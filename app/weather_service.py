"""
Propósito: Temperatura máxima de hoy y de mañana desde Open-Meteo (sin clave), según la provincia del paciente.
Dependencias / Tablas: urllib, json, time (librería estándar). Sin flet ni supabase. No lee ni escribe tablas.
Contrato de Entrada/Salida:
    PROVINCIAS: dict[str, tuple[float, float]]   Barcelona, Girona, Lleida, Tarragona -> (lat, lon)
    tmax_hoy_manana(provincia: str = "Barcelona") -> tuple[float | None, float | None]
    Devuelve (None, None) si no hay red: las vistas siguen funcionando con el último dato guardado.
"""
from __future__ import annotations

import json
import time
import urllib.request

PROVINCIAS: dict[str, tuple[float, float]] = {"Barcelona": (41.39, 2.17), "Girona": (41.98, 2.82),
                                              "Lleida": (41.62, 0.62), "Tarragona": (41.12, 1.25)}
URL = ("https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&daily=temperature_2m_max"
       "&timezone=Europe%2FMadrid&forecast_days=2")
_CACHE: dict[str, tuple[float, tuple[float | None, float | None]]] = {}


def tmax_hoy_manana(provincia: str = "Barcelona") -> tuple[float | None, float | None]:
    ahora = time.time()
    if provincia in _CACHE and ahora - _CACHE[provincia][0] < 1800:
        return _CACHE[provincia][1]
    lat, lon = PROVINCIAS.get(provincia, PROVINCIAS["Barcelona"])
    try:
        with urllib.request.urlopen(URL.format(lat=lat, lon=lon), timeout=4) as r:
            t = json.load(r)["daily"]["temperature_2m_max"]
        res: tuple[float | None, float | None] = (float(t[0]), float(t[1]))
    except Exception as e:  # noqa: BLE001 - sin red o cambio de formato: no romper la UI
        print(f"Open-Meteo no disponible: {e}")
        res = (None, None)
    _CACHE[provincia] = (ahora, res)
    return res
