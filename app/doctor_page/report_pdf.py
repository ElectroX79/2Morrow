"""One-page PDF summary for the visit."""
from __future__ import annotations

import textwrap
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

ORANGE, INK, GRAY, BLUE = "#F26A0F", "#1D2B36", "#5F6E79", "#006CB7"
BINS = [(3, "#FDE4D0"), (5, "#F8BB8A"), (7, "#EF8A45"), (9, "#C95A14"), (11, "#7D3405")]


def _color(f: float | None) -> str:
    return "#F1EFEC" if f is None else next(c for lim, c in BINS if f < lim)


def generate_pdf(name: str, report: dict, summary: list[str], path: Path) -> Path:
    k, ch, per = report.get("kpis") or {}, report.get("charts") or {}, report.get("period") or {}
    path.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(path) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))  # A4
        fig.text(0.06, 0.965, f"Kairos · Informe de visita · {name}", fontsize=16, weight="bold", color=INK)
        fig.text(0.06, 0.945, f"Període {per.get('inicio', '')} a {per.get('fin', '')} · dia dolent = cansament ≥ 7/10 · generat el {date.today():%d/%m/%Y}",
                 fontsize=8.5, color=GRAY)
        trigger = k.get("disparador_principal")
        figures = [("Dies dolents/mes", f"{k.get('dias_malos_mes', 0):.1f}"),
                   ("Tendència", {"mejor": "Millor", "peor": "Pitjor", "igual": "Igual"}.get(k.get("tendencia") or "", "—")),
                   ("Desencadenant", trigger["label"] if trigger else "Sense un de clar"),
                   ("Despesa últim mes", f"{k['gasto_eur_mes']:.0f} €" if k.get("gasto_eur_mes") else "—")]
        for i, (t, v) in enumerate(figures):
            x = 0.06 + i * 0.225
            fig.patches.append(plt.Rectangle((x, 0.855), 0.21, 0.07, transform=fig.transFigure, facecolor="#FAF8F5", edgecolor=ORANGE, lw=1))
            fig.text(x + 0.01, 0.905, t, fontsize=8, color=GRAY)
            fig.text(x + 0.01, 0.868, textwrap.shorten(v, 26), fontsize=12 if len(v) < 14 else 9, weight="bold", color=INK)

        # Calendar (weeks in columns)
        days = ch.get("calendario") or []
        ax = fig.add_axes((0.06, 0.66, 0.88, 0.17))
        if days:
            w0 = date.fromisoformat(days[0]["fecha"]).weekday()
            for i, d in enumerate(days):
                pos = i + w0
                ax.add_patch(plt.Rectangle((pos // 7, 6 - pos % 7), 0.9, 0.9, color=_color(d.get("cansancio"))))
                if d.get("aviso") == "alto":
                    ax.plot(pos // 7 + 0.45, 6 - pos % 7 + 0.45, "o", color=INK, ms=2.5)
            ax.set_xlim(0, (len(days) + w0) // 7 + 1)
        ax.set_ylim(0, 7)
        ax.set_yticks([i + 0.45 for i in range(7)], ["D", "S", "V", "J", "X", "M", "L"], fontsize=7)
        ax.set_xticks([])
        ax.set_title("Calendari de cansament (més fosc = més cansament; punt = avís de risc alt)", fontsize=9, loc="left", color=INK)
        for s in ax.spines.values():
            s.set_visible(False)

        # Fatigue and temperature: two charts sharing the same date axis (no dual axis)
        series = ch.get("cansancio_y_tmax") or []
        x = list(range(len(series)))
        a1 = fig.add_axes((0.08, 0.50, 0.86, 0.12))
        a2 = fig.add_axes((0.08, 0.37, 0.86, 0.11), sharex=a1)
        a1.plot(x, [p.get("cansancio") for p in series], color=ORANGE, lw=1.5)
        a1.axhline(7, ls="--", color=GRAY, lw=0.8)
        a1.set_ylim(0, 10)
        a1.set_title("Cansament (0-10)", fontsize=9, loc="left")
        a2.plot(x, [p.get("tmax") for p in series], color=BLUE, lw=1.5)
        a2.axhline(28, ls="--", color=GRAY, lw=0.8)
        a2.set_title("Temperatura màxima (°C) · gris = salt brusc > 6 °C", fontsize=9, loc="left")
        for i, p in enumerate(series):
            if p.get("salto_brusco"):
                for a in (a1, a2):
                    a.axvspan(i - 0.5, i + 0.5, color="#E6E2DD", lw=0)
        step = max(1, len(series) // 6)
        a2.set_xticks(x[::step], [p["fecha"][5:] for p in series][::step], fontsize=7)
        for a in (a1, a2):
            a.tick_params(labelsize=7)
            a.spines[["top", "right"]].set_visible(False)
        plt.setp(a1.get_xticklabels(), visible=False)

        # Triggers
        bars = ch.get("disparadores") or []
        a3 = fig.add_axes((0.30, 0.22, 0.62, 0.11))
        if bars:
            a3.barh([b["label"] for b in bars][::-1], [b["delta"] for b in bars][::-1], color=[ORANGE if b["delta"] > 0 else "#9AA5AD" for b in bars][::-1])
        a3.set_title("Què li fa pujar el cansament (punts de diferència)", fontsize=9, loc="left")
        a3.tick_params(labelsize=7)
        a3.spines[["top", "right"]].set_visible(False)

        # Talking points
        y = 0.17
        fig.text(0.06, y, "Per comentar a la visita", fontsize=10, weight="bold", color=INK)
        for i, t in enumerate((summary or report.get("talking_points") or [])[:5]):
            for j, line in enumerate(textwrap.wrap(f"{i + 1}. {t}", 110)):
                y -= 0.018
                fig.text(0.07 if j == 0 else 0.085, y, line, fontsize=8.5, color=INK)
        fig.text(0.06, 0.02, "Kairos no diagnostica: els brots es vigilen amb la regla de símptomes > 24 h i els confirma la unitat. "
                 "Referència de despesa SEN: 583-1.500 €/mes.", fontsize=7, color=GRAY)
        pdf.savefig(fig)
        plt.close(fig)
    return path
