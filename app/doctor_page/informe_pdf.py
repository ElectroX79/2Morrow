"""
Propósito: Ficha resumen de UNA página para la visita en PDF (feedback del mentor): 4 cifras clave, calendario de
    cansancio con avisos, cansancio y temperatura, desencadenantes y 2-3 puntos para comentar con el paciente.
Dependencias / Tablas: matplotlib (backend Agg, PdfPages). Sin flet ni supabase. No lee tablas: recibe el informe ya calculado.
Contrato de Entrada/Salida:
    generar_pdf(nombre: str, inf: dict, resumen: list[str], ruta: pathlib.Path) -> pathlib.Path
        inf = salida de kairos_service.informe_visita ; devuelve la ruta del PDF escrito
"""
from __future__ import annotations

import textwrap
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

NARANJA, TINTA, GRIS, AZUL = "#E8701A", "#1D2B36", "#5F6E79", "#2F6DB5"
BINS = [(3, "#FDE4D0"), (5, "#F8BB8A"), (7, "#EF8A45"), (9, "#C95A14"), (11, "#7D3405")]


def _color(f: float | None) -> str:
    return "#F1EFEC" if f is None else next(c for lim, c in BINS if f < lim)


def generar_pdf(nombre: str, inf: dict, resumen: list[str], ruta: Path) -> Path:
    k, ch, per = inf.get("kpis") or {}, inf.get("charts") or {}, inf.get("period") or {}
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(ruta) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))  # A4
        fig.text(0.06, 0.965, f"Kairos · Informe de visita · {nombre}", fontsize=16, weight="bold", color=TINTA)
        fig.text(0.06, 0.945, f"Periodo {per.get('inicio', '')} a {per.get('fin', '')} · día malo = cansancio ≥ 7/10 · generado el {date.today():%d/%m/%Y}",
                 fontsize=8.5, color=GRIS)
        trig = k.get("disparador_principal")
        cifras = [("Días malos/mes", f"{k.get('dias_malos_mes', 0):.1f}"),
                  ("Tendencia", {"mejor": "Mejor", "peor": "Peor", "igual": "Igual"}.get(k.get("tendencia") or "", "—")),
                  ("Desencadenante", trig["label"] if trig else "Sin uno claro"),
                  ("Gasto/mes", f"{k['gasto_eur_mes']:.0f} €" if k.get("gasto_eur_mes") else "—")]
        for i, (t, v) in enumerate(cifras):
            x = 0.06 + i * 0.225
            fig.patches.append(plt.Rectangle((x, 0.855), 0.21, 0.07, transform=fig.transFigure, facecolor="#FAF8F5", edgecolor=NARANJA, lw=1))
            fig.text(x + 0.01, 0.905, t, fontsize=8, color=GRIS)
            fig.text(x + 0.01, 0.868, textwrap.shorten(v, 26), fontsize=12 if len(v) < 14 else 9, weight="bold", color=TINTA)

        # Calendario (semanas en columnas)
        dias = ch.get("calendario") or []
        ax = fig.add_axes((0.06, 0.66, 0.88, 0.17))
        if dias:
            w0 = date.fromisoformat(dias[0]["fecha"]).weekday()
            for i, d in enumerate(dias):
                pos = i + w0
                ax.add_patch(plt.Rectangle((pos // 7, 6 - pos % 7), 0.9, 0.9, color=_color(d.get("cansancio"))))
                if d.get("aviso") == "alto":
                    ax.plot(pos // 7 + 0.45, 6 - pos % 7 + 0.45, "o", color=TINTA, ms=2.5)
            ax.set_xlim(0, (len(dias) + w0) // 7 + 1)
        ax.set_ylim(0, 7)
        ax.set_yticks([i + 0.45 for i in range(7)], ["D", "S", "V", "J", "X", "M", "L"], fontsize=7)
        ax.set_xticks([])
        ax.set_title("Calendario de cansancio (más oscuro = más cansancio; punto = aviso de riesgo alto)", fontsize=9, loc="left", color=TINTA)
        for s in ax.spines.values():
            s.set_visible(False)

        # Cansancio y temperatura: dos gráficos con el mismo eje de fechas (no doble eje)
        serie = ch.get("cansancio_y_tmax") or []
        x = list(range(len(serie)))
        a1 = fig.add_axes((0.08, 0.50, 0.86, 0.12))
        a2 = fig.add_axes((0.08, 0.37, 0.86, 0.11), sharex=a1)
        a1.plot(x, [p.get("cansancio") for p in serie], color=NARANJA, lw=1.5)
        a1.axhline(7, ls="--", color=GRIS, lw=0.8)
        a1.set_ylim(0, 10)
        a1.set_title("Cansancio (0-10)", fontsize=9, loc="left")
        a2.plot(x, [p.get("tmax") for p in serie], color=AZUL, lw=1.5)
        a2.axhline(28, ls="--", color=GRIS, lw=0.8)
        a2.set_title("Temperatura máxima (°C) · gris = salto brusco > 6 °C", fontsize=9, loc="left")
        for i, p in enumerate(serie):
            if p.get("salto_brusco"):
                for a in (a1, a2):
                    a.axvspan(i - 0.5, i + 0.5, color="#E6E2DD", lw=0)
        step = max(1, len(serie) // 6)
        a2.set_xticks(x[::step], [p["fecha"][5:] for p in serie][::step], fontsize=7)
        for a in (a1, a2):
            a.tick_params(labelsize=7)
            a.spines[["top", "right"]].set_visible(False)
        plt.setp(a1.get_xticklabels(), visible=False)

        # Desencadenantes
        bars = ch.get("disparadores") or []
        a3 = fig.add_axes((0.30, 0.22, 0.62, 0.11))
        if bars:
            a3.barh([b["label"] for b in bars][::-1], [b["delta"] for b in bars][::-1], color=[NARANJA if b["delta"] > 0 else "#9AA5AD" for b in bars][::-1])
        a3.set_title("Qué le sube el cansancio (puntos de diferencia)", fontsize=9, loc="left")
        a3.tick_params(labelsize=7)
        a3.spines[["top", "right"]].set_visible(False)

        # Puntos para comentar
        y = 0.17
        fig.text(0.06, y, "Para comentar en la visita", fontsize=10, weight="bold", color=TINTA)
        for i, t in enumerate((resumen or inf.get("talking_points") or [])[:5]):
            for j, linea in enumerate(textwrap.wrap(f"{i + 1}. {t}", 110)):
                y -= 0.018
                fig.text(0.07 if j == 0 else 0.085, y, linea, fontsize=8.5, color=TINTA)
        fig.text(0.06, 0.02, "Kairos no diagnostica: los brotes se vigilan con la regla de síntomas > 24 h y los confirma la unidad. "
                 "Referencia de gasto SEN: 583-1.500 €/mes.", fontsize=7, color=GRIS)
        pdf.savefig(fig)
        plt.close(fig)
    return ruta
