import flet as ft
from login_page import LoginPage
from patient_page.dashboard import DashboardPatient
from doctor_page.dashboard import DashboardDoctor
from data_base import DatabaseManager


def main(page: ft.Page):
    page.title = "Sistema Clínico"
    page.padding = 0

    def mostrar_login():
        page.controls.clear()
        login = LoginPage(page, on_login_success=abrir_dashboard)
        page.add(login.build())

    def abrir_dashboard(db: DatabaseManager, perfil: dict):
        page.controls.clear()
        rol = perfil.get("role")

        if rol == "Paciente":
            dash = DashboardPatient(page, db, perfil, on_logout=mostrar_login)
            page.add(dash.build())
        elif rol == "Doctor" :
            dash = DashboardDoctor(page, db, perfil, on_logout=mostrar_login)
            page.add(dash.build())
        else: #TODO: add later if had time, role = "Familiar"
            page.padding = 24
            page.add(
                ft.Column(
                    spacing=16,
                    controls=[
                        ft.Text(f"Bienvenido, {perfil.get('name', 'Familiar')} (Rol: {rol})", size=22,
                                weight=ft.FontWeight.BOLD),
                        ft.Text("Vista de Familiar en desarrollo.", color="#64748B"),
                        ft.OutlinedButton("Cerrar sesión", icon=ft.Icons.LOGOUT_ROUNDED,
                                          on_click=lambda _: mostrar_login()),
                    ],
                )
            )

    page.update()



    mostrar_login()


ft.run(main)