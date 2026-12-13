"""Maximum temperature today and tomorrow from Open-Meteo, by province."""
from __future__ import annotations

import json
import time
import urllib.request

PROVINCES: dict[str, tuple[float, float]] = {"Barcelona": (41.39, 2.17), "Girona": (41.98, 2.82),
                                             "Lleida": (41.62, 0.62), "Tarragona": (41.12, 1.25)}
URL = ("https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&daily=temperature_2m_max"
       "&timezone=Europe%2FMadrid&forecast_days=2")
_CACHE: dict[str, tuple[float, tuple[float | None, float | None]]] = {}


def today_tomorrow_tmax(province: str = "Barcelona") -> tuple[float | None, float | None]:
    now = time.time()
    if province in _CACHE and now - _CACHE[province][0] < 1800:
        return _CACHE[province][1]
    lat, lon = PROVINCES.get(province, PROVINCES["Barcelona"])
    try:
        with urllib.request.urlopen(URL.format(lat=lat, lon=lon), timeout=4) as r:
            t = json.load(r)["daily"]["temperature_2m_max"]
        result: tuple[float | None, float | None] = (float(t[0]), float(t[1]))
    except Exception as e:  # noqa: BLE001 - no network or format change: do not break the UI
        print(f"Open-Meteo unavailable: {e}")
        result = (None, None)
    _CACHE[province] = (now, result)
    return result
