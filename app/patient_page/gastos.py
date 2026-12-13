"""
Propósito:
    Pestaña "Gastos" del paciente: libro de gastos y facturas de bolsillo de la EM. Permite apuntar un gasto
    (categoría, concepto, importe, fecha y si tiene factura), ver el historial completo agrupado por meses,
    filtrar por periodo/categoría, consultar totales y el reparto por categoría. También registra el impacto
    funcional y las fases de la Ley de Dependencia.

Dependencias / Tablas:
    flet, theme_kairos, kairos_data. LogPatient:
      "gasto" {fecha, categoria, importe_eur, concepto?, factura?}
      "impacto" {fecha, trabajo_perdido, planes_cancelados}
      "dependencia" {fecha, fase}.
    Los datos alimentan el informe de visita del médico (kpis.visit_kpis ignora las claves nuevas).

Contrato de Entrada/Salida:
    GastosPatient(app) -> build() -> ft.Control      app: GeneralManagerPatient (page, db, perfil, ir_a)
"""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import guardar_evento, leer_eventos

CATEGORIAS = ["Taxi o transporte", "Fisioterapia", "Farmacia", "Ayuda en casa", "Aire acondicionado", "Psicología", "Adaptar la casa", "Otros"]
SEN_EUR_MES = (583, 1500)  # Sociedad Española de Neurología: 7.000-18.000 €/año de gasto de bolsillo
PERIODOS = [("mes", "Este mes"), ("90", "Últimos 90 días"), ("todo", "Todo")]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MAX_FILAS = 200  # límite de historial visible para no cargar la UI con años de gastos
FASES = [("Solicitud", "Has entregado la solicitud."),
         ("Visita del SEVAD", "Una persona del SEVAD viene a casa a valorar qué necesitas."),
         ("Resolución del grado", "Te llega una carta con tu grado (I, II o III)."),
         ("Plan (PIA)", "Servicios sociales pactan contigo qué ayuda recibes."),
         ("Cobro", "Empiezas a recibir la ayuda.")]


def _eur(x: float) -> str:
    if abs(x - round(x)) < 0.005:
        return f"{x:,.0f} €".replace(",", ".")
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _fecha_iso(txt: str) -> str | None:
    try:
        return date.fromisoformat(str(txt or "").strip()).isoformat()
    except ValueError:
        return None


def _mes(fecha: str) -> str:
    try:
        d = date.fromisoformat(str(fecha)[:10])
        return f"{MESES[d.month - 1]} {d.year}"
    except ValueError:
        return str(fecha)[:7] or "Sin fecha"


def _mini(t: str, valor: float) -> ft.Container:
    return ft.Container(expand=True, padding=12, bgcolor="white", border_radius=12,
                        content=ft.Column([ft.Text(t, size=12, color=K.GRIS),
                                           ft.Text(_eur(valor), size=20, weight=ft.FontWeight.BOLD, color=K.TINTA)],
                                          spacing=2, tight=True))


class GastosPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.categoria: str | None = None
        self.periodo: str = "mes"
        self.filtro_cat: str = "Todas"
        self.solo_factura: bool = False
        self.mensaje: str = ""
        self.concepto = ft.TextField(label="Concepto (opcional)", hint_text="Ej. taxi a la consulta", text_size=K.TXT, width=320,
                                     border_radius=12, bgcolor="white")
        self.importe = ft.TextField(label="Importe en €", keyboard_type=ft.KeyboardType.NUMBER, text_size=K.TXT_GRANDE, width=170,
                                    border_radius=12, bgcolor="white", on_submit=self._guardar_gasto)
        self.fecha = ft.TextField(label="Fecha (AAAA-MM-DD)", value=date.today().isoformat(), text_size=K.TXT, width=190,
                                  border_radius=12, bgcolor="white")
        self.factura = ft.Switch(label="Tengo factura o justificante", value=False, active_color=K.NARANJA,
                                 label_text_style=ft.TextStyle(size=15))
        self.filtro = ft.Dropdown(label="Filtrar por categoría", value="Todas", width=250,
                                  options=[ft.dropdown.Option("Todas")] + [ft.dropdown.Option(c) for c in CATEGORIAS],
                                  on_select=self._filtrar)
        self.raiz = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=24, vertical=20))

    # ---------- acciones ----------
    def _elegir(self, c: str) -> None:
        self.categoria = c
        self.mensaje = ""
        self._pintar()

    def _periodo(self, clave: str) -> None:
        self.periodo = clave
        self._pintar()

    def _filtrar(self, e) -> None:
        self.filtro_cat = e.control.value or "Todas"
        self._pintar()

    def _toggle_factura(self, _=None) -> None:
        self.solo_factura = not self.solo_factura
        self._pintar()

    def _limpiar_filtros(self, _=None) -> None:
        self.periodo, self.filtro_cat, self.solo_factura = "mes", "Todas", False
        self.filtro.value = "Todas"
        self._pintar()

    def _guardar_gasto(self, _=None) -> None:
        try:
            valor = float(str(self.importe.value or "").replace(",", ".").replace("€", "").strip())
        except ValueError:
            valor = 0.0
        fecha = _fecha_iso(self.fecha.value or "")
        if not self.categoria or valor <= 0 or not fecha:
            self.mensaje = "Elige qué has pagado, escribe el importe y una fecha válida (AAAA-MM-DD)."
        else:
            data = {"fecha": fecha, "categoria": self.categoria, "importe_eur": round(valor, 2)}
            concepto = (self.concepto.value or "").strip()
            if concepto:
                data["concepto"] = concepto[:120]
            if self.factura.value:
                data["factura"] = True
            ok = guardar_evento(self.db, self.uuid, "gasto", data)
            self.mensaje = f"Guardado: {_eur(valor)} en {self.categoria.lower()}." if ok else "No se ha podido guardar. Inténtalo otra vez."
            if ok:
                self.categoria, self.importe.value, self.concepto.value = None, "", ""
                self.factura.value, self.fecha.value = False, date.today().isoformat()
        self._pintar()

    def _guardar_impacto(self, campo: str) -> None:
        data = {"fecha": date.today().isoformat(), "trabajo_perdido": int(campo == "trabajo"), "planes_cancelados": int(campo == "planes")}
        ok = guardar_evento(self.db, self.uuid, "impacto", data)
        self.mensaje = "Apuntado. Tu unidad lo verá en el informe de la visita." if ok else "No se ha podido guardar."
        self._pintar()

    def _siguiente_fase(self, actual: int) -> None:
        if actual < len(FASES) - 1:
            guardar_evento(self.db, self.uuid, "dependencia", {"fecha": date.today().isoformat(), "fase": actual + 1})
        self._pintar()

    # ---------- UI ----------
    def _desde(self) -> str | None:
        hoy = date.today()
        if self.periodo == "mes":
            return hoy.replace(day=1).isoformat()
        if self.periodo == "90":
            return (hoy - timedelta(days=89)).isoformat()
        return None

    def _fila_gasto(self, g: dict) -> ft.Control:
        fecha = str(g.get("fecha") or "")
        concepto = str(g.get("concepto") or "").strip()
        titulo = concepto or str(g.get("categoria") or "Gasto")
        detalle = f"{fecha[8:10]}/{fecha[5:7]} · {g.get('categoria', '')}"
        if g.get("factura"):
            detalle += " · con factura"
        return ft.Container(padding=ft.Padding.symmetric(horizontal=14, vertical=10), border_radius=12, bgcolor="white",
                            border=ft.Border.all(1, "#ECE9E4"),
                            content=ft.Row([
                                ft.Column([ft.Text(titulo, size=K.TXT, weight=ft.FontWeight.W_600, color=K.TINTA),
                                           ft.Text(detalle, size=13, color=K.GRIS)], spacing=2, expand=True),
                                ft.Text(_eur(float(g.get("importe_eur") or 0)), size=K.TXT, weight=ft.FontWeight.BOLD,
                                        color=K.NARANJA_OSCURO)],
                                vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def _bloque_mes(self, mes: str, gastos: list[dict]) -> ft.Control:
        subtotal = sum(float(g.get("importe_eur") or 0) for g in gastos)
        return ft.Column([
            ft.Row([ft.Text(mes.capitalize(), size=15, weight=ft.FontWeight.BOLD, color=K.TINTA),
                    ft.Text(_eur(subtotal), size=15, weight=ft.FontWeight.BOLD, color=K.NARANJA_OSCURO)],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            *[self._fila_gasto(g) for g in gastos]], spacing=8)

    def _reparto(self, por_cat: dict[str, float], total: float) -> list[ft.Control]:
        if not por_cat:
            return [K.texto("Sin datos en este periodo.", 14, K.GRIS)]
        filas: list[ft.Control] = []
        for cat, val in sorted(por_cat.items(), key=lambda kv: -kv[1]):
            pct = (val / total * 100) if total else 0
            filas.append(ft.Row([
                ft.Text(cat, size=14, color=K.TINTA, expand=True),
                ft.Container(width=110, height=8, bgcolor="#ECE9E4", border_radius=4,
                             content=ft.Container(width=max(4, 110 * pct / 100), height=8, bgcolor=K.NARANJA, border_radius=4)),
                ft.Text(f"{pct:.0f} %", size=13, color=K.GRIS, width=44),
                ft.Text(_eur(val), size=14, weight=ft.FontWeight.W_600, color=K.TINTA, width=88)], spacing=8))
        return filas

    def _contenido(self) -> list[ft.Control]:
        gastos = leer_eventos(self.db, self.uuid, "gasto")
        hoy = date.today()
        inicio_mes = hoy.replace(day=1).isoformat()
        desde_30 = (hoy - timedelta(days=29)).isoformat()
        desde = self._desde()
        sel = [g for g in gastos if (not desde or str(g.get("fecha", "")) >= desde)
               and (self.filtro_cat == "Todas" or g.get("categoria") == self.filtro_cat)
               and (not self.solo_factura or g.get("factura"))]
        sel.sort(key=lambda g: (str(g.get("fecha", "")), str(g.get("_dt", ""))), reverse=True)
        total = sum(float(g.get("importe_eur") or 0) for g in sel)
        mes_total = sum(float(g.get("importe_eur") or 0) for g in gastos if str(g.get("fecha", "")) >= inicio_mes)
        d30_total = sum(float(g.get("importe_eur") or 0) for g in gastos if str(g.get("fecha", "")) >= desde_30)
        total_all = sum(float(g.get("importe_eur") or 0) for g in gastos)
        con_factura = sum(float(g.get("importe_eur") or 0) for g in sel if g.get("factura"))
        por_cat: dict[str, float] = {}
        for g in sel:
            cat = str(g.get("categoria") or "Otros")
            por_cat[cat] = por_cat.get(cat, 0.0) + float(g.get("importe_eur") or 0)

        resumen = K.tarjeta(
            K.texto("En el periodo elegido has gastado", 15, K.GRIS, True),
            ft.Row([ft.Text(_eur(total), size=44, weight=ft.FontWeight.BOLD, color=K.NARANJA_OSCURO),
                    ft.Column([ft.Text(f"{len(sel)} gasto{'s' if len(sel) != 1 else ''}", size=14, color=K.GRIS),
                               ft.Text(f"Con factura: {_eur(con_factura)} · Sin justificante: {_eur(total - con_factura)}",
                                       size=13, color=K.GRIS)], spacing=2, expand=True)],
                   spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([_mini("Este mes", mes_total), _mini("Últimos 30 días", d30_total), _mini("Total registrado", total_all)], spacing=10),
            K.texto(f"Referencia: las personas con EM en España pagan de su bolsillo entre {_eur(SEN_EUR_MES[0])} y "
                    f"{_eur(SEN_EUR_MES[1])} al mes (Sociedad Española de Neurología).", 13, K.GRIS),
            K.seccion("Reparto por categoría"), *self._reparto(por_cat, total), bg=K.NARANJA_CLARO)

        filtros = K.tarjeta(
            K.texto("Rastrear tus gastos", 16, K.GRIS, True),
            ft.Row([K.chip(etiqueta, self.periodo == clave, lambda e, k=clave: self._periodo(k)) for clave, etiqueta in PERIODOS]
                   + [K.chip("Solo con factura", self.solo_factura, self._toggle_factura)], wrap=True, spacing=8, run_spacing=8),
            ft.Row([self.filtro, *([ft.TextButton("Limpiar filtros", on_click=self._limpiar_filtros)]
                                   if self.periodo != "mes" or self.filtro_cat != "Todas" or self.solo_factura else [])], wrap=True, spacing=10))

        chips = [ft.Container(content=ft.Text(c, size=K.TXT, color="white" if c == self.categoria else K.TINTA),
                              bgcolor=K.NARANJA if c == self.categoria else "white",
                              border=ft.Border.all(2, K.NARANJA if c == self.categoria else "#DFE6E8"), border_radius=99,
                              padding=ft.Padding.symmetric(horizontal=18, vertical=12), on_click=lambda e, c=c: self._elegir(c), ink=True)
                 for c in CATEGORIAS]
        nuevo = K.tarjeta(K.texto("Apuntar un gasto o una factura", 16, K.GRIS, True), K.texto("¿Qué has pagado?"),
                          ft.Row(chips, wrap=True, spacing=10, run_spacing=10),
                          ft.Row([self.concepto, self.importe], wrap=True, spacing=12, run_spacing=10),
                          ft.Row([self.fecha, self.factura], wrap=True, spacing=12, run_spacing=10),
                          ft.Row([K.boton_grande("Guardar gasto", self._guardar_gasto, seleccionado=True)]),
                          *([K.texto(self.mensaje, 15, K.NARANJA_OSCURO, True)] if self.mensaje else []))

        visibles = sel[:MAX_FILAS]
        por_mes: dict[str, list[dict]] = {}
        for g in visibles:
            por_mes.setdefault(_mes(str(g.get("fecha") or "")), []).append(g)
        intro = f"{len(sel)} gasto{'s' if len(sel) != 1 else ''} en el periodo"
        if len(sel) > MAX_FILAS:
            intro += f" · mostrando los últimos {MAX_FILAS}"
        historial = K.tarjeta(K.texto("Historial", 16, K.GRIS, True), K.texto(intro + ".", 14, K.GRIS),
                              *([self._bloque_mes(m, gs) for m, gs in por_mes.items()]
                                or [K.texto("Todavía no hay gastos en este periodo.", 15, K.GRIS)]))

        impacto = K.tarjeta(K.texto("Hoy, por el cansancio, he tenido que…", 16, K.GRIS, True),
                            ft.Row([K.boton_grande("Faltar al trabajo", lambda e: self._guardar_impacto("trabajo")),
                                    K.boton_grande("Cancelar un plan", lambda e: self._guardar_impacto("planes"))], spacing=10))

        fases_ev = leer_eventos(self.db, self.uuid, "dependencia")
        actual = int(fases_ev[-1]["fase"]) if fases_ev else 0
        pasos = []
        for i, (nombre, desc) in enumerate(FASES):
            hecho, ahora = i < actual, i == actual
            col = K.VERDE if hecho else K.NARANJA if ahora else "#C9CFD3"
            pasos.append(ft.Row([ft.Container(width=30, height=30, border_radius=15, bgcolor=col, alignment=ft.Alignment(0, 0),
                                              content=ft.Icon(ft.Icons.CHECK_ROUNDED, color="white", size=18) if hecho else ft.Text(str(i + 1), color="white", weight=ft.FontWeight.BOLD)),
                                 ft.Column([ft.Text(nombre + ("  · Estás aquí" if ahora else ""), size=K.TXT, weight=ft.FontWeight.BOLD if ahora else ft.FontWeight.W_500,
                                                    color=K.TINTA if hecho or ahora else K.GRIS),
                                            ft.Text(desc, size=14, color=K.GRIS)], spacing=2, expand=True)],
                                vertical_alignment=ft.CrossAxisAlignment.START))
        dependencia = K.tarjeta(K.texto("Tus ayudas: Ley de Dependencia", 16, K.GRIS, True),
                                K.texto("Da ayudas (dinero o servicios) si necesitas ayuda para el día a día. El trámite tiene 5 fases:", 15, K.GRIS),
                                *pasos,
                                *([ft.Row([K.boton_grande("Me ha llegado una carta: siguiente fase", lambda e: self._siguiente_fase(actual))])]
                                  if actual < len(FASES) - 1 else []))
        return [K.titulo("Tus gastos y facturas"), resumen, filtros, nuevo, historial, impacto, dependencia]

    def _pintar(self) -> None:
        try:
            hijos = self._contenido()
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error en gastos: {e}")
            hijos = [K.titulo("Tus gastos"), K.texto("No se han podido cargar tus gastos ahora mismo.", color=K.GRIS)]
        self.raiz.content = ft.Column(hijos, spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self._pintar()
        return self.raiz
