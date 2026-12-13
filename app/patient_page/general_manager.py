"""Navigation manager for the Patient role and its five tabs."""
from __future__ import annotations

from typing import Callable

import flet as ft

from data_base import DatabaseManager
from kairos_data import patient_profile
from patient_page.checkin import CheckInPatient
from patient_page.expenses import ExpensesPatient
from patient_page.morning import MorningPatient
from patient_page.my_people import MyPeoplePatient
from patient_page.onboarding import OnboardingPatient
from patient_page.patterns import PatternsPatient
from patient_page.profile import ProfilePatient
from shell_kairos import ShellKairos


class PatientManager:
    def __init__(self, page: ft.Page, db: DatabaseManager, profile: dict, on_logout: Callable | None = None,
                 extra_views: dict | None = None) -> None:
        self.page, self.db, self.profile, self.on_logout = page, db, profile, on_logout
        self.short_name = (profile.get("name") or "").split(" ")[0] or "de nou"
        self.root = ft.Container(expand=True)
        sections = [
            {"title": "Demà", "icon": ft.Icons.WB_SUNNY_ROUNDED, "icon_out": ft.Icons.WB_SUNNY_OUTLINED, "view": MorningPatient(self)},
            {"title": "Registre", "icon": ft.Icons.ADD_CIRCLE_ROUNDED, "icon_out": ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED, "view": CheckInPatient(self)},
            {"title": "Patrons", "icon": ft.Icons.INSIGHTS_ROUNDED, "icon_out": ft.Icons.INSIGHTS_OUTLINED, "view": PatternsPatient(self)},
            {"title": "Els meus", "icon": ft.Icons.PEOPLE_ALT_ROUNDED, "icon_out": ft.Icons.PEOPLE_OUTLINE_ROUNDED, "view": MyPeoplePatient(self)},
            {"title": "Despeses", "icon": ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "icon_out": ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, "view": ExpensesPatient(self)},
        ]
        for name, view in (extra_views or {}).items():  # sample contract: inject extra views
            for s in sections:
                if s["title"] == name:
                    s["view"] = view
        self.shell = ShellKairos(page, profile.get("name", "Pacient"), "Pacient", sections, on_logout,
                                 extra_header=[ft.IconButton(ft.Icons.ACCOUNT_CIRCLE_ROUNDED, icon_color="white", tooltip="Perfil",
                                                             on_click=lambda e: self.show_profile())])
        self.profile_view = ProfilePatient(self)

    # --- navigation used by the views ---
    def go_to(self, title: str) -> None:
        self.shell.go_to(title)

    def show_profile(self) -> None:
        self.shell.body.content = self.profile_view.build()
        self._update()

    def close_profile(self) -> None:
        self.shell.refresh_current()

    def edit_profile(self) -> None:
        previous = patient_profile(self.db, self.profile.get("UUID", "")) or {}
        self.shell.body.content = OnboardingPatient(self.page, self.db, self.profile, self._after_edit, previous).build()
        self._update()

    def _after_edit(self) -> None:
        self.show_profile()

    def _after_onboarding(self) -> None:
        self.root.content = self.shell.build()
        self._update()

    def _update(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass

    def build(self) -> ft.Control:
        if patient_profile(self.db, self.profile.get("UUID", "")) is None:
            self.root.content = OnboardingPatient(self.page, self.db, self.profile, self._after_onboarding).build()
        else:
            self.root.content = self.shell.build()
        return self.root
