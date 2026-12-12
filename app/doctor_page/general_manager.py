"""
Propósito: Gestor de navegación del rol Doctor (unidad de EM): Semáforo, Ficha, Informe de visita y la vista
    Predict Demo del modelo de brotes del equipo (sin cambios).
Dependencias / Tablas: flet, shell_kairos, doctor_page.semaforo, doctor_page.ficha, doctor_page.visita, doctor_page.predict_page_demo.
Contrato de Entrada/Salida: GeneralManagerDoctor(page, db, perfil, on_logout=None, vistas_extra=None) -> build() -> ft.Control
    Las vistas reciben este objeto como `app` (page, db, perfil, abrir_ficha, abrir_informe).
"""
from __future__ import annotations

from typing import Callable

import flet as ft

from data_base import DatabaseManager
from doctor_page.ficha import FichaDoctor
from doctor_page.semaforo import SemaforoDoctor
from doctor_page.visita import VisitaDoctor
from shell_kairos import ShellKairos


class GeneralManagerDoctor:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout: Callable | None = None, vistas_extra: dict | None = None) -> None:
        self.page, self.db, self.perfil = page, db, perfil
        self.ficha, self.visita = FichaDoctor(self), VisitaDoctor(self)
        secciones = [
            {"titulo": "Semáforo", "icono": ft.Icons.TRAFFIC_ROUNDED, "icono_out": ft.Icons.TRAFFIC_OUTLINED, "vista": SemaforoDoctor(self)},
            {"titulo": "Ficha", "icono": ft.Icons.BADGE_ROUNDED, "icono_out": ft.Icons.BADGE_OUTLINED, "vista": self.ficha},
            {"titulo": "Informe de visita", "icono": ft.Icons.ASSIGNMENT_ROUNDED, "icono_out": ft.Icons.ASSIGNMENT_OUTLINED, "vista": self.visita},
        ]
        try:  # vista del modelo de brotes a 7 días del equipo (carga su .pkl al importar)
            from doctor_page.predict_page_demo import PredictDemoDoctor
            secciones.append({"titulo": "Predict Demo", "icono": ft.Icons.SCIENCE_ROUNDED, "icono_out": ft.Icons.SCIENCE_OUTLINED,
                              "vista": PredictDemoDoctor(page, db, perfil)})
        except Exception as e:  # noqa: BLE001 - si falta su modelo, el resto de la app sigue
            print(f"Predict Demo no disponible: {e}")
        for nombre, vista in (vistas_extra or {}).items():
            for s in secciones:
                if s["titulo"] == nombre:
                    s["vista"] = vista
        self.shell = ShellKairos(page, perfil.get("name", "Médico"), "Unidad de EM", secciones, on_logout)

    def abrir_ficha(self, uuid_paciente: str | None) -> None:
        self.ficha.seleccionar(uuid_paciente or "")
        self.shell.ir_a("Ficha")

    def abrir_informe(self, uuid_paciente: str | None) -> None:
        self.visita.seleccionar(uuid_paciente)
        self.shell.ir_a("Informe de visita")

    def build(self) -> ft.Control:
        return self.shell.build()
