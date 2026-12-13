"""Navigation manager for the Doctor role: traffic light, clinical record, report and Predict Demo."""
from __future__ import annotations

from typing import Callable

import flet as ft

from data_base import DatabaseManager
from doctor_page.clinical_record import ClinicalRecordDoctor
from doctor_page.traffic_light import TrafficLightDoctor
from doctor_page.visit import VisitDoctor
from shell_kairos import ShellKairos


class DoctorManager:
    def __init__(self, page: ft.Page, db: DatabaseManager, profile: dict, on_logout: Callable | None = None, extra_views: dict | None = None) -> None:
        self.page, self.db, self.profile = page, db, profile
        self.record, self.visit = ClinicalRecordDoctor(self), VisitDoctor(self)
        sections = [
            {"title": "Semàfor", "icon": ft.Icons.TRAFFIC_ROUNDED, "icon_out": ft.Icons.TRAFFIC_OUTLINED, "view": TrafficLightDoctor(self)},
            {"title": "Fitxa", "icon": ft.Icons.BADGE_ROUNDED, "icon_out": ft.Icons.BADGE_OUTLINED, "view": self.record},
            {"title": "Informe de visita", "icon": ft.Icons.ASSIGNMENT_ROUNDED, "icon_out": ft.Icons.ASSIGNMENT_OUTLINED, "view": self.visit},
        ]
        try:  # 7-day flare model view for the team (loads its .pkl on import)
            from doctor_page.predict_page_demo import PredictDemoDoctor
            sections.append({"title": "Predict Demo", "icon": ft.Icons.SCIENCE_ROUNDED, "icon_out": ft.Icons.SCIENCE_OUTLINED,
                             "view": PredictDemoDoctor(page, db, profile)})
        except Exception as e:  # noqa: BLE001 - if its model is missing, the rest of the app keeps working
            print(f"Predict Demo not available: {e}")
        for name, view in (extra_views or {}).items():
            for s in sections:
                if s["title"] == name:
                    s["view"] = view
        self.shell = ShellKairos(page, profile.get("name", "Metge"), "Unitat d'EM", sections, on_logout)

    def open_record(self, patient_uuid: str | None) -> None:
        self.record.select(patient_uuid or "")
        self.shell.go_to("Fitxa")

    def open_report(self, patient_uuid: str | None) -> None:
        self.visit.select(patient_uuid)
        self.shell.go_to("Informe de visita")

    def build(self) -> ft.Control:
        return self.shell.build()
