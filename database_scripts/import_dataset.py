"""Upload the daily dataset to Supabase as "registro_diario" events."""
from __future__ import annotations

import os
import sys
import uuid

import pandas as pd

NAMESPACE = uuid.UUID("6f1c2a4e-2b1d-4c55-9a8e-6b0d1c2a3e4f")
SKIP_COLUMNS = {"paciente_id", "fecha", "cansancio_manana", "dia_malo_manana", "brote_proximos_7d", "brote_proximos_14d", "dias_hasta_brote"}  # labels: not stored


def patient_uuid(patient_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, str(patient_id)))


def to_log_patient(df: pd.DataFrame) -> list[dict]:
    rows = []
    for row in df.to_dict("records"):
        data = {k: (None if pd.isna(v) else v) for k, v in row.items() if k not in SKIP_COLUMNS}
        rows.append({"UUID": patient_uuid(row["paciente_id"]), "datetime": f"{row['fecha']}T20:00:00+01:00",
                     "event_type": "registro_diario", "data": data})
    return rows


def upload(rows: list[dict], batch: int = 500) -> int:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        raise SystemExit("Set SUPABASE_URL and SUPABASE_SERVICE_KEY as environment variables.")
    try:
        from supabase import create_client
        client = create_client(url, key)
        for i in range(0, len(rows), batch):
            client.table("LogPatient").upsert(rows[i:i + batch]).execute()
        return len(rows)
    except Exception as e:  # noqa: BLE001 - surface the network/RLS error as is
        raise SystemExit(f"Error uploading to Supabase: {e}") from e


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python database_scripts/import_dataset.py dataset_kairos.csv [--upload]")
    try:
        records = to_log_patient(pd.read_csv(sys.argv[1]))
    except (OSError, pd.errors.ParserError) as e:
        raise SystemExit(f"Could not read {sys.argv[1]}: {e}") from e
    print(len(records), "registro_diario rows")
    if "--upload" in sys.argv:
        print("Uploaded", upload(records))
