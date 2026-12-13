"""Family views: tomorrow's forecast, alerts, notes and messages."""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import family_patients, last_event, messages, names, read_events, send_message, time_ago

ENCOURAGEMENTS = ["Ànims! Sóc aquí per al que necessitis.", "Demà m'encarrego jo de la compra.", "Vols que et truqui després?"]


class FamilyMorning:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.root = ft.Container(expand=True)
        self.status = ""

    def _send_encouragement(self, recipient: str, text: str) -> None:
        self.status = "Missatge enviat." if send_message(self.db, self.uuid, recipient, text) else "No s'ha pogut enviar."
        self._render()

    def _patient_card(self, patient: dict) -> list[ft.Control]:
        name = patient["name"].split(" ")[0]
        patient_uuid = patient["UUID_Patient"]
        out: list[ft.Control] = []
        if not patient.get("comparte_prevision"):
            return [K.card(K.text(f"{name} ({patient['relacion']})", K.TEXT_LARGE, bold=True), K.text(f"{name} no comparteix la seva previsió amb tu ara mateix.", color=K.GRAY))]
        alert = last_event(self.db, patient_uuid, "aviso")
        if alert and alert.get("fecha", "") >= (date.today() - timedelta(days=1)).isoformat():
            urgent = alert.get("tipo") == "urgencia"
            out.append(K.notice(f"{name} t'ha avisat", "Li hem recomanat trucar al 112." if urgent else
                                "Fa més de 24 h que té símptomes. Li hem recomanat trucar avui a la seva unitat d'EM.", K.RED))
        prediction = last_event(self.db, patient_uuid, "prevision")
        if prediction:
            color = K.RISK_COLOR.get(prediction.get("riesgo") or "", K.GRAY)
            out.append(K.card(K.text(f"Així estarà {name} demà", 16, K.ORANGE_DARK, True),
                              ft.Row([ft.Container(width=16, height=16, border_radius=8, bgcolor=color), K.title(prediction.get("titulo", ""), 24)]),
                              K.section("Com pots ajudar"),
                              *[ft.Row([ft.Icon(ft.Icons.FAVORITE_ROUNDED, color=K.ORANGE, size=20), ft.Text(t, size=K.TEXT_SIZE, color=K.INK, expand=True)])
                                for t in prediction.get("ayuda", [])],
                              ft.Text(f"Actualitzat {time_ago(prediction.get('_dt', ''))}", size=13, color=K.GRAY), bg=K.ORANGE_LIGHT))
        else:
            out.append(K.empty(f"{name} encara no ha registrat cap dia."))
        notes = [n for n in read_events(self.db, patient_uuid, "nota") if n.get("compartir")]
        if notes and patient.get("comparte_notas"):
            out.append(K.card(K.section(f"Notes que {name} comparteix"),
                              *[ft.Text(f"· {n['fecha'][8:10]}/{n['fecha'][5:7]}  {n.get('texto', '')}", size=16, color=K.INK) for n in reversed(notes[-3:])]))
        out.append(K.card(K.section(f"Envia ànims a {name}"),
                          ft.Row([K.chip(t, False, lambda e, t=t: self._send_encouragement(patient_uuid, t), 15) for t in ENCOURAGEMENTS], wrap=True, spacing=8, run_spacing=8)))
        return out

    def _render(self) -> None:
        children: list[ft.Control] = [K.text(f"Hola, {(self.app.profile.get('name') or '').split(' ')[0]}", K.TEXT_TITLE, bold=True)]
        if self.status:
            children.append(K.card(K.text(self.status, 16, K.ORANGE_DARK, True), bg=K.ORANGE_LIGHT, padding=14))
        patients = family_patients(self.db, self.uuid)
        if not patients:
            children.append(K.card(K.text("Encara ningú no comparteix el seu estat amb tu."),
                                   K.text(f"Demana a la persona amb EM que t'afegeixi des de «Els meus» amb el teu correu: {self.app.profile.get('email', '')}", 16, K.GRAY)))
        for patient in patients:
            children += self._patient_card(patient)
        children.append(K.text("Només veus el que la persona decideix compartir: mai els seus símptomes ni les seves despeses.", 14, K.GRAY))
        self.root.content = K.screen(*children)
        K.refresh(self.root)

    def build(self) -> ft.Control:
        self.status = ""
        self._render()
        return self.root


class FamilyMessages:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.root = ft.Container(expand=True)
        self.text_field = ft.TextField(label="Escriu un missatge", text_size=16, border_radius=12, bgcolor="white", expand=True, on_submit=self._send)
        self.recipient = ft.Dropdown(label="Per a", expand=True)

    def _send(self, _=None) -> None:
        if self.recipient.value and send_message(self.db, self.uuid, self.recipient.value, self.text_field.value or ""):
            self.text_field.value = ""
        self._render()

    def _render(self) -> None:
        patients = family_patients(self.db, self.uuid)
        self.recipient.options = [ft.dropdown.Option(patient["UUID_Patient"], patient["name"]) for patient in patients]
        if self.recipient.value is None and patients:
            self.recipient.value = patients[0]["UUID_Patient"]
        chat = messages(self.db, self.uuid)
        who = names(self.db, [m["de"] for m in chat] + [m["para"] for m in chat])
        items = [ft.Container(padding=12, border_radius=12, bgcolor="#F1F5F9" if m["de"] == self.uuid else K.ORANGE_LIGHT, content=ft.Column([
            ft.Text(("Tu, a " + who.get(m["para"], {}).get("name", "")) if m["de"] == self.uuid else who.get(m["de"], {}).get("name", ""), size=13, color=K.GRAY),
            ft.Text(m["texto"], size=K.TEXT_SIZE), ft.Text(time_ago(m.get("creado") or ""), size=12, color=K.GRAY)], spacing=2, tight=True)) for m in chat[-10:]]
        self.root.content = K.screen(K.title("Missatges"), *(items or [K.empty("Encara no hi ha missatges.")]),
                                     *([ft.Row([self.recipient]), ft.Row([self.text_field, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.ORANGE, on_click=self._send)])] if patients else []))
        K.refresh(self.root)

    def build(self) -> ft.Control:
        self._render()
        return self.root
