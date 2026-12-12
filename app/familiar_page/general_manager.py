"""
Propósito: Gestor de navegación del rol Familiar (antes un TODO en app.py): pestañas Mañana y Mensajes.
Dependencias / Tablas: flet, shell_kairos, familiar_page.hoy (Family-Patient, LogPatient compartido, Mensaje).
Contrato de Entrada/Salida: GeneralManagerFamiliar(page, db, perfil, on_logout=None) -> build() -> ft.Control
"""
from __future__ import annotations

from typing import Callable

import flet as ft

from data_base import DatabaseManager
from familiar_page.hoy import MananaFamiliar, MensajesFamiliar
from shell_kairos import ShellKairos


class GeneralManagerFamiliar:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout: Callable | None = None) -> None:
        self.page, self.db, self.perfil = page, db, perfil
        self.shell = ShellKairos(page, perfil.get("name", "Familiar"), "Familia", [
            {"titulo": "Mañana", "icono": ft.Icons.WB_SUNNY_ROUNDED, "icono_out": ft.Icons.WB_SUNNY_OUTLINED, "vista": MananaFamiliar(self)},
            {"titulo": "Mensajes", "icono": ft.Icons.CHAT_BUBBLE_ROUNDED, "icono_out": ft.Icons.CHAT_BUBBLE_OUTLINE_ROUNDED, "vista": MensajesFamiliar(self)},
        ], on_logout)

    def build(self) -> ft.Control:
        return self.shell.build()
