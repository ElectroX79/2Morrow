"""
Propósito:
    Pestaña "Patrones" del paciente: qué le cansa y qué le ayuda, explicado en palabras (sin cifras), a partir de
    sus propios registros. Incluye un calendario de colores (día bueno / regular / duro) y la tendencia.

Dependencias / Tablas:
    flet, theme_kairos, kairos_data (lee LogPatient "registro_diario"), kairos_service.informe_visita (mismos KPIs
    que ve el médico, aquí traducidos a frases).

Contrato de Entrada/Salida:
    PatronesPatient(app) -> build() -> ft.Control      app: GeneralManagerPatient (page, db, perfil, ir_a)
"""
from __future__ import annotations

import flet as ft

import theme_kairos as K
from kairos_data import leer_registros, cargar_ejemplo
from kairos_service import informe_visita

PERIODOS = [(30, "Último mes"), (90, "Últimos 3 meses")]
FRASES = {  # disparador -> frase; {f} = "un poco" / "bastante" / "mucho"
    "poco_sueno": "Cuando duermes menos de 6 horas, al día siguiente tienes {f} más cansancio.",
    "calor": "Con calor o con un cambio brusco de temperatura, tienes {f} más cansancio.",
    "estres": "Después de un día de mucho estrés, tienes {f} más cansancio.",
    "pasarse": "Si un día te mueves mucho más de lo normal, al día siguiente lo notas {f}.",
    "sintomas": "Los días con síntomas tienes {f} más cansancio.",
}
TENDENCIA = {"mejor": ("Vas mejor: has tenido menos días duros que en el periodo anterior.", K.VERDE),
             "peor": ("Has tenido más días duros que en el periodo anterior. Coméntalo en tu próxima visita.", K.ROJO),
             "igual": ("Has tenido más o menos los mismos días duros que en el periodo anterior.", K.GRIS)}


def _fuerza(delta: float) -> str:
    return "mucho" if delta >= 1.5 else "bastante" if delta >= 0.8 else "un poco"


def _color_dia(c: float | None) -> str:
    if c is None:
        return "#ECEAE6"
    return K.ROJO if c >= 7 else K.AMBAR if c >= 4 else K.VERDE


class PatronesPatient:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.periodo: int = 30
        self.raiz = ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=24, vertical=20))

    def _cambiar_periodo(self, dias: int) -> None:
        self.periodo = dias
        self._pintar()

    def _contenido(self) -> list[ft.Control]:
        filas = leer_registros(self.db, self.uuid)
        selector = ft.Row([K.boton_grande(t, lambda e, d=d: self._cambiar_periodo(d), self.periodo == d) for d, t in PERIODOS], spacing=10)
        hijos: list[ft.Control] = [K.titulo("Tus patrones"), selector]
        if len(filas) < 14:
            hijos.append(K.tarjeta(K.texto("Aún no hay suficientes días para ver patrones. Sigue registrando: en dos semanas empezarás a verlos."),
                                   K.texto("¿Quieres ver cómo se verá? Puedes cargar 90 días de ejemplo en tu cuenta.", 15, K.GRIS),
                                   ft.Row([K.boton_grande("Cargar ejemplo", lambda e: self._ejemplo())])))
            return hijos
        inf = informe_visita(filas, period_days=self.periodo)
        k, ch = inf["kpis"], inf["charts"]

        # 1. Calendario de colores
        dias = ch.get("calendario", [])
        celdas = [ft.Container(width=26, height=26, border_radius=6, bgcolor=_color_dia(d.get("cansancio")), tooltip=d["fecha"]) for d in dias]
        leyenda = ft.Row([ft.Row([ft.Container(width=14, height=14, border_radius=4, bgcolor=c), ft.Text(t, size=14, color=K.GRIS)], spacing=4, tight=True)
                          for c, t in [(K.VERDE, "Día bueno"), (K.AMBAR, "Regular"), (K.ROJO, "Día duro"), ("#ECEAE6", "Sin registro")]], wrap=True, spacing=14)
        hijos.append(K.tarjeta(K.texto("Cómo han ido tus días", 16, K.GRIS, True), ft.Row(celdas, wrap=True, spacing=4, run_spacing=4), leyenda))

        # 2. Tendencia
        if k.get("tendencia") in TENDENCIA:
            t, c = TENDENCIA[k["tendencia"]]
            hijos.append(K.tarjeta(K.texto(t, K.TXT_GRANDE, c, True), bg=K.NARANJA_CLARO))

        # 3. Lo que más te cansa (barras sin cifras)
        bars = [b for b in ch.get("disparadores", []) if b["delta"] > 0.3 and b["key"] in FRASES]
        if bars:
            maxd = max(b["delta"] for b in bars)
            lineas: list[ft.Control] = [K.texto("Lo que más te cansa", 16, K.GRIS, True)]
            for b in bars[:3]:
                lineas += [K.texto(FRASES[b["key"]].format(f=_fuerza(b["delta"]))),
                           ft.ProgressBar(value=b["delta"] / maxd, color=K.NARANJA, bgcolor="#ECEAE6", height=10, border_radius=6)]
            hijos.append(K.tarjeta(*lineas))
        else:
            hijos.append(K.tarjeta(K.texto("En este periodo no vemos nada que te canse claramente más que el resto de días.")))

        # 4. Lo que te ayuda
        ayuda: list[str] = []
        poco, bien = k.get("cansancio_tras_dormir_poco"), k.get("cansancio_tras_dormir_bien")
        if poco is not None and bien is not None and poco - bien > 0.5:
            ayuda.append("Las noches que duermes 7 horas o más, al día siguiente te encuentras mejor.")
        if (k.get("sensibilidad_calor") or 0) > 0.7:
            ayuda.append("En días de calor, refrescarte y dejar lo pesado para primera hora te puede ayudar.")
        if ayuda:
            hijos.append(K.tarjeta(K.texto("Lo que te ayuda", 16, K.GRIS, True),
                                   *[ft.Row([ft.Icon(ft.Icons.CHECK_ROUNDED, color=K.VERDE), ft.Text(a, size=K.TXT, color=K.TINTA, expand=True)]) for a in ayuda]))

        hijos.append(K.texto("Son patrones de tus propios registros, no un diagnóstico. Coméntalos con tu equipo de EM.", 14, K.GRIS))
        return hijos

    def _ejemplo(self) -> None:
        cargar_ejemplo(self.db, self.uuid)
        self._pintar()

    def _pintar(self) -> None:
        try:
            hijos = self._contenido()
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error en patrones: {e}")
            hijos = [K.titulo("Tus patrones"), K.texto("No se han podido calcular tus patrones ahora mismo.", color=K.GRIS)]
        self.raiz.content = ft.Column(hijos, spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self._pintar()
        return self.raiz
