"""
Propósito:
    Entrena offline el modelo de Kairos "cansancio de MAÑANA" (fatigue_model.py) con datasets_void/dataset_kairos.csv
    y lo guarda en models_artifacts/modelo_cansancio_manana.pkl. Convive con el modelo de brotes/pseudobrotes a 7 días
    de ment_phys_fatigue.py (no lo sustituye).

Dependencias / Tablas:
    pandas, joblib, prediction_models.fatigue_model. No toca Supabase.
    Si dataset_kairos.csv no existe, lo crea desde dataset_sintetico_brotes_em.csv con database_scripts/add_fatigue.py.

Contrato de Entrada/Salida:
    CLI: python prediction_models/train_fatigue.py  -> escribe el .pkl e imprime las métricas (validación por pacientes no vistos)
    El .pkl es el dict de fatigue_model.train(): {"model", "features", "threshold", "metrics", "medians"}.
"""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from prediction_models import fatigue_model  # noqa: E402

DATA = ROOT / "datasets_void" / "dataset_kairos.csv"
BASE = ROOT / "datasets_void" / "dataset_sintetico_brotes_em.csv"
OUT = ROOT / "models_artifacts" / "modelo_cansancio_manana.pkl"


def main() -> None:
    try:
        if not DATA.exists():
            from database_scripts.add_fatigue import add_fatigue
            add_fatigue(pd.read_csv(BASE)).to_csv(DATA, index=False)
        rows = pd.read_csv(DATA).to_dict("records")
    except (OSError, pd.errors.ParserError) as e:
        raise SystemExit(f"No se pudo leer el dataset: {e}") from e
    bundle = fatigue_model.train(rows)
    OUT.parent.mkdir(exist_ok=True)
    joblib.dump(bundle, OUT)
    print("Métricas (pacientes no vistos):", bundle["metrics"], "umbral:", bundle["threshold"])
    print("Guardado en", OUT)


if __name__ == "__main__":
    main()
