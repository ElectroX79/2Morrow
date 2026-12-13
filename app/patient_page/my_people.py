"""My people tab: shared notes, messages and family management."""
from __future__ import annotations

from datetime import date

import flet as ft

import theme_kairos as K
from kairos_data import (link_family_member, messages, names, patient_family, patient_unit, read_events, save_event,
                         send_message, time_ago, update_family_member)

RELATIONSHIPS = ["Parella", "Fill/a", "Mare/Pare", "Germà/na", "Un altre familiar", "Amistat", "Cuidador/a"]
LEARNS = {"company": "estar amb els teus", "famíl": "estar amb els teus", "famil": "estar amb els teus",
          "amic": "estar amb els teus", "amig": "estar amb els teus", "feina": "la feina", "treball": "la feina",
          "dorm": "el son", "camin": "moure't", "passej": "moure't", "calor": "la calor"}


class MyPeoplePatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.root = ft.Container(expand=True)
        self.screen = K.screen()
        self.root.content = self.screen
        self.scroll = self.screen.content
        self.message_status = ""
        self.note = ft.TextField(label="Alguna cosa que vulguis recordar d'avui?", hint_text="Ex.: ha vingut la meva germana a dinar", multiline=True,
                                 min_lines=2, max_lines=4, text_size=K.TEXT_SIZE, border_radius=12, bgcolor="white", expand=True)
        self.share = ft.Checkbox(label="Comparteix aquesta nota amb la meva família", value=True, active_color=K.ORANGE, label_style=ft.TextStyle(size=16))
        self.email = ft.TextField(label="Correu del teu familiar (amb compte de Familiar)", text_size=16, border_radius=12, bgcolor="white",
                                  keyboard_type=ft.KeyboardType.EMAIL, expand=True)
        self.relationship = ft.Dropdown(label="Què és per a tu?", value="Parella", width=200, options=[ft.dropdown.Option(r) for r in RELATIONSHIPS])
        self.reply = ft.TextField(label="Escriu un missatge", text_size=16, border_radius=12, bgcolor="white", expand=True)
        self.recipient = ft.Dropdown(label="Per a", expand=True)

    # ---------- actions ----------
    def _save_note(self, _=None) -> None:
        t = (self.note.value or "").strip()
        if not t:
            return
        theme = next((v for k, v in LEARNS.items() if k in t.lower()), None)
        ok = save_event(self.db, self.uuid, "nota", {"fecha": date.today().isoformat(), "texto": t[:500], "compartir": bool(self.share.value),
                                                     **({"tema": theme} if theme else {})})
        self.message_status = ("Nota desada." + (f" Kairos entén: {theme}." if theme else "")) if ok else "No s'ha pogut desar la nota."
        if ok:
            self.note.value = ""
        self._render()

    def _add(self, _=None) -> None:
        ok, txt = link_family_member(self.db, self.uuid, self.email.value or "", self.relationship.value or "Un altre familiar")
        self.message_status = txt
        if ok:
            self.email.value = ""
        self._render()

    def _change(self, family_uuid: str, field: str, value: bool) -> None:
        update_family_member(self.db, self.uuid, family_uuid, {field: value})

    def _remove(self, family_uuid: str) -> None:
        from datetime import datetime
        update_family_member(self.db, self.uuid, family_uuid, {"endtime": datetime.now().astimezone().isoformat()})
        self.message_status = "Ja no comparteixes res amb aquesta persona."
        self._render()

    def _send(self, _=None) -> None:
        if self.recipient.value and send_message(self.db, self.uuid, self.recipient.value, self.reply.value or ""):
            self.reply.value = ""
            self.message_status = "Missatge enviat."
        self._render()

    # ---------- UI ----------
    def _content(self) -> list[ft.Control]:
        children: list[ft.Control] = [K.title("Els meus")]
        if self.message_status:
            children.append(K.card(K.text(self.message_status, 16, K.ORANGE_DARK, True), bg=K.ORANGE_LIGHT, padding=14))

        # Note of the day
        notes = read_events(self.db, self.uuid, "nota")
        children.append(K.card(K.section("Nota d'avui"), ft.Row([self.note]), self.share,
                               ft.Row([K.big_button("Desa la nota", self._save_note, True)]),
                               *[ft.Text(f"· {n['fecha'][8:10]}/{n['fecha'][5:7]}  {n.get('texto', '')}{'  (compartida)' if n.get('compartir') else ''}",
                                         size=15, color=K.INK) for n in reversed(notes[-3:])]))
        learned = self._learned(notes)
        if learned:
            children.append(K.card(K.section("Après de les teves notes"), K.text(learned), bg=K.ORANGE_LIGHT))

        # Messages
        family = patient_family(self.db, self.uuid)
        unit = patient_unit(self.db, self.uuid)
        chat = messages(self.db, self.uuid)
        who = names(self.db, [m["de"] for m in chat] + [m["para"] for m in chat])
        items = [ft.Container(padding=12, border_radius=12, bgcolor=K.ORANGE_LIGHT if m["de"] != self.uuid else "#F1F5F9", content=ft.Column([
            ft.Text(("Tu, a " + who.get(m["para"], {}).get("name", "")) if m["de"] == self.uuid else who.get(m["de"], {}).get("name", "Algú"),
                    size=13, color=K.GRAY, weight=ft.FontWeight.W_600),
            ft.Text(m["texto"], size=K.TEXT_SIZE, color=K.INK), ft.Text(time_ago(m.get("creado") or ""), size=12, color=K.GRAY)], spacing=2, tight=True))
            for m in chat[-6:]]
        self.recipient.options = [ft.dropdown.Option(f["UUID_FAM"], f"{f['name']} ({f['relacion']})") for f in family] + \
                                 [ft.dropdown.Option(u["UUID"], f"{u['name']} (unitat)") for u in unit]
        if self.recipient.value not in [o.key for o in self.recipient.options]:
            self.recipient.value = self.recipient.options[0].key if self.recipient.options else None
        children.append(K.card(K.section("Missatges"), *(items or [K.text("Encara no hi ha missatges.", 16, K.GRAY)]),
                               *([ft.Row([self.recipient]), ft.Row([self.reply, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.ORANGE, on_click=self._send)])]
                                 if self.recipient.options else []),
                               K.text("La teva infermera de referència continua sent per telèfon; els missatges no són per a urgències.", 13, K.GRAY)))

        # My people
        family_rows = []
        for f in family:
            family_rows.append(ft.Container(padding=12, border_radius=12, border=ft.Border.all(1, "#ECE9E4"), content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.PERSON_ROUNDED, color=K.ORANGE), ft.Text(f"{f['name']} · {f['relacion']}", size=K.TEXT_SIZE, weight=ft.FontWeight.BOLD, expand=True)]),
                ft.Switch(label="Ve la meva previsió de demà i els meus avisos", value=bool(f.get("comparte_prevision")), active_color=K.ORANGE,
                          on_change=lambda e, u=f["UUID_FAM"]: self._change(u, "comparte_prevision", e.control.value)),
                ft.Switch(label="Ve les notes que marco com a compartides", value=bool(f.get("comparte_notas")), active_color=K.ORANGE,
                          on_change=lambda e, u=f["UUID_FAM"]: self._change(u, "comparte_notas", e.control.value)),
                ft.TextButton("Deixa de compartir amb aquesta persona", on_click=lambda e, u=f["UUID_FAM"]: self._remove(u))], spacing=4, tight=True)))
        children.append(K.card(K.section("La meva gent"), K.text("Mai no veuen els teus símptomes ni les teves despeses.", 15, K.GRAY), *family_rows,
                               K.section("Afegeix algú"), ft.Row([self.email]), ft.Row([self.relationship]),
                               ft.Row([K.big_button("Afegeix", self._add)])))
        return children

    @staticmethod
    def _learned(notes: list[dict]) -> str:
        themes = [n.get("tema") for n in notes if n.get("tema")]
        if len(themes) < 3:
            return ""
        t = max(set(themes), key=themes.count)
        return f"Has escrit {themes.count(t)} vegades sobre {t}. Kairos ho tindrà en compte per als teus patrons."

    def _render(self) -> None:
        try:
            children = self._content()
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Error in My People: {e}")
            children = [K.title("Els meus"), K.text("No s'ha pogut carregar ara mateix.", color=K.GRAY)]
        self.scroll.controls = children
        K.refresh(self.scroll)

    def build(self) -> ft.Control:
        self.message_status = ""
        self._render()
        return self.root
