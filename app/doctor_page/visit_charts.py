"""Visit report charts as PNG (matplotlib, Agg backend)."""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ORANGE, BLUE, GRAY, BAND, GRID = "#C24E0C", "#006CB7", "#5F6E79", "#E7E4DF", "#EBE8E3"
PALETTE = ["#006CB7", "#F26A0F", "#00B894", "#F2A600", "#EE7FAC"]


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _style(ax) -> None:
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=GRAY, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=1)


def fatigue_and_tmax(charts: dict) -> bytes | None:
    points = charts.get("cansancio_y_tmax") or []
    if not points:
        return None
    x = np.array([np.datetime64(p["fecha"]) for p in points])
    fatigue = np.array([np.nan if p["cansancio"] is None else p["cansancio"] for p in points], dtype=float)
    tmax = np.array([np.nan if p["tmax"] is None else p["tmax"] for p in points], dtype=float)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True)
    for ax in (a1, a2):
        _style(ax)
        for p, xi in zip(points, x):
            if p.get("salto_brusco"):
                ax.axvspan(xi - np.timedelta64(12, "h"), xi + np.timedelta64(12, "h"), color=BAND, lw=0)
    a1.plot(x, fatigue, color=ORANGE, lw=2)
    a1.axhline(7, color=GRAY, lw=1.5, ls=(0, (6, 4)))
    a1.text(x[-1], 7.2, " dia dolent 7", color=GRAY, fontsize=9, ha="right")
    a1.set_ylim(0, 10)
    a1.set_title("Cansament (0-10)", loc="left", fontsize=11, color="#1D2B36")
    a2.plot(x, tmax, color=BLUE, lw=2)
    a2.axhline(28, color=GRAY, lw=1.5, ls=(0, (6, 4)))
    a2.text(x[-1], 28.3, " 28 °C", color=GRAY, fontsize=9, ha="right")
    a2.set_title("Temperatura màxima (°C) · gris = salt brusc > 6 °C", loc="left", fontsize=11, color="#1D2B36")
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout()
    return _png(fig)


def scatter(charts: dict, mode: str = "temp") -> bytes | None:
    points = charts.get("dispersion_temp" if mode == "temp" else "dispersion_sueno") or []
    if len(points) < 5:
        return None
    x = np.array([p["x"] for p in points], float)
    y = np.array([p["y"] for p in points], float)
    fig, ax = plt.subplots(figsize=(5, 3.6))
    _style(ax)
    ax.scatter(x, y, s=36, color=ORANGE, alpha=0.75, edgecolors="white", linewidths=1.5)
    b, a = np.polyfit(x, y, 1)
    xs = np.linspace(x.min(), x.max(), 20)
    ax.plot(xs, a + b * xs, color="#1D2B36", lw=2)
    ax.set_ylim(0, 10.5)
    ax.set_xlabel("Temperatura màxima de demà (°C)" if mode == "temp" else "Hores de son", color=GRAY, fontsize=9)
    ax.set_ylabel("Cansament de l'endemà", color=GRAY, fontsize=9)
    txt = f"+5 °C → {b * 5:+.1f} punts" if mode == "temp" else f"−1 h de son → {-b:+.1f} punts"
    ax.set_title(txt, loc="left", fontsize=10, color="#1D2B36")
    fig.tight_layout()
    return _png(fig)


def _two_panel(charts: dict, key: str, bottom_title: str, color: str,
               ylim: tuple[float, float] | None = None, hlines: tuple[float, ...] = (), bars: bool = False) -> bytes | None:
    series = charts.get("series") or []
    if len(series) < 5:
        return None
    x = np.array([np.datetime64(s["fecha"]) for s in series])
    fatigue = np.array([np.nan if s.get("cansancio") is None else s["cansancio"] for s in series], dtype=float)
    values = np.array([np.nan if s.get(key) is None else s[key] for s in series], dtype=float)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True)
    for ax in (a1, a2):
        _style(ax)
    a1.plot(x, fatigue, color=ORANGE, lw=2)
    a1.axhline(7, color=GRAY, lw=1.5, ls=(0, (6, 4)))
    a1.set_ylim(0, 10)
    a1.set_title("Cansament (0-10)", loc="left", fontsize=11, color="#1D2B36")
    if bars:
        a2.bar(x, values, width=0.8, color=color, edgecolor="white", linewidth=1)
    else:
        a2.plot(x, values, color=color, lw=2)
    for h in hlines:
        a2.axhline(h, color=GRAY, lw=1.2, ls=(0, (5, 4)))
    if ylim:
        a2.set_ylim(*ylim)
    a2.set_title(bottom_title, loc="left", fontsize=11, color="#1D2B36")
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout()
    return _png(fig)


def sleep_and_fatigue(charts: dict) -> bytes | None:
    return _two_panel(charts, "horas_sueno", "Hores de son (h) · línia 6 h i 7 h", BLUE, (0, 10), (6, 7))


def stress_and_fatigue(charts: dict) -> bytes | None:
    return _two_panel(charts, "nivel_estres", "Estrès (0-3)", "#8E44AD", (0, 3), (2,))


def steps_and_fatigue(charts: dict) -> bytes | None:
    return _two_panel(charts, "variacion_pasos_pct", "Variació de passos respecte a l'habitual (%)", "#16A085", None, (0,))


def symptom_burden(charts: dict) -> bytes | None:
    return _two_panel(charts, "n_sintomas", "Nombre de símptomes registrats", "#C0392B", (0, 8), (), bars=True)


def weekly_bad_days(charts: dict) -> bytes | None:
    series = charts.get("series") or []
    if len(series) < 7:
        return None
    weeks: dict[str, list[int]] = {}
    for row in series:
        try:
            day = np.datetime64(row["fecha"]).astype("datetime64[D]").astype(object)
            iso = day.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        except (TypeError, ValueError):
            continue
        bucket = weeks.setdefault(key, [0, 0])
        bucket[1] += 1
        if row.get("cansancio") is not None and row["cansancio"] >= 7:
            bucket[0] += 1
    labels = list(weeks)[-12:]
    if not labels:
        return None
    bad = [weeks[k][0] for k in labels]
    total = [weeks[k][1] for k in labels]
    fig, ax = plt.subplots(figsize=(10, 3.4))
    _style(ax)
    ax.bar(labels, bad, color=ORANGE, label="Dies dolents (cansament ≥ 7)")
    ax.plot(labels, total, color=GRAY, marker="o", lw=1.5, label="Dies registrats")
    ax.set_ylim(0, 7.5)
    ax.set_ylabel("Dies", color=GRAY, fontsize=9)
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    fig.tight_layout()
    return _png(fig)


def monthly_expense(charts: dict) -> bytes | None:
    rows = charts.get("gasto_mensual") or []
    if not rows:
        return None
    categories = sorted({k for f in rows for k in f if k != "mes"})
    fig, ax = plt.subplots(figsize=(5, 3.6))
    _style(ax)
    low, high = charts.get("banda_sen", [583, 1500])
    ax.axhspan(low, high, color=BAND, alpha=0.7, lw=0, label="Rang SEN")
    base = np.zeros(len(rows))
    for i, c in enumerate(categories):
        v = np.array([f.get(c) or 0 for f in rows], float)
        ax.bar([f["mes"] for f in rows], v, bottom=base, width=0.35, color=PALETTE[i % len(PALETTE)], label=c, edgecolor="white", linewidth=2)
        base += v
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    ax.set_ylabel("€ / mes", color=GRAY, fontsize=9)
    fig.tight_layout()
    return _png(fig)
