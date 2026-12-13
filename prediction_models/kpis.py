"""KPIs, chart data and talking points for the visit report."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

BAD = 7.0              # bad day = fatigue >= 7/10
HOT, JUMP = 28.0, 6.0  # Uhthoff: Tmax > 28 °C or jump > 6 °C
SHORT_SLEEP = 6.0
SEN_EUR_MONTH = (583.0, 1500.0)  # SEN: 7,000-18,000 €/year out-of-pocket expenses
SYMPTOMS = ["vision_borrosa", "dolor_ocular", "diplopia", "parestesias", "debilidad_motora", "mareo_inestabilidad", "problemas_vejiga", "boira_mental"]
TRIGGERS = {"poco_sueno": "Dormir poc (< 6 h)", "calor": "Calor o canvi brusc de temperatura",
            "estres": "Estrès alt", "pasarse": "Passar-se d'activitat el dia abans", "sintomas": "Dies amb símptomes"}


def _f(x) -> float | None:
    try:
        x = float(x)
        return None if math.isnan(x) else round(x, 2)
    except (TypeError, ValueError):
        return None


def _diff(df: pd.DataFrame, mask: pd.Series, col: str) -> float | None:
    a, b = df.loc[mask, col].dropna(), df.loc[~mask, col].dropna()
    return _f(a.mean() - b.mean()) if len(a) >= 3 and len(b) >= 3 else None


def _in(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    d = pd.to_datetime(df.fecha)
    return df[(d >= start) & (d <= end)]


def visit_kpis(days: list[dict], end_date: str | None = None, period_days: int = 90,
               predictions: list[dict] | None = None, expenses: list[dict] | None = None,
               questionnaires: list[dict] | None = None, functional: list[dict] | None = None) -> dict:
    df = pd.DataFrame(days)
    if df.empty or "cansancio" not in df:
        return {"period": None, "kpis": {}, "charts": {}, "talking_points": ["Sense registres en el període."]}
    df = df.sort_values("fecha").drop_duplicates("fecha", keep="last")
    end = pd.Timestamp(end_date) if end_date else pd.to_datetime(df.fecha).max()
    start = end - pd.Timedelta(days=period_days - 1)
    p_start, p_end = start - pd.Timedelta(days=period_days), start - pd.Timedelta(days=1)

    calendar = pd.DataFrame({"fecha": pd.date_range(p_start, end).strftime("%Y-%m-%d")}).merge(df, on="fecha", how="left")
    for c in ["horas_sueno", "nivel_estres", "variacion_pasos_pct", "temperatura_c"] + SYMPTOMS:
        if c not in calendar:
            calendar[c] = np.nan
    calendar["n_sintomas"] = calendar[SYMPTOMS].sum(axis=1, min_count=1)
    calendar["cansancio_manana"] = calendar.cansancio.shift(-1)
    calendar["jump"] = calendar.temperatura_c - calendar.temperatura_c.shift(1)
    calendar["hot"] = (calendar.temperatura_c > HOT) | (calendar.jump.abs() > JUMP)
    calendar["bad"] = calendar.cansancio >= BAD
    current, previous = _in(calendar, start, end).copy(), _in(calendar, p_start, p_end)
    logged = current.cansancio.notna()
    months = period_days / 30.4

    bad_days, bad_days_prev = int(current.bad.sum()), int(previous.bad.sum())
    bad_per_month, bad_per_month_prev = _f(bad_days / months), (_f(bad_days_prev / months) if previous.cansancio.notna().any() else None)
    trend = None if bad_per_month_prev is None else ("mejor" if bad_per_month < bad_per_month_prev - 0.5 else "peor" if bad_per_month > bad_per_month_prev + 0.5 else "igual")
    longest_streak = run = 0
    for b in current.bad.fillna(False):
        run = run + 1 if b else 0
        longest_streak = max(longest_streak, run)

    triggers = {"poco_sueno": _diff(current, current.horas_sueno < SHORT_SLEEP, "cansancio_manana"),
                "calor": _diff(current, current.hot, "cansancio"),
                "estres": _diff(current, current.nivel_estres >= 2, "cansancio_manana"),
                "pasarse": _diff(current, current.variacion_pasos_pct > 20, "cansancio_manana"),
                "sintomas": _diff(current, current.n_sintomas > 0, "cansancio")}
    bars = sorted([{"key": k, "label": TRIGGERS[k], "delta": v} for k, v in triggers.items() if v is not None], key=lambda r: -r["delta"])
    main = bars[0] if bars and bars[0]["delta"] > 0.3 else None

    alerts_confusion, alert_day = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}, {}
    pr = _in(pd.DataFrame(predictions or []), start, end)
    if not pr.empty:
        truth = dict(zip(current.fecha, current.cansancio))
        for d, risk in zip(pr.fecha, pr.risk):
            alert_day[d] = risk
            f = truth.get(d)
            if f is None or pd.isna(f):
                continue
            a, b = risk == "alto", f >= BAD
            alerts_confusion["tp" if a and b else "fp" if a else "fn" if b else "tn"] += 1

    fu = _in(pd.DataFrame(functional or []), start, end)
    ex = _in(pd.DataFrame(expenses or []), start, end)
    cost_rows, cost_month, cost_avg, by_cat = [], None, None, {}
    if not ex.empty:
        ex = ex.assign(mes=ex.fecha.str[:7])
        pv = ex.pivot_table(index="mes", columns="categoria", values="importe_eur", aggfunc="sum").fillna(0)
        cost_rows = [{"mes": m, **{c: _f(v) for c, v in r.items()}} for m, r in pv.iterrows()]
        totals = pv.sum(axis=1).sort_index()
        cost_month = _f(totals.iloc[-1]) if len(totals) else None
        cost_avg = _f(totals.mean()) if len(totals) else None
        by_cat = {c: _f(v) for c, v in pv.mean().sort_values(ascending=False).items()}
    q_last: dict[str, dict] = {}
    qs = pd.DataFrame(questionnaires or [])
    for k in ["mfis5", "fss", "eq5d_vas", "barthel", "hads_d"]:
        if not qs.empty and k in qs:
            s = qs[["fecha", k]].dropna().sort_values("fecha")
            s = s[pd.to_datetime(s.fecha) <= end]
            if not s.empty:
                q_last[k] = {"valor": _f(s[k].iloc[-1]), "fecha": s.fecha.iloc[-1], "anterior": _f(s[k].iloc[-2]) if len(s) > 1 else None}

    sleep = current.horas_sueno.dropna()
    kpis = {"dias_malos": bad_days, "dias_malos_pct": _f(100 * bad_days / logged.sum()) if logged.any() else None,
            "dias_malos_mes": bad_per_month, "dias_malos_mes_antes": bad_per_month_prev, "tendencia": trend,
            "cansancio_media": _f(current.cansancio.mean()), "cansancio_sd": _f(current.cansancio.std()), "racha_mas_larga": longest_streak,
            "sensibilidad_calor": triggers["calor"],
            "sueno_media_h": _f(sleep.mean()), "noches_menos_6h_pct": _f(100 * (sleep < SHORT_SLEEP).mean()) if len(sleep) else None,
            "cansancio_tras_dormir_poco": _f(current.loc[current.horas_sueno < SHORT_SLEEP, "cansancio_manana"].mean()),
            "cansancio_tras_dormir_bien": _f(current.loc[current.horas_sueno >= 7, "cansancio_manana"].mean()),
            "disparador_principal": main,
            "avisos_acertados_pct": _f(100 * alerts_confusion["tp"] / (alerts_confusion["tp"] + alerts_confusion["fp"])) if alerts_confusion["tp"] + alerts_confusion["fp"] else None,
            "dias_malos_sin_aviso_pct": _f(100 * alerts_confusion["fn"] / (alerts_confusion["tp"] + alerts_confusion["fn"])) if alerts_confusion["tp"] + alerts_confusion["fn"] else None,
            "adherencia_pct": _f(100 * logged.sum() / len(current)),
            "dias_trabajo_perdidos": int(fu.get("trabajo_perdido", pd.Series(dtype=float)).fillna(0).sum()) if not fu.empty else None,
            "planes_cancelados": int(fu.get("planes_cancelados", pd.Series(dtype=float)).fillna(0).sum()) if not fu.empty else None,
            "gasto_eur_mes": cost_month, "gasto_media_mes": cost_avg, "gasto_por_categoria": by_cat, "rango_sen_eur_mes": list(SEN_EUR_MONTH),
            "cuestionarios": q_last}

    charts = {
        "series": [{"fecha": d, "cansancio": _f(f), "horas_sueno": _f(s), "nivel_estres": _f(e),
                    "variacion_pasos_pct": _f(p), "n_sintomas": int(n) if n == n else 0}
                   for d, f, s, e, p, n in zip(current.fecha, current.cansancio, current.horas_sueno,
                                               current.nivel_estres, current.variacion_pasos_pct, current.n_sintomas)],
        "calendario": [{"fecha": d, "cansancio": _f(f), "aviso": alert_day.get(d)} for d, f in zip(current.fecha, current.cansancio)],
        "cansancio_y_tmax": [{"fecha": d, "cansancio": _f(f), "tmax": _f(t), "salto_brusco": bool(abs(j) > JUMP) if j == j else False}
                             for d, f, t, j in zip(current.fecha, current.cansancio, current.temperatura_c, current.jump)],
        "dispersion_temp": [{"x": _f(t), "y": _f(f)} for t, f in zip(current.temperatura_c.shift(-1), current.cansancio_manana) if t == t and f == f],
        "dispersion_sueno": [{"x": _f(s), "y": _f(f)} for s, f in zip(current.horas_sueno, current.cansancio_manana) if s == s and f == f],
        "disparadores": bars, "matriz_avisos": alerts_confusion, "gasto_mensual": cost_rows, "banda_sen": list(SEN_EUR_MONTH)}

    trend_labels = {"mejor": "millor", "peor": "pitjor", "igual": "igual"}
    tp = []
    if trend:
        tp.append(f"Dies dolents: {bad_per_month:.1f} al mes (abans {bad_per_month_prev:.1f}); va {trend_labels[trend]}.")
    if main:
        tp.append(f"El seu desencadenant principal és «{main['label']}» (+{main['delta']} punts de cansament).")
    if kpis["sensibilidad_calor"] and kpis["sensibilidad_calor"] > 0.7 and (not main or main["key"] != "calor"):
        tp.append(f"Sensible a la calor: +{kpis['sensibilidad_calor']} punts amb > 28 °C o salt > 6 °C. Revisa la climatització i els horaris.")
    if kpis["noches_menos_6h_pct"] and kpis["noches_menos_6h_pct"] > 25:
        tp.append(f"Dorm menys de 6 h el {kpis['noches_menos_6h_pct']:.0f} % de les nits.")
    if cost_month and cost_month > SEN_EUR_MONTH[0]:
        tp.append(f"Despesa de butxaca ~{round(cost_month)} €/mes (rang SEN): valora treball social.")
    if kpis["adherencia_pct"] is not None and kpis["adherencia_pct"] < 60:
        tp.insert(0, f"Només registra el {kpis['adherencia_pct']:.0f} % dels dies: dades menys fiables.")
    return {"period": {"inicio": start.strftime("%Y-%m-%d"), "fin": end.strftime("%Y-%m-%d"), "dias": period_days},
            "kpis": kpis, "charts": charts, "talking_points": tp[:3] or ["Període estable, sense canvis rellevants."]}
