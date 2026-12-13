"""
Propósito: Perfil del paciente (desde el icono de la cabecera): sus datos, su EM según la unidad (solo lectura),
    su unidad de EM y cargar un historial de ejemplo para probar la app.
Dependencias / Tablas: flet, theme_kairos, kairos_data (LogPatient "perfil", "Ficha", "Doc-Patient", "Users").
Contrato de Entrada/Salida: PerfilPatient(app) -> build() -> ft.Control     app: GeneralManagerPatient
"""
from __future__ import annotations

import flet as ft

import theme_kairos as K
from kairos_data import cargar_ejemplo, leer_ficha, leer_registros, perfil_paciente, unidad_del_paciente, vincular_medico


class PerfilPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.estado = ""
        self.email_medico = ft.TextField(
            label="Correo del profesional de tu unidad de EM",
            hint_text="nombre@hospital.cat",
            text_size=K.TXT,
            border_radius=12,
            bgcolor="white",
            width=380,
            keyboard_type=ft.KeyboardType.EMAIL,
            on_submit=self._anadir_medico,
        )

    def _ejemplo(self) -> None:
        n = cargar_ejemplo(self.db, self.uuid)
        self.estado = f"Cargados {n} días de ejemplo." if n else "Ya tenías esos días o no se ha podido cargar."
        self.app.mostrar_perfil()

    def _anadir_medico(self, _=None) -> None:
        ok, txt = vincular_medico(self.db, self.uuid, self.email_medico.value or "")
        self.estado = txt
        if ok:
            self.email_medico.value = ""
        self.app.mostrar_perfil()

    def build(self) -> ft.Control:
        p = perfil_paciente(self.db, self.uuid) or {}
        ficha = leer_ficha(self.db, self.uuid)
        unidad = unidad_del_paciente(self.db, self.uuid)
        n = len(leer_registros(self.db, self.uuid))
        fila = lambda a, b: ft.Row([ft.Text(a, size=16, color=K.GRIS, width=190), ft.Text(str(b) if b not in (None, "", []) else "—", size=K.TXT, color=K.TINTA, expand=True)])  # noqa: E731
        hijos: list[ft.Control] = [ft.Row([K.titulo("Perfil"), ft.TextButton("Volver", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=lambda e: self.app.cerrar_perfil())],
                                          alignment=ft.MainAxisAlignment.SPACE_BETWEEN)]
        if self.estado:
            hijos.append(K.tarjeta(K.texto(self.estado, 16, K.NARANJA_OSCURO, True), bg=K.NARANJA_CLARO, padding=14))
        hijos += [
            K.tarjeta(K.seccion("Tus datos"), fila("Nombre", self.app.perfil.get("name")), fila("Correo", self.app.perfil.get("email")),
                      fila("Provincia", p.get("provincia")), fila("Sexo", p.get("sexo")), fila("Año de nacimiento", p.get("anio_nacimiento")),
                      fila("Actividades", ", ".join(p.get("actividades") or [])), fila("Aviso diario", p.get("hora_aviso")),
                      ft.Row([K.boton_grande("Cambiar mis datos", lambda e: self.app.editar_perfil())])),
            K.tarjeta(K.seccion("Mi EM (lo pone tu unidad a partir de tu historia clínica)"),
                      fila("Tipo", ficha.get("tipo_em")), fila("Año del diagnóstico", ficha.get("anio_dx")), fila("Tratamiento", ficha.get("tratamiento")),
                      fila("EDSS", ficha.get("edss")), fila("Otras condiciones", ", ".join(ficha.get("comorbilidades") or []))),
            K.tarjeta(K.seccion("Mi unidad de EM"),
                      *([fila("Profesional", u["name"]) for u in unidad] or [K.texto("Aún no estás vinculado a ninguna unidad.", 16, K.GRIS)]),
                      K.texto("Añade aquí el correo de tu profesional de la unidad de EM; te verá en su semáforo.", 14, K.GRIS),
                      self.email_medico,
                      ft.Row([K.boton_grande("Añadir a mi unidad", self._anadir_medico, seleccionado=True)]),
                      K.texto("Enfermera de referencia: 932 483 000", bold=True)),
            K.tarjeta(K.seccion("Probar Kairos"), K.texto(f"Tienes {n} días registrados."),
                      K.texto("Puedes cargar 90 días de ejemplo para ver patrones y previsiones desde hoy.", 15, K.GRIS),
                      ft.Row([K.boton_grande("Cargar 90 días de ejemplo", lambda e: self._ejemplo())])),
        ]
        self.estado = ""
        return K.pantalla(*hijos)
