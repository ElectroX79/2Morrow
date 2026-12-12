"""
Propósito:
    Pestaña "Informe de visita" del médico (feedback del mentor Aleix Fontanals): para el periodo entre visitas,
    4 cifras clave, 2-3 puntos para hablar, calendario de cansancio con los avisos, cansancio y temperatura,
    qué pasa al día siguiente, disparadores, aciertos de los avisos, gasto frente a la SEN y cuestionarios.
    Kairos no diagnostica: un síntoma > 24 h es "posible brote" y lo confirma la unidad.

    Incluye el resumen automático, un asistente para preguntar por los datos (por reglas, sin IA externa) y la
    ficha de una página en PDF.

Dependencias / Tablas: flet, theme_kairos, doctor_page.kairos_pacientes (Doc-Patient, Users, LogPatient, Ficha),
    doctor_page.graficas_visita (matplotlib), doctor_page.informe_pdf, kairos_service (informe_visita, resumen_visita,
    responder_pregunta). Escribe el PDF en app/assets/informes/ (servido por Flet en /informes/...).
Contrato de Entrada/Salida:
    VisitaDoctor(app) -> build() -> ft.Control      app: GeneralManagerDoctor (page, db, perfil)
    seleccionar(uuid_paciente: str) -> None   (lo llaman el Semáforo y la Ficha)
"""
from __future__ import annotations

import flet as ft

import theme_kairos as K
import re
import unicodedata
from pathlib import Path

from doctor_page import graficas_visita as G
from doctor_page.informe_pdf import generar_pdf
from doctor_page.kairos_pacientes import cuestionarios_de, paciente_completo
from kairos_data import pacientes_del_medico
from kairos_service import informe_visita, resumen_visita, responder_pregunta

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SUGERENCIAS = ["¿Cómo duerme?", "¿Le afecta el calor?", "¿Aciertan los avisos?", "¿Cuánto gasta?"]

BINS = [(3, "#FDE4D0", "Muy poco"), (5, "#F8BB8A", "Poco"), (7, "#EF8A45", "Algo"), (9, "#C95A14", "Bastante"), (11, "#7D3405", "Muchísimo")]
SIN_REGISTRO = "#F1EFEC"
CUEST = [("mfis5", "MFIS-5 (0-20, más = más fatiga) · mensual"), ("fss", "FSS (1-7) · mensual"), ("eq5d_vas", "EQ-5D EVA (0-100, más = mejor) · cada 3 meses"),
         ("barthel", "Barthel (0-100) · cada 3 meses"), ("hads_d", "HADS depresión (0-21; ≥ 8 posible depresión) · cada 3 meses")]


def _color(f: float | None) -> str:
    if f is None:
        return SIN_REGISTRO
    return next(c for lim, c, _ in BINS if f < lim)


class VisitaDoctor:
    def __init__(self, app) -> None:
        self.app, self.db, self.perfil = app, app.db, app.perfil
        self.uuid_pac: str | None = None
        self.paciente: dict | None = None
        self.periodo: int = 90
        self.modo_disp: str = "temp"
        self.raiz = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=20, vertical=16))
        self._pacientes: list[dict] = []
        self.chat: list[tuple[str, str]] = []
        self.pregunta = ft.TextField(label="Pregunta por los datos de este paciente", text_size=15, expand=True, on_submit=self._preguntar)
        self.pdf_estado = ""

    def seleccionar(self, uuid_paciente: str | None) -> None:
        self.uuid_pac, self.paciente, self.chat, self.pdf_estado, self.pdf_url = uuid_paciente, None, [], "", None

    # ---------- piezas ----------
    @staticmethod
    def _hero(etiqueta: str, valor: str, sub: str, color: str = K.TINTA) -> ft.Container:
        return ft.Container(expand=True, bgcolor="white", border_radius=16, padding=16, border=ft.Border(top=ft.BorderSide(4, K.NARANJA)),
                            content=ft.Column([ft.Text(etiqueta, size=13, color=K.GRIS, weight=ft.FontWeight.W_600),
                                               ft.Text(valor, size=24, weight=ft.FontWeight.BOLD, color=color),
                                               ft.Text(sub, size=12, color=K.GRIS)], spacing=4, tight=True))

    @staticmethod
    def _calendario(charts: dict) -> ft.Control:
        dias = charts.get("calendario") or []
        cols: list[ft.Control] = []
        col: list[ft.Control] = []
        import datetime as dt
        if dias:
            primero = dt.date.fromisoformat(dias[0]["fecha"]).weekday()
            col = [ft.Container(width=18, height=18) for _ in range(primero)]
        for d in dias:
            f = d.get("cansancio")
            alerta = d.get("aviso") == "alto"
            tip = f"{d['fecha']} · {'sin registro' if f is None else f'cansancio {f:.0f}/10'}{' · aviso de riesgo alto' if alerta else ''}"
            col.append(ft.Container(width=18, height=18, border_radius=4, bgcolor=_color(f), tooltip=tip, alignment=ft.Alignment(0, 0),
                                    content=ft.Container(width=7, height=7, border_radius=4, bgcolor=K.TINTA, border=ft.Border.all(1.5, "white")) if alerta else None))
            if len(col) == 7:
                cols.append(ft.Column(col, spacing=3))
                col = []
        if col:
            cols.append(ft.Column(col, spacing=3))
        leyenda = ft.Row([ft.Row([ft.Container(width=12, height=12, bgcolor=c, border_radius=3), ft.Text(n, size=12, color=K.GRIS)], spacing=4, tight=True) for _, c, n in BINS]
                         + [ft.Row([ft.Container(width=12, height=12, bgcolor=SIN_REGISTRO, border_radius=3), ft.Text("Sin registro", size=12, color=K.GRIS)], spacing=4, tight=True),
                            ft.Row([ft.Container(width=8, height=8, bgcolor=K.TINTA, border_radius=4), ft.Text("Aviso de riesgo alto", size=12, color=K.GRIS)], spacing=4, tight=True)], wrap=True, spacing=12)
        return ft.Column([ft.Row(cols, spacing=3, scroll=ft.ScrollMode.AUTO), leyenda], spacing=8)

    @staticmethod
    def _barras_disparadores(charts: dict) -> ft.Control:
        bars = charts.get("disparadores") or []
        if not bars:
            return ft.Text("Pocos datos para ver disparadores.", color=K.GRIS)
        mx = max(1.0, max(abs(b["delta"]) for b in bars))
        return ft.Column([ft.Row([ft.Text(b["label"], size=13, width=210, color=K.TINTA),
                                  ft.Container(width=max(4, 200 * abs(b["delta"]) / mx), height=16, bgcolor=K.NARANJA_OSCURO if b["delta"] > 0 else "#9AA5AD",
                                               border_radius=ft.BorderRadius(0, 4, 0, 4), tooltip=f"{b['delta']:+.2f} puntos"),
                                  ft.Text(f"{(0.0 if abs(b['delta']) < 0.05 else b['delta']):+.1f}", size=13, weight=ft.FontWeight.BOLD)], spacing=8) for b in bars], spacing=6)

    @staticmethod
    def _matriz(charts: dict, k: dict) -> ft.Control:
        c = charts.get("matriz_avisos") or {}

        def celda(n: int, t: str, ok: bool) -> ft.Container:
            return ft.Container(width=130, padding=10, border_radius=10, bgcolor="#FAF8F5", border=ft.Border.all(1, "#ECE9E4"),
                                content=ft.Column([ft.Text(str(n), size=22, weight=ft.FontWeight.BOLD, color=K.TINTA if ok else K.NARANJA_OSCURO),
                                                   ft.Text(t, size=12, color=K.GRIS)], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=0))
        cab = lambda t: ft.Text(t, size=12, color=K.GRIS, weight=ft.FontWeight.W_600, width=130, text_align=ft.TextAlign.CENTER)  # noqa: E731
        lado = lambda t: ft.Text(t, size=12, color=K.GRIS, weight=ft.FontWeight.W_600, width=120)  # noqa: E731
        notas = []
        if k.get("avisos_acertados_pct") is not None:
            notas.append(f"{k['avisos_acertados_pct']:.0f} % de los avisos de riesgo alto acabaron en día malo")
        if k.get("dias_malos_sin_aviso_pct") is not None:
            notas.append(f"{k['dias_malos_sin_aviso_pct']:.0f} % de los días malos no tuvieron aviso")
        return ft.Column([ft.Row([ft.Container(width=120), cab("Fue día malo"), cab("No fue día malo")]),
                          ft.Row([lado("Avisamos riesgo alto"), celda(c.get("tp", 0), "acierto", True), celda(c.get("fp", 0), "falsa alarma", False)]),
                          ft.Row([lado("No avisamos"), celda(c.get("fn", 0), "día malo sin aviso", False), celda(c.get("tn", 0), "acierto", True)]),
                          *[ft.Text(n, size=12, color=K.GRIS) for n in notas]], spacing=6)

    @staticmethod
    def _cuestionarios(k: dict) -> ft.Control:
        q = k.get("cuestionarios") or {}
        filas = []
        for clave, nombre in CUEST:
            v = q.get(clave) or {}
            filas.append(ft.DataRow(cells=[ft.DataCell(ft.Text(nombre, size=12)), ft.DataCell(ft.Text("—" if v.get("valor") is None else str(v["valor"]))),
                                           ft.DataCell(ft.Text("—" if v.get("anterior") is None else str(v["anterior"])))]))
        nota = [] if q else [ft.Text("Aún no hay cuestionarios guardados: la app los pedirá cada mes (MFIS-5/FSS) y cada 3 meses (EQ-5D, Barthel, HADS).", size=12, color=K.GRIS)]
        return ft.Column([ft.DataTable(columns=[ft.DataColumn(ft.Text("Escala")), ft.DataColumn(ft.Text("Ahora")), ft.DataColumn(ft.Text("Antes"))], rows=filas,
                                       heading_row_height=34, data_row_min_height=32, data_row_max_height=40), *nota], spacing=6)

    # ---------- eventos ----------
    def _cambiar_paciente(self, e) -> None:
        self.seleccionar(e.control.value)
        self._pintar()

    def _preguntar(self, _=None, texto: str | None = None) -> None:
        q = (texto or self.pregunta.value or "").strip()
        if q and self._inf:
            self.chat.append((q, responder_pregunta(self._inf, q)))
            self.pregunta.value = ""
        self._pintar(recalcular=False)

    def _pdf(self, _=None) -> None:
        try:
            plano = unicodedata.normalize("NFKD", self.paciente["nombre"]).encode("ascii", "ignore").decode().lower()
            slug = re.sub(r"[^a-z0-9]+", "-", plano).strip("-")
            ruta = generar_pdf(self.paciente["nombre"], self._inf, resumen_visita(self._inf, self.paciente["nombre"].split(" ")[0]),
                               ASSETS / "informes" / f"informe-{slug}.pdf")
            self.pdf_url = f"/informes/{ruta.name}"
            self.pdf_estado = f"PDF listo: {ruta.name}"
        except Exception as e:  # noqa: BLE001
            print(f"Error generando el PDF: {e}")
            self.pdf_estado = f"No se ha podido generar el PDF: {e}"
        self._pintar(recalcular=False)

    def _cambiar_periodo(self, e) -> None:
        self.periodo = int(e.control.value)
        self._pintar()

    def _cambiar_disp(self, modo: str) -> None:
        self.modo_disp = modo
        self._pintar()

    # ---------- render ----------
    def _contenido(self, recalcular: bool = True) -> list[ft.Control]:
        self._pacientes = pacientes_del_medico(self.db, self.perfil.get("UUID", ""))
        if not self._pacientes:
            return [K.titulo("Informe de visita", 24), K.vacio("Aún no tienes pacientes.")]
        if self.uuid_pac not in [p["UUID"] for p in self._pacientes]:
            self.seleccionar(self._pacientes[0]["UUID"])
        if self.paciente is None:
            u = next(p for p in self._pacientes if p["UUID"] == self.uuid_pac)
            self.paciente = paciente_completo(self.db, u)
        if not self.paciente.get("filas"):
            return [K.titulo(f"Informe de visita · {self.paciente['nombre']}", 24), K.vacio("Este paciente aún no tiene registros.")]
        if recalcular or not getattr(self, "_inf", None):
            self._inf = informe_visita(self.paciente["filas"], period_days=self.periodo, expenses=self.paciente.get("gastos") or None,
                                       functional=self.paciente.get("impacto") or None, questionnaires=cuestionarios_de(self.paciente) or None)
        inf = self._inf
        k, ch, per = inf["kpis"], inf["charts"], inf["period"]
        tend = k.get("tendencia")
        tcol = {"mejor": K.VERDE, "peor": K.ROJO}.get(tend or "", K.TINTA)
        trig = k.get("disparador_principal")
        gasto = k.get("gasto_eur_mes")
        cab = ft.Row([
            ft.Column([K.titulo(f"Informe de visita · {self.paciente['nombre']}", 24),
                       ft.Text(f"Del {per['inicio']} al {per['fin']} · comparado con el periodo anterior · día malo = cansancio ≥ 7/10", size=12, color=K.GRIS)], spacing=2, expand=True),
            ft.Dropdown(label="Paciente", width=220, value=self.uuid_pac, options=[ft.dropdown.Option(p["UUID"], p["name"]) for p in self._pacientes], on_select=self._cambiar_paciente),
            ft.Dropdown(label="Periodo", width=130, value=str(self.periodo), options=[ft.dropdown.Option(str(d), f"{d} días") for d in (30, 45, 90)], on_select=self._cambiar_periodo),
        ], vertical_alignment=ft.CrossAxisAlignment.START)
        cab = ft.Container(cab, padding=ft.Padding.only(top=8))
        heroes = ft.Row([
            self._hero("Días malos al mes", f"{k.get('dias_malos_mes', 0):.1f}", f"{k.get('dias_malos_pct') or 0:.0f} % de los días registrados"),
            self._hero("Tendencia", {"mejor": "Mejor", "peor": "Peor", "igual": "Igual"}.get(tend or "", "—"),
                       f"antes {k['dias_malos_mes_antes']:.1f} días malos/mes" if k.get("dias_malos_mes_antes") is not None else "sin periodo anterior", tcol),
            self._hero("Disparador principal", trig["label"] if trig else "Sin uno claro", f"+{trig['delta']:.1f} puntos de cansancio" if trig else ""),
            self._hero("Gasto de bolsillo", f"{gasto:.0f} €/mes" if gasto else "—", "SEN: 583-1.500 €/mes" if gasto else "Aún sin gastos registrados"),
        ], spacing=10)
        resumen = resumen_visita(inf, self.paciente["nombre"].split(" ")[0])
        charla = [ft.Container(padding=10, border_radius=10, bgcolor="#F1F5F9" if i % 2 == 0 else K.NARANJA_CLARO,
                               content=ft.Text(t, size=14, color=K.TINTA)) for q, a in self.chat[-4:] for i, t in enumerate((q, a))]
        puntos = K.tarjeta(ft.Row([ft.Icon(ft.Icons.AUTO_AWESOME_ROUNDED, color=K.NARANJA), ft.Text("Resumen automático para la visita", size=13, color=K.GRIS, weight=ft.FontWeight.W_600)]),
                           *[ft.Text(f"{i + 1}. {t}", size=15, color=K.TINTA) for i, t in enumerate(resumen)],
                           ft.Row([ft.Button("Ficha de 1 página (PDF)", icon=ft.Icons.PICTURE_AS_PDF_ROUNDED, bgcolor=K.NARANJA, color="white", on_click=self._pdf),
                                   ft.OutlinedButton("Ver ficha clínica", icon=ft.Icons.BADGE_ROUNDED, on_click=lambda e: self.app.abrir_ficha(self.uuid_pac))], wrap=True),
                           *([ft.Row([ft.Text(self.pdf_estado, size=13, color=K.NARANJA_OSCURO),
                                      *([K.boton_accion("Abrir PDF", ft.Icons.OPEN_IN_NEW_ROUNDED, url=self.pdf_url, lleno=False)] if getattr(self, "pdf_url", None) else [])],
                                     wrap=True)] if self.pdf_estado else []),
                           ft.Divider(), ft.Text("Pregunta por los datos (asistente por reglas, sin IA externa)", size=13, color=K.GRIS, weight=ft.FontWeight.W_600),
                           ft.Row([K.chip(t, False, lambda e, t=t: self._preguntar(texto=t), 13) for t in SUGERENCIAS], wrap=True, spacing=6, run_spacing=6),
                           *charla, ft.Row([self.pregunta, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.NARANJA, on_click=self._preguntar)]))

        def mini(etq: str, val: str, sub: str = "") -> ft.Container:
            return ft.Container(width=220, padding=12, border_radius=12, bgcolor="#FAF8F5",
                                content=ft.Column([ft.Text(etq, size=12, color=K.GRIS), ft.Text(val, size=18, weight=ft.FontWeight.BOLD), ft.Text(sub, size=11, color=K.GRIS)], spacing=2, tight=True))
        f = lambda v, d=1, s="": "—" if v is None else f"{(0.0 if abs(v) < 0.05 else v):.{d}f}{s}"  # noqa: E731
        mas = K.tarjeta(ft.Text("Más indicadores", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), ft.Row([
            mini("Cansancio medio", f(k.get("cansancio_media"), 1, "/10"), f"± {f(k.get('cansancio_sd'))} (variabilidad)"),
            mini("Racha más larga de días malos", f"{k.get('racha_mas_larga', 0)} día" + ("" if k.get("racha_mas_larga") == 1 else "s")),
            mini("Sensibilidad al calor", f(k.get("sensibilidad_calor"), 1, " puntos"), "días > 28 °C o salto > 6 °C"),
            mini("Sueño", f(k.get("sueno_media_h"), 1, " h"), f"{f(k.get('noches_menos_6h_pct'), 0, ' %')} noches < 6 h" + (f" · cansancio tras dormir poco {f(k.get('cansancio_tras_dormir_poco'))} frente a {f(k.get('cansancio_tras_dormir_bien'))}" if k.get("cansancio_tras_dormir_poco") is not None else "")),
            mini("Adherencia", f(k.get("adherencia_pct"), 0, " %"), "días registrados"),
            mini("Impacto funcional", "—" if k.get("dias_trabajo_perdidos") is None else f"{k['dias_trabajo_perdidos']} días / {k['planes_cancelados']} planes", "trabajo perdido / planes cancelados"),
        ], wrap=True, spacing=10, run_spacing=10))
        img = lambda b: ft.Image(src=b, fit=ft.BoxFit.CONTAIN) if b else ft.Text("Sin datos suficientes.", color=K.GRIS)  # noqa: E731
        disp_btns = ft.Row([K.boton_grande("Temperatura", lambda e: self._cambiar_disp("temp"), self.modo_disp == "temp"),
                            K.boton_grande("Sueño", lambda e: self._cambiar_disp("sueno"), self.modo_disp == "sueno")])
        return [cab, heroes, puntos,
                K.tarjeta(ft.Text("Calendario de cansancio", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), self._calendario(ch)), mas,
                K.tarjeta(ft.Text("Cansancio y temperatura", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), img(G.cansancio_y_tmax(ch))),
                ft.Row([ft.Container(K.tarjeta(ft.Text("Qué pasa al día siguiente", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), disp_btns, img(G.dispersion(ch, self.modo_disp))), expand=True),
                        ft.Container(K.tarjeta(ft.Text("Qué le sube el cansancio", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), self._barras_disparadores(ch),
                                               ft.Text("¿Acertaron los avisos?", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), self._matriz(ch, k)), expand=True)],
                       vertical_alignment=ft.CrossAxisAlignment.START),
                ft.Row([ft.Container(K.tarjeta(ft.Text("Gasto de bolsillo por mes", size=13, color=K.GRIS, weight=ft.FontWeight.W_600),
                                               img(G.gasto_mensual(ch)) if ch.get("gasto_mensual") else ft.Text("Aún sin gastos registrados (pestaña Despeses). Referencia SEN: 7.000-18.000 €/año.", color=K.GRIS)), expand=True),
                        ft.Container(K.tarjeta(ft.Text("Cuestionarios", size=13, color=K.GRIS, weight=ft.FontWeight.W_600), self._cuestionarios(k),
                                               K.tarjeta(ft.Row([ft.Icon(ft.Icons.PHONE_ROUNDED, color=K.NARANJA_OSCURO, size=20), ft.Text("Enfermera de referencia de EM", weight=ft.FontWeight.BOLD)], spacing=6),
                                                         ft.Text("El contacto habitual sigue siendo por teléfono; el chat es un extra para no sobrecargar a la unidad.", size=13), bg="#FDF0E7")), expand=True)],
                       vertical_alignment=ft.CrossAxisAlignment.START),
                ]

    def _pintar(self, recalcular: bool = True) -> None:
        try:
            hijos = self._contenido(recalcular)
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error en el informe de visita: {e}")
            hijos = [K.titulo("Informe de visita", 24), K.texto(f"No se ha podido generar el informe: {e}", color=K.ROJO)]
        self.raiz.content = ft.Column(hijos, spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self._pintar()
        return self.raiz
