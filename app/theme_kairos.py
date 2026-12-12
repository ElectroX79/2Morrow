"""
Propósito: Estilo común de Kairos (naranja de la EM, letra grande para pacientes, colores de riesgo) y piezas de UI pequeñas reutilizables.
Dependencias / Tablas: flet. No accede a datos.
Contrato de Entrada/Salida: constantes de color/tamaño y funciones que devuelven ft.Control
    (tarjeta, titulo, texto, boton_grande, chip_riesgo, seccion, chip, aviso, boton_accion, vacio, pantalla) y refrescar(control).
"""
from __future__ import annotations

from typing import Callable

import flet as ft

NARANJA = "#E8701A"      # color de la EM (feedback del mentor)
NARANJA_OSCURO = "#B4530C"
NARANJA_CLARO = "#FDF0E7"
TINTA = "#1D2B36"
GRIS = "#5F6E79"
FONDO = "#F6F3EE"
VERDE, AMBAR, ROJO = "#2A9D8F", "#E9A23B", "#C0392B"
RIESGO_COLOR = {"bajo": VERDE, "medio": AMBAR, "alto": ROJO}
RIESGO_TINTA = {"bajo": "#1E6E64", "medio": "#8A5A12", "alto": "#962D22"}  # texto oscuro legible sobre el fondo claro
RIESGO_TXT = {"bajo": "Riesgo bajo", "medio": "Riesgo medio", "alto": "Riesgo alto"}
# Letra grande para pacientes (visión y manos): mínimo 18 px y botones de 60 px
TXT, TXT_GRANDE, TXT_TITULO = 18, 22, 28
ALTO_BOTON = 60


def tarjeta(*controls: ft.Control, bg: str = "white", padding: int = 20) -> ft.Container:
    return ft.Container(bgcolor=bg, border_radius=18, padding=padding,
                        shadow=ft.BoxShadow(blur_radius=10, color=ft.Colors.with_opacity(0.07, "#0F172A"), offset=ft.Offset(0, 3)),
                        content=ft.Column(list(controls), spacing=10, tight=True))


def titulo(texto: str, size: int = TXT_TITULO) -> ft.Text:
    return ft.Text(texto, size=size, weight=ft.FontWeight.BOLD, color=TINTA)


def texto(t: str, size: int = TXT, color: str = TINTA, bold: bool = False) -> ft.Text:
    return ft.Text(t, size=size, color=color, weight=ft.FontWeight.BOLD if bold else None)


def boton_grande(t: str, on_click: Callable, seleccionado: bool = False, color: str = NARANJA, expand: bool = True) -> ft.Container:
    return ft.Container(
        content=ft.Text(t, size=TXT, weight=ft.FontWeight.W_600, color="white" if seleccionado else TINTA, text_align=ft.TextAlign.CENTER),
        height=ALTO_BOTON, expand=expand, border_radius=16,
        alignment=ft.Alignment(0, 0) if expand else None,  # sin expand: ancho del texto (si no, falla dentro de Row)
        bgcolor=color if seleccionado else "white", border=ft.Border.all(2, color if seleccionado else "#DFE6E8"),
        on_click=on_click, padding=ft.Padding.symmetric(horizontal=14, vertical=6), ink=True)


def chip_riesgo(riesgo: str | None) -> ft.Container:
    c = RIESGO_COLOR.get(riesgo or "", GRIS)
    return ft.Container(content=ft.Text(RIESGO_TXT.get(riesgo or "", "Sin datos"), size=14, weight=ft.FontWeight.BOLD,
                                            color=RIESGO_TINTA.get(riesgo or "", TINTA)),
                        bgcolor=ft.Colors.with_opacity(0.12, c), border_radius=99, padding=ft.Padding.symmetric(horizontal=12, vertical=4))


def seccion(t: str) -> ft.Text:
    """Etiqueta pequeña de sección dentro de una tarjeta."""
    return ft.Text(t, size=15, color=GRIS, weight=ft.FontWeight.W_600)


def chip(t: str, activo: bool, on_click: Callable, size: int = TXT) -> ft.Container:
    """Píldora seleccionable (síntomas, actividades, categorías...)."""
    return ft.Container(content=ft.Text(t, size=size, color="white" if activo else TINTA),
                        bgcolor=NARANJA if activo else "white", border=ft.Border.all(2, NARANJA if activo else "#DFE6E8"),
                        border_radius=99, padding=ft.Padding.symmetric(horizontal=16, vertical=10), on_click=on_click, ink=True)


def aviso(titulo_: str, cuerpo: str, color: str = ROJO, *acciones: ft.Control) -> ft.Container:
    """Tarjeta de alerta (síntomas > 24 h, urgencia...)."""
    return tarjeta(ft.Row([ft.Icon(ft.Icons.WARNING_ROUNDED, color=color, size=30), texto(titulo_, TXT_GRANDE, color, True)], wrap=True),
                   texto(cuerpo), *([ft.Row(list(acciones), wrap=True, spacing=10, run_spacing=10)] if acciones else []), bg="#FFF5F4")


def boton_accion(t: str, icono: ft.IconData, on_click: Callable | None = None, color: str = NARANJA, lleno: bool = True, url: str | None = None) -> ft.Button:
    """Botón con icono de tamaño cómodo (llamar, enviar, abrir un PDF...). Con `url` abre el enlace (tel:, /informes/...)."""
    return ft.Button(t, icon=icono, on_click=on_click, url=url, bgcolor=color if lleno else "white", color="white" if lleno else color,
                     height=52, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=14), text_style=ft.TextStyle(size=16, weight=ft.FontWeight.W_600)))


def vacio(t: str, icono: ft.IconData = ft.Icons.INBOX_ROUNDED) -> ft.Container:
    return tarjeta(ft.Row([ft.Icon(icono, color=GRIS), ft.Text(t, size=16, color=GRIS, expand=True)]))


def pantalla(*hijos: ft.Control, spacing: int = 14, padding: int = 20) -> ft.Container:
    """Contenedor estándar de una pestaña: columna con scroll."""
    return ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=padding, vertical=16),
                        content=ft.Column(list(hijos), spacing=spacing, scroll=ft.ScrollMode.AUTO, expand=True))


def refrescar(control: ft.Control) -> None:
    """update() seguro: si el control aún no está montado, no hace nada."""
    try:
        if control.page:
            control.update()
    except Exception:  # noqa: BLE001
        pass
