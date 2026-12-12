"""
Propósito:
    KPIs de la visita (los que pidió el mentor, Aleix Fontanals) para el periodo entre dos visitas
    (por defecto 90 días), los datos de sus gráficas y 2-3 puntos para hablar en la consulta.
    Son cifras para el médico; al paciente se le enseñan en palabras.

Dependencias / Tablas:
    numpy, pandas. No importa flet ni supabase.
    Entrada principal: filas diarias de UN paciente con las columnas de dataset_kairos.csv
    (fecha, cansancio, horas_sueno, nivel_estres, variacion_pasos_pct, temperatura_c, síntomas...).
    Opcionales (si la app los guarda en LogPatient): predicciones, gastos, cuestionarios e impacto funcional.
    Si no hay, esos KPIs salen None.

Contrato de Entrada/Salida:
    visit_kpis(days: list[dict], end_date: str | None = None, period_days: int = 90,
               predictions: list[dict] | None = None,    # {"fecha": día predicho, "risk": "alto"|"medio"|"bajo"}
               expenses: list[dict] | None = None,       # {"fecha", "categoria", "importe_eur"}
               questionnaires: list[dict] | None = None, # {"fecha", "mfis5"?, "fss"?, "eq5d_vas"?, "barthel"?}
               functional: list[dict] | None = None      # {"fecha", "trabajo_perdido": 0/1, "planes_cancelados": n}
               ) -> dict  {"period", "kpis", "charts", "talking_points"}   (todo serializable a JSON)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

BAD = 7.0              # día malo = cansancio >= 7/10
HOT, JUMP = 28.0, 6.0  # Uhthoff: Tmax > 28 °C o salto > 6 °C
SHORT_SLEEP = 6.0
SEN_EUR_MONTH = (583.0, 1500.0)  # SEN: 7.000-18.000 €/año de gasto de bolsillo
SYMPTOMS = ["vision_borrosa", "dolor_ocular", "diplopia", "parestesias", "debilidad_motora", "mareo_inestabilidad", "problemas_vejiga", "boira_mental"]
TRIGGERS = {"poco_sueno": "Dormir poco (< 6 h)", "calor": "Calor o cambio brusco de temperatura",
            "estres": "Estrés alto", "pasarse": "Pasarse de actividad el día antes", "sintomas": "Días con síntomas"}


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
        return {"period": None, "kpis": {}, "charts": {}, "talking_points": ["Sin registros en el periodo."]}
    df = df.sort_values("fecha").drop_duplicates("fecha", keep="last")
    end = pd.Timestamp(end_date) if end_date else pd.to_datetime(df.fecha).max()
    start = end - pd.Timedelta(days=period_days - 1)
    p_start, p_end = start - pd.Timedelta(days=period_days), start - pd.Timedelta(days=1)

    cal = pd.DataFrame({"fecha": pd.date_range(p_start, end).strftime("%Y-%m-%d")}).merge(df, on="fecha", how="left")
    for c in ["horas_sueno", "nivel_estres", "variacion_pasos_pct", "temperatura_c"] + SYMPTOMS:
        if c not in cal:
            cal[c] = np.nan
    cal["n_sintomas"] = cal[SYMPTOMS].sum(axis=1, min_count=1)
    cal["cansancio_manana"] = cal.cansancio.shift(-1)
    cal["salto"] = cal.temperatura_c - cal.temperatura_c.shift(1)
    cal["calor"] = (cal.temperatura_c > HOT) | (cal.salto.abs() > JUMP)
    cal["malo"] = cal.cansancio >= BAD
    cur, prv = _in(cal, start, end).copy(), _in(cal, p_start, p_end)
    logged = cur.cansancio.notna()
    months = period_days / 30.4

    nb, nbp = int(cur.malo.sum()), int(prv.malo.sum())
    bm, bmp = _f(nb / months), (_f(nbp / months) if prv.cansancio.notna().any() else None)
    trend = None if bmp is None else ("mejor" if bm < bmp - 0.5 else "peor" if bm > bmp + 0.5 else "igual")
    best = run = 0
    for b in cur.malo.fillna(False):
        run = run + 1 if b else 0
        best = max(best, run)

    trig = {"poco_sueno": _diff(cur, cur.horas_sueno < SHORT_SLEEP, "cansancio_manana"),
            "calor": _diff(cur, cur.calor, "cansancio"),
            "estres": _diff(cur, cur.nivel_estres >= 2, "cansancio_manana"),
            "pasarse": _diff(cur, cur.variacion_pasos_pct > 20, "cansancio_manana"),
            "sintomas": _diff(cur, cur.n_sintomas > 0, "cansancio")}
    bars = sorted([{"key": k, "label": TRIGGERS[k], "delta": v} for k, v in trig.items() if v is not None], key=lambda r: -r["delta"])
    main = bars[0] if bars and bars[0]["delta"] > 0.3 else None

    conf, alert_day = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}, {}
    pr = _in(pd.DataFrame(predictions or []), start, end)
    if not pr.empty:
        truth = dict(zip(cur.fecha, cur.cansancio))
        for d, risk in zip(pr.fecha, pr.risk):
            alert_day[d] = risk
            f = truth.get(d)
            if f is None or pd.isna(f):
                continue
            a, b = risk == "alto", f >= BAD
            conf["tp" if a and b else "fp" if a else "fn" if b else "tn"] += 1

    fu = _in(pd.DataFrame(functional or []), start, end)
    ex = _in(pd.DataFrame(expenses or []), start, end)
    cost_rows, cost_month, by_cat = [], None, {}
    if not ex.empty:
        ex = ex.assign(mes=ex.fecha.str[:7])
        pv = ex.pivot_table(index="mes", columns="categoria", values="importe_eur", aggfunc="sum").fillna(0)
        cost_rows = [{"mes": m, **{c: _f(v) for c, v in r.items()}} for m, r in pv.iterrows()]
        cost_month = _f(pv.sum(axis=1).mean())
        by_cat = {c: _f(v) for c, v in pv.mean().sort_values(ascending=False).items()}
    q_last: dict[str, dict] = {}
    qs = pd.DataFrame(questionnaires or [])
    for k in ["mfis5", "fss", "eq5d_vas", "barthel", "hads_d"]:
        if not qs.empty and k in qs:
            s = qs[["fecha", k]].dropna().sort_values("fecha")
            s = s[pd.to_datetime(s.fecha) <= end]
            if not s.empty:
                q_last[k] = {"valor": _f(s[k].iloc[-1]), "fecha": s.fecha.iloc[-1], "anterior": _f(s[k].iloc[-2]) if len(s) > 1 else None}

    sl = cur.horas_sueno.dropna()
    k = {"dias_malos": nb, "dias_malos_pct": _f(100 * nb / logged.sum()) if logged.any() else None,
         "dias_malos_mes": bm, "dias_malos_mes_antes": bmp, "tendencia": trend,
         "cansancio_media": _f(cur.cansancio.mean()), "cansancio_sd": _f(cur.cansancio.std()), "racha_mas_larga": best,
         "sensibilidad_calor": trig["calor"],
         "sueno_media_h": _f(sl.mean()), "noches_menos_6h_pct": _f(100 * (sl < SHORT_SLEEP).mean()) if len(sl) else None,
         "cansancio_tras_dormir_poco": _f(cur.loc[cur.horas_sueno < SHORT_SLEEP, "cansancio_manana"].mean()),
         "cansancio_tras_dormir_bien": _f(cur.loc[cur.horas_sueno >= 7, "cansancio_manana"].mean()),
         "disparador_principal": main,
         "avisos_acertados_pct": _f(100 * conf["tp"] / (conf["tp"] + conf["fp"])) if conf["tp"] + conf["fp"] else None,
         "dias_malos_sin_aviso_pct": _f(100 * conf["fn"] / (conf["tp"] + conf["fn"])) if conf["tp"] + conf["fn"] else None,
         "adherencia_pct": _f(100 * logged.sum() / len(cur)),
         "dias_trabajo_perdidos": int(fu.get("trabajo_perdido", pd.Series(dtype=float)).fillna(0).sum()) if not fu.empty else None,
         "planes_cancelados": int(fu.get("planes_cancelados", pd.Series(dtype=float)).fillna(0).sum()) if not fu.empty else None,
         "gasto_eur_mes": cost_month, "gasto_por_categoria": by_cat, "rango_sen_eur_mes": list(SEN_EUR_MONTH),
         "cuestionarios": q_last}

    charts = {
        "calendario": [{"fecha": d, "cansancio": _f(f), "aviso": alert_day.get(d)} for d, f in zip(cur.fecha, cur.cansancio)],
        "cansancio_y_tmax": [{"fecha": d, "cansancio": _f(f), "tmax": _f(t), "salto_brusco": bool(abs(j) > JUMP) if j == j else False}
                             for d, f, t, j in zip(cur.fecha, cur.cansancio, cur.temperatura_c, cur.salto)],
        "dispersion_temp": [{"x": _f(t), "y": _f(f)} for t, f in zip(cur.temperatura_c.shift(-1), cur.cansancio_manana) if t == t and f == f],
        "dispersion_sueno": [{"x": _f(s), "y": _f(f)} for s, f in zip(cur.horas_sueno, cur.cansancio_manana) if s == s and f == f],
        "disparadores": bars, "matriz_avisos": conf, "gasto_mensual": cost_rows, "banda_sen": list(SEN_EUR_MONTH)}

    tp = []
    if trend:
        tp.append(f"Días malos: {bm:.1f} al mes (antes {bmp:.1f}); va {trend}.")
    if main:
        tp.append(f"Su disparador principal es «{main['label']}» (+{main['delta']} puntos de cansancio).")
    if k["sensibilidad_calor"] and k["sensibilidad_calor"] > 0.7 and (not main or main["key"] != "calor"):
        tp.append(f"Sensible al calor: +{k['sensibilidad_calor']} puntos con > 28 °C o salto > 6 °C. Revisar climatización y horarios.")
    if k["noches_menos_6h_pct"] and k["noches_menos_6h_pct"] > 25:
        tp.append(f"Duerme menos de 6 h el {k['noches_menos_6h_pct']:.0f} % de las noches.")
    if cost_month and cost_month > SEN_EUR_MONTH[0]:
        tp.append(f"Gasto de bolsillo ~{round(cost_month)} €/mes (rango SEN): valorar trabajo social.")
    if k["adherencia_pct"] is not None and k["adherencia_pct"] < 60:
        tp.insert(0, f"Solo registra el {k['adherencia_pct']:.0f} % de los días: datos menos fiables.")
    return {"period": {"inicio": start.strftime("%Y-%m-%d"), "fin": end.strftime("%Y-%m-%d"), "dias": period_days},
            "kpis": k, "charts": charts, "talking_points": tp[:3] or ["Periodo estable, sin cambios relevantes."]}
