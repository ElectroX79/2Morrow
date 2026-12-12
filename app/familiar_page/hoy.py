"""
Propósito:
    Vista del familiar: cómo estará mañana la persona con EM (solo lo que ella comparte), avisos (síntomas > 24 h o
    urgencia), cómo ayudar, sus notas compartidas, y enviarle un mensaje de ánimo. Nunca muestra síntomas ni gastos.

Dependencias / Tablas:
    flet, theme_kairos, kairos_data: "Family-Patient", LogPatient "prevision"/"aviso"/"nota" (la RLS solo deja leer
    estos tipos si el paciente los comparte), "Mensaje".

Contrato de Entrada/Salida:
    MananaFamiliar(app) -> build() -> ft.Control ; MensajesFamiliar(app) -> build() -> ft.Control
    app: GeneralManagerFamiliar (page, db, perfil)
"""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import enviar_mensaje, hace, leer_eventos, mensajes, nombres, pacientes_del_familiar, ultimo_evento

ANIMOS = ["¡Ánimo! Estoy aquí para lo que necesites.", "Mañana me encargo yo de la compra.", "¿Te apetece que te llame luego?"]


class MananaFamiliar:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.raiz = ft.Container(expand=True)
        self.estado = ""

    def _animo(self, para: str, texto: str) -> None:
        self.estado = "Mensaje enviado." if enviar_mensaje(self.db, self.uuid, para, texto) else "No se ha podido enviar."
        self._pintar()

    def _tarjeta_paciente(self, p: dict) -> list[ft.Control]:
        nombre = p["name"].split(" ")[0]
        uuid_p = p["UUID_Patient"]
        out: list[ft.Control] = []
        if not p.get("comparte_prevision"):
            return [K.tarjeta(K.texto(f"{nombre} ({p['relacion']})", K.TXT_GRANDE, bold=True), K.texto(f"{nombre} no comparte su previsión contigo ahora mismo.", color=K.GRIS))]
        aviso = ultimo_evento(self.db, uuid_p, "aviso")
        if aviso and aviso.get("fecha", "") >= (date.today() - timedelta(days=1)).isoformat():
            urg = aviso.get("tipo") == "urgencia"
            out.append(K.aviso(f"{nombre} te ha avisado", "Le hemos recomendado llamar al 112." if urg else
                               "Lleva más de 24 h con síntomas. Le hemos recomendado llamar hoy a su unidad de EM.", K.ROJO))
        prev = ultimo_evento(self.db, uuid_p, "prevision")
        if prev:
            color = K.RIESGO_COLOR.get(prev.get("riesgo") or "", K.GRIS)
            out.append(K.tarjeta(K.texto(f"Así estará {nombre} mañana", 16, K.NARANJA_OSCURO, True),
                                 ft.Row([ft.Container(width=16, height=16, border_radius=8, bgcolor=color), K.titulo(prev.get("titulo", ""), 24)]),
                                 K.seccion("Cómo puedes ayudar"),
                                 *[ft.Row([ft.Icon(ft.Icons.FAVORITE_ROUNDED, color=K.NARANJA, size=20), ft.Text(t, size=K.TXT, color=K.TINTA, expand=True)])
                                   for t in prev.get("ayuda", [])],
                                 ft.Text(f"Actualizado {hace(prev.get('_dt', ''))}", size=13, color=K.GRIS), bg=K.NARANJA_CLARO))
        else:
            out.append(K.vacio(f"{nombre} aún no ha registrado ningún día."))
        notas = [n for n in leer_eventos(self.db, uuid_p, "nota") if n.get("compartir")]
        if notas and p.get("comparte_notas"):
            out.append(K.tarjeta(K.seccion(f"Notas que {nombre} comparte"),
                                 *[ft.Text(f"· {n['fecha'][8:10]}/{n['fecha'][5:7]}  {n.get('texto', '')}", size=16, color=K.TINTA) for n in reversed(notas[-3:])]))
        out.append(K.tarjeta(K.seccion(f"Enviar ánimo a {nombre}"),
                             ft.Row([K.chip(t, False, lambda e, t=t: self._animo(uuid_p, t), 15) for t in ANIMOS], wrap=True, spacing=8, run_spacing=8)))
        return out

    def _pintar(self) -> None:
        hijos: list[ft.Control] = [K.texto(f"Hola, {(self.app.perfil.get('name') or '').split(' ')[0]}", K.TXT_TITULO, bold=True)]
        if self.estado:
            hijos.append(K.tarjeta(K.texto(self.estado, 16, K.NARANJA_OSCURO, True), bg=K.NARANJA_CLARO, padding=14))
        pacs = pacientes_del_familiar(self.db, self.uuid)
        if not pacs:
            hijos.append(K.tarjeta(K.texto("Aún nadie comparte su estado contigo."),
                                   K.texto(f"Pídele a la persona con EM que te añada desde «Los míos» con tu correo: {self.app.perfil.get('email', '')}", 16, K.GRIS)))
        for p in pacs:
            hijos += self._tarjeta_paciente(p)
        hijos.append(K.texto("Solo ves lo que la persona decide compartir: nunca sus síntomas ni sus gastos.", 14, K.GRIS))
        self.raiz.content = K.pantalla(*hijos)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self.estado = ""
        self._pintar()
        return self.raiz


class MensajesFamiliar:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.raiz = ft.Container(expand=True)
        self.texto = ft.TextField(label="Escribe un mensaje", text_size=16, border_radius=12, bgcolor="white", expand=True, on_submit=self._enviar)
        self.para = ft.Dropdown(label="Para", expand=True)

    def _enviar(self, _=None) -> None:
        if self.para.value and enviar_mensaje(self.db, self.uuid, self.para.value, self.texto.value or ""):
            self.texto.value = ""
        self._pintar()

    def _pintar(self) -> None:
        pacs = pacientes_del_familiar(self.db, self.uuid)
        self.para.options = [ft.dropdown.Option(p["UUID_Patient"], p["name"]) for p in pacs]
        if self.para.value is None and pacs:
            self.para.value = pacs[0]["UUID_Patient"]
        msgs = mensajes(self.db, self.uuid)
        quien = nombres(self.db, [m["de"] for m in msgs] + [m["para"] for m in msgs])
        lista = [ft.Container(padding=12, border_radius=12, bgcolor="#F1F5F9" if m["de"] == self.uuid else K.NARANJA_CLARO, content=ft.Column([
            ft.Text(("Tú, a " + quien.get(m["para"], {}).get("name", "")) if m["de"] == self.uuid else quien.get(m["de"], {}).get("name", ""), size=13, color=K.GRIS),
            ft.Text(m["texto"], size=K.TXT), ft.Text(hace(m.get("creado") or ""), size=12, color=K.GRIS)], spacing=2, tight=True)) for m in msgs[-10:]]
        self.raiz.content = K.pantalla(K.titulo("Mensajes"), *(lista or [K.vacio("Aún no hay mensajes.")]),
                                       *([ft.Row([self.para]), ft.Row([self.texto, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.NARANJA, on_click=self._enviar)])] if pacs else []))
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self._pintar()
        return self.raiz
