"""Patient profile creation and editing (province, activities, permissions)."""
from __future__ import annotations

from datetime import date
from typing import Callable

import flet as ft

import theme_kairos as K
from data_base import DatabaseManager
from kairos_data import save_event
from weather_service import PROVINCES

ACTIVITIES = ["Caminar pel matí", "Nedar", "Migdiada curta", "Ioga suau", "Fisioteràpia", "Bici estàtica", "Estiraments",
              "Meditar o respirar", "Llegir", "Treballar", "Tasques de casa", "Cuinar", "Fer la compra", "Cuidar d'altres",
              "Jardineria", "Sortir amb amics", "Música o pintar"]
PERMISSIONS = [("meteo", "Utilitzar el temps de la meva província per a la previsió"), ("unidad", "Compartir els meus registres amb la meva unitat d'EM"),
               ("familia", "Poder compartir la meva previsió i avisos amb la meva família")]


class OnboardingPatient:
    def __init__(self, page: ft.Page, db: DatabaseManager, user_profile: dict, on_done: Callable[[], None], previous: dict | None = None) -> None:
        self.page, self.db, self.user, self.on_done = page, db, user_profile, on_done
        p = previous or {}
        self.editing = previous is not None
        self.data: dict = {"provincia": p.get("provincia"), "sexo": p.get("sexo"), "anio_nacimiento": p.get("anio_nacimiento"),
                           "actividades": list(p.get("actividades") or []), "hora_aviso": p.get("hora_aviso", "21:00"),
                           "telefono": p.get("telefono", ""), "permisos": dict(p.get("permisos") or {k: True for k, _ in PERMISSIONS})}
        self.error = ""
        self.root = ft.Container(expand=True, bgcolor=K.BACKGROUND)
        self.screen = K.screen()
        self.root.content = self.screen
        self.scroll = self.screen.content
        self.phone = ft.TextField(label="Mòbil per a l'avís diari (opcional)", value=self.data["telefono"], keyboard_type=ft.KeyboardType.PHONE,
                                  text_size=K.TEXT_SIZE, border_radius=12, bgcolor="white")

    def _set(self, k: str, v) -> None:
        self.data[k] = v
        self.error = ""
        self._render()

    def _toggle_activity(self, a: str) -> None:
        chosen = set(self.data["actividades"]) ^ {a}
        self.data["actividades"] = [x for x in ACTIVITIES if x in chosen]
        self._render()

    def _permission(self, k: str, v: bool) -> None:
        self.data["permisos"][k] = v

    def _save(self, _=None) -> None:
        if not self.data["provincia"] or not self.data["sexo"] or not self.data["anio_nacimiento"]:
            self.error = "Falta triar província, sexe i any de naixement."
            self._render()
            return
        self.data["telefono"] = (self.phone.value or "").strip()
        if save_event(self.db, self.user.get("UUID", ""), "perfil", {**self.data, "fecha": date.today().isoformat()}):
            self.on_done()
        else:
            self.error = "No s'ha pogut desar. Revisa la connexió."
            self._render()

    def _render(self) -> None:
        d = self.data
        first_name = (self.user.get("name") or "").split(" ")[0]
        years = [str(a) for a in range(date.today().year - 18, 1929, -1)]
        children: list[ft.Control] = [
            K.title("Les teves dades" if self.editing else f"Benvingut/da a Kairos, {first_name}"),
            K.text("Kairos t'ajuda a saber com estaràs demà i a repartir la teva energia. Només per a persones amb EM diagnosticada.", color=K.GRAY),
            K.card(K.section("On vius? De moment Kairos funciona a Catalunya."),
                   ft.Row([K.chip(p, d["provincia"] == p, lambda e, p=p: self._set("provincia", p)) for p in PROVINCES], wrap=True, spacing=8, run_spacing=8)),
            K.card(K.section("Sobre tu"),
                   ft.Row([K.chip(s, d["sexo"] == s, lambda e, s=s: self._set("sexo", s)) for s in ("Femení", "Masculí")], spacing=8),
                   ft.Dropdown(label="Any de naixement", value=str(d["anio_nacimiento"]) if d["anio_nacimiento"] else None, width=240,
                               options=[ft.dropdown.Option(a) for a in years], on_select=lambda e: self._set("anio_nacimiento", int(e.control.value)))),
            K.card(K.section("Què t'agrada fer? Kairos només et proposarà coses d'aquesta llista."),
                   ft.Row([K.chip(a, a in d["actividades"], lambda e, a=a: self._toggle_activity(a), 16) for a in ACTIVITIES], wrap=True, spacing=8, run_spacing=8)),
            K.card(K.section("Avís diari per registrar el teu dia"),
                   ft.Row([K.chip(h, d["hora_aviso"] == h, lambda e, h=h: self._set("hora_aviso", h)) for h in ("20:00", "21:00", "22:00")], spacing=8),
                   self.phone, K.text("Per WhatsApp amb botons (3 preguntes). El que contestis apareix a l'app.", 14, K.GRAY)),
            K.card(K.section("Tu decideixes quines dades fem servir"),
                   *[ft.Switch(label=t, value=bool(d["permisos"].get(k, True)), active_color=K.ORANGE, label_text_style=ft.TextStyle(size=16),
                               on_change=lambda e, k=k: self._permission(k, e.control.value)) for k, t in PERMISSIONS]),
        ]
        if self.error:
            children.append(K.text(self.error, color=K.RED, bold=True))
        children.append(ft.Row([K.big_button("Desa" if self.editing else "Comença", self._save, True)]))
        if self.editing:
            children.append(ft.Row([K.big_button("Cancel·la", lambda e: self.on_done())]))
        self.scroll.controls = children
        K.refresh(self.scroll)

    def build(self) -> ft.Control:
        self._render()
        return self.root
