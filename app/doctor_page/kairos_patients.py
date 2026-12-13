"""Gathers the doctor's patients with the data used by the traffic light and the report."""
from __future__ import annotations

from data_base import DatabaseManager
from kairos_data import doctor_patients, read_clinical_record, read_events, read_records


def complete_patient(db: DatabaseManager, user: dict) -> dict:
    patient_id = user["UUID"]
    return {"id": patient_id, "nombre": user.get("name") or user.get("email", "Pacient"), "email": user.get("email", ""),
            "filas": read_records(db, patient_id), "gastos": read_events(db, patient_id, "gasto"), "impacto": read_events(db, patient_id, "impacto"),
            "cuestionarios": read_events(db, patient_id, "cuestionario"), "avisos": read_events(db, patient_id, "aviso"), "ficha": read_clinical_record(db, patient_id)}


def patients_with_records(db: DatabaseManager, doctor_uuid: str) -> list[dict]:
    return [complete_patient(db, u) for u in doctor_patients(db, doctor_uuid)] if doctor_uuid else []


def questionnaires_of(p: dict) -> list[dict]:
    return list(p.get("cuestionarios") or []) + list((p.get("ficha") or {}).get("escalas") or [])
