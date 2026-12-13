"""Doctor's Clinical record tab: patient data, clinical record, episodes and messages."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import doctor_patients, patient_profile, read_clinical_record, read_events, read_records, save_clinical_record, send_message
from kairos_service import SYMPTOMS, SYMPTOM_LABELS

# Persisted values: keep them as stored in the record, only the visible label changes.
MS_TYPES = ["Remitente-recurrente", "Secundaria progresiva", "Primaria progresiva", "Síndrome clínico aislado"]
MS_TYPE_LABELS = {"Remitente-recurrente": "Remitent-recurrent", "Secundaria progresiva": "Secundària progressiva",
                  "Primaria progresiva": "Primària progressiva", "Síndrome clínico aislado": "Síndrome clínic aïllat"}
COMORBIDITIES = ["Depresión", "Ansiedad", "Hipertensión", "Diabetes", "Colesterol alto", "Enfermedad del corazón", "Epilepsia",
                 "Enfermedad pulmonar", "Tiroides", "Migraña", "Dolor crónico", "Apnea del sueño"]
COMORBIDITY_LABELS = {"Depresión": "Depressió", "Ansiedad": "Ansietat", "Hipertensión": "Hipertensió", "Diabetes": "Diabetis",
                      "Colesterol alto": "Colesterol alt", "Enfermedad del corazón": "Malaltia del cor", "Epilepsia": "Epilèpsia",
                      "Enfermedad pulmonar": "Malaltia pulmonar", "Tiroides": "Tiroide", "Migraña": "Migranya",
                      "Dolor crónico": "Dolor crònic", "Apnea del sueño": "Apnea del son"}
EDSS = [f"{x / 2:.1f}" for x in range(0, 21)]
EPISODE_OPTIONS = [("Brot", "brote"), ("Pseudobrot", "pseudobrote"), ("Descartat", "descartado")]
EPISODE_LABELS = {value: label for label, value in EPISODE_OPTIONS}


class ClinicalRecordDoctor:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.doctor_uuid: str = app.profile.get("UUID", "")
        self.patient: str | None = None
        self.root = ft.Container(expand=True)
        self.status = ""
        self.record: dict = {}

    def select(self, patient_uuid: str) -> None:
        self.patient = patient_uuid
        self.record = {}

    # ---------- actions ----------
    def _change_patient(self, e) -> None:
        self.select(e.control.value)
        self._render()

    def _set_field(self, k: str, v) -> None:
        self.record[k] = v

    def _sync(self) -> None:
        """Keep in memory what was typed in the fields before re-rendering (so it is not lost)."""
        for k, field in (("tratamiento", "field_treatment"), ("anio_dx", "field_dx"), ("notas", "field_notes")):
            if hasattr(self, field):
                self.record[k] = getattr(self, field).value or ""

    def _toggle_comorbidity(self, c: str) -> None:
        self._sync()
        selected = set(self.record.get("comorbilidades") or []) ^ {c}
        self.record["comorbilidades"] = [x for x in COMORBIDITIES if x in selected]
        self._render(reload=False)

    def _save(self, _=None) -> None:
        record = dict(self.record)
        barthel, hads = self.field_barthel.value, self.field_hads.value
        try:
            if barthel or hads:
                record.setdefault("escalas", []).append({"fecha": date.today().isoformat(), **({"barthel": int(barthel)} if barthel else {}), **({"hads_d": int(hads)} if hads else {})})
        except ValueError:
            self.status = "Barthel i HADS han de ser números."
            self._render(reload=False)
            return
        record["notas"] = self.field_notes.value or ""
        record["tratamiento"] = self.field_treatment.value or ""
        record["anio_dx"] = self.field_dx.value or ""
        ok = save_clinical_record(self.db, self.patient or "", record, self.doctor_uuid)
        self.status = "Fitxa desada." if ok else "No s'ha pogut desar la fitxa (vincle actiu?)."
        self._render()

    def _episode(self, episode_date: str, state: str) -> None:
        self._sync()
        episodes = [e for e in (self.record.get("episodios") or []) if e.get("fecha") != episode_date]
        episodes.append({"fecha": episode_date, "estado": state, "confirmado": datetime.now().astimezone().isoformat()})
        self.record["episodios"] = sorted(episodes, key=lambda e: e["fecha"])
        ok = save_clinical_record(self.db, self.patient or "", self.record, self.doctor_uuid)
        self.status = f"Episodi del {episode_date} marcat com a {EPISODE_LABELS.get(state, state)}." if ok else "No s'ha pogut desar."
        self._render()

    def _send_message(self, _=None) -> None:
        ok = send_message(self.db, self.doctor_uuid, self.patient or "", self.field_message.value or "")
        self.status = "Missatge enviat al pacient." if ok else "Escriu un missatge."
        self._render(reload=False)

    # ---------- UI ----------
    def _content(self, reload: bool) -> list[ft.Control]:
        patients = doctor_patients(self.db, self.doctor_uuid)
        if not patients:
            return [K.title("Fitxa", 24), K.empty("Encara no tens pacients.")]
        if self.patient not in [p["UUID"] for p in patients]:
            self.select(patients[0]["UUID"])
        if reload or not self.record:
            self.record = read_clinical_record(self.db, self.patient or "")
        record = self.record
        name = next(p["name"] for p in patients if p["UUID"] == self.patient)
        profile = patient_profile(self.db, self.patient or "") or {}
        age = date.today().year - int(profile["anio_nacimiento"]) if profile.get("anio_nacimiento") else None

        header = ft.Row([K.title(f"Fitxa · {name}", 24),
                         ft.Dropdown(label="Pacient", width=240, value=self.patient, options=[ft.dropdown.Option(p["UUID"], p["name"]) for p in patients],
                                     on_select=self._change_patient),
                         ft.Button("Informe de visita", icon=ft.Icons.DESCRIPTION_ROUNDED, bgcolor=K.ORANGE, color="white",
                                   on_click=lambda e: self.app.open_report(self.patient))], wrap=True, spacing=12)
        header = ft.Container(header, padding=ft.Padding.only(top=8))
        row = lambda a, b: ft.Row([ft.Text(a, size=13, color=K.GRAY, width=150), ft.Text(str(b) if b not in (None, "", []) else "—", size=15, expand=True)])  # noqa: E731
        patient_data = K.card(K.section("El que explica el pacient"), row("Província", profile.get("provincia")), row("Sexe", profile.get("sexo")),
                              row("Edat", f"{age} anys" if age else None), row("Activitats", ", ".join(profile.get("actividades") or [])),
                              row("Avís diari", profile.get("hora_aviso")))

        self.field_dx = ft.TextField(label="Any del diagnòstic", value=str(record.get("anio_dx") or ""), width=170, text_size=15)
        self.field_treatment = ft.TextField(label="Tractament modificador", value=record.get("tratamiento") or "", width=300, text_size=15)
        self.field_notes = ft.TextField(label="Notes de la unitat", value=record.get("notas") or "", multiline=True, min_lines=2, text_size=15)
        scales = (record.get("escalas") or [{}])[-1]
        self.field_barthel = ft.TextField(label=f"Barthel 0-100 (últim: {scales.get('barthel', '—')})", width=230, text_size=15, keyboard_type=ft.KeyboardType.NUMBER)
        self.field_hads = ft.TextField(label=f"HADS-D 0-21 (últim: {scales.get('hads_d', '—')})", width=230, text_size=15, keyboard_type=ft.KeyboardType.NUMBER)
        comorbidities = record.get("comorbilidades") or []
        clinical = K.card(
            K.section("Fitxa clínica (l'edita la unitat; el pacient la veu al seu perfil)"),
            ft.Row([ft.Dropdown(label="Tipus d'EM", width=260, value=record.get("tipo_em"), options=[ft.dropdown.Option(t, MS_TYPE_LABELS[t]) for t in MS_TYPES],
                                on_select=lambda e: self._set_field("tipo_em", e.control.value)),
                    self.field_dx,
                    ft.Dropdown(label="EDSS", width=120, value=f"{float(record['edss']):.1f}" if record.get("edss") not in (None, "") else None,
                                options=[ft.dropdown.Option(x) for x in EDSS], on_select=lambda e: self._set_field("edss", float(e.control.value)))], wrap=True, spacing=10),
            self.field_treatment,
            ft.Text(f"Comorbiditats ({len(comorbidities)}) · cadascuna suma ≈ +0,18 d'EDSS (Zhang 2018); la depressió és el factor més lligat a la fatiga (Berrigan 2016)",
                    size=13, color=K.GRAY),
            ft.Row([K.chip(COMORBIDITY_LABELS[c], c in comorbidities, lambda e, c=c: self._toggle_comorbidity(c), 14) for c in COMORBIDITIES], wrap=True, spacing=6, run_spacing=6),
            ft.Row([self.field_barthel, self.field_hads], wrap=True, spacing=10), self.field_notes,
            ft.Row([ft.Button("Desa la fitxa", icon=ft.Icons.SAVE_ROUNDED, bgcolor=K.ORANGE, color="white", on_click=self._save)]))

        # Episodes: symptom alerts > 24 h / urgency for the unit to confirm
        alerts = read_events(self.db, self.patient or "", "aviso")
        records = read_records(self.db, self.patient or "")
        candidates = {a["fecha"]: a.get("tipo", "sintomas_24h") for a in alerts}
        candidates.update({r["fecha"]: "sintomas_24h" for r in records if int(r.get("sintomas_persisten_24h") or 0)})
        states = {e["fecha"]: e["estado"] for e in (record.get("episodios") or [])}
        lines = []
        for episode_date in sorted(candidates, reverse=True)[:6]:
            state = states.get(episode_date)
            buttons = [ft.TextButton(label, on_click=lambda e, d=episode_date, v=value: self._episode(d, v),
                                     style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=8, vertical=0)))
                       for label, value in EPISODE_OPTIONS]
            lines.append(ft.Row([ft.Text(f"{episode_date}", size=15, width=95), ft.Text("Urgència" if candidates[episode_date] == "urgencia" else "> 24 h", size=14, width=70),
                                 ft.Text(EPISODE_LABELS.get(state, "Pendent") if state else "Pendent", size=14, weight=ft.FontWeight.BOLD, color=K.INK if state else K.RED, width=90),
                                 *buttons], spacing=4))
        episodes = K.card(K.section("Episodis per confirmar (símptomes > 24 h: l'app avisa, la unitat decideix)"),
                          *(lines or [K.text("Sense avisos de símptomes > 24 h.", 15, K.GRAY)]))

        last7 = [r for r in records if r["fecha"] >= (date.today() - timedelta(days=7)).isoformat()]
        symptoms = sorted({SYMPTOM_LABELS[s] for r in last7 for s in SYMPTOMS if int(r.get(s) or 0)})
        self.field_message = ft.TextField(label=f"Missatge per a {name.split(' ')[0]}", text_size=15, expand=True, on_submit=self._send_message)
        other = K.card(K.section("Últims 7 dies"), K.text(", ".join(symptoms) if symptoms else "Sense símptomes registrats.", 15),
                       K.section("Missatge al pacient (extra: el contacte habitual és la infermera per telèfon)"),
                       ft.Row([self.field_message, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.ORANGE, on_click=self._send_message)]))
        children: list[ft.Control] = [header]
        if self.status:
            children.append(K.card(K.text(self.status, 16, K.ORANGE_DARK, True), bg=K.ORANGE_LIGHT, padding=12))
        children += [ft.Row([ft.Container(patient_data, expand=1), ft.Container(episodes, expand=1)], vertical_alignment=ft.CrossAxisAlignment.START),
                     clinical, other]
        return children

    def _render(self, reload: bool = True) -> None:
        try:
            children = self._content(reload)
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Clinical record error: {e}")
            children = [K.title("Fitxa", 24), K.text(f"No s'ha pogut carregar: {e}", color=K.RED)]
        self.root.content = K.screen(*children, spacing=12)
        K.refresh(self.root)

    def build(self) -> ft.Control:
        self.status = ""
        self._render()
        return self.root
