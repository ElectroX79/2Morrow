"""Kairos entry point: login and app by role (Paciente, Familiar, Doctor)."""
import os

import flet as ft

import theme_kairos as K
from data_base import DatabaseManager
from login_page import LoginPage


def main(page: ft.Page) -> None:
    page.title = "Kairos"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(color_scheme_seed=K.BRAND)
    page.bgcolor = K.BACKGROUND
    page.padding = 0

    def show_login() -> None:
        page.controls.clear()
        page.add(LoginPage(page, on_login_success=open_app).build())
        page.update()

    def open_app(db: DatabaseManager, profile: dict) -> None:
        page.controls.clear()
        role = profile.get("role")
        if role == "Paciente":
            from patient_page.general_manager import PatientManager

            view = PatientManager(page, db, profile, on_logout=show_login)
        elif role == "Doctor":
            from doctor_page.general_manager import DoctorManager

            view = DoctorManager(page, db, profile, on_logout=show_login)
        elif role == "Familiar":
            from familiar_page.general_manager import FamilyManager

            view = FamilyManager(page, db, profile, on_logout=show_login)
        else:
            page.add(ft.Text("No trobem el teu perfil a Users. Torna a registrar-te.", size=18), ft.TextButton("Torna", on_click=lambda _: show_login()))
            page.update()
            return
        page.add(ft.Container(content=view.build(), expand=True))
        page.update()

    show_login()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8550))
    ft.run(main, view=ft.AppView.WEB_BROWSER, host="0.0.0.0", port=port, assets_dir="assets")
