import flet as ft
from data_base import DatabaseManager
from patient_page.dashboard import DashboardPatient


class GeneralManagerPatient:
    def __init__(
        self,
        page: ft.Page,
        db: DatabaseManager,
        perfil: dict,
        on_logout=None,
        vistas_extra: dict = None,
    ):
        self.page = page
        self.db = db
        self.perfil = perfil
        self.on_logout = on_logout
        self.indice_activo = 0

        # Instanciamos el Dashboard principal del Paciente
        self.dashboard_pat = DashboardPatient(page, db, perfil, on_logout=on_logout)

        # Diccionario opcional para inyectar las otras vistas cuando las tengas creadas
        # Ej: {"Mañana": MananaPatient(page, db, perfil), "Registrar": RegistrarPatient(...)}
        vistas_extra = vistas_extra or {}

        # Definición de los botones estáticos y su vista asociada
        self.secciones = [
            {
                "titulo": "Dashboard",
                "icono": ft.Icons.DASHBOARD_ROUNDED,
                "icono_out": ft.Icons.DASHBOARD_OUTLINED,
                "color": "#0284C7",
                "vista": self.dashboard_pat,
            },
            {
                "titulo": "Mañana",
                "icono": ft.Icons.WB_SUNNY_ROUNDED,
                "icono_out": ft.Icons.WB_SUNNY_OUTLINED,
                "color": "#F59E0B",
                "vista": vistas_extra.get("Mañana"),
            },
            {
                "titulo": "Registrar",
                "icono": ft.Icons.ADD_CIRCLE_ROUNDED,
                "icono_out": ft.Icons.ADD_CIRCLE_OUTLINE_ROUNDED,
                "color": "#0EA5E9",
                "vista": vistas_extra.get("Registrar"),
            },
            {
                "titulo": "Patrons",
                "icono": ft.Icons.INSIGHTS_ROUNDED,
                "icono_out": ft.Icons.SHOW_CHART_ROUNDED,
                "color": "#8B5CF6",
                "vista": vistas_extra.get("Patrons"),
            },
            {
                "titulo": "Els meus",
                "icono": ft.Icons.PERSON_ROUNDED,
                "icono_out": ft.Icons.PERSON_OUTLINE_ROUNDED,
                "color": "#10B981",
                "vista": vistas_extra.get("Els meus"),
            },
            {
                "titulo": "Despeses",
                "icono": ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED,
                "icono_out": ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED,
                "color": "#E11D48",
                "vista": vistas_extra.get("Despeses"),
            },
        ]

        # Contenedor superior dinámico que cambia de dibujo/vista al pulsar los botones
        self.vista_superior = ft.Container(expand=True)

        # Barra inferior estática con los iconos
        self.fila_botones = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_AROUND,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        self._actualizar_vista()

    def _cambiar_seccion(self, nuevo_indice: int):
        if self.indice_activo == nuevo_indice:
            return
        self.indice_activo = nuevo_indice
        self._actualizar_vista()
        if self.page:
            self.page.update()

    def _obtener_contenido_vista(self, sec: dict) -> ft.Control:
        """Invoca .build() o .run() de la clase asociada, o muestra un dibujo provisional."""
        vista_obj = sec.get("vista")

        if vista_obj is not None:
            if hasattr(vista_obj, "build"):
                return vista_obj.build()
            if hasattr(vista_obj, "run"):
                return vista_obj.run()
            if isinstance(vista_obj, ft.Control):
                return vista_obj

        # Dibujo provisional para las secciones aún sin clase asignada
        return ft.Container(
            expand=True,
            bgcolor="white",
            border_radius=16,
            margin=ft.Margin(24, 24, 24, 0),
            padding=24,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            alignment=ft.Alignment(0, 0),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=14,
                controls=[
                    ft.Container(
                        bgcolor=f"{sec['color']}18",
                        padding=24,
                        border_radius=50,
                        content=ft.Icon(sec["icono"], size=64, color=sec["color"]),
                    ),
                    ft.Text(
                        f"Sección: {sec['titulo']}",
                        size=24,
                        weight=ft.FontWeight.BOLD,
                        color="#0F172A",
                    ),
                    ft.Text(
                        "Vista en construcción · Lista para conectar su clase .build()",
                        size=14,
                        color="#64748B",
                    ),
                ],
            ),
        )

    def _actualizar_vista(self):
        # 1. Cambiar la vista superior según la pestaña seleccionada
        sec_actual = self.secciones[self.indice_activo]
        self.vista_superior.content = self._obtener_contenido_vista(sec_actual)

        # 2. Actualizar el estado visual de los botones estáticos inferiores
        self.fila_botones.controls.clear()
        for idx, sec in enumerate(self.secciones):
            activo = idx == self.indice_activo
            color_item = sec["color"] if activo else "#64748B"

            boton = ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                border_radius=12,
                bgcolor=f"{sec['color']}15" if activo else "transparent",
                on_click=lambda e, i=idx: self._cambiar_seccion(i),
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=4,
                    tight=True,
                    controls=[
                        ft.Icon(
                            sec["icono"] if activo else sec["icono_out"],
                            color=color_item,
                            size=24,
                        ),
                        ft.Text(
                            sec["titulo"],
                            size=11,
                            weight=ft.FontWeight.BOLD if activo else ft.FontWeight.W_500,
                            color=color_item,
                        ),
                    ],
                ),
            )
            self.fila_botones.controls.append(boton)

    def build(self) -> ft.Container:
        barra_inferior = ft.Container(
            bgcolor="white",
            border_radius=16,
            margin=ft.Margin(24, 0, 24, 16),
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, -2)),
            content=self.fila_botones,
        )

        return ft.Container(
            expand=True,
            bgcolor="#F4F7FA",
            content=ft.Column(
                spacing=8,
                expand=True,
                controls=[
                    self.vista_superior,  # Cambia de dibujo/clase al hacer clic
                    barra_inferior,       # Botones estáticos abajo
                ],
            ),
        )