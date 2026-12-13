"""Patterns tab: what tires you and what helps, calendar and trend."""
from __future__ import annotations

import flet as ft

import theme_kairos as K
from kairos_data import load_sample, read_records
from kairos_service import visit_report

PERIODS = [(30, "Últim mes"), (90, "Últims 3 mesos")]
PHRASES = {  # trigger -> sentence; {f} = "una mica" / "força" / "molt"
    "poco_sueno": "Quan dorms menys de 6 hores, l'endemà tens {f} més cansament.",
    "calor": "Amb calor o amb un canvi sobtat de temperatura, tens {f} més cansament.",
    "estres": "Després d'un dia de molt estrès, tens {f} més cansament.",
    "pasarse": "Si un dia et mous molt més del normal, l'endemà ho notes {f}.",
    "sintomas": "Els dies amb símptomes tens {f} més cansament.",
}
TREND = {"mejor": ("Vas millor: has tingut menys dies durs que en el període anterior.", K.GREEN),
         "peor": ("Has tingut més dies durs que en el període anterior. Comenta-ho a la teva pròxima visita.", K.RED),
         "igual": ("Has tingut més o menys els mateixos dies durs que en el període anterior.", K.GRAY)}


def _strength(delta: float) -> str:
    return "molt" if delta >= 1.5 else "força" if delta >= 0.8 else "una mica"


def _day_color(c: float | None) -> str:
    if c is None:
        return "#ECEAE6"
    return K.RED if c >= 7 else K.AMBER if c >= 4 else K.GREEN


class PatternsPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.period: int = 30
        self.root = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=24, vertical=20))
        self.scroll = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        self.root.content = self.scroll

    def _change_period(self, days: int) -> None:
        self.period = days
        self._render()

    def _content(self) -> list[ft.Control]:
        rows = read_records(self.db, self.uuid)
        selector = ft.Row([K.big_button(label, lambda e, d=d: self._change_period(d), self.period == d) for d, label in PERIODS], spacing=10)
        children: list[ft.Control] = [K.title("Els teus patrons"), selector]
        if len(rows) < 14:
            children.append(K.card(K.text("Encara no hi ha prou dies per veure patrons. Continua registrant: en dues setmanes començaràs a veure'ls."),
                                   K.text("Vols veure com es veurà? Pots carregar 90 dies d'exemple al teu compte.", 15, K.GRAY),
                                   ft.Row([K.big_button("Carrega un exemple", lambda e: self._example())])))
            return children
        report = visit_report(rows, period_days=self.period)
        kpis, charts = report["kpis"], report["charts"]

        # 1. Colour calendar
        days = charts.get("calendario", [])
        cells = [ft.Container(width=26, height=26, border_radius=6, bgcolor=_day_color(d.get("cansancio")), tooltip=d["fecha"]) for d in days]
        legend = ft.Row([ft.Row([ft.Container(width=14, height=14, border_radius=4, bgcolor=c), ft.Text(t, size=14, color=K.GRAY)], spacing=4, tight=True)
                         for c, t in [(K.GREEN, "Dia bo"), (K.AMBER, "Regular"), (K.RED, "Dia dur"), ("#ECEAE6", "Sense registre")]], wrap=True, spacing=14)
        children.append(K.card(K.text("Com han anat els teus dies", 16, K.GRAY, True), ft.Row(cells, wrap=True, spacing=4, run_spacing=4), legend))

        # 2. Trend
        if kpis.get("tendencia") in TREND:
            t, c = TREND[kpis["tendencia"]]
            children.append(K.card(K.text(t, K.TEXT_LARGE, c, True), bg=K.ORANGE_LIGHT))

        # 3. What tires you most (bars without figures)
        bars = [b for b in charts.get("disparadores", []) if b["delta"] > 0.3 and b["key"] in PHRASES]
        if bars:
            max_delta = max(b["delta"] for b in bars)
            lines: list[ft.Control] = [K.text("El que més et cansa", 16, K.GRAY, True)]
            for b in bars[:3]:
                lines += [K.text(PHRASES[b["key"]].format(f=_strength(b["delta"]))),
                          ft.ProgressBar(value=b["delta"] / max_delta, color=K.ORANGE, bgcolor="#ECEAE6", height=10, border_radius=6)]
            children.append(K.card(*lines))
        else:
            children.append(K.card(K.text("En aquest període no veiem res que et cansi clarament més que la resta de dies.")))

        # 4. What helps you
        helps: list[str] = []
        low_sleep, good_sleep = kpis.get("cansancio_tras_dormir_poco"), kpis.get("cansancio_tras_dormir_bien")
        if low_sleep is not None and good_sleep is not None and low_sleep - good_sleep > 0.5:
            helps.append("Les nits que dorms 7 hores o més, l'endemà et trobes millor.")
        if (kpis.get("sensibilidad_calor") or 0) > 0.7:
            helps.append("En dies de calor, refrescar-te i deixar el que és pesat per a primera hora et pot ajudar.")
        if helps:
            children.append(K.card(K.text("El que t'ajuda", 16, K.GRAY, True),
                                   *[ft.Row([ft.Icon(ft.Icons.CHECK_ROUNDED, color=K.GREEN), ft.Text(a, size=K.TEXT_SIZE, color=K.INK, expand=True)]) for a in helps]))

        children.append(K.text("Són patrons dels teus propis registres, no un diagnòstic. Comenta'ls amb el teu equip d'EM.", 14, K.GRAY))
        return children

    def _example(self) -> None:
        load_sample(self.db, self.uuid)
        self._render()

    def _render(self) -> None:
        try:
            children = self._content()
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Error in patterns: {e}")
            children = [K.title("Els teus patrons"), K.text("No s'han pogut calcular els teus patrons ara mateix.", color=K.GRAY)]
        self.scroll.controls = children
        K.refresh(self.scroll)

    def build(self) -> ft.Control:
        self._render()
        return self.root
