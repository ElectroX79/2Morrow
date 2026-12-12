import flet as ft
from data_base import DatabaseManager
from enum import Enum


class Role(Enum):
    Doctor = "Doctor"
    Paciente = "Paciente"
    Familiar = "Familiar"


class LoginPage:
    def __init__(self, page: ft.Page, on_login_success):
        self.page = page
        self.on_login_success = on_login_success
        self.db = DatabaseManager()
        self.modo_registro = False  # False = Login, True = Signup

        # Campo Nombre (solo visible en modo registro)
        self.nombre_input = ft.TextField(
            label="Nombre completo",
            hint_text="Dra. Ana Martínez",
            prefix_icon=ft.Icons.PERSON_OUTLINE_ROUNDED,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            visible=False,
            on_submit=self.procesar_formulario,
        )

        self.email_input = ft.TextField(
            label="Correo electrónico",
            hint_text="doctor@clinica.com",
            prefix_icon=ft.Icons.EMAIL_OUTLINED,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            on_submit=self.procesar_formulario,
        )

        self.password_input = ft.TextField(
            label="Contraseña",
            prefix_icon=ft.Icons.LOCK_OUTLINE_ROUNDED,
            password=True,
            can_reveal_password=True,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            on_submit=self.procesar_formulario,
        )

        # Selector de Rol (solo visible en modo registro)
        self.rol_input = ft.Dropdown(
            label="Rol en el sistema",
            leading_icon=ft.Icons.BADGE_OUTLINED,
            border_radius=12,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            width=336,
            value=Role.Paciente.value,
            options=[ft.dropdown.Option(rol.value) for rol in Role],
            visible=False,
        )

        self.mensaje_estado = ft.Text(
            value="",
            color="#E11D48",
            size=13,
            weight=ft.FontWeight.W_500,
            visible=False,
        )

        self.titulo_texto = ft.Text(
            "Acceso Clínico",
            size=24,
            weight=ft.FontWeight.BOLD,
            color="#0F172A",
        )

        self.subtitulo_texto = ft.Text(
            "Ingresa tus credenciales para continuar",
            size=13,
            color="#64748B",
        )

        self.boton_texto = ft.Text("Iniciar Sesión", size=15, weight=ft.FontWeight.W_600)
        self.boton_principal = ft.Button(
            content=self.boton_texto,
            bgcolor="#0284C7",
            color="white",
            width=float("inf"),
            height=48,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=12),
            ),
            on_click=self.procesar_formulario,
        )

        self.boton_cambiar_modo = ft.TextButton(
            content=ft.Text("¿No tienes cuenta? Regístrate aquí", color="#0284C7", size=13),
            on_click=self.alternar_modo,
        )

    def alternar_modo(self, e):
        self.modo_registro = not self.modo_registro
        self.mensaje_estado.visible = False

        # Mostrar u ocultar campos exclusivos de registro
        self.nombre_input.visible = self.modo_registro
        self.rol_input.visible = self.modo_registro

        if self.modo_registro:
            self.titulo_texto.value = "Crear Cuenta"
            self.subtitulo_texto.value = "Registra un nuevo usuario en el sistema"
            self.boton_texto.value = "Registrarme"
            self.boton_cambiar_modo.content.value = "¿Ya tienes cuenta? Inicia sesión"
        else:
            self.titulo_texto.value = "Acceso Clínico"
            self.subtitulo_texto.value = "Ingresa tus credenciales para continuar"
            self.boton_texto.value = "Iniciar Sesión"
            self.boton_cambiar_modo.content.value = "¿No tienes cuenta? Regístrate aquí"

        self.page.update()

    def mostrar_mensaje(self, texto: str, es_error: bool = True):
        self.mensaje_estado.value = texto
        self.mensaje_estado.color = "#E11D48" if es_error else "#16A34A"
        self.mensaje_estado.visible = True
        self.page.update()

    def set_cargando(self, cargando: bool):
        self.boton_principal.disabled = cargando
        if cargando:
            self.boton_texto.value = "Conectando..."
        else:
            self.boton_texto.value = "Registrarme" if self.modo_registro else "Iniciar Sesión"
        self.page.update()

    def _registrar_en_tablas(self, user_id: str, nombre: str, email: str, rol: Role) -> bool:
        """Inserta el usuario en Users y en la tabla específica según su rol."""
        # 1. Insertar primero en la tabla central "Users" (obligatorio por FK)
        res_user = self.db.insert_rows_database(
            "Users",
            {
                "UUID": user_id,
                "name": nombre,
                "email": email,
                "role": rol.value,
            },
        )
        if not res_user:
            return False

        # 2. Insertar en la tabla hija correspondiente
        if rol == Role.Doctor:
            res_rol = self.db.insert_rows_database(
                "Doctor",
                {
                    "UUID": user_id,
                    "nom": nombre,   # En tu SQL esta columna se llama "nom"
                    "email": email,
                },
            )
            return bool(res_rol)

        elif rol == Role.Paciente:
            res_rol = self.db.insert_rows_database(
                "Patient",
                {
                    "UUID": user_id,
                    "name": nombre,  # En tu SQL esta columna se llama "name"
                    "email": email,
                },
            )
            return bool(res_rol)

        # Si es Familiar, por ahora queda registrado en "Users" con role="Familiar"
        return True

    def procesar_formulario(self, e):
        nombre = self.nombre_input.value.strip()
        email = self.email_input.value.strip()
        password = self.password_input.value.strip()
        rol_seleccionado = Role(self.rol_input.value)

        if not email or not password or (self.modo_registro and not nombre):
            self.mostrar_mensaje("Por favor, completa todos los campos obligatorios.")
            return

        if len(password) < 6:
            self.mostrar_mensaje("La contraseña debe tener al menos 6 caracteres.")
            return

        self.mensaje_estado.visible = False
        self.set_cargando(True)

        if self.modo_registro:
            exito_auth = self.db.signup(email, password)
            if exito_auth and self.db.user_status and self.db.user_status.user:
                user_id = self.db.user_status.user.id
                exito_db = self._registrar_en_tablas(user_id, nombre, email, rol_seleccionado)

                self.set_cargando(False)
                if exito_db:
                    self.mostrar_mensaje(
                        f"Cuenta de {rol_seleccionado.value} creada. Inicia sesión.",
                        es_error=False,
                    )
                    self.modo_registro = False
                    self.nombre_input.visible = False
                    self.rol_input.visible = False
                    self.titulo_texto.value = "Acceso Clínico"
                    self.subtitulo_texto.value = "Ingresa tus credenciales para continuar"
                    self.boton_texto.value = "Iniciar Sesión"
                    self.boton_cambiar_modo.content.value = "¿No tienes cuenta? Regístrate aquí"
                    self.page.update()
                else:
                    self.mostrar_mensaje("Usuario creado en Auth, pero falló al guardar en tablas (revisa RLS).")
            else:
                self.set_cargando(False)
                self.mostrar_mensaje("No se pudo crear la cuenta. Revisa el correo o la conexión.")
        else:
            exito = self.db.login(email, password)
            if exito and self.db.logged():
                # Consultamos su perfil en la tabla "Users" para saber su rol y nombre
                user_id = self.db.user_status.user.id
                perfil = self._obtener_perfil_usuario(user_id)
                self.set_cargando(False)

                self.page.controls.clear()
                # Pasamos tanto self.db como el diccionario perfil (UUID, name, email, role)
                self.on_login_success(self.db, perfil)
            else:
                self.set_cargando(False)
                self.mostrar_mensaje("Correo o contraseña incorrectos.")

    def _obtener_perfil_usuario(self, user_id: str) -> dict:
        """Busca la fila del usuario en la tabla Users."""
        try:
            res = self.db._client.table("Users").select("*").eq("UUID", user_id).execute()
            return res.data[0] if res.data else {}
        except Exception as e:
            print(f"Error obteniendo perfil: {e}")
            return {}

    def build(self) -> ft.Container:
        tarjeta_login = ft.Container(
            width=400,
            bgcolor="white",
            border_radius=20,
            padding=32,
            shadow=ft.BoxShadow(
                blur_radius=20,
                color="#0F172A14",
                offset=ft.Offset(0, 8),
            ),
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=14,
                controls=[
                    ft.Container(
                        bgcolor="#E0F2FE",
                        padding=14,
                        border_radius=16,
                        content=ft.Icon(
                            ft.Icons.MEDICAL_SERVICES_ROUNDED,
                            color="#0284C7",
                            size=34,
                        ),
                    ),
                    ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=4,
                        controls=[self.titulo_texto, self.subtitulo_texto],
                    ),
                    ft.Container(height=2),
                    self.nombre_input,     # Visible solo en registro
                    self.email_input,
                    self.password_input,
                    self.rol_input,        # Visible solo en registro
                    self.mensaje_estado,
                    self.boton_principal,
                    self.boton_cambiar_modo,
                ],
            ),
        )

        return ft.Container(
            expand=True,
            bgcolor="#F4F7FA",
            alignment=ft.Alignment(0, 0),
            content=tarjeta_login,
        )