"""
Propósito:
    Coge el dataset sintético del equipo (dataset_sintetico_brotes_em.csv) y le añade SOLO lo que le falta
    para el reto ("avisar del día malo de fatiga antes de que llegue"):
        fecha              día real (para cruzar con el tiempo de Open-Meteo)
        cansancio          0-10, lo que el paciente responde hoy (en la app con palabras: 4 niveles)
        cansancio_manana   el cansancio del día siguiente (lo que predice el modelo)
        dia_malo_manana    1 si cansancio_manana >= 7 (criterio del mentor)
    No cambia ni quita ninguna columna del equipo.

    Cómo se genera el cansancio (supuestos defendibles en el pitch):
        cada paciente tiene su nivel base; dormir poco, estrés, "pasarse" de pasos el día antes,
        calor (> 25 °C, más en sensibles: fenómeno de Uhthoff), subidas bruscas de temperatura,
        niebla mental y síntomas que duran > 24 h lo suben; hay inercia de un día al siguiente.

Dependencias / Tablas:
    numpy, pandas. No toca Supabase (para subirlo: import_brotes_csv.py).

Contrato de Entrada/Salida:
    add_fatigue(df: pd.DataFrame, seed: int = 7) -> pd.DataFrame   mismas filas, 4 columnas más
    CLI: python database_scripts/add_fatigue.py entrada.csv salida.csv
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

SEASON_START: dict[str, str] = {"Invierno": "2025-12-21", "Primavera": "2026-03-21", "Verano": "2026-06-21", "Otono": "2026-09-22"}
OTHER_SYMPTOMS: list[str] = ["vision_borrosa", "dolor_ocular", "diplopia", "parestesias", "debilidad_motora",
                             "mareo_inestabilidad", "problemas_vejiga"]
BAD_DAY: float = 7.0


def add_fatigue(df: pd.DataFrame, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = []
    for pid, g in df.sort_values(["paciente_id", "dia"]).groupby("paciente_id", sort=False):
        g = g.copy()
        base = rng.uniform(2.0, 4.2)
        heat = rng.uniform(0.15, 0.4) if rng.random() < 0.7 else rng.uniform(0, 0.05)  # ~70 % sensibles al calor
        fat, prev = [], None
        for r in g.itertuples():
            if prev is None:
                f = base + rng.normal(0, 0.8)
            else:
                f = (base + 0.35 * (fat[-1] - base)
                     + 0.55 * max(0.0, 7 - prev.horas_sueno)            # sueño de anoche (fila de ayer)
                     + 0.45 * prev.nivel_estres                         # estrés de ayer (0-3)
                     + 0.02 * max(0.0, prev.variacion_pasos_pct - 15)    # "pasarse" ayer
                     + heat * max(0.0, r.temperatura_c - 25)             # calor de hoy
                     + 0.15 * max(0.0, r.variacion_temperatura_c)        # subida brusca
                     + 0.7 * r.boira_mental + 0.35 * sum(getattr(r, s) for s in OTHER_SYMPTOMS)
                     + 1.2 * r.sintomas_persisten_24h
                     + rng.normal(0, 0.6))
            fat.append(float(np.clip(f, 0, 10)))
            prev = r
        g["cansancio"] = np.round(fat).astype(int)
        g["cansancio_manana"] = g["cansancio"].shift(-1)
        g["dia_malo_manana"] = (g["cansancio_manana"] >= BAD_DAY).astype("Int64").where(g["cansancio_manana"].notna())
        g["fecha"] = [(pd.Timestamp(SEASON_START.get(s, "2026-01-01")) + pd.Timedelta(days=int(d) - 1)).strftime("%Y-%m-%d")
                      for s, d in zip(g.estacion, g.dia)]
        out.append(g)
    res = pd.concat(out)
    cols = ["paciente_id", "dia", "fecha"] + [c for c in df.columns if c not in ("paciente_id", "dia")] + ["cansancio", "cansancio_manana", "dia_malo_manana"]
    return res[cols]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Uso: python database_scripts/add_fatigue.py dataset_sintetico_brotes_em.csv dataset_kairos.csv")
    try:
        src = pd.read_csv(sys.argv[1])
    except (OSError, pd.errors.ParserError) as e:
        raise SystemExit(f"No se pudo leer {sys.argv[1]}: {e}") from e
    res = add_fatigue(src)
    res.to_csv(sys.argv[2], index=False)
    print(f"{len(res)} filas, {res.paciente_id.nunique()} pacientes; días malos mañana: {res.dia_malo_manana.mean():.1%}")
