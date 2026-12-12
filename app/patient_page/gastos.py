"""
Propósito:
    Pestaña "Gastos" del paciente: los costes ocultos de la EM. Apunta gastos de bolsillo en dos toques, marca los
    días en que el cansancio le hizo faltar al trabajo o cancelar planes, y sigue las 5 fases de la Ley de Dependencia.
    Estos datos alimentan el informe de visita del médico (gasto/mes frente a la referencia SEN e impacto funcional).

Dependencias / Tablas:
    flet, theme_kairos, kairos_data. LogPatient con event_type "gasto" {fecha, categoria, importe_eur},
    "impacto" {fecha, trabajo_perdido, planes_cancelados} y "dependencia" {fecha, fase}.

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
FASES = [("Solicitud", "Has entregado la solicitud."),
         ("Visita del SEVAD", "Una persona del SEVAD viene a casa a valorar qué necesitas."),
         ("Resolución del grado", "Te llega una carta con tu grado (I, II o III)."),
         ("Plan (PIA)", "Servicios sociales pactan contigo qué ayuda recibes."),
         ("Cobro", "Empiezas a recibir la ayuda.")]


def _eur(x: float) -> str:
    if abs(x - round(x)) < 0.005:
        return f"{x:,.0f} €".replace(",", ".")
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


class GastosPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.categoria: str | None = None
        self.mensaje: str = ""
        self.importe = ft.TextField(label="Importe en €", keyboard_type=ft.KeyboardType.NUMBER, text_size=K.TXT_GRANDE, width=170,
                                    on_submit=self._guardar_gasto)
        self.raiz = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=24, vertical=20))

    # ---------- acciones ----------
    def _elegir(self, c: str) -> None:
        self.categoria = c
        self.mensaje = ""
        self._pintar()

    def _guardar_gasto(self, _=None) -> None:
        try:
            valor = float(str(self.importe.value or "").replace(",", ".").replace("€", "").strip())
        except ValueError:
            valor = 0.0
        if not self.categoria or valor <= 0:
            self.mensaje = "Elige qué has pagado y escribe el importe."
        else:
            ok = guardar_evento(self.db, self.uuid, "gasto",
                                       {"fecha": date.today().isoformat(), "categoria": self.categoria, "importe_eur": round(valor, 2)})
            self.mensaje = f"Guardado: {_eur(valor)} en {self.categoria.lower()}." if ok else "No se ha podido guardar. Inténtalo otra vez."
            if ok:
                self.categoria, self.importe.value = None, ""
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
    def _contenido(self) -> list[ft.Control]:
        gastos = leer_eventos(self.db, self.uuid, "gasto")
        desde = (date.today() - timedelta(days=29)).isoformat()
        recientes = [g for g in gastos if g.get("fecha", "") >= desde]
        total = sum(float(g.get("importe_eur") or 0) for g in recientes)

        resumen = K.tarjeta(K.texto("En los últimos 30 días has gastado", 16, K.GRIS, True),
                            ft.Text(_eur(total), size=48, weight=ft.FontWeight.BOLD, color=K.NARANJA_OSCURO),
                            K.texto(f"Las personas con EM en España pagan de su bolsillo entre {_eur(SEN_EUR_MES[0])} y {_eur(SEN_EUR_MES[1])} al mes "
                                    "(Sociedad Española de Neurología).", 15, K.GRIS),
                            *[ft.Text(f"· {g['fecha'][8:10]}/{g['fecha'][5:7]}  {g['categoria']}: {_eur(float(g['importe_eur']))}", size=15, color=K.TINTA)
                              for g in reversed(recientes[-5:])], bg=K.NARANJA_CLARO)

        chips = [ft.Container(content=ft.Text(c, size=K.TXT, color="white" if c == self.categoria else K.TINTA),
                              bgcolor=K.NARANJA if c == self.categoria else "white",
                              border=ft.Border.all(2, K.NARANJA if c == self.categoria else "#DFE6E8"), border_radius=99,
                              padding=ft.Padding.symmetric(horizontal=18, vertical=12), on_click=lambda e, c=c: self._elegir(c), ink=True)
                 for c in CATEGORIAS]
        nuevo = K.tarjeta(K.texto("Apuntar un gasto", 16, K.GRIS, True), K.texto("¿Qué has pagado?"),
                          ft.Row(chips, wrap=True, spacing=10, run_spacing=10),
                          ft.Row([self.importe, K.boton_grande("Guardar", self._guardar_gasto, seleccionado=True)], spacing=12),
                          *([K.texto(self.mensaje, 15, K.NARANJA_OSCURO, True)] if self.mensaje else []))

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
        hijos: list[ft.Control] = [K.titulo("Tus gastos"), resumen, nuevo, impacto, dependencia]
        return hijos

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
