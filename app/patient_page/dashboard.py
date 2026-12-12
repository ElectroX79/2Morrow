import flet as ft
from data_base import DatabaseManager
import random


class DashboardPatient:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout=None):
        self.page = page
        self.db = db
        self.perfil = perfil  # Diccionario de la tabla "Users" {"UUID", "name", "email", "role"}
        self.on_logout = on_logout
        self.uuid = perfil.get("UUID", "")

        # Textos dinámicos (los datos personales vienen directamente de Users en self.perfil)
        self.txt_nombre = ft.Text(
            perfil.get("name", "Paciente"),
            size=20,
            weight=ft.FontWeight.BOLD,
            color="#0F172A",
        )
        self.txt_info_bd = ft.Text(
            f"UUID: {self.uuid[:8]}...  |  Email: {perfil.get('email', '')}",
            size=12,
            color="#64748B",
        )
        self.txt_doctor = ft.Text("Cargando médico...", size=13, color="#0284C7", weight=ft.FontWeight.W_600)
        self.txt_estado_bd = ft.Text("Sincronizado con Supabase", size=12, color="#15803D", weight=ft.FontWeight.W_600)

        # Valores vitales (se cargan desde el campo jsonb "data" del último registro de LogPatient)
        self.txt_fc = ft.Text("--", size=32, weight=ft.FontWeight.BOLD, color="#1E293B")
        self.txt_spo2 = ft.Text("--", size=32, weight=ft.FontWeight.BOLD, color="#1E293B")
        self.txt_temp = ft.Text("--", size=32, weight=ft.FontWeight.BOLD, color="#1E293B")

        # Lista visual de registros de la tabla LogPatient
        self.lista_logs = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)

        # Cargar datos reales al instanciar
        self.cargar_datos_bd()

    def cargar_datos_bd(self, e=None):
        """Consulta las tablas Doc-Patient, Users y LogPatient en Supabase."""
        try:
            # 1. Buscar médico asignado activo (endtime IS NULL) en "Doc-Patient" y su nombre en "Users"
            res_asign = (
                self.db._client.table("Doc-Patient")
                .select("UUID_DOC")
                .eq("UUID_Patient", self.uuid)
                .is_("endtime", "null")
                .execute()
            )
            if res_asign.data:
                doc_uuid = res_asign.data[0]["UUID_DOC"]
                res_doc = self.db._client.table("Users").select("name").eq("UUID", doc_uuid).execute()
                nom_doc = res_doc.data[0]["name"] if res_doc.data else doc_uuid[:8]
                self.txt_doctor.value = f"Médico asignado: Dr/a. {nom_doc}"
            else:
                self.txt_doctor.value = "Sin médico asignado actualmente"

            # 2. Leer historial en "LogPatient" ordenado del más reciente al más antiguo
            res_logs = (
                self.db._client.table("LogPatient")
                .select("*")
                .eq("UUID", self.uuid)
                .order("datetime", desc=True)
                .limit(10)
                .execute()
            )

            self.lista_logs.controls.clear()
            if res_logs.data:
                # Extraer métricas desde la columna jsonb "data" del registro más reciente
                ultimo_data = res_logs.data[0].get("data", {})
                self.txt_fc.value = str(ultimo_data.get("fc", "--"))
                self.txt_spo2.value = str(ultimo_data.get("spo2", "--"))
                self.txt_temp.value = str(ultimo_data.get("temp", "--"))

                for fila in res_logs.data:
                    fecha = str(fila.get("datetime", ""))[:19].replace("T", " ")
                    tipo = fila.get("event_type", "vitals")
                    datos = fila.get("data", {})
                    self.lista_logs.controls.append(
                        ft.Text(f"• [{fecha}] ({tipo}) — {datos}", size=13, color="#334155")
                    )
            else:
                self.txt_fc.value = "--"
                self.txt_spo2.value = "--"
                self.txt_temp.value = "--"
                self.lista_logs.controls.append(
                    ft.Text("No hay registros en LogPatient todavía.", size=13, color="#94A3B8")
                )

            self.txt_estado_bd.value = "Conectado · RLS Activo"
        except Exception as ex:
            self.txt_estado_bd.value = f"Error leyendo BD: {ex}"

        if self.page:
            self.page.update()

    def insertar_registro_demo(self, e):
        """Inserta una fila en LogPatient guardando las métricas en la columna jsonb 'data'."""
        nuevo_log = {
            "UUID": self.uuid,
            "event_type": "vitals",
            "data": {
                "fc": random.randint(70, 84),
                "spo2": random.randint(97, 99),
                "temp": round(random.uniform(36.5, 36.9), 1),
            },
        }

        res = self.db.insert_rows_database("LogPatient", nuevo_log)
        if res:
            self.cargar_datos_bd()

    def _crear_tarjeta(self, titulo: str, control_valor: ft.Text, unidad: str, icono, color: str):
        return ft.Container(
            expand=True,
            bgcolor="white",
            border_radius=16,
            padding=20,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            content=ft.Column(
                spacing=8,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(titulo, size=14, weight=ft.FontWeight.W_600, color="#64748B"),
                            ft.Icon(icono, color=color, size=22),
                        ],
                    ),
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.END,
                        spacing=6,
                        controls=[control_valor, ft.Text(unidad, size=14, color="#94A3B8")],
                    ),
                ],
            ),
        )

    def build(self) -> ft.Container:
        header = ft.Container(
            bgcolor="white",
            border_radius=16,
            padding=20,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=4,
                        controls=[self.txt_nombre, self.txt_info_bd, self.txt_doctor],
                    ),
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.Container(
                                bgcolor="#DCFCE7",
                                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                                border_radius=20,
                                content=self.txt_estado_bd,
                            ),
                            ft.OutlinedButton(
                                "Salir",
                                icon=ft.Icons.LOGOUT_ROUNDED,
                                on_click=lambda _: self.on_logout() if self.on_logout else None,
                            ),
                        ],
                    ),
                ],
            ),
        )

        fila_metricas = ft.Row(
            spacing=16,
            controls=[
                self._crear_tarjeta("Frecuencia Cardíaca", self.txt_fc, "bpm", ft.Icons.FAVORITE_ROUNDED, "#E11D48"),
                self._crear_tarjeta("Saturación O₂", self.txt_spo2, "%", ft.Icons.AIR_ROUNDED, "#0284C7"),
                self._crear_tarjeta("Temperatura", self.txt_temp, "°C", ft.Icons.THERMOSTAT_ROUNDED, "#EA580C"),
            ],
        )

        panel_logs = ft.Container(
            bgcolor="white",
            border_radius=16,
            padding=20,
            expand=True,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Historial en BD (LogPatient · JSONB)", size=16, weight=ft.FontWeight.BOLD, color="#0F172A"),
                            ft.Row(
                                spacing=10,
                                controls=[
                                    ft.OutlinedButton(
                                        "Refrescar BD",
                                        icon=ft.Icons.REFRESH_ROUNDED,
                                        on_click=self.cargar_datos_bd,
                                    ),
                                    ft.Button(
                                        "Enviar lectura a BD",
                                        icon=ft.Icons.UPLOAD_ROUNDED,
                                        bgcolor="#0284C7",
                                        color="white",
                                        on_click=self.insertar_registro_demo,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    ft.Divider(height=1, color="#E2E8F0"),
                    self.lista_logs,
                ],
            ),
        )

        return ft.Container(
            expand=True,
            bgcolor="#F4F7FA",
            padding=24,
            content=ft.Column(spacing=18, expand=True, controls=[header, fila_metricas, panel_logs]),
        )