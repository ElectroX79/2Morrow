"""Patient profile: data, MS details and sample-history loading."""
from __future__ import annotations

import flet as ft

import theme_kairos as K
from kairos_data import link_doctor, load_sample, patient_profile, patient_unit, read_clinical_record, read_records


class ProfilePatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.status = ""
        self.doctor_email = ft.TextField(
            label="Correu del professional de la teva unitat d'EM",
            hint_text="nom@hospital.cat",
            text_size=K.TEXT_SIZE,
            border_radius=12,
            bgcolor="white",
            width=380,
            keyboard_type=ft.KeyboardType.EMAIL,
            on_submit=self._add_doctor,
        )

    def _sample(self) -> None:
        n = load_sample(self.db, self.uuid)
        self.status = f"Carregats {n} dies d'exemple." if n else "Ja tenies aquests dies o no s'ha pogut carregar."
        self.app.show_profile()

    def _add_doctor(self, _=None) -> None:
        ok, txt = link_doctor(self.db, self.uuid, self.doctor_email.value or "")
        self.status = txt
        if ok:
            self.doctor_email.value = ""
        self.app.show_profile()

    def build(self) -> ft.Control:
        p = patient_profile(self.db, self.uuid) or {}
        record = read_clinical_record(self.db, self.uuid)
        unit = patient_unit(self.db, self.uuid)
        n = len(read_records(self.db, self.uuid))
        row = lambda a, b: ft.Row([ft.Text(a, size=16, color=K.GRAY, width=190), ft.Text(str(b) if b not in (None, "", []) else "—", size=K.TEXT_SIZE, color=K.INK, expand=True)])  # noqa: E731
        children: list[ft.Control] = [ft.Row([K.title("Perfil"), ft.TextButton("Torna", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=lambda e: self.app.close_profile())],
                                             alignment=ft.MainAxisAlignment.SPACE_BETWEEN)]
        if self.status:
            children.append(K.card(K.text(self.status, 16, K.ORANGE_DARK, True), bg=K.ORANGE_LIGHT, padding=14))
        children += [
            K.card(K.section("Les teves dades"), row("Nom", self.app.profile.get("name")), row("Correu", self.app.profile.get("email")),
                   row("Província", p.get("provincia")), row("Sexe", p.get("sexo")), row("Any de naixement", p.get("anio_nacimiento")),
                   row("Activitats", ", ".join(p.get("actividades") or [])), row("Avís diari", p.get("hora_aviso")),
                   ft.Row([K.big_button("Canvia les meves dades", lambda e: self.app.edit_profile())])),
            K.card(K.section("La meva EM (ho posa la teva unitat a partir de la teva història clínica)"),
                   row("Tipus", record.get("tipo_em")), row("Any del diagnòstic", record.get("anio_dx")), row("Tractament", record.get("tratamiento")),
                   row("EDSS", record.get("edss")), row("Altres condicions", ", ".join(record.get("comorbilidades") or []))),
            K.card(K.section("La meva unitat d'EM"),
                   *([row("Professional", u["name"]) for u in unit] or [K.text("Encara no estàs vinculat a cap unitat.", 16, K.GRAY)]),
                   K.text("Afegeix aquí el correu del professional de la teva unitat d'EM; et veurà al seu semàfor.", 14, K.GRAY),
                   self.doctor_email,
                   ft.Row([K.big_button("Afegeix a la meva unitat", self._add_doctor, True)]),
                   K.text("Infermera de referència: 932 483 000", bold=True)),
            K.card(K.section("Prova Kairos"), K.text(f"Tens {n} dies registrats."),
                   K.text("Pots carregar 90 dies d'exemple per veure patrons i previsions des d'avui.", 15, K.GRAY),
                   ft.Row([K.big_button("Carrega 90 dies d'exemple", lambda e: self._sample())])),
        ]
        self.status = ""
        return K.screen(*children)
