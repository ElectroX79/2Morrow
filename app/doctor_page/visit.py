"""Doctor's Visit report tab: KPIs, charts, summary and PDF."""
from __future__ import annotations

import flet as ft

import theme_kairos as K
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

from doctor_page import visit_charts as G
from doctor_page.kairos_patients import complete_patient, questionnaires_of
from doctor_page.report_pdf import generate_pdf
from kairos_data import doctor_patients, read_clinical_record, save_prediction_review
from kairos_service import answer_question, tomorrow_prediction, visit_report, visit_summary

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SUGGESTIONS = ["Com dorm?", "Li afecta la calor?", "Encerten els avisos?", "Quant gasta?"]

BINS = [(3, "#FDE4D0", "Molt poc"), (5, "#F8BB8A", "Poc"), (7, "#EF8A45", "Una mica"), (9, "#C95A14", "Bastant"), (11, "#7D3405", "Moltíssim")]
NO_RECORD = "#F1EFEC"
QUESTIONNAIRES = [("mfis5", "MFIS-5 (0-20, més = més fatiga) · mensual"), ("fss", "FSS (1-7) · mensual"), ("eq5d_vas", "EQ-5D EVA (0-100, més = millor) · cada 3 mesos"),
                  ("barthel", "Barthel (0-100) · cada 3 mesos"), ("hads_d", "HADS depressió (0-21; ≥ 8 possible depressió) · cada 3 mesos")]
REVIEW_LABELS = {"confirm": "Confirmat", "adjust": "Ajustat", "discard": "Descartat"}


def _color(f: float | None) -> str:
    if f is None:
        return NO_RECORD
    return next(c for lim, c, _ in BINS if f < lim)


class VisitDoctor:
    def __init__(self, app) -> None:
        self.app, self.db, self.profile = app, app.db, app.profile
        self.patient_uuid: str | None = None
        self.patient: dict | None = None
        self.period: int = 90
        self.scatter_mode: str = "temp"
        self.root = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=20, vertical=16))
        self._patients: list[dict] = []
        self.chat: list[tuple[str, str]] = []
        self.question = ft.TextField(label="Pregunta per les dades d'aquest pacient", text_size=15, expand=True, on_submit=self._ask)
        self.review_note = ft.TextField(label="Nota de la revisió (opcional)", text_size=14, multiline=True, min_lines=1, max_lines=3, expand=True)
        self.review_status = ""
        self.pdf_status = ""

    def select(self, patient_uuid: str | None) -> None:
        self.patient_uuid, self.patient, self.chat, self.pdf_status, self.pdf_url = patient_uuid, None, [], "", None
        self.review_status = ""
        self.review_note.value = ""

    # ---------- pieces ----------
    @staticmethod
    def _hero(label: str, value: str, sub: str, color: str = K.INK) -> ft.Container:
        return ft.Container(expand=True, bgcolor="white", border_radius=16, padding=16, border=ft.Border(top=ft.BorderSide(4, K.ORANGE)),
                            content=ft.Column([ft.Text(label, size=13, color=K.GRAY, weight=ft.FontWeight.W_600),
                                               ft.Text(value, size=24, weight=ft.FontWeight.BOLD, color=color),
                                               ft.Text(sub, size=12, color=K.GRAY)], spacing=4, tight=True))

    @staticmethod
    def _calendar(charts: dict) -> ft.Control:
        days = charts.get("calendario") or []
        cols: list[ft.Control] = []
        col: list[ft.Control] = []
        import datetime as dt
        if days:
            first = dt.date.fromisoformat(days[0]["fecha"]).weekday()
            col = [ft.Container(width=18, height=18) for _ in range(first)]
        for d in days:
            f = d.get("cansancio")
            alert = d.get("aviso") == "alto"
            tip = f"{d['fecha']} · {'sense registre' if f is None else f'cansament {f:.0f}/10'}{' · avís de risc alt' if alert else ''}"
            col.append(ft.Container(width=18, height=18, border_radius=4, bgcolor=_color(f), tooltip=tip, alignment=ft.Alignment(0, 0),
                                    content=ft.Container(width=7, height=7, border_radius=4, bgcolor=K.INK, border=ft.Border.all(1.5, "white")) if alert else None))
            if len(col) == 7:
                cols.append(ft.Column(col, spacing=3))
                col = []
        if col:
            cols.append(ft.Column(col, spacing=3))
        legend = ft.Row([ft.Row([ft.Container(width=12, height=12, bgcolor=c, border_radius=3), ft.Text(n, size=12, color=K.GRAY)], spacing=4, tight=True) for _, c, n in BINS]
                        + [ft.Row([ft.Container(width=12, height=12, bgcolor=NO_RECORD, border_radius=3), ft.Text("Sense registre", size=12, color=K.GRAY)], spacing=4, tight=True),
                           ft.Row([ft.Container(width=8, height=8, bgcolor=K.INK, border_radius=4), ft.Text("Avís de risc alt", size=12, color=K.GRAY)], spacing=4, tight=True)], wrap=True, spacing=12)
        return ft.Column([ft.Row(cols, spacing=3, scroll=ft.ScrollMode.AUTO), legend], spacing=8)

    @staticmethod
    def _trigger_bars(charts: dict) -> ft.Control:
        bars = charts.get("disparadores") or []
        if not bars:
            return ft.Text("Poques dades per veure desencadenants.", color=K.GRAY)
        mx = max(1.0, max(abs(b["delta"]) for b in bars))
        return ft.Column([ft.Row([ft.Text(b["label"], size=13, width=210, color=K.INK),
                                  ft.Container(width=max(4, 200 * abs(b["delta"]) / mx), height=16, bgcolor=K.ORANGE_DARK if b["delta"] > 0 else "#9AA5AD",
                                               border_radius=ft.BorderRadius(0, 4, 0, 4), tooltip=f"{b['delta']:+.2f} punts"),
                                  ft.Text(f"{(0.0 if abs(b['delta']) < 0.05 else b['delta']):+.1f}", size=13, weight=ft.FontWeight.BOLD)], spacing=8) for b in bars], spacing=6)

    @staticmethod
    def _matrix(charts: dict, k: dict) -> ft.Control:
        c = charts.get("matriz_avisos") or {}

        def cell(n: int, label: str, ok: bool) -> ft.Container:
            return ft.Container(width=130, padding=10, border_radius=10, bgcolor="#FAF8F5", border=ft.Border.all(1, "#ECE9E4"),
                                content=ft.Column([ft.Text(str(n), size=22, weight=ft.FontWeight.BOLD, color=K.INK if ok else K.ORANGE_DARK),
                                                   ft.Text(label, size=12, color=K.GRAY)], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=0))
        header = lambda t: ft.Text(t, size=12, color=K.GRAY, weight=ft.FontWeight.W_600, width=130, text_align=ft.TextAlign.CENTER)  # noqa: E731
        side = lambda t: ft.Text(t, size=12, color=K.GRAY, weight=ft.FontWeight.W_600, width=120)  # noqa: E731
        notes = []
        if k.get("avisos_acertados_pct") is not None:
            notes.append(f"{k['avisos_acertados_pct']:.0f} % dels avisos de risc alt van acabar en dia dolent")
        if k.get("dias_malos_sin_aviso_pct") is not None:
            notes.append(f"{k['dias_malos_sin_aviso_pct']:.0f} % dels dies dolents no van tenir avís")
        return ft.Column([ft.Row([ft.Container(width=120), header("Va ser un dia dolent"), header("No va ser un dia dolent")]),
                          ft.Row([side("Avisem risc alt"), cell(c.get("tp", 0), "encert", True), cell(c.get("fp", 0), "falsa alarma", False)]),
                          ft.Row([side("No avisem"), cell(c.get("fn", 0), "dia dolent sense avís", False), cell(c.get("tn", 0), "encert", True)]),
                          *[ft.Text(n, size=12, color=K.GRAY) for n in notes]], spacing=6)

    @staticmethod
    def _questionnaires(k: dict) -> ft.Control:
        q = k.get("cuestionarios") or {}
        rows = []
        for key, label in QUESTIONNAIRES:
            v = q.get(key) or {}
            rows.append(ft.DataRow(cells=[ft.DataCell(ft.Text(label, size=12)), ft.DataCell(ft.Text("—" if v.get("valor") is None else str(v["valor"]))),
                                          ft.DataCell(ft.Text("—" if v.get("anterior") is None else str(v["anterior"])))]))
        note = [] if q else [ft.Text("Encara no hi ha qüestionaris desats: l'app els demanarà cada mes (MFIS-5/FSS) i cada 3 mesos (EQ-5D, Barthel, HADS).", size=12, color=K.GRAY)]
        return ft.Column([ft.DataTable(columns=[ft.DataColumn(ft.Text("Escala")), ft.DataColumn(ft.Text("Ara")), ft.DataColumn(ft.Text("Abans"))], rows=rows,
                                       heading_row_height=34, data_row_min_height=32, data_row_max_height=40), *note], spacing=6)

    # ---------- events ----------
    def _change_patient(self, e) -> None:
        self.select(e.control.value)
        self._render()

    def _ask(self, _=None, text: str | None = None) -> None:
        q = (text or self.question.value or "").strip()
        if q and self._report:
            self.chat.append((q, answer_question(self._report, q)))
            self.question.value = ""
        self._render(recompute=False)

    def _review_card(self) -> ft.Control:
        prediction = tomorrow_prediction(self.patient.get("filas") or [])
        risk = prediction.get("riesgo")
        reviews = (self.patient.get("ficha") or {}).get("prediction_reviews") or []
        last = reviews[-1] if reviews else None
        reasons = [m.get("texto") for m in prediction.get("motivos") or [] if m.get("texto")][:3]
        days = prediction.get("dias_base") or 0
        confidence = {"baixa": "baixa", "mitjana": "mitjana", "alta": "alta"}.get(prediction.get("confianza") or "", "baixa")
        margin = prediction.get("margen")
        meta = f"Basat en {days} dies · confiança {confidence}" + (f" · marge orientatiu ±{margin:.1f}" if margin else "")
        controls: list[ft.Control] = [
            ft.Row([K.section("Suggeriment del model per a demà"), K.risk_chip(risk) if risk else K.text("Sense suggeriment", 14, K.GRAY)],
                   wrap=True, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            K.text(prediction.get("titulo") or "Sense suggeriment", K.TEXT_LARGE, bold=True),
            K.text(meta, 13, K.GRAY),
        ]
        if reasons:
            controls.append(K.text("Motius: " + " · ".join(reasons), 14, K.INK))
        controls += [
            K.text(prediction.get("disclaimer", "És una estimació orientativa, no un diagnòstic."), 13, K.GRAY),
            self.review_note,
            ft.Row([
                ft.Button("Confirmo", icon=ft.Icons.CHECK_ROUNDED, bgcolor=K.GREEN, color="white",
                          on_click=lambda e: self._save_review("confirm")),
                ft.OutlinedButton("Ajusto", icon=ft.Icons.EDIT_ROUNDED, on_click=lambda e: self._save_review("adjust")),
                ft.TextButton("Descarto", icon=ft.Icons.CLOSE_ROUNDED, on_click=lambda e: self._save_review("discard")),
            ], wrap=True, spacing=10, run_spacing=10),
        ]
        if last:
            controls.append(K.text(f"Última revisió: {REVIEW_LABELS.get(last.get('decision'), last.get('decision'))} · {last.get('fecha', '')}",
                                   13, K.GREEN))
        if self.review_status:
            controls.append(K.text(self.review_status, 13, K.ORANGE_DARK, True))
        return K.card(*controls, bg=K.BRAND_LIGHT)

    def _save_review(self, decision: str) -> None:
        if not self.patient_uuid:
            return
        prediction = tomorrow_prediction(self.patient.get("filas") or [])
        review = {"fecha": date.today().isoformat(), "modelo": prediction.get("modelo"),
                  "sugerencia": prediction.get("riesgo"), "decision": decision,
                  "nota": (self.review_note.value or "").strip()[:300], "doctor": self.profile.get("UUID"),
                  "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
        ok = save_prediction_review(self.db, self.patient_uuid, review, self.profile.get("UUID", ""))
        if ok:
            self.patient["ficha"] = read_clinical_record(self.db, self.patient_uuid)
            self.review_note.value = ""
            self.review_status = "Revisió desada. La unitat en té el registre."
        else:
            self.review_status = "No s'ha pogut desar la revisió."
        self._render(recompute=False)

    def _export_pdf(self, _=None) -> None:
        try:
            flat = unicodedata.normalize("NFKD", self.patient["nombre"]).encode("ascii", "ignore").decode().lower()
            slug = re.sub(r"[^a-z0-9]+", "-", flat).strip("-")
            summary = visit_summary(self._report, self.patient["nombre"].split(" ")[0])
            reviews = (self.patient.get("ficha") or {}).get("prediction_reviews") or []
            if reviews:
                last = reviews[-1]
                summary.append(f"Revisió de la unitat: {REVIEW_LABELS.get(last.get('decision'), last.get('decision'))} ({last.get('fecha', '')}).")
            path = generate_pdf(self.patient["nombre"], self._report, summary,
                                ASSETS / "informes" / f"informe-{slug}.pdf")
            self.pdf_url = f"/informes/{path.name}"
            self.pdf_status = f"PDF a punt: {path.name}"
        except Exception as e:  # noqa: BLE001
            print(f"PDF generation error: {e}")
            self.pdf_status = f"No s'ha pogut generar el PDF: {e}"
        self._render(recompute=False)

    def _change_period(self, e) -> None:
        self.period = int(e.control.value)
        self._render()

    def _change_scatter(self, mode: str) -> None:
        self.scatter_mode = mode
        self._render()

    # ---------- render ----------
    def _content(self, recompute: bool = True) -> list[ft.Control]:
        self._patients = doctor_patients(self.db, self.profile.get("UUID", ""))
        if not self._patients:
            return [K.title("Informe de visita", 24), K.empty("Encara no tens pacients.")]
        if self.patient_uuid not in [p["UUID"] for p in self._patients]:
            self.select(self._patients[0]["UUID"])
        if self.patient is None:
            user = next(p for p in self._patients if p["UUID"] == self.patient_uuid)
            self.patient = complete_patient(self.db, user)
        if not self.patient.get("filas"):
            return [K.title(f"Informe de visita · {self.patient['nombre']}", 24), K.empty("Aquest pacient encara no té registres.")]
        if recompute or not getattr(self, "_report", None):
            self._report = visit_report(self.patient["filas"], period_days=self.period, expenses=self.patient.get("gastos") or None,
                                        functional=self.patient.get("impacto") or None, questionnaires=questionnaires_of(self.patient) or None)
        report = self._report
        k, ch, per = report["kpis"], report["charts"], report["period"]
        trend = k.get("tendencia")
        trend_color = {"mejor": K.GREEN, "peor": K.RED}.get(trend or "", K.INK)
        trigger = k.get("disparador_principal")
        expense = k.get("gasto_eur_mes")
        header = ft.Row([
            ft.Column([K.title(f"Informe de visita · {self.patient['nombre']}", 24),
                       ft.Text(f"Del {per['inicio']} a {per['fin']} · comparat amb el període anterior · dia dolent = cansament ≥ 7/10", size=12, color=K.GRAY)], spacing=2, expand=True),
            ft.Dropdown(label="Pacient", width=220, value=self.patient_uuid, options=[ft.dropdown.Option(p["UUID"], p["name"]) for p in self._patients], on_select=self._change_patient),
            ft.Dropdown(label="Període", width=130, value=str(self.period), options=[ft.dropdown.Option(str(d), f"{d} dies") for d in (30, 45, 90)], on_select=self._change_period),
        ], vertical_alignment=ft.CrossAxisAlignment.START)
        header = ft.Container(header, padding=ft.Padding.only(top=8))
        heroes = ft.Row([
            self._hero("Dies dolents al mes", f"{k.get('dias_malos_mes', 0):.1f}", f"{k.get('dias_malos_pct') or 0:.0f} % dels dies registrats"),
            self._hero("Tendència", {"mejor": "Millor", "peor": "Pitjor", "igual": "Igual"}.get(trend or "", "—"),
                       f"abans {k['dias_malos_mes_antes']:.1f} dies dolents/mes" if k.get("dias_malos_mes_antes") is not None else "sense període anterior", trend_color),
            self._hero("Desencadenant principal", trigger["label"] if trigger else "Sense un de clar", f"+{trigger['delta']:.1f} punts de cansament" if trigger else ""),
            self._hero("Despesa de butxaca (últim mes)", f"{expense:.0f} €/mes" if expense else "—",
                       f"mitjana {k['gasto_media_mes']:.0f} €/mes · SEN 583-1.500 €/mes" if expense and k.get("gasto_media_mes") else
                       ("SEN: 583-1.500 €/mes" if expense else "Encara sense despeses registrades")),
        ], spacing=10)
        summary = visit_summary(report, self.patient["nombre"].split(" ")[0])
        conversation = [ft.Container(padding=10, border_radius=10, bgcolor="#F1F5F9" if i % 2 == 0 else K.ORANGE_LIGHT,
                                     content=ft.Text(t, size=14, color=K.INK)) for q, a in self.chat[-4:] for i, t in enumerate((q, a))]
        points = K.card(ft.Row([ft.Icon(ft.Icons.AUTO_AWESOME_ROUNDED, color=K.ORANGE), ft.Text("Resum automàtic per a la visita", size=13, color=K.GRAY, weight=ft.FontWeight.W_600)]),
                        *[ft.Text(f"{i + 1}. {t}", size=15, color=K.INK) for i, t in enumerate(summary)],
                        ft.Row([ft.Button("Fitxa d'1 pàgina (PDF)", icon=ft.Icons.PICTURE_AS_PDF_ROUNDED, bgcolor=K.ORANGE, color="white", on_click=self._export_pdf),
                                ft.OutlinedButton("Veure fitxa clínica", icon=ft.Icons.BADGE_ROUNDED, on_click=lambda e: self.app.open_record(self.patient_uuid))], wrap=True),
                        *([ft.Row([ft.Text(self.pdf_status, size=13, color=K.ORANGE_DARK),
                                   *([K.action_button("Obre el PDF", ft.Icons.OPEN_IN_NEW_ROUNDED, url=self.pdf_url, filled=False)] if getattr(self, "pdf_url", None) else [])],
                                  wrap=True)] if self.pdf_status else []),
                        ft.Divider(), ft.Text("Pregunta per les dades (assistent per regles, sense IA externa)", size=13, color=K.GRAY, weight=ft.FontWeight.W_600),
                        ft.Row([K.chip(t, False, lambda e, t=t: self._ask(text=t), 13) for t in SUGGESTIONS], wrap=True, spacing=6, run_spacing=6),
                        *conversation, ft.Row([self.question, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.ORANGE, on_click=self._ask)]))

        def mini(label: str, value: str, sub: str = "") -> ft.Container:
            return ft.Container(width=220, padding=12, border_radius=12, bgcolor="#FAF8F5",
                                content=ft.Column([ft.Text(label, size=12, color=K.GRAY), ft.Text(value, size=18, weight=ft.FontWeight.BOLD), ft.Text(sub, size=11, color=K.GRAY)], spacing=2, tight=True))
        num = lambda v, d=1, s="": "—" if v is None else f"{(0.0 if abs(v) < 0.05 else v):.{d}f}{s}"  # noqa: E731
        more = K.card(ft.Text("Més indicadors", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), ft.Row([
            mini("Cansament mitjà", num(k.get("cansancio_media"), 1, "/10"), f"± {num(k.get('cansancio_sd'))} (variabilitat)"),
            mini("Ratxa més llarga de dies dolents", f"{k.get('racha_mas_larga', 0)} dia" + ("" if k.get("racha_mas_larga") == 1 else "s")),
            mini("Sensibilitat a la calor", num(k.get("sensibilidad_calor"), 1, " punts"), "dies > 28 °C o salt > 6 °C"),
            mini("Son", num(k.get("sueno_media_h"), 1, " h"), f"{num(k.get('noches_menos_6h_pct'), 0, ' %')} nits < 6 h" + (f" · cansament després de dormir poc {num(k.get('cansancio_tras_dormir_poco'))} enfront de {num(k.get('cansancio_tras_dormir_bien'))}" if k.get("cansancio_tras_dormir_poco") is not None else "")),
            mini("Dies registrats", num(k.get("adherencia_pct"), 0, " %"), "del període"),
            mini("Impacte funcional", "—" if k.get("dias_trabajo_perdidos") is None else f"{k['dias_trabajo_perdidos']} dies / {k['planes_cancelados']} plans", "feina perduda / plans cancel·lats"),
        ], wrap=True, spacing=10, run_spacing=10))
        image = lambda b: ft.Image(src=b, fit=ft.BoxFit.CONTAIN) if b else ft.Text("Sense dades suficients.", color=K.GRAY)  # noqa: E731
        scatter_buttons = ft.Row([K.big_button("Temperatura", lambda e: self._change_scatter("temp"), self.scatter_mode == "temp"),
                                  K.big_button("Son", lambda e: self._change_scatter("sueno"), self.scatter_mode == "sueno")])
        more_charts = ft.ExpansionTile(
            title=ft.Text("Més gràfiques: son, estrès, activitat, símptomes i setmanes", size=13, color=K.GRAY, weight=ft.FontWeight.W_600),
            controls=[
                ft.Row([ft.Container(K.card(ft.Text("Son i cansament", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), image(G.sleep_and_fatigue(ch))), expand=True),
                        ft.Container(K.card(ft.Text("Estrès i cansament", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), image(G.stress_and_fatigue(ch))), expand=True)],
                       wrap=True, spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
                ft.Row([ft.Container(K.card(ft.Text("Activitat i cansament", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), image(G.steps_and_fatigue(ch))), expand=True),
                        ft.Container(K.card(ft.Text("Càrrega de símptomes", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), image(G.symptom_burden(ch))), expand=True)],
                       wrap=True, spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
                K.card(ft.Text("Dies dolents per setmana", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), image(G.weekly_bad_days(ch))),
                K.text("Aquestes gràfiques són suport a la visita; no substitueixen el judici clínic.", 13, K.GRAY),
            ],
            expanded=False,
            maintain_state=True,
        )
        return [header, heroes, points, self._review_card(),
                K.card(ft.Text("Calendari de cansament", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), self._calendar(ch)), more,
                K.card(ft.Text("Cansament i temperatura", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), image(G.fatigue_and_tmax(ch))),
                ft.Row([ft.Container(K.card(ft.Text("Què passa l'endemà", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), scatter_buttons, image(G.scatter(ch, self.scatter_mode))), expand=True),
                        ft.Container(K.card(ft.Text("Què li fa pujar el cansament", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), self._trigger_bars(ch),
                                               ft.Text("Van encertar els avisos?", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), self._matrix(ch, k)), expand=True)],
                       vertical_alignment=ft.CrossAxisAlignment.START),
                more_charts,
                ft.Row([ft.Container(K.card(ft.Text("Despesa de butxaca per mes", size=13, color=K.GRAY, weight=ft.FontWeight.W_600),
                                               image(G.monthly_expense(ch)) if ch.get("gasto_mensual") else ft.Text("Encara sense despeses registrades (pestanya Despeses). Referència SEN: 7.000-18.000 €/any.", color=K.GRAY)), expand=True),
                        ft.Container(K.card(ft.Text("Qüestionaris", size=13, color=K.GRAY, weight=ft.FontWeight.W_600), self._questionnaires(k),
                                               K.card(ft.Row([ft.Icon(ft.Icons.PHONE_ROUNDED, color=K.ORANGE_DARK, size=20), ft.Text("Infermera de referència d'EM", weight=ft.FontWeight.BOLD)], spacing=6),
                                                         ft.Text("El contacte habitual continua sent per telèfon; el xat és un extra per no sobrecarregar la unitat.", size=13), bg="#FDF0E7")), expand=True)],
                       vertical_alignment=ft.CrossAxisAlignment.START),
                ]

    def _render(self, recompute: bool = True) -> None:
        try:
            children = self._content(recompute)
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Visit report error: {e}")
            children = [K.title("Informe de visita", 24), K.text(f"No s'ha pogut generar l'informe: {e}", color=K.RED)]
        self.root.content = ft.Column(children, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
        K.refresh(self.root)

    def build(self) -> ft.Control:
        self._render()
        return self.root
