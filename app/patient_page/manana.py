"""
Propósito:
    Pestaña "Mañana" del paciente: cómo pinta mañana en palabras (sin cifras), por qué, y un plan de 2-3 consejos.
    Si hay síntomas de más de 24 h o una urgencia, el aviso va primero con los botones de llamar.

Dependencias / Tablas:
    flet, theme_kairos, kairos_flujos.prevision_de (LogPatient "registro_diario" y "perfil" + Open-Meteo), kairos_data (unidad).

Contrato de Entrada/Salida:
    MananaPatient(app) -> build() -> ft.Control      app: GeneralManagerPatient (page, db, perfil, ir_a)
"""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import ultimo_evento
from kairos_flujos import prevision_de

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
TEL_UNIDAD = "932 483 000"  # Hospital del Mar (centralita); en producción, el de la unidad del paciente


def fecha_larga(d: date) -> str:
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]}"


class MananaPatient:
    def __init__(self, app) -> None:
        self.app = app

    def build(self) -> ft.Control:
        db, uuid = self.app.db, self.app.perfil.get("UUID", "")
        info = prevision_de(db, uuid)
        p, filas, t_man = info["pred"], info["filas"], info["t_man"]
        hoy = date.today().isoformat()
        hijos: list[ft.Control] = [K.texto(f"Hola, {self.app.nombre_corto}", K.TXT_TITULO, bold=True)]

        aviso = ultimo_evento(db, uuid, "aviso")
        if aviso and aviso.get("fecha") == hoy and aviso.get("tipo") == "urgencia":
            hijos.append(K.aviso("Llama al 112 o ve a urgencias", "Lo que nos has contado puede ser una urgencia. No esperes a mañana.", K.ROJO,
                                 K.boton_accion("Llamar al 112", ft.Icons.CALL_ROUNDED, color=K.ROJO, url="tel:112")))
        elif p.get("aviso_24h"):
            hijos.append(K.aviso("Podría ser un brote", "Llevas más de 24 horas con síntomas. Llama hoy a tu enfermera de referencia de EM. "
                                 "Tu unidad ya lo ve marcado en rojo.", K.ROJO,
                                 K.boton_accion(f"Llamar a mi unidad · {TEL_UNIDAD}", ft.Icons.CALL_ROUNDED,
                                                color=K.ROJO, url="tel:" + TEL_UNIDAD.replace(" ", ""))))

        registrado = bool(filas) and filas[-1].get("fecha") == hoy
        if not registrado:
            hijos.append(K.tarjeta(ft.Row([ft.Icon(ft.Icons.EDIT_NOTE_ROUNDED, color=K.NARANJA, size=30),
                                           ft.Text("Aún no has contado cómo ha ido hoy.", size=K.TXT, color=K.TINTA, expand=True)]),
                                   ft.Row([K.boton_grande("Registrar mi día (1 minuto)", lambda e: self.app.ir_a("Registrar"), seleccionado=True)]),
                                   bg="white"))

        m = date.today() + timedelta(days=1)
        color = K.RIESGO_COLOR.get(p.get("riesgo") or "", K.GRIS)
        cab = ft.Row([K.texto(f"Mañana · {fecha_larga(m)}", 16, K.NARANJA_OSCURO, True)]
                     + ([K.texto(f"{round(t_man)}°", K.TXT_GRANDE, bold=True)] if t_man is not None else []),
                     alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        energia = [ft.Row([ft.Icon(ft.Icons.BATTERY_CHARGING_FULL_ROUNDED, color=color, size=34),
                           ft.Text("Tu batería para mañana", size=K.TXT, weight=ft.FontWeight.BOLD, color=K.RIESGO_TINTA.get(p.get("riesgo") or "", K.TINTA))]),
                   ft.ProgressBar(value=p["energia"] / 100, color=color, bgcolor="#ECEAE6", height=16, border_radius=8)] if p.get("energia") is not None else []
        hijos.append(K.tarjeta(cab, K.titulo(p["titulo"]), *energia, K.chip_riesgo(p.get("riesgo")) if p.get("riesgo") else ft.Container(),
                               K.texto(p.get("frase", ""), K.TXT_GRANDE), bg=K.NARANJA_CLARO))
        if p.get("motivos"):
            hijos.append(K.tarjeta(K.seccion("¿Por qué?"), *[
                ft.Row([ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED if mo["sube"] else ft.Icons.ARROW_DOWNWARD_ROUNDED, color=K.ROJO if mo["sube"] else K.VERDE),
                        ft.Text(mo["texto"], size=K.TXT, color=K.TINTA, expand=True)]) for mo in p["motivos"]]))
        if p.get("consejos"):
            hijos.append(K.tarjeta(K.seccion("Tu plan para mañana"), *[
                ft.Row([ft.Icon(ft.Icons.CHECK_ROUNDED, color=K.NARANJA), ft.Text(c, size=K.TXT, color=K.TINTA, expand=True)]) for c in p["consejos"]]))
        hijos.append(K.texto("Kairos no diagnostica: te ayuda a repartir tu energía. Ante la duda, llama a tu unidad.", 14, K.GRIS))
        return K.pantalla(*hijos)
