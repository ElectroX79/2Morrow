"""
Propósito: Dibuja las gráficas del informe de visita (feedback del mentor) como PNG para mostrarlas en Flet con ft.Image.
    Cansancio y temperatura van en DOS gráficos apilados con el mismo eje de fechas (nunca dos ejes Y), con los días
    de salto brusco (> 6 °C) sombreados; dispersión con línea de tendencia; gasto mensual apilado con la banda SEN.
Dependencias / Tablas: matplotlib (backend Agg), numpy. Sin flet ni supabase. Consume la salida de kpis.visit_kpis()["charts"].
Contrato de Entrada/Salida: cansancio_y_tmax(charts) -> bytes | None; dispersion(charts, modo: str) -> bytes | None;
    gasto_mensual(charts) -> bytes | None   (PNG; None si no hay datos)
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

NARANJA, AZUL, GRIS, BANDA, REJILLA = "#C24E0C", "#257DE0", "#5F6E79", "#E7E4DF", "#EBE8E3"
CATS = ["#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC"]


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _estilo(ax) -> None:
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(REJILLA)
    ax.spines["bottom"].set_color(REJILLA)
    ax.tick_params(colors=GRIS, labelsize=9)
    ax.grid(axis="y", color=REJILLA, linewidth=1)


def cansancio_y_tmax(charts: dict) -> bytes | None:
    pts = charts.get("cansancio_y_tmax") or []
    if not pts:
        return None
    x = np.array([np.datetime64(p["fecha"]) for p in pts])
    fat = np.array([np.nan if p["cansancio"] is None else p["cansancio"] for p in pts], dtype=float)
    tmx = np.array([np.nan if p["tmax"] is None else p["tmax"] for p in pts], dtype=float)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True)
    for ax in (a1, a2):
        _estilo(ax)
        for p, xi in zip(pts, x):
            if p.get("salto_brusco"):
                ax.axvspan(xi - np.timedelta64(12, "h"), xi + np.timedelta64(12, "h"), color=BANDA, lw=0)
    a1.plot(x, fat, color=NARANJA, lw=2)
    a1.axhline(7, color=GRIS, lw=1.5, ls=(0, (6, 4)))
    a1.text(x[-1], 7.2, " día malo 7", color=GRIS, fontsize=9, ha="right")
    a1.set_ylim(0, 10)
    a1.set_title("Cansancio (0-10)", loc="left", fontsize=11, color="#1D2B36")
    a2.plot(x, tmx, color=AZUL, lw=2)
    a2.axhline(28, color=GRIS, lw=1.5, ls=(0, (6, 4)))
    a2.text(x[-1], 28.3, " 28 °C", color=GRIS, fontsize=9, ha="right")
    a2.set_title("Temperatura máxima (°C) · gris = salto brusco > 6 °C", loc="left", fontsize=11, color="#1D2B36")
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout()
    return _png(fig)


def dispersion(charts: dict, modo: str = "temp") -> bytes | None:
    pts = charts.get("dispersion_temp" if modo == "temp" else "dispersion_sueno") or []
    if len(pts) < 5:
        return None
    x = np.array([p["x"] for p in pts], float)
    y = np.array([p["y"] for p in pts], float)
    fig, ax = plt.subplots(figsize=(5, 3.6))
    _estilo(ax)
    ax.scatter(x, y, s=36, color=NARANJA, alpha=0.75, edgecolors="white", linewidths=1.5)
    b, a = np.polyfit(x, y, 1)
    xs = np.linspace(x.min(), x.max(), 20)
    ax.plot(xs, a + b * xs, color="#1D2B36", lw=2)
    ax.set_ylim(0, 10.5)
    ax.set_xlabel("Temperatura máxima de mañana (°C)" if modo == "temp" else "Horas de sueño", color=GRIS, fontsize=9)
    ax.set_ylabel("Cansancio del día siguiente", color=GRIS, fontsize=9)
    txt = f"+5 °C → {b * 5:+.1f} puntos" if modo == "temp" else f"−1 h de sueño → {-b:+.1f} puntos"
    ax.set_title(txt, loc="left", fontsize=10, color="#1D2B36")
    fig.tight_layout()
    return _png(fig)


def gasto_mensual(charts: dict) -> bytes | None:
    filas = charts.get("gasto_mensual") or []
    if not filas:
        return None
    cats = sorted({k for f in filas for k in f if k != "mes"})
    fig, ax = plt.subplots(figsize=(5, 3.6))
    _estilo(ax)
    lo, hi = charts.get("banda_sen", [583, 1500])
    ax.axhspan(lo, hi, color=BANDA, alpha=0.7, lw=0, label="Rango SEN")
    base = np.zeros(len(filas))
    for i, c in enumerate(cats):
        v = np.array([f.get(c) or 0 for f in filas], float)
        ax.bar([f["mes"] for f in filas], v, bottom=base, width=0.35, color=CATS[i % len(CATS)], label=c, edgecolor="white", linewidth=2)
        base += v
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    ax.set_ylabel("€ / mes", color=GRIS, fontsize=9)
    fig.tight_layout()
    return _png(fig)
