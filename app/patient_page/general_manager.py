"""
Propósito: Gestor de navegación del rol Paciente. La primera vez muestra el alta (provincia, actividades, permisos);
    después, las 5 pestañas de Kairos: Mañana, Registrar, Patrones, Los míos y Gastos, y el Perfil desde la cabecera.
Dependencias / Tablas: flet, shell_kairos, kairos_data (LogPatient "perfil") y las vistas de patient_page.
Contrato de Entrada/Salida: GeneralManagerPatient(page, db, perfil, on_logout=None) -> build() -> ft.Control
    Las vistas reciben este objeto como `app` (page, db, perfil, nombre_corto, ir_a, mostrar_perfil, cerrar_perfil, editar_perfil).
"""
from __future__ import annotations

from typing import Callable

import flet as ft

from data_base import DatabaseManager
from kairos_data import perfil_paciente
from patient_page.gastos import GastosPatient
from patient_page.los_mios import LosMiosPatient
from patient_page.manana import MananaPatient
from patient_page.onboarding import OnboardingPatient
from patient_page.patrones import PatronesPatient
from patient_page.perfil import PerfilPatient
from patient_page.registrar import RegistrarPatient
from shell_kairos import ShellKairos


class GeneralManagerPatient:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout: Callable | None = None, vistas_extra: dict | None = None) -> None:
        self.page, self.db, self.perfil, self.on_logout = page, db, perfil, on_logout
        self.nombre_corto = (perfil.get("name") or "").split(" ")[0] or "de nuevo"
        self.raiz = ft.Container(expand=True)
        secciones = [
            {"titulo": "Mañana", "icono": ft.Icons.WB_SUNNY_ROUNDED, "icono_out": ft.Icons.WB_SUNNY_OUTLINED, "vista": MananaPatient(self)},
            {"titulo": "Registrar", "icono": ft.Icons.ADD_CIRCLE_ROUNDED, "icono_out": ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED, "vista": RegistrarPatient(self)},
            {"titulo": "Patrones", "icono": ft.Icons.INSIGHTS_ROUNDED, "icono_out": ft.Icons.INSIGHTS_OUTLINED, "vista": PatronesPatient(self)},
            {"titulo": "Los míos", "icono": ft.Icons.PEOPLE_ALT_ROUNDED, "icono_out": ft.Icons.PEOPLE_OUTLINE_ROUNDED, "vista": LosMiosPatient(self)},
            {"titulo": "Gastos", "icono": ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "icono_out": ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, "vista": GastosPatient(self)},
        ]
        for nombre, vista in (vistas_extra or {}).items():  # contrato del ejemplo: inyectar vistas
            for s in secciones:
                if s["titulo"] == nombre:
                    s["vista"] = vista
        self.shell = ShellKairos(page, perfil.get("name", "Paciente"), "Paciente", secciones, on_logout,
                                 extra_header=[ft.IconButton(ft.Icons.ACCOUNT_CIRCLE_ROUNDED, icon_color="white", tooltip="Perfil",
                                                             on_click=lambda e: self.mostrar_perfil())])
        self.perfil_vista = PerfilPatient(self)

    # --- navegación usada por las vistas ---
    def ir_a(self, titulo: str) -> None:
        self.shell.ir_a(titulo)

    def mostrar_perfil(self) -> None:
        self.shell.cuerpo.content = self.perfil_vista.build()
        self._update()

    def cerrar_perfil(self) -> None:
        self.shell.refrescar_actual()

    def editar_perfil(self) -> None:
        previo = perfil_paciente(self.db, self.perfil.get("UUID", "")) or {}
        self.shell.cuerpo.content = OnboardingPatient(self.page, self.db, self.perfil, self._tras_editar, previo).build()
        self._update()

    def _tras_editar(self) -> None:
        self.mostrar_perfil()

    def _tras_alta(self) -> None:
        self.raiz.content = self.shell.build()
        self._update()

    def _update(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass

    def build(self) -> ft.Control:
        if perfil_paciente(self.db, self.perfil.get("UUID", "")) is None:
            self.raiz.content = OnboardingPatient(self.page, self.db, self.perfil, self._tras_alta).build()
        else:
            self.raiz.content = self.shell.build()
        return self.raiz
