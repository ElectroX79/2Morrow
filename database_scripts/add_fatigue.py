"""Add the date, current fatigue and tomorrow's fatigue to the team dataset."""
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
    frames = []
    for patient_id, group in df.sort_values(["paciente_id", "dia"]).groupby("paciente_id", sort=False):
        group = group.copy()
        base = rng.uniform(2.0, 4.2)
        heat = rng.uniform(0.15, 0.4) if rng.random() < 0.7 else rng.uniform(0, 0.05)  # ~70% heat-sensitive
        fatigue, prev_row = [], None
        for row in group.itertuples():
            if prev_row is None:
                value = base + rng.normal(0, 0.8)
            else:
                value = (base + 0.35 * (fatigue[-1] - base)
                         + 0.55 * max(0.0, 7 - prev_row.horas_sueno)            # last night's sleep (yesterday's row)
                         + 0.45 * prev_row.nivel_estres                         # yesterday's stress (0-3)
                         + 0.02 * max(0.0, prev_row.variacion_pasos_pct - 15)    # overdoing it yesterday
                         + heat * max(0.0, row.temperatura_c - 25)               # today's heat
                         + 0.15 * max(0.0, row.variacion_temperatura_c)          # sudden rise
                         + 0.7 * row.boira_mental + 0.35 * sum(getattr(row, s) for s in OTHER_SYMPTOMS)
                         + 1.2 * row.sintomas_persisten_24h
                         + rng.normal(0, 0.6))
            fatigue.append(float(np.clip(value, 0, 10)))
            prev_row = row
        group["cansancio"] = np.round(fatigue).astype(int)
        group["cansancio_manana"] = group["cansancio"].shift(-1)
        group["dia_malo_manana"] = (group["cansancio_manana"] >= BAD_DAY).astype("Int64").where(group["cansancio_manana"].notna())
        group["fecha"] = [(pd.Timestamp(SEASON_START.get(s, "2026-01-01")) + pd.Timedelta(days=int(d) - 1)).strftime("%Y-%m-%d")
                          for s, d in zip(group.estacion, group.dia)]
        frames.append(group)
    result = pd.concat(frames)
    columns = ["paciente_id", "dia", "fecha"] + [c for c in df.columns if c not in ("paciente_id", "dia")] + ["cansancio", "cansancio_manana", "dia_malo_manana"]
    return result[columns]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Usage: python database_scripts/add_fatigue.py dataset_sintetico_brotes_em.csv dataset_kairos.csv")
    try:
        source = pd.read_csv(sys.argv[1])
    except (OSError, pd.errors.ParserError) as e:
        raise SystemExit(f"Could not read {sys.argv[1]}: {e}") from e
    result = add_fatigue(source)
    result.to_csv(sys.argv[2], index=False)
    print(f"{len(result)} rows, {result.paciente_id.nunique()} patients; bad days tomorrow: {result.dia_malo_manana.mean():.1%}")
