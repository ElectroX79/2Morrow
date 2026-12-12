"""
Propósito:
    Pestaña "Los míos" del paciente: nota del día (que puede compartir con su familia), mensajes de su familia y de su
    unidad, y su gente: añadir familiares por correo, con relación, y decidir qué ve cada uno (previsión/avisos y notas).

Dependencias / Tablas:
    flet, theme_kairos, kairos_data: LogPatient "nota", "Family-Patient", "Mensaje", "Users", "Doc-Patient".

Contrato de Entrada/Salida:
    LosMiosPatient(app) -> build() -> ft.Control      app: GeneralManagerPatient (page, db, perfil, ir_a)
"""
from __future__ import annotations

from datetime import date

import flet as ft

import theme_kairos as K
from kairos_data import (actualizar_familiar, enviar_mensaje, familiares_del_paciente, guardar_evento, hace, leer_eventos,
                         mensajes, nombres, unidad_del_paciente, vincular_familiar)

RELACIONES = ["Pareja", "Hijo/a", "Madre/Padre", "Hermano/a", "Otro familiar", "Amistad", "Cuidador/a"]
APRENDE = {"compañ": "estar con los tuyos", "famil": "estar con los tuyos", "amig": "estar con los tuyos", "trabaj": "el trabajo",
           "dorm": "el sueño", "sueñ": "el sueño", "camin": "moverte", "pasea": "moverte", "calor": "el calor"}


class LosMiosPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.raiz = ft.Container(expand=True)
        self.msg_estado = ""
        self.nota = ft.TextField(label="¿Algo que quieras recordar de hoy?", hint_text="Ej.: ha venido mi hermana a comer", multiline=True,
                                 min_lines=2, max_lines=4, text_size=K.TXT, border_radius=12, bgcolor="white", expand=True)
        self.compartir = ft.Checkbox(label="Compartir esta nota con mi familia", value=True, active_color=K.NARANJA, label_style=ft.TextStyle(size=16))
        self.email = ft.TextField(label="Correo de tu familiar (con cuenta de Familiar)", text_size=16, border_radius=12, bgcolor="white",
                                  keyboard_type=ft.KeyboardType.EMAIL, expand=True)
        self.relacion = ft.Dropdown(label="¿Qué es para ti?", value="Pareja", width=200, options=[ft.dropdown.Option(r) for r in RELACIONES])
        self.respuesta = ft.TextField(label="Escribe un mensaje", text_size=16, border_radius=12, bgcolor="white", expand=True)
        self.destino = ft.Dropdown(label="Para", expand=True)

    # ---------- acciones ----------
    def _guardar_nota(self, _=None) -> None:
        t = (self.nota.value or "").strip()
        if not t:
            return
        tema = next((v for k, v in APRENDE.items() if k in t.lower()), None)
        ok = guardar_evento(self.db, self.uuid, "nota", {"fecha": date.today().isoformat(), "texto": t[:500], "compartir": bool(self.compartir.value),
                                                         **({"tema": tema} if tema else {})})
        self.msg_estado = ("Nota guardada." + (f" Kairos entiende: {tema}." if tema else "")) if ok else "No se ha podido guardar la nota."
        if ok:
            self.nota.value = ""
        self._pintar()

    def _anadir(self, _=None) -> None:
        ok, txt = vincular_familiar(self.db, self.uuid, self.email.value or "", self.relacion.value or "Otro familiar")
        self.msg_estado = txt
        if ok:
            self.email.value = ""
        self._pintar()

    def _cambiar(self, uuid_fam: str, campo: str, valor: bool) -> None:
        actualizar_familiar(self.db, self.uuid, uuid_fam, {campo: valor})

    def _quitar(self, uuid_fam: str) -> None:
        from datetime import datetime
        actualizar_familiar(self.db, self.uuid, uuid_fam, {"endtime": datetime.now().astimezone().isoformat()})
        self.msg_estado = "Ya no compartes nada con esa persona."
        self._pintar()

    def _enviar(self, _=None) -> None:
        if self.destino.value and enviar_mensaje(self.db, self.uuid, self.destino.value, self.respuesta.value or ""):
            self.respuesta.value = ""
            self.msg_estado = "Mensaje enviado."
        self._pintar()

    # ---------- UI ----------
    def _contenido(self) -> list[ft.Control]:
        hijos: list[ft.Control] = [K.titulo("Los míos")]
        if self.msg_estado:
            hijos.append(K.tarjeta(K.texto(self.msg_estado, 16, K.NARANJA_OSCURO, True), bg=K.NARANJA_CLARO, padding=14))

        # Nota del día
        notas = leer_eventos(self.db, self.uuid, "nota")
        hijos.append(K.tarjeta(K.seccion("Nota de hoy"), ft.Row([self.nota]), self.compartir,
                               ft.Row([K.boton_grande("Guardar nota", self._guardar_nota, seleccionado=True)]),
                               *[ft.Text(f"· {n['fecha'][8:10]}/{n['fecha'][5:7]}  {n.get('texto', '')}{'  (compartida)' if n.get('compartir') else ''}",
                                         size=15, color=K.TINTA) for n in reversed(notas[-3:])]))
        aprendido = self._aprendido(notas)
        if aprendido:
            hijos.append(K.tarjeta(K.seccion("Aprendido de tus notas"), K.texto(aprendido), bg=K.NARANJA_CLARO))

        # Mensajes
        fam = familiares_del_paciente(self.db, self.uuid)
        unidad = unidad_del_paciente(self.db, self.uuid)
        msgs = mensajes(self.db, self.uuid)
        quien = nombres(self.db, [m["de"] for m in msgs] + [m["para"] for m in msgs])
        lista = [ft.Container(padding=12, border_radius=12, bgcolor=K.NARANJA_CLARO if m["de"] != self.uuid else "#F1F5F9", content=ft.Column([
            ft.Text(("Tú, a " + quien.get(m["para"], {}).get("name", "")) if m["de"] == self.uuid else quien.get(m["de"], {}).get("name", "Alguien"),
                    size=13, color=K.GRIS, weight=ft.FontWeight.W_600),
            ft.Text(m["texto"], size=K.TXT, color=K.TINTA), ft.Text(hace(m.get("creado") or ""), size=12, color=K.GRIS)], spacing=2, tight=True))
            for m in msgs[-6:]]
        self.destino.options = [ft.dropdown.Option(f["UUID_FAM"], f"{f['name']} ({f['relacion']})") for f in fam] + \
                               [ft.dropdown.Option(u["UUID"], f"{u['name']} (unidad)") for u in unidad]
        if self.destino.value not in [o.key for o in self.destino.options]:
            self.destino.value = self.destino.options[0].key if self.destino.options else None
        hijos.append(K.tarjeta(K.seccion("Mensajes"), *(lista or [K.texto("Aún no hay mensajes.", 16, K.GRIS)]),
                               *([ft.Row([self.destino]), ft.Row([self.respuesta, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.NARANJA, on_click=self._enviar)])]
                                 if self.destino.options else []),
                               K.texto("Tu enfermera de referencia sigue siendo por teléfono; los mensajes no son para urgencias.", 13, K.GRIS)))

        # Mi gente
        filas_fam = []
        for f in fam:
            filas_fam.append(ft.Container(padding=12, border_radius=12, border=ft.Border.all(1, "#ECE9E4"), content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.PERSON_ROUNDED, color=K.NARANJA), ft.Text(f"{f['name']} · {f['relacion']}", size=K.TXT, weight=ft.FontWeight.BOLD, expand=True)]),
                ft.Switch(label="Ve mi previsión de mañana y mis avisos", value=bool(f.get("comparte_prevision")), active_color=K.NARANJA,
                          on_change=lambda e, u=f["UUID_FAM"]: self._cambiar(u, "comparte_prevision", e.control.value)),
                ft.Switch(label="Ve las notas que marco como compartidas", value=bool(f.get("comparte_notas")), active_color=K.NARANJA,
                          on_change=lambda e, u=f["UUID_FAM"]: self._cambiar(u, "comparte_notas", e.control.value)),
                ft.TextButton("Dejar de compartir con esta persona", on_click=lambda e, u=f["UUID_FAM"]: self._quitar(u))], spacing=4, tight=True)))
        hijos.append(K.tarjeta(K.seccion("Mi gente"), K.texto("Nunca ven tus síntomas ni tus gastos.", 15, K.GRIS), *filas_fam,
                               K.seccion("Añadir a alguien"), ft.Row([self.email]), ft.Row([self.relacion]),
                               ft.Row([K.boton_grande("Añadir", self._anadir)])))
        return hijos

    @staticmethod
    def _aprendido(notas: list[dict]) -> str:
        temas = [n.get("tema") for n in notas if n.get("tema")]
        if len(temas) < 3:
            return ""
        t = max(set(temas), key=temas.count)
        return f"Has escrito {temas.count(t)} veces sobre {t}. Kairos lo tendrá en cuenta para tus patrones."

    def _pintar(self) -> None:
        try:
            hijos = self._contenido()
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error en Los míos: {e}")
            hijos = [K.titulo("Los míos"), K.texto("No se ha podido cargar ahora mismo.", color=K.GRIS)]
        self.raiz.content = K.pantalla(*hijos)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self.msg_estado = ""
        self._pintar()
        return self.raiz
