"""
Propósito: Punto de entrada de Kairos. Muestra el login (Supabase o modo demo sin cuenta) y abre la app según el rol:
    Paciente, Familiar o Doctor (unidad de EM).
Dependencias / Tablas: flet, login_page, patient_page, familiar_page, doctor_page, DatabaseManager. Users (rol) vía login.
Contrato de Entrada/Salida: python app/app.py  ->  servidor web en http://localhost:$PORT (8550 por defecto).
    Sirve app/assets/ (los PDF de los informes en /informes/...).
"""
import os

import flet as ft

import theme_kairos as K
from data_base import DatabaseManager
from doctor_page.general_manager import GeneralManagerDoctor
from familiar_page.general_manager import GeneralManagerFamiliar
from login_page import LoginPage
from patient_page.general_manager import GeneralManagerPatient


def main(page: ft.Page) -> None:
    page.title = "Kairos"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(color_scheme_seed=K.NARANJA)
    page.bgcolor = K.FONDO
    page.padding = 0

    def mostrar_login() -> None:
        page.controls.clear()
        page.add(LoginPage(page, on_login_success=abrir_app).build())
        page.update()

    def abrir_app(db: DatabaseManager, perfil: dict) -> None:
        page.controls.clear()
        rol = perfil.get("role")
        if rol == "Paciente":
            vista = GeneralManagerPatient(page, db, perfil, on_logout=mostrar_login)
        elif rol == "Doctor":
            vista = GeneralManagerDoctor(page, db, perfil, on_logout=mostrar_login)
        elif rol == "Familiar":
            vista = GeneralManagerFamiliar(page, db, perfil, on_logout=mostrar_login)
        else:
            page.add(ft.Text("No encontramos tu perfil en Users. Vuelve a registrarte.", size=18), ft.TextButton("Volver", on_click=lambda _: mostrar_login()))
            page.update()
            return
        page.add(ft.Container(content=vista.build(), expand=True))
        page.update()

    mostrar_login()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8550))
    ft.run(main, view=ft.AppView.WEB_BROWSER, host="0.0.0.0", port=port, assets_dir="assets")
