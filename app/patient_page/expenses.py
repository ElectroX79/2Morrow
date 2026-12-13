"""Expenses tab: expenses, invoices, impact and dependency."""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import read_events, save_event

CATEGORIES = ["Taxi o transport", "Fisioteràpia", "Farmàcia", "Ajuda a casa", "Aire condicionat", "Psicologia", "Adaptar la casa", "Altres"]
SEN_EUR_MONTH = (583, 1500)  # Spanish Society of Neurology: €7,000-18,000/year of out-of-pocket spending
PERIODS = [("month", "Aquest mes"), ("90", "Últims 90 dies"), ("all", "Tot")]
MONTHS = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"]
MAX_ROWS = 200  # visible history limit so the UI does not load years of expenses
PHASES = [("Sol·licitud", "Has entregat la sol·licitud."),
          ("Visita del SEVAD", "Una persona del SEVAD ve a casa a valorar què necessites."),
          ("Resolució del grau", "Et arriba una carta amb el teu grau (I, II o III)."),
          ("Pla (PIA)", "Serveis socials pacten amb tu quina ajuda reps."),
          ("Cobrament", "Comença a rebre l'ajuda.")]


def _eur(x: float) -> str:
    if abs(x - round(x)) < 0.005:
        return f"{x:,.0f} €".replace(",", ".")
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _iso_date(txt: str) -> str | None:
    try:
        return date.fromisoformat(str(txt or "").strip()).isoformat()
    except ValueError:
        return None


def _month(value: str) -> str:
    try:
        d = date.fromisoformat(str(value)[:10])
        return f"{MONTHS[d.month - 1]} {d.year}"
    except ValueError:
        return str(value)[:7] or "Sense data"


def _mini(t: str, value: float) -> ft.Container:
    return ft.Container(width=150, padding=12, bgcolor="white", border_radius=12,
                        content=ft.Column([ft.Text(t, size=12, color=K.GRAY),
                                           ft.Text(_eur(value), size=20, weight=ft.FontWeight.BOLD, color=K.INK)],
                                          spacing=2, tight=True))


class ExpensesPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.profile.get("UUID", "")
        self.category: str | None = None
        self.period: str = "month"
        self.category_filter: str = "Totes"
        self.only_invoice: bool = False
        self.message: str = ""
        self.concept = ft.TextField(label="Concepte (opcional)", hint_text="Ex. taxi a la consulta", text_size=K.TEXT_SIZE, width=320,
                                    border_radius=12, bgcolor="white")
        self.amount = ft.TextField(label="Import en €", keyboard_type=ft.KeyboardType.NUMBER, text_size=K.TEXT_LARGE, width=170,
                                   border_radius=12, bgcolor="white", on_submit=self._save_expense)
        self.expense_date = ft.TextField(label="Data (AAAA-MM-DD)", value=date.today().isoformat(), text_size=K.TEXT_SIZE, width=190,
                                         border_radius=12, bgcolor="white")
        self.invoice = ft.Switch(label="Tinc factura o justificant", value=False, active_color=K.ORANGE,
                                 label_text_style=ft.TextStyle(size=15))
        self.category_dropdown = ft.Dropdown(label="Filtra per categoria", value="Totes", width=250,
                                             options=[ft.dropdown.Option("Totes")] + [ft.dropdown.Option(c) for c in CATEGORIES],
                                             on_select=self._filter)
        self.root = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=24, vertical=20))
        self.scroll = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        self.root.content = self.scroll

    # ---------- actions ----------
    def _choose(self, c: str) -> None:
        self.category = c
        self.message = ""
        self._render()

    def _set_period(self, key: str) -> None:
        self.period = key
        self._render()

    def _filter(self, e) -> None:
        self.category_filter = e.control.value or "Totes"
        self._render()

    def _toggle_invoice(self, _=None) -> None:
        self.only_invoice = not self.only_invoice
        self._render()

    def _clear_filters(self, _=None) -> None:
        self.period, self.category_filter, self.only_invoice = "month", "Totes", False
        self.category_dropdown.value = "Totes"
        self._render()

    def _save_expense(self, _=None) -> None:
        try:
            value = float(str(self.amount.value or "").replace(",", ".").replace("€", "").strip())
        except ValueError:
            value = 0.0
        iso_date = _iso_date(self.expense_date.value or "")
        if not self.category or value <= 0 or not iso_date:
            self.message = "Tria què has pagat, escriu l'import i una data vàlida (AAAA-MM-DD)."
        else:
            data = {"fecha": iso_date, "categoria": self.category, "importe_eur": round(value, 2)}
            concept = (self.concept.value or "").strip()
            if concept:
                data["concepto"] = concept[:120]
            if self.invoice.value:
                data["factura"] = True
            ok = save_event(self.db, self.uuid, "gasto", data)
            self.message = f"Desat: {_eur(value)} en {self.category.lower()}." if ok else "No s'ha pogut desar. Torna-ho a provar."
            if ok:
                self.category, self.amount.value, self.concept.value = None, "", ""
                self.invoice.value, self.expense_date.value = False, date.today().isoformat()
        self._render()

    def _save_impact(self, field: str) -> None:
        data = {"fecha": date.today().isoformat(), "trabajo_perdido": int(field == "work"), "planes_cancelados": int(field == "plans")}
        ok = save_event(self.db, self.uuid, "impacto", data)
        self.message = "Apuntat. La teva unitat ho veurà en l'informe de la visita." if ok else "No s'ha pogut desar."
        self._render()

    def _next_phase(self, current: int) -> None:
        if current < len(PHASES) - 1:
            save_event(self.db, self.uuid, "dependencia", {"fecha": date.today().isoformat(), "fase": current + 1})
        self._render()

    # ---------- UI ----------
    def _from_date(self) -> str | None:
        today = date.today()
        if self.period == "month":
            return today.replace(day=1).isoformat()
        if self.period == "90":
            return (today - timedelta(days=89)).isoformat()
        return None

    def _expense_row(self, expense: dict) -> ft.Control:
        date_text = str(expense.get("fecha") or "")
        concept = str(expense.get("concepto") or "").strip()
        title = concept or str(expense.get("categoria") or "Despesa")
        detail = f"{date_text[8:10]}/{date_text[5:7]} · {expense.get('categoria', '')}"
        if expense.get("factura"):
            detail += " · amb factura"
        return ft.Container(padding=ft.Padding.symmetric(horizontal=14, vertical=10), border_radius=12, bgcolor="white",
                            border=ft.Border.all(1, "#ECE9E4"),
                            content=ft.Row([
                                ft.Column([ft.Text(title, size=K.TEXT_SIZE, weight=ft.FontWeight.W_600, color=K.INK),
                                           ft.Text(detail, size=13, color=K.GRAY)], spacing=2, expand=True),
                                ft.Text(_eur(float(expense.get("importe_eur") or 0)), size=K.TEXT_SIZE, weight=ft.FontWeight.BOLD,
                                        color=K.ORANGE_DARK)],
                                vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def _month_block(self, month: str, expenses: list[dict]) -> ft.Control:
        subtotal = sum(float(g.get("importe_eur") or 0) for g in expenses)
        return ft.Column([
            ft.Row([ft.Text(month.capitalize(), size=15, weight=ft.FontWeight.BOLD, color=K.INK),
                    ft.Text(_eur(subtotal), size=15, weight=ft.FontWeight.BOLD, color=K.ORANGE_DARK)],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            *[self._expense_row(g) for g in expenses]], spacing=8)

    def _breakdown(self, by_category: dict[str, float], total: float) -> list[ft.Control]:
        if not by_category:
            return [K.text("Sense dades en aquest període.", 14, K.GRAY)]
        rows: list[ft.Control] = []
        for cat, value in sorted(by_category.items(), key=lambda kv: -kv[1]):
            pct = (value / total * 100) if total else 0
            rows.append(ft.Row([
                ft.Text(cat, size=14, color=K.INK, expand=True),
                ft.Container(width=110, height=8, bgcolor="#ECE9E4", border_radius=4,
                             content=ft.Container(width=max(4, 110 * pct / 100), height=8, bgcolor=K.ORANGE, border_radius=4)),
                ft.Text(f"{pct:.0f} %", size=13, color=K.GRAY, width=44),
                ft.Text(_eur(value), size=14, weight=ft.FontWeight.W_600, color=K.INK, width=88)], spacing=8))
        return rows

    def _monthly_bars(self, monthly: dict[str, float], current_key: str) -> ft.Control:
        keys = sorted(monthly)[-6:]
        if not keys:
            return K.text("Encara no hi ha prou mesos per veure l'evolució.", 14, K.GRAY)
        top = max(monthly[k] for k in keys) or 1
        bars = []
        for key in keys:
            value = monthly[key]
            day = date.fromisoformat(f"{key}-01")
            bars.append(ft.Column([
                ft.Text(_eur(value), size=10, color=K.GRAY),
                ft.Container(width=26, height=max(6, 84 * value / top), border_radius=6,
                             bgcolor=K.ORANGE if key == current_key else K.BRAND),
                ft.Text(MONTHS[day.month - 1][:3], size=11, color=K.GRAY),
            ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
        return ft.Row(bars, alignment=ft.MainAxisAlignment.SPACE_AROUND, vertical_alignment=ft.CrossAxisAlignment.END, spacing=8)

    def _content(self) -> list[ft.Control]:
        expenses = read_events(self.db, self.uuid, "gasto")
        today = date.today()
        since = self._from_date()
        selected = [g for g in expenses if (not since or str(g.get("fecha", "")) >= since)
                    and (self.category_filter == "Totes" or g.get("categoria") == self.category_filter)
                    and (not self.only_invoice or g.get("factura"))]
        selected.sort(key=lambda g: (str(g.get("fecha", "")), str(g.get("_dt", ""))), reverse=True)
        total = sum(float(g.get("importe_eur") or 0) for g in selected)
        monthly: dict[str, float] = {}
        for g in expenses:
            key = str(g.get("fecha", ""))[:7]
            if len(key) == 7:
                monthly[key] = monthly.get(key, 0.0) + float(g.get("importe_eur") or 0)
        current_key = today.strftime("%Y-%m")
        previous_key = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        month_total = monthly.get(current_key, 0.0)
        previous_total = monthly.get(previous_key, 0.0)
        average_month = sum(monthly.values()) / len(monthly) if monthly else 0.0
        total_all = sum(float(g.get("importe_eur") or 0) for g in expenses)
        with_invoice = sum(float(g.get("importe_eur") or 0) for g in selected if g.get("factura"))
        by_category: dict[str, float] = {}
        for g in selected:
            cat = str(g.get("categoria") or "Altres")
            by_category[cat] = by_category.get(cat, 0.0) + float(g.get("importe_eur") or 0)

        headline = {"month": "Aquest mes has gastat (fins avui)", "90": "En els últims 90 dies has gastat", "all": "En total has gastat"}.get(self.period, "Has gastat")
        if self.category_filter != "Totes" or self.only_invoice:
            headline = "Amb els filtres triats has gastat"
        comparison: list[ft.Control] = []
        if previous_total > 0:
            change = month_total - previous_total
            pct = change / previous_total * 100
            color = K.GREEN if change <= 0 else K.RED
            comparison.append(K.text(f"{change:+.0f} € respecte al mes anterior ({pct:+.0f} %) · mes en curs", 13, color, True))
        if selected:
            comparison.append(K.text(f"Despesa mitjana per moviment: {_eur(total / len(selected))}", 13, K.GRAY))
        summary = K.card(
            K.text(headline, 15, K.GRAY, True),
            ft.Row([ft.Text(_eur(total), size=44, weight=ft.FontWeight.BOLD, color=K.ORANGE_DARK),
                    ft.Column([ft.Text(f"{len(selected)} {'despesa' if len(selected) == 1 else 'despeses'}", size=14, color=K.GRAY),
                               ft.Text(f"Amb factura: {_eur(with_invoice)} · Sense justificant: {_eur(total - with_invoice)}",
                                       size=13, color=K.GRAY)], spacing=2, expand=True)],
                   spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            *comparison,
            ft.Row([_mini("Aquest mes (fins avui)", month_total), _mini("Mes anterior", previous_total),
                    _mini("Mitjana mensual", average_month), _mini("Total registrat", total_all)], wrap=True, spacing=10, run_spacing=10),
            K.text(f"Referència: les persones amb EM a Espanya paguen de la seva butxaca entre {_eur(SEN_EUR_MONTH[0])} i "
                   f"{_eur(SEN_EUR_MONTH[1])} al mes (Societat Espanyola de Neurologia).", 13, K.GRAY),
            K.section("Evolució mensual"), self._monthly_bars(monthly, current_key),
            K.section("Repartiment per categoria"), *self._breakdown(by_category, total), bg=K.ORANGE_LIGHT)

        filters = K.card(
            K.text("Rastreja les teves despeses", 16, K.GRAY, True),
            ft.Row([K.chip(label, self.period == key, lambda e, k=key: self._set_period(k)) for key, label in PERIODS]
                   + [K.chip("Només amb factura", self.only_invoice, self._toggle_invoice)], wrap=True, spacing=8, run_spacing=8),
            ft.Row([self.category_dropdown, *([ft.TextButton("Neteja els filtres", on_click=self._clear_filters)]
                                              if self.period != "month" or self.category_filter != "Totes" or self.only_invoice else [])], wrap=True, spacing=10))

        chips = [ft.Container(content=ft.Text(c, size=K.TEXT_SIZE, color="white" if c == self.category else K.INK),
                              bgcolor=K.ORANGE if c == self.category else "white",
                              border=ft.Border.all(2, K.ORANGE if c == self.category else "#DFE6E8"), border_radius=99,
                              padding=ft.Padding.symmetric(horizontal=18, vertical=12), on_click=lambda e, c=c: self._choose(c), ink=True)
                 for c in CATEGORIES]
        new_expense = K.card(K.text("Apunta una despesa o una factura", 16, K.GRAY, True), K.text("Què has pagat?"),
                             ft.Row(chips, wrap=True, spacing=10, run_spacing=10),
                             ft.Row([self.concept, self.amount], wrap=True, spacing=12, run_spacing=10),
                             ft.Row([self.expense_date, self.invoice], wrap=True, spacing=12, run_spacing=10),
                             ft.Row([K.big_button("Desa la despesa", self._save_expense, True)]),
                             *([K.text(self.message, 15, K.ORANGE_DARK, True)] if self.message else []))

        visible = selected[:MAX_ROWS]
        by_month: dict[str, list[dict]] = {}
        for g in visible:
            by_month.setdefault(_month(str(g.get("fecha") or "")), []).append(g)
        intro = f"{len(selected)} {'despesa' if len(selected) == 1 else 'despeses'} en el període"
        if len(selected) > MAX_ROWS:
            intro += f" · mostrant les últimes {MAX_ROWS}"
        history = K.card(K.text("Historial", 16, K.GRAY, True), K.text(intro + ".", 14, K.GRAY),
                         *([self._month_block(m, gs) for m, gs in by_month.items()]
                           or [K.text("Encara no hi ha despeses en aquest període.", 15, K.GRAY)]))

        impact = K.card(K.text("Avui, pel cansament, he hagut de…", 16, K.GRAY, True),
                        ft.Row([K.big_button("Faltar a la feina", lambda e: self._save_impact("work")),
                                K.big_button("Cancel·lar un pla", lambda e: self._save_impact("plans"))], spacing=10))

        phase_events = read_events(self.db, self.uuid, "dependencia")
        current = int(phase_events[-1]["fase"]) if phase_events else 0
        steps = []
        for i, (name, desc) in enumerate(PHASES):
            done, now = i < current, i == current
            col = K.GREEN if done else K.ORANGE if now else "#C9CFD3"
            steps.append(ft.Row([ft.Container(width=30, height=30, border_radius=15, bgcolor=col, alignment=ft.Alignment(0, 0),
                                              content=ft.Icon(ft.Icons.CHECK_ROUNDED, color="white", size=18) if done else ft.Text(str(i + 1), color="white", weight=ft.FontWeight.BOLD)),
                                 ft.Column([ft.Text(name + ("  · Ets aquí" if now else ""), size=K.TEXT_SIZE, weight=ft.FontWeight.BOLD if now else ft.FontWeight.W_500,
                                                    color=K.INK if done or now else K.GRAY),
                                            ft.Text(desc, size=14, color=K.GRAY)], spacing=2, expand=True)],
                                vertical_alignment=ft.CrossAxisAlignment.START))
        dependency = K.card(K.text("Els teus ajuts: Llei de Dependència", 16, K.GRAY, True),
                            K.text("Dóna ajuts (diners o serveis) si necessites ajuda per al dia a dia. El tràmit té 5 fases:", 15, K.GRAY),
                            *steps,
                            *([ft.Row([K.big_button("M'ha arribat una carta: fase següent", lambda e: self._next_phase(current))])]
                              if current < len(PHASES) - 1 else []))
        return [K.title("Les teves despeses i factures"), summary, filters, new_expense, history, impact, dependency]

    def _render(self) -> None:
        try:
            children = self._content()
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Error in expenses: {e}")
            children = [K.title("Les teves despeses"), K.text("No s'han pogut carregar les teves despeses ara mateix.", color=K.GRAY)]
        self.scroll.controls = children
        K.refresh(self.scroll)

    def build(self) -> ft.Control:
        self._render()
        return self.root
