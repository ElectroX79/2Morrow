"""
Propósito:
    Pestaña "Registrar" del paciente: el check-in diario (1 minuto). Una pregunta cada vez, botones grandes y palabras:
    cansancio, sueño, estrés y síntomas (+ señales de urgencia). Aplica la regla clínica de síntomas > 24 h, publica la
    previsión para la familia y, una vez al mes, ofrece el cuestionario corto (MFIS-5 + salud percibida EQ-5D).

Dependencias / Tablas:
    flet, theme_kairos, kairos_flujos.guardar_dia (LogPatient "registro_diario", "aviso", "prevision"),
    kairos_data (LogPatient "cuestionario"), weather_service (temperatura de hoy).

Contrato de Entrada/Salida:
    RegistrarPatient(app) -> build() -> ft.Control      app: GeneralManagerPatient (page, db, perfil, ir_a)
    Guarda en LogPatient.data las columnas de dataset_kairos.csv (ver prediction_models/EVENTS.md).
"""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import guardar_evento, leer_registros, perfil_paciente, ultimo_evento
from kairos_flujos import guardar_dia
from kairos_service import SINTOMAS, SINTOMAS_ES
from patient_page.voz import VozCheckin
from weather_service import tmax_hoy_manana

PREGUNTAS = [
    ("cansancio", "¿Cuánto cansancio has tenido hoy?", ["Poco, con energía", "Algo", "Bastante", "Muchísimo, agotamiento"], [2, 4, 6, 9]),
    ("horas_sueno", "¿Cuánto dormiste anoche?", ["Menos de 5 h", "5-6 h", "6-7 h", "7-8 h", "Más de 8 h"], [4.5, 5.5, 6.5, 7.5, 8.5]),
    ("nivel_estres", "¿Y el estrés de hoy?", ["Tranquilo", "Normal", "Bastante", "Mucho"], [0, 1, 2, 3]),
]
URGENCIAS = ["Pérdida brusca de visión", "No puedo mover un lado del cuerpo", "Me cuesta hablar o tragar", "Fiebre alta y empeoramiento"]
MFIS5 = ["He estado menos alerta", "He tenido que limitar lo que hago fuera de casa", "Me ha costado mantener el esfuerzo físico mucho rato",
         "He podido hacer menos tareas que requieren esfuerzo físico", "Me ha costado concentrarme"]
FRECUENCIA = ["Nunca", "Pocas veces", "A veces", "A menudo", "Casi siempre"]
TEL_UNIDAD = "932 483 000"


def _estacion(d: date) -> str:
    return ["Invierno", "Primavera", "Verano", "Otono"][(d.month % 12) // 3]


class RegistrarPatient:
    def __init__(self, app) -> None:
        self.app = app
        self.raiz = ft.Container(expand=True)
        self.voz = VozCheckin(app.page, self._desde_voz)
        self._reset()

    def _desde_voz(self, campos: dict, _texto: str) -> None:
        """La voz rellena las respuestas; saltamos a la primera pregunta que falte (o a síntomas para revisar)."""
        self.sint |= set(campos.pop("sintomas", []))
        self.resp.update(campos)
        faltan = [i for i, p in enumerate(PREGUNTAS) if p[0] not in self.resp]
        self.paso = faltan[0] if faltan else len(PREGUNTAS)
        self._pintar()

    def _reset(self) -> None:
        self.paso, self.resp, self.sint, self.urg = 0, {}, set(), set()
        self.resultado: dict | None = None
        self.mfis: dict[int, int] = {}
        self.eq = 70
        self.modo = "dia"  # dia | cuestionario | gracias

    # ---------- lógica ----------
    def _responder(self, campo: str, valor: float) -> None:
        self.resp[campo] = valor
        self.paso += 1
        self._pintar()

    def _toggle(self, conjunto: set, s: str) -> None:
        conjunto ^= {s}
        self._pintar()

    def _guardar(self, _=None) -> None:
        db, uuid = self.app.db, self.app.perfil.get("UUID", "")
        try:
            filas = leer_registros(db, uuid)
            ultima = filas[-1] if filas else {}
            prov = (perfil_paciente(db, uuid) or {}).get("provincia", "Barcelona")
            t_hoy, _ = tmax_hoy_manana(prov)
            t_hoy = t_hoy if t_hoy is not None else float(ultima.get("temperatura_c") or 20)
            hoy = date.today()
            data = {"estacion": _estacion(hoy), **self.resp,
                    "indice_sueno": round(min(100, max(0, 10 * float(self.resp.get("horas_sueno", 7))))),
                    "pasos_diarios": ultima.get("pasos_diarios", 6000), "variacion_pasos_pct": 0.0,
                    "temperatura_c": round(t_hoy, 1),
                    "variacion_temperatura_c": round(t_hoy - float(ultima.get("temperatura_c") or t_hoy), 1),
                    **{s: int(s in self.sint) for s in SINTOMAS}, "urgencia": sorted(self.urg)}
            self.resultado = guardar_dia(db, uuid, data)
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error guardando el registro: {e}")
            self.resultado = {"ok": False}
        self.paso = len(PREGUNTAS) + 1
        self._pintar()

    def _toca_cuestionario(self) -> bool:
        u = ultimo_evento(self.app.db, self.app.perfil.get("UUID", ""), "cuestionario")
        return not u or u.get("fecha", "") < (date.today() - timedelta(days=28)).isoformat()

    def _guardar_cuestionario(self, _=None) -> None:
        if len(self.mfis) < len(MFIS5):
            return
        ok = guardar_evento(self.app.db, self.app.perfil.get("UUID", ""), "cuestionario",
                            {"fecha": date.today().isoformat(), "mfis5": sum(self.mfis.values()), "eq5d_vas": int(self.eq)})
        self.modo = "gracias" if ok else "dia"
        self._pintar()

    # ---------- UI ----------
    def _progreso(self) -> ft.Control:
        total = len(PREGUNTAS) + 1
        return ft.Column([ft.Text(f"Pregunta {min(self.paso + 1, total)} de {total}", size=14, color=K.GRIS),
                          ft.ProgressBar(value=min(self.paso + 1, total) / total, color=K.NARANJA, bgcolor="#ECEAE6", height=8, border_radius=8)], spacing=4)

    def _vista_pregunta(self) -> list[ft.Control]:
        campo, preg, opciones, valores = PREGUNTAS[self.paso]
        botones = [ft.Row([K.boton_grande(o, on_click=lambda e, v=v: self._responder(campo, v), seleccionado=self.resp.get(campo) == v)])
                   for o, v in zip(opciones, valores)]
        atras = [ft.TextButton("Atrás", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=lambda e: self._atras())] if self.paso else []
        voz = [self.voz.build()] if self.paso == 0 else []
        return [self._progreso(), *voz, K.titulo(preg), *botones, *atras]

    def _atras(self) -> None:
        self.paso = max(0, self.paso - 1)
        self._pintar()

    def _vista_sintomas(self) -> list[ft.Control]:
        chips = [K.chip(SINTOMAS_ES[s], s in self.sint, lambda e, s=s: self._toggle(self.sint, s)) for s in SINTOMAS]
        urg = [K.chip(u, u in self.urg, lambda e, u=u: self._toggle(self.urg, u), 16) for u in URGENCIAS]
        etiqueta = "Nada nuevo, guardar" if not (self.sint or self.urg) else "Listo, guardar"
        return [self._progreso(), K.titulo("¿Has notado alguno de estos síntomas?"),
                K.texto("Marca todos los que notes hoy.", color=K.GRIS),
                ft.Row(chips, wrap=True, spacing=10, run_spacing=10),
                K.tarjeta(K.seccion("Señales de urgencia (si te pasa, llama al 112)"), ft.Row(urg, wrap=True, spacing=8, run_spacing=8), bg="#FFF5F4"),
                ft.Row([K.boton_grande(etiqueta, self._guardar, seleccionado=True)]),
                ft.TextButton("Atrás", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=lambda e: self._atras())]

    def _vista_hecho(self) -> list[ft.Control]:
        r = self.resultado or {}
        if not r.get("ok"):
            return [K.titulo("No se ha podido guardar"), K.texto("Comprueba la conexión e inténtalo otra vez.", color=K.GRIS),
                    ft.Row([K.boton_grande("Volver a intentarlo", lambda e: self._guardar())])]
        hijos: list[ft.Control] = []
        if r.get("urgente"):
            hijos.append(K.aviso("Llama al 112 o ve a urgencias", "Lo que nos cuentas puede ser una urgencia. No esperes a mañana.", K.ROJO,
                                 K.boton_accion("Llamar al 112", ft.Icons.CALL_ROUNDED, color=K.ROJO, url="tel:112")))
        elif r.get("aviso_24h"):
            hijos.append(K.aviso("Llevas más de 24 h con síntomas", "Puede ser un brote. Llama hoy a tu enfermera de referencia de EM. "
                                 "Tu unidad lo verá marcado en rojo y tu familia recibirá el aviso.", K.ROJO,
                                 K.boton_accion(f"Llamar a mi unidad · {TEL_UNIDAD}", ft.Icons.CALL_ROUNDED,
                                                color=K.ROJO, url="tel:" + TEL_UNIDAD.replace(" ", ""))))
        p = r.get("pred") or {}
        hijos += [ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=K.VERDE, size=48), K.titulo("¡Guardado!")]),
                  K.tarjeta(K.seccion("Mañana"), K.texto(p.get("titulo", ""), K.TXT_GRANDE, bold=True), K.texto(p.get("frase", "")), bg=K.NARANJA_CLARO),
                  ft.Row([K.boton_grande("Ver mi plan para mañana", lambda e: self.app.ir_a("Mañana"), seleccionado=True)])]
        if self._toca_cuestionario():
            hijos.append(K.tarjeta(K.seccion("Cuestionario del mes (2 minutos)"),
                                   K.texto("Ayuda a tu unidad a comparar tu fatiga con la de otras visitas."),
                                   ft.Row([K.boton_grande("Hacerlo ahora", lambda e: self._ir_cuestionario())])))
        return hijos

    def _ir_cuestionario(self) -> None:
        self.modo = "cuestionario"
        self._pintar()

    def _vista_cuestionario(self) -> list[ft.Control]:
        hijos: list[ft.Control] = [K.titulo("En las últimas 4 semanas, por la fatiga…", 24)]
        for i, item in enumerate(MFIS5):
            hijos.append(K.tarjeta(K.texto(f"{i + 1}. {item}", bold=True),
                                   ft.Row([K.chip(f, self.mfis.get(i) == j, lambda e, i=i, j=j: self._marcar(i, j), 15) for j, f in enumerate(FRECUENCIA)],
                                          wrap=True, spacing=6, run_spacing=6)))
        etiqueta = ft.Text(f"{int(self.eq)}", size=K.TXT_GRANDE, weight=ft.FontWeight.BOLD, color=K.NARANJA_OSCURO)

        def mover(e) -> None:
            self.eq = e.control.value
            etiqueta.value = f"{int(self.eq)}"
            K.refrescar(etiqueta)
        hijos.append(K.tarjeta(K.texto("¿Cómo de buena es tu salud hoy? (0 = la peor, 100 = la mejor)", bold=True),
                               ft.Row([ft.Slider(min=0, max=100, divisions=20, value=self.eq, active_color=K.NARANJA, on_change=mover, expand=True), etiqueta])))
        listo = len(self.mfis) == len(MFIS5)
        hijos.append(ft.Row([K.boton_grande("Guardar cuestionario" if listo else f"Faltan {len(MFIS5) - len(self.mfis)} respuestas",
                                            self._guardar_cuestionario, seleccionado=listo)]))
        return hijos

    def _marcar(self, i: int, j: int) -> None:
        self.mfis[i] = j
        self._pintar()

    def _pintar(self) -> None:
        if self.modo == "cuestionario":
            hijos = self._vista_cuestionario()
        elif self.modo == "gracias":
            hijos = [ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=K.VERDE, size=48), K.titulo("¡Gracias!")]),
                     K.texto("Tu unidad lo verá en tu próximo informe de visita."),
                     ft.Row([K.boton_grande("Ver mi plan para mañana", lambda e: self.app.ir_a("Mañana"), seleccionado=True)])]
        elif self.paso < len(PREGUNTAS):
            hijos = self._vista_pregunta()
        elif self.paso == len(PREGUNTAS):
            hijos = self._vista_sintomas()
        else:
            hijos = self._vista_hecho()
        self.raiz.content = K.pantalla(*hijos)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        filas = leer_registros(self.app.db, self.app.perfil.get("UUID", ""))
        if self.resultado is None and filas and filas[-1].get("fecha") == date.today().isoformat() and self.paso == 0 and self.modo == "dia":
            self.raiz.content = K.pantalla(ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=K.VERDE, size=40), K.titulo("Hoy ya está registrado")]),
                                           K.texto("Si algo ha cambiado (por ejemplo, un síntoma nuevo), puedes registrar otra vez."),
                                           ft.Row([K.boton_grande("Registrar otra vez", lambda e: self._pintar())]),
                                           ft.Row([K.boton_grande("Ver mi plan para mañana", lambda e: self.app.ir_a("Mañana"), seleccionado=True)]))
            return self.raiz
        if self.modo == "gracias" or self.resultado is not None:
            self._reset()
        self._pintar()
        return self.raiz
