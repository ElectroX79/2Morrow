"""Access screen: login/signup on Supabase or demo mode."""
import flet as ft

import theme_kairos as K
from data_base import DatabaseManager
from enum import Enum


class Role(Enum):
    Doctor = "Doctor"
    Patient = "Paciente"
    FamilyMember = "Familiar"


ROLE_OPTIONS = {"Doctor": "Professional de la unitat d'EM", "Paciente": "Persona amb EM", "Familiar": "Família o entorn"}


class LoginPage:
    def __init__(self, page: ft.Page, on_login_success):
        self.page = page
        self.on_login_success = on_login_success
        self.db = DatabaseManager()
        self.signup_mode = False  # False = Login, True = Signup

        self.name_input = ft.TextField(
            label="Nom complet",
            hint_text="Marta García",
            prefix_icon=ft.Icons.PERSON_OUTLINE_ROUNDED,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            visible=False,
            on_submit=self.submit_form,
        )

        self.email_input = ft.TextField(
            label="Correu electrònic",
            hint_text="tu@correu.com",
            prefix_icon=ft.Icons.EMAIL_OUTLINED,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            on_submit=self.submit_form,
        )

        self.password_input = ft.TextField(
            label="Contrasenya",
            prefix_icon=ft.Icons.LOCK_OUTLINE_ROUNDED,
            password=True,
            can_reveal_password=True,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            on_submit=self.submit_form,
        )

        self.role_input = ft.Dropdown(
            label="Qui ets?",
            leading_icon=ft.Icons.BADGE_OUTLINED,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            width=336,
            value=Role.Patient.value,
            options=[ft.dropdown.Option(role.value, ROLE_OPTIONS[role.value]) for role in Role],
            visible=False,
        )

        self.status_message = ft.Text(
            value="",
            color="#E11D48",
            size=13,
            weight=ft.FontWeight.W_500,
            visible=False,
        )

        self.title_text = ft.Text(
            "Kairos",
            size=24,
            weight=ft.FontWeight.BOLD,
            color="#0F172A",
        )

        self.subtitle_text = ft.Text(
            "Sap com estaràs demà i reparteix la teva energia",
            size=13,
            color="#64748B",
        )

        self.button_text = ft.Text("Inicia la sessió", size=15, weight=ft.FontWeight.W_600)
        self.main_button = ft.Button(
            content=self.button_text,
            bgcolor=K.BRAND,
            color="white",
            width=float("inf"),
            height=48,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=12),
            ),
            on_click=self.submit_form,
        )

        self.toggle_mode_button = ft.TextButton(
            content=ft.Text("No tens compte? Registra't aquí", color=K.BRAND_MID, size=13),
            on_click=self.toggle_mode,
        )

    def toggle_mode(self, e):
        self.signup_mode = not self.signup_mode
        self.status_message.visible = False

        self.name_input.visible = self.signup_mode
        self.role_input.visible = self.signup_mode

        if self.signup_mode:
            self.title_text.value = "Crea un compte"
            self.subtitle_text.value = "Registra un usuari nou al sistema"
            self.button_text.value = "Registra'm"
            self.toggle_mode_button.content.value = "Ja tens compte? Inicia la sessió"
        else:
            self.title_text.value = "Kairos"
            self.subtitle_text.value = "Sap com estaràs demà i reparteix la teva energia"
            self.button_text.value = "Inicia la sessió"
            self.toggle_mode_button.content.value = "No tens compte? Registra't aquí"

        self.page.update()

    def show_message(self, text: str, is_error: bool = True):
        self.status_message.value = text
        self.status_message.color = "#E11D48" if is_error else "#16A34A"
        self.status_message.visible = True
        self.page.update()

    def set_loading(self, loading: bool):
        self.main_button.disabled = loading
        if loading:
            self.button_text.value = "Connectant..."
        else:
            self.button_text.value = "Registra'm" if self.signup_mode else "Inicia la sessió"
        self.page.update()

    def _register_in_tables(self, user_id: str, name: str, email: str, role: Role) -> bool:
        """Inserts the user into Users and their UUID into the role-specific table."""
        # 1. First insert into the central "Users" table (single source of name, email and role)
        res_user = self.db.insert_rows_database(
            "Users",
            {
                "UUID": user_id,
                "name": name,
                "email": email,
                "role": role.value,
            },
        )
        if not res_user:
            return False

        # 2. Insert only the UUID into the matching child table
        if role == Role.Doctor:
            res_role = self.db.insert_rows_database("Doctor", {"UUID": user_id})
            return bool(res_role)

        elif role == Role.Patient:
            res_role = self.db.insert_rows_database("Patient", {"UUID": user_id})
            return bool(res_role)

        # Family members stay registered in "Users" with role="Familiar"
        return True

    def submit_form(self, e):
        name = self.name_input.value.strip()
        email = self.email_input.value.strip().lower()
        password = self.password_input.value.strip()
        selected_role = Role(self.role_input.value)

        if not email or not password or (self.signup_mode and not name):
            self.show_message("Si us plau, completa tots els camps obligatoris.")
            return

        if len(password) < 6:
            self.show_message("La contrasenya ha de tenir com a mínim 6 caràcters.")
            return

        self.status_message.visible = False
        self.set_loading(True)

        if self.signup_mode:
            signup_ok = self.db.signup(email, password)
            if signup_ok and self.db.user_status and self.db.user_status.user:
                user_id = self.db.user_status.user.id
                saved = self._register_in_tables(user_id, name, email, selected_role)

                self.set_loading(False)
                if saved:
                    self.show_message(
                        "Compte creat. Inicia la sessió.",
                        is_error=False,
                    )
                    self.signup_mode = False
                    self.name_input.visible = False
                    self.role_input.visible = False
                    self.title_text.value = "Kairos"
                    self.subtitle_text.value = "Sap com estaràs demà i reparteix la teva energia"
                    self.button_text.value = "Inicia la sessió"
                    self.toggle_mode_button.content.value = "No tens compte? Registra't aquí"
                    self.page.update()
                else:
                    self.show_message("Usuari creat a Auth, però ha fallat en desar a les taules (revisa RLS).")
            else:
                self.set_loading(False)
                self.show_message("No s'ha pogut crear el compte. Revisa el correu o la connexió.")
        else:
            login_ok = self.db.login(email, password)
            if login_ok and self.db.logged():
                user_id = self.db.user_status.user.id
                profile = self._get_user_profile(user_id)
                self.set_loading(False)

                self.page.controls.clear()
                self.on_login_success(self.db, profile)
            else:
                self.set_loading(False)
                self.show_message("Correu o contrasenya incorrectes.")

    def _get_user_profile(self, user_id: str) -> dict:
        """Looks up the user's row in the Users table."""
        try:
            res = self.db._client.table("Users").select("*").eq("UUID", user_id).execute()
            return res.data[0] if res.data else {}
        except Exception as e:
            print(f"Error getting profile: {e}")
            return {}

    def enter_demo(self, role: str) -> None:
        """Demo mode: in-memory database with sample patients (does not touch Supabase)."""
        from demo_backend import DemoDatabase
        db = DemoDatabase()
        self.page.controls.clear()
        self.on_login_success(db, db.profile(role))

    def build(self) -> ft.Container:
        login_card = ft.Container(
            width=400,
            bgcolor="white",
            border_radius=20,
            padding=32,
            shadow=ft.BoxShadow(
                blur_radius=20,
                color=ft.Colors.with_opacity(0.08, "#0F172A"),
                offset=ft.Offset(0, 8),
            ),
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=14,
                controls=[
                    ft.Container(
                        bgcolor=K.BRAND_LIGHT,
                        padding=14,
                        border_radius=16,
                        content=ft.Icon(
                            ft.Icons.WB_TWILIGHT_ROUNDED,
                            color=K.BRAND,
                            size=34,
                        ),
                    ),
                    ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=4,
                        controls=[self.title_text, self.subtitle_text],
                    ),
                    ft.Container(height=2),
                    self.name_input,     # Visible only on signup
                    self.email_input,
                    self.password_input,
                    self.role_input,      # Visible only on signup
                    self.status_message,
                    self.main_button,
                    self.toggle_mode_button,
                    ft.Divider(),
                    ft.Text("Prova sense compte (dades d'exemple)", size=13, color="#64748B"),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        wrap=True,
                        controls=[
                            ft.OutlinedButton("Pacient", icon=ft.Icons.PERSON_ROUNDED, on_click=lambda e: self.enter_demo("Paciente")),
                            ft.OutlinedButton("Familiar", icon=ft.Icons.FAVORITE_ROUNDED, on_click=lambda e: self.enter_demo("Familiar")),
                            ft.OutlinedButton("Unitat d'EM", icon=ft.Icons.LOCAL_HOSPITAL_ROUNDED, on_click=lambda e: self.enter_demo("Doctor")),
                        ],
                    ),
                ],
            ),
        )

        return ft.Container(
            expand=True,
            bgcolor=K.BACKGROUND,
            alignment=ft.Alignment(0, 0),
            content=ft.Column([login_card], scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                              alignment=ft.MainAxisAlignment.CENTER),
        )
