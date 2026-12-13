"""Train and save the tomorrow-fatigue model."""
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
        raise SystemExit(f"Could not read the dataset: {e}") from e
    bundle = fatigue_model.train(rows)
    OUT.parent.mkdir(exist_ok=True)
    joblib.dump(bundle, OUT)
    print("Metrics (unseen patients):", bundle["metrics"], "threshold:", bundle["threshold"])
    print("Saved to", OUT)


if __name__ == "__main__":
    main()
