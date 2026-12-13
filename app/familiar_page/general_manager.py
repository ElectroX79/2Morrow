"""Navigation manager for the Family role: Tomorrow and Messages."""
from __future__ import annotations

from typing import Callable

import flet as ft

from data_base import DatabaseManager
from familiar_page.today import FamilyMessages, FamilyMorning
from shell_kairos import ShellKairos


class FamilyManager:
    def __init__(self, page: ft.Page, db: DatabaseManager, profile: dict, on_logout: Callable | None = None) -> None:
        self.page, self.db, self.profile = page, db, profile
        self.shell = ShellKairos(page, profile.get("name", "Familiar"), "Família", [
            {"title": "Demà", "icon": ft.Icons.WB_SUNNY_ROUNDED, "icon_out": ft.Icons.WB_SUNNY_OUTLINED, "view": FamilyMorning(self)},
            {"title": "Missatges", "icon": ft.Icons.CHAT_BUBBLE_ROUNDED, "icon_out": ft.Icons.CHAT_BUBBLE_OUTLINE_ROUNDED, "view": FamilyMessages(self)},
        ], on_logout)

    def build(self) -> ft.Control:
        return self.shell.build()
