"""
Propósito:
    Sube el dataset del proyecto (dataset_kairos.csv = dataset del equipo + cansancio, ver add_fatigue.py)
    a Supabase como filas de LogPatient, para que la app y el panel del médico lo lean como datos reales.
    Cada fila del CSV (un paciente y un día) es UN evento "registro_diario" con todas sus columnas en data.

Dependencias / Tablas:
    pandas; supabase solo con --upload. Tabla destino: "LogPatient" ("UUID", datetime, event_type, data jsonb).
    SUPABASE_URL y SUPABASE_SERVICE_KEY por variable de entorno (nunca en el código; la clave de servicio
    solo en local, porque con RLS la clave anon no puede escribir filas de otros pacientes).
    Los UUID de los pacientes se generan estables a partir de paciente_id (PAC_001 -> siempre el mismo UUID);
    deben existir en "Users"/"Patient" antes de subir.

Contrato de Entrada/Salida:
    to_logpatient(df: pd.DataFrame) -> list[dict]     filas {"UUID", "datetime", "event_type", "data"}
    upload(rows: list[dict], batch: int = 500) -> int
    CLI: python database_scripts/import_dataset.py dataset_kairos.csv [--upload]
"""
from __future__ import annotations

import os
import sys
import uuid

import pandas as pd

NS = uuid.UUID("6f1c2a4e-2b1d-4c55-9a8e-6b0d1c2a3e4f")
SKIP = {"paciente_id", "fecha", "cansancio_manana", "dia_malo_manana", "brote_proximos_7d", "brote_proximos_14d", "dias_hasta_brote"}  # etiquetas: no se guardan


def pid_uuid(pid: str) -> str:
    return str(uuid.uuid5(NS, str(pid)))


def to_logpatient(df: pd.DataFrame) -> list[dict]:
    rows = []
    for r in df.to_dict("records"):
        data = {k: (None if pd.isna(v) else v) for k, v in r.items() if k not in SKIP}
        rows.append({"UUID": pid_uuid(r["paciente_id"]), "datetime": f"{r['fecha']}T20:00:00+01:00",
                     "event_type": "registro_diario", "data": data})
    return rows


def upload(rows: list[dict], batch: int = 500) -> int:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        raise SystemExit("Define SUPABASE_URL y SUPABASE_SERVICE_KEY como variables de entorno.")
    try:
        from supabase import create_client
        cli = create_client(url, key)
        for i in range(0, len(rows), batch):
            cli.table("LogPatient").upsert(rows[i:i + batch]).execute()
        return len(rows)
    except Exception as e:  # noqa: BLE001 - enseñar el error de red/RLS tal cual
        raise SystemExit(f"Error subiendo a Supabase: {e}") from e


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Uso: python database_scripts/import_dataset.py dataset_kairos.csv [--upload]")
    try:
        out = to_logpatient(pd.read_csv(sys.argv[1]))
    except (OSError, pd.errors.ParserError) as e:
        raise SystemExit(f"No se pudo leer {sys.argv[1]}: {e}") from e
    print(len(out), "filas registro_diario")
    if "--upload" in sys.argv:
        print("Subidas", upload(out))
