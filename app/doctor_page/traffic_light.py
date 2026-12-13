"""Doctor's Traffic light tab: patients by color (red, amber, green)."""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from doctor_page.kairos_patients import patients_with_records
from kairos_data import unlink_patient
from kairos_service import tomorrow_prediction, visit_report

COLORS = {"r": K.RED, "a": K.AMBER, "g": K.GREEN}
SEM_LABELS = {"r": "Símptomes > 24 h: trucar", "a": "Risc estimat alt demà", "g": "Estimat estable"}
ORDER = {"r": 0, "a": 1, "g": 2}


def _bars(values: list[float]) -> ft.Control:
    return ft.Row([ft.Container(width=7, height=max(3, v * 3), bgcolor=K.RED if v >= 7 else K.ORANGE if v >= 4 else K.GREEN, border_radius=2,
                                tooltip=f"{v:.0f}/10") for v in values], spacing=2, vertical_alignment=ft.CrossAxisAlignment.END, height=32)


def patient_summary(p: dict) -> dict:
    rows = p["filas"]
    prediction = tomorrow_prediction(rows) if rows else {"riesgo": None}
    last = rows[-1] if rows else {}
    recent = last.get("fecha", "") >= (date.today() - timedelta(days=2)).isoformat()
    urgent = any(a.get("tipo") == "urgencia" and a.get("fecha", "") >= (date.today() - timedelta(days=1)).isoformat() for a in p.get("avisos", []))
    light = "r" if urgent or (recent and int(last.get("sintomas_persisten_24h") or 0)) else "a" if prediction.get("riesgo") == "alto" else "g"
    report = visit_report(rows, period_days=30) if rows else {"kpis": {}}
    reviews = (p.get("ficha") or {}).get("prediction_reviews") or []
    return {**p, "sem": light, "riesgo": prediction.get("riesgo"), "fatigue14": [float(f.get("cansancio") or 0) for f in rows[-14:]],
            "adherence": report["kpis"].get("adherencia_pct"), "trigger": (report["kpis"].get("disparador_principal") or {}).get("label", "—"),
            "last": last.get("fecha"), "review": reviews[-1] if reviews else None}


class TrafficLightDoctor:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.root = ft.Container(expand=True)
        self.status = ""
        self.pending_removal: str | None = None
        self._cache: list[dict] | None = None

    def _request_removal(self, pid: str | None) -> None:
        self.pending_removal = pid
        self._render()

    def _remove(self, pid: str, name: str) -> None:
        ok = unlink_patient(self.db, self.uuid, pid)
        self.status = f"{name} ja no és al teu panell. Les seves dades es conserven." if ok else "No s'ha pogut donar de baixa."
        self.pending_removal, self._cache = None, None
        self._render()

    def _row(self, r: dict) -> ft.Control:
        actions: list[ft.Control]
        if self.pending_removal == r["id"]:
            actions = [ft.Text(f"Vols donar de baixa {r['nombre']}?", size=13, color=K.RED),
                       ft.TextButton("Sí, dona de baixa", on_click=lambda e, r=r: self._remove(r["id"], r["nombre"])),
                       ft.TextButton("Cancel·la", on_click=lambda e: self._request_removal(None))]
        else:
            actions = [ft.OutlinedButton("Fitxa", icon=ft.Icons.BADGE_ROUNDED, on_click=lambda e, r=r: self.app.open_record(r["id"])),
                       ft.Button("Informe de visita", icon=ft.Icons.DESCRIPTION_ROUNDED, on_click=lambda e, r=r: self.app.open_report(r["id"]),
                                 bgcolor=K.ORANGE, color="white"),
                       ft.IconButton(ft.Icons.PERSON_REMOVE_ROUNDED, icon_color=K.GRAY, tooltip="Donar de baixa del seguiment",
                                     on_click=lambda e, r=r: self._request_removal(r["id"]))]
        return ft.Container(bgcolor="white", border_radius=14, padding=14, content=ft.Row([
            ft.Container(width=18, height=18, border_radius=9, bgcolor=COLORS[r["sem"]], tooltip=SEM_LABELS[r["sem"]]),
            ft.Column([ft.Text(r["nombre"], size=16, weight=ft.FontWeight.BOLD, color=K.INK),
                       ft.Text(SEM_LABELS[r["sem"]], size=12, color=COLORS[r["sem"]] if r["sem"] == "r" else K.GRAY)], spacing=2, width=190),
            ft.Column([ft.Text("Demà (estimat)", size=11, color=K.GRAY), K.risk_chip(r["riesgo"]),
                       *([ft.Text("Revisat per la unitat", size=11, color=K.GREEN)] if r.get("review") else [])], spacing=2, width=140),
            ft.Column([ft.Text("Cansament 14 dies", size=11, color=K.GRAY), _bars(r["fatigue14"])], spacing=2, width=140),
            ft.Column([ft.Text("Dies registrats (30 d)", size=11, color=K.GRAY), ft.Text(f"{r['adherence']:.0f} %" if r["adherence"] is not None else "—", size=15, weight=ft.FontWeight.BOLD)],
                      spacing=2, width=120),
            ft.Column([ft.Text("Desencadenant principal", size=11, color=K.GRAY), ft.Text(r["trigger"], size=13, color=K.INK)], spacing=2, expand=True),
            *actions], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def _content(self) -> list[ft.Control]:
        if self._cache is None:
            self._cache = sorted((patient_summary(p) for p in patients_with_records(self.db, self.uuid)), key=lambda r: (ORDER[r["sem"]], r["nombre"]))
        rows = self._cache
        since = (date.today() - timedelta(days=1)).isoformat()
        counts = {s: sum(r["sem"] == s for r in rows) for s in "rag"}
        registered = sum((r.get("last") or "") >= since for r in rows)
        registered_pct = round(100 * registered / len(rows)) if rows else 0
        figures = [("Pacients", len(rows)), ("Avisos oberts", counts["r"]), ("Risc alt demà", counts["a"]),
                   ("Van registrar ahir o avui", f"{registered}/{len(rows)} ({registered_pct} %)")]
        children: list[ft.Control] = [
            K.title("Unitat d'EM · Semàfor de pacients", 24),
            ft.Row([ft.Container(expand=True, bgcolor="white", border_radius=14, padding=14, border=ft.Border(top=ft.BorderSide(4, K.ORANGE)),
                                 content=ft.Column([ft.Text(t, size=12, color=K.GRAY), ft.Text(str(v), size=26, weight=ft.FontWeight.BOLD)], spacing=2, tight=True))
                    for t, v in figures], spacing=10)]
        if self.status:
            children.append(K.card(K.text(self.status, 16, K.ORANGE_DARK, True), bg=K.ORANGE_LIGHT, padding=12))
        children += [self._row(r) for r in rows] or [K.empty("Encara no tens pacients. Cada pacient t'afegeix des del seu Perfil › La meva unitat d'EM.")]
        children.append(K.card(K.section("Com t'afegeixen"),
                               K.text("Cada pacient t'afegeix des del seu Perfil › La meva unitat d'EM amb el teu correu:", 13, K.GRAY),
                               K.text(self.app.profile.get("email") or "—", 15, K.INK, True)))
        return children

    def _render(self) -> None:
        try:
            children = self._content()
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Traffic light error: {e}")
            children = [K.title("Semàfor"), K.text(f"No s'ha pogut carregar: {e}", color=K.RED)]
        self.root.content = K.screen(*children, spacing=10)
        K.refresh(self.root)

    def build(self) -> ft.Control:
        self._cache, self.status = None, ""
        self._render()
        return self.root
