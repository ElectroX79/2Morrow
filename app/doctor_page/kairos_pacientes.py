"""
Propósito: Reúne, para el médico, sus pacientes con todo lo necesario para el semáforo y el informe de visita.
Dependencias / Tablas: kairos_data (Doc-Patient, Users, LogPatient: registro_diario, gasto, impacto, cuestionario, aviso; Ficha). Sin flet.
Contrato de Entrada/Salida:
    pacientes_con_registros(db, uuid_doc: str) -> list[dict]
        [{"id", "nombre", "email", "filas", "gastos", "impacto", "cuestionarios", "avisos", "ficha"}]
    cuestionarios_de(p: dict) -> list[dict]    los del paciente (MFIS-5, EQ-5D) + los de la unidad (Barthel, HADS) de la ficha
"""
from __future__ import annotations

from data_base import DatabaseManager
from kairos_data import leer_eventos, leer_ficha, leer_registros, pacientes_del_medico


def paciente_completo(db: DatabaseManager, u: dict) -> dict:
    pid = u["UUID"]
    return {"id": pid, "nombre": u.get("name") or u.get("email", "Paciente"), "email": u.get("email", ""),
            "filas": leer_registros(db, pid), "gastos": leer_eventos(db, pid, "gasto"), "impacto": leer_eventos(db, pid, "impacto"),
            "cuestionarios": leer_eventos(db, pid, "cuestionario"), "avisos": leer_eventos(db, pid, "aviso"), "ficha": leer_ficha(db, pid)}


def pacientes_con_registros(db: DatabaseManager, uuid_doc: str) -> list[dict]:
    return [paciente_completo(db, u) for u in pacientes_del_medico(db, uuid_doc)] if uuid_doc else []


def cuestionarios_de(p: dict) -> list[dict]:
    return list(p.get("cuestionarios") or []) + list((p.get("ficha") or {}).get("escalas") or [])
