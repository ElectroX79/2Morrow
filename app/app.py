import os
import flet as ft
from login_page import LoginPage
from patient_page.general_manager import GeneralManagerPatient
from doctor_page.general_manager import GeneralManagerDoctor
from data_base import DatabaseManager


def main(page: ft.Page):
    page.title = "Sistema Clínico"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0

    def mostrar_login():
        page.controls.clear()
        page.padding = 0
        login = LoginPage(page, on_login_success=abrir_dashboard)
        page.add(login.build())
        page.update()

    def abrir_dashboard(db: DatabaseManager, perfil: dict):
        page.controls.clear()
        page.padding = 0
        rol = perfil.get("role")

        if rol == "Paciente":
            gm_pat = GeneralManagerPatient(page, db, perfil, on_logout=mostrar_login)
            page.add(gm_pat.build())
        elif rol == "Doctor":
            gm_doc = GeneralManagerDoctor(page, db, perfil, on_logout=mostrar_login)
            page.add(gm_doc.build())
        else:  # TODO: add later if had time, role = "Familiar"
            page.padding = 24
            page.add(
                ft.Column(
                    spacing=16,
                    controls=[
                        ft.Text(
                            f"Bienvenido, {perfil.get('name', 'Familiar')} (Rol: {rol})",
                            size=22,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text("Vista de Familiar en desarrollo.", color="#64748B"),
                        ft.OutlinedButton(
                            "Cerrar sesión",
                            icon=ft.Icons.LOGOUT_ROUNDED,
                            on_click=lambda _: mostrar_login(),
                        ),
                    ],
                )
            )

        page.update()

    mostrar_login()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8550))
    ft.run(main, view=ft.AppView.WEB_BROWSER, host="0.0.0.0", port=port)