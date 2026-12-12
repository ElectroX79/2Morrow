import flet as ft
from data_base import DatabaseManager


class DashboardDoctor:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout=None):
        self.page = page
        self.db = db
        self.perfil = perfil
        self.on_logout = on_logout
        self.uuid_doc = perfil.get("UUID", "")
        self.paciente_seleccionado = None

        # Encabezado del Médico
        self.txt_nombre_doc = ft.Text(
            f"Dr/a. {perfil.get('name', 'Médico')}",
            size=20,
            weight=ft.FontWeight.BOLD,
            color="#0F172A",
        )
        self.txt_info_doc = ft.Text(
            f"ID Médico: {self.uuid_doc[:8]}...  |  {perfil.get('email', '')}",
            size=12,
            color="#64748B",
        )
        self.txt_estado_bd = ft.Text("Sincronizado", size=12, color="#15803D", weight=ft.FontWeight.W_600)

        # Panel izquierdo: Asignar y listar pacientes
        self.input_email_paciente = ft.TextField(
            hint_text="Email del paciente a vincular...",
            text_size=13,
            border_radius=10,
            bgcolor="#F8FAFC",
            border_color="#E2E8F0",
            expand=True,
        )
        self.txt_feedback_asign = ft.Text("", size=12, visible=False)
        self.lista_pacientes_ui = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)

        # Panel derecho: Detalle y LogPatient del paciente seleccionado
        self.txt_titulo_detalle = ft.Text(
            "Selecciona un paciente",
            size=17,
            weight=ft.FontWeight.BOLD,
            color="#0F172A",
        )
        self.txt_subtitulo_detalle = ft.Text(
            "Haz clic en un paciente de la lista izquierda para ver su historial.",
            size=13,
            color="#64748B",
        )
        self.txt_fc = ft.Text("--", size=28, weight=ft.FontWeight.BOLD, color="#1E293B")
        self.txt_spo2 = ft.Text("--", size=28, weight=ft.FontWeight.BOLD, color="#1E293B")
        self.txt_temp = ft.Text("--", size=28, weight=ft.FontWeight.BOLD, color="#1E293B")
        self.lista_logs_paciente = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)

        self.cargar_pacientes_asignados()

    def cargar_pacientes_asignados(self, e=None):
        """Lee los datos del médico y sus pacientes activos en Doc-Patient."""
        try:
            # 1. Validar ficha en tabla "Doctor"
            res_doc = self.db._client.table("Doctor").select("nom").eq("UUID", self.uuid_doc).execute()
            if res_doc.data:
                self.txt_nombre_doc.value = f"Dr/a. {res_doc.data[0]['nom']}"

            # 2. Buscar relaciones activas (endtime IS NULL) en "Doc-Patient"
            res_rel = (
                self.db._client.table("Doc-Patient")
                .select("UUID_Patient, starttime")
                .eq("UUID_DOC", self.uuid_doc)
                .is_("endtime", "null")
                .execute()
            )

            self.lista_pacientes_ui.controls.clear()

            if not res_rel.data:
                self.lista_pacientes_ui.controls.append(
                    ft.Text("No tienes pacientes asignados aún.", size=13, color="#94A3B8")
                )
            else:
                uuids_pacientes = [r["UUID_Patient"] for r in res_rel.data]
                res_pats = (
                    self.db._client.table("Patient")
                    .select("*")
                    .in_("UUID", uuids_pacientes)
                    .execute()
                )

                for pat in res_pats.data:
                    self.lista_pacientes_ui.controls.append(self._crear_item_paciente(pat))

            self.txt_estado_bd.value = f"Conectado · {len(res_rel.data)} pacientes"
        except Exception as ex:
            self.txt_estado_bd.value = f"Error BD: {ex}"

        if self.page:
            self.page.update()

    def asignar_paciente_por_email(self, e):
        """Busca un paciente por email y crea el registro en Doc-Patient."""
        email = self.input_email_paciente.value.strip()
        if not email:
            return

        try:
            # Nota: Si tienes RLS estricto en "Patient", asegúrate de tener una política
            # que permita a los médicos buscar pacientes por email para vincularlos.
            res_pat = self.db._client.table("Patient").select("*").eq("email", email).execute()

            if not res_pat.data:
                self._mostrar_feedback("No existe ningún paciente con ese email.", error=True)
                return

            pat = res_pat.data[0]
            nueva_asignacion = {
                "UUID_DOC": self.uuid_doc,
                "UUID_Patient": pat["UUID"],
            }
            res_ins = self.db.insert_rows_database("Doc-Patient", nueva_asignacion)

            if res_ins:
                self.input_email_paciente.value = ""
                self._mostrar_feedback(f"Paciente {pat['name']} vinculado.", error=False)
                self.cargar_pacientes_asignados()
            else:
                self._mostrar_feedback("No se pudo vincular (¿ya está asignado?).", error=True)
        except Exception as ex:
            self._mostrar_feedback(f"Error: {ex}", error=True)

    def seleccionar_paciente(self, paciente: dict):
        """Carga los registros de LogPatient del paciente seleccionado."""
        self.paciente_seleccionado = paciente
        uuid_pat = paciente["UUID"]

        self.txt_titulo_detalle.value = paciente.get("name", "Paciente")
        self.txt_subtitulo_detalle.value = f"Email: {paciente.get('email', '')}  |  UUID: {uuid_pat[:8]}..."

        try:
            res_logs = (
                self.db._client.table("LogPatient")
                .select("*")
                .eq("UUID", uuid_pat)
                .order("datetime", desc=True)
                .limit(10)
                .execute()
            )

            self.lista_logs_paciente.controls.clear()
            if res_logs.data:
                ultimo = res_logs.data[0]
                self.txt_fc.value = str(ultimo.get("fc", "76"))
                self.txt_spo2.value = str(ultimo.get("spo2", "98"))
                self.txt_temp.value = str(ultimo.get("temp", "36.6"))

                for fila in res_logs.data:
                    fecha = str(fila.get("datetime", ""))[:19].replace("T", " ")
                    detalle = {k: v for k, v in fila.items() if k not in ("UUID", "datetime")}
                    texto_detalle = str(detalle) if detalle else "Lectura de monitoreo recibida"
                    self.lista_logs_paciente.controls.append(
                        ft.Text(f"• [{fecha}] — {texto_detalle}", size=13, color="#334155")
                    )
            else:
                self.txt_fc.value = "--"
                self.txt_spo2.value = "--"
                self.txt_temp.value = "--"
                self.lista_logs_paciente.controls.append(
                    ft.Text("Este paciente aún no tiene registros en LogPatient.", size=13, color="#94A3B8")
                )
        except Exception as ex:
            self.lista_logs_paciente.controls.append(ft.Text(f"Error al leer logs: {ex}", color="#E11D48"))

        self.page.update()

    def _mostrar_feedback(self, msg: str, error: bool):
        self.txt_feedback_asign.value = msg
        self.txt_feedback_asign.color = "#E11D48" if error else "#16A34A"
        self.txt_feedback_asign.visible = True
        self.page.update()

    def _crear_item_paciente(self, pat: dict) -> ft.Container:
        return ft.Container(
            bgcolor="#F8FAFC",
            border_radius=12,
            padding=12,
            border=ft.Border.all(1, "#E2E8F0"),
            on_click=lambda _: self.seleccionar_paciente(pat),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text(pat.get("name", "Sin nombre"), weight=ft.FontWeight.W_600, size=14, color="#0F172A"),
                            ft.Text(pat.get("email", ""), size=12, color="#64748B"),
                        ],
                    ),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color="#0284C7"),
                ],
            ),
        )

    def _crear_mini_tarjeta(self, titulo: str, control_valor: ft.Text, unidad: str, color: str):
        return ft.Container(
            expand=True,
            bgcolor="#F8FAFC",
            border_radius=12,
            padding=14,
            border=ft.Border.all(1, "#E2E8F0"),
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Text(titulo, size=12, weight=ft.FontWeight.W_600, color="#64748B"),
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.END,
                        spacing=4,
                        controls=[control_valor, ft.Text(unidad, size=13, color=color)],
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
                    ft.Column(spacing=4, controls=[self.txt_nombre_doc, self.txt_info_doc]),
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
                                "Refrescar",
                                icon=ft.Icons.REFRESH_ROUNDED,
                                on_click=self.cargar_pacientes_asignados,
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

        # Columna Izquierda: Lista de Pacientes + Vincular nuevo
        panel_izquierdo = ft.Container(
            width=340,
            bgcolor="white",
            border_radius=16,
            padding=20,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Text("Mis Pacientes Activos", size=16, weight=ft.FontWeight.BOLD, color="#0F172A"),
                    ft.Row(
                        spacing=8,
                        controls=[
                            self.input_email_paciente,
                            ft.IconButton(
                                icon=ft.Icons.PERSON_ADD_ALT_1_ROUNDED,
                                bgcolor="#0284C7",
                                icon_color="white",
                                tooltip="Vincular paciente por email",
                                on_click=self.asignar_paciente_por_email,
                            ),
                        ],
                    ),
                    self.txt_feedback_asign,
                    ft.Divider(height=1, color="#E2E8F0"),
                    self.lista_pacientes_ui,
                ],
            ),
        )

        # Columna Derecha: Monitor del paciente elegido
        panel_derecho = ft.Container(
            expand=True,
            bgcolor="white",
            border_radius=16,
            padding=20,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            content=ft.Column(
                spacing=14,
                controls=[
                    ft.Column(spacing=2, controls=[self.txt_titulo_detalle, self.txt_subtitulo_detalle]),
                    ft.Row(
                        spacing=12,
                        controls=[
                            self._crear_mini_tarjeta("Frecuencia Cardíaca", self.txt_fc, "bpm", "#E11D48"),
                            self._crear_mini_tarjeta("Saturación O₂", self.txt_spo2, "%", "#0284C7"),
                            self._crear_mini_tarjeta("Temperatura", self.txt_temp, "°C", "#EA580C"),
                        ],
                    ),
                    ft.Text("Registros Clínicos (LogPatient)", size=14, weight=ft.FontWeight.BOLD, color="#0F172A"),
                    ft.Divider(height=1, color="#E2E8F0"),
                    self.lista_logs_paciente,
                ],
            ),
        )

        return ft.Container(
            expand=True,
            bgcolor="#F4F7FA",
            padding=24,
            content=ft.Column(
                spacing=18,
                expand=True,
                controls=[
                    header,
                    ft.Row(spacing=18, expand=True, controls=[panel_izquierdo, panel_derecho]),
                ],
            ),
        )