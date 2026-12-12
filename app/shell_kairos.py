"""
Propósito: Marco común de navegación de Kairos (cabecera naranja + vista + barra de pestañas inferior) para los tres roles.
    Sustituye al patrón de GeneralManager del ejemplo conservando su contrato (secciones con .build()).
Dependencias / Tablas: flet, theme_kairos. No accede a datos.
Contrato de Entrada/Salida:
    ShellKairos(page, nombre: str, subtitulo: str, secciones: list[dict], on_logout: Callable | None, extra_header: list | None)
        secciones = [{"titulo", "icono", "icono_out", "vista"}] ; vista = objeto con build() -> ft.Control
    .build() -> ft.Container ;  .ir_a(titulo: str) cambia de pestaña ;  .refrescar_actual() vuelve a construir la vista
"""
from __future__ import annotations

from typing import Callable

import flet as ft

import theme_kairos as K


class ShellKairos:
    def __init__(self, page: ft.Page, nombre: str, subtitulo: str, secciones: list[dict],
                 on_logout: Callable | None = None, extra_header: list[ft.Control] | None = None) -> None:
        self.page, self.secciones, self.on_logout = page, secciones, on_logout
        self.indice = 0
        self.cuerpo = ft.Container(expand=True)
        self.barra = ft.Row(alignment=ft.MainAxisAlignment.SPACE_AROUND, scroll=ft.ScrollMode.AUTO)
        acciones = list(extra_header or [])
        if on_logout:
            acciones.append(ft.IconButton(ft.Icons.LOGOUT_ROUNDED, icon_color="white", tooltip="Cerrar sesión", on_click=lambda e: on_logout()))
        self.cabecera = ft.Container(
            bgcolor=K.NARANJA, padding=ft.Padding.symmetric(horizontal=18, vertical=10),
            content=ft.Row([ft.Row([ft.Icon(ft.Icons.WB_TWILIGHT_ROUNDED, color="white", size=28),
                                    ft.Column([ft.Text("Kairos", size=20, weight=ft.FontWeight.BOLD, color="white"),
                                               ft.Text(f"{nombre} · {subtitulo}", size=13, color="white")], spacing=0, tight=True)], spacing=10),
                            ft.Row(acciones, spacing=0)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN))
        self._pintar()

    def ir_a(self, titulo: str) -> None:
        idx = next((i for i, s in enumerate(self.secciones) if s["titulo"] == titulo), None)
        if idx is not None:
            self._cambiar(idx, forzar=True)

    def refrescar_actual(self) -> None:
        self._cambiar(self.indice, forzar=True)

    def _cambiar(self, idx: int, forzar: bool = False) -> None:
        if idx == self.indice and not forzar:
            return
        self.indice = idx
        self._pintar()
        try:
            self.page.update()
        except Exception:  # noqa: BLE001 - página aún no montada
            pass

    def _contenido(self, sec: dict) -> ft.Control:
        try:
            return sec["vista"].build()
        except Exception as e:  # noqa: BLE001 - una vista rota no debe tumbar la app
            print(f"Error construyendo {sec['titulo']}: {e}")
            return K.pantalla(K.titulo(sec["titulo"]), K.texto(f"No se ha podido cargar esta sección: {e}", color=K.ROJO))

    def _pintar(self) -> None:
        self.cuerpo.content = self._contenido(self.secciones[self.indice])
        self.barra.controls = []
        for i, s in enumerate(self.secciones):
            activo = i == self.indice
            col = K.NARANJA_OSCURO if activo else K.GRIS
            self.barra.controls.append(ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=6), border_radius=14,
                bgcolor=ft.Colors.with_opacity(0.12, K.NARANJA) if activo else None, on_click=lambda e, i=i: self._cambiar(i), ink=True,
                content=ft.Column([ft.Icon(s["icono"] if activo else s["icono_out"], color=col, size=26),
                                   ft.Text(s["titulo"], size=13, color=col, weight=ft.FontWeight.BOLD if activo else ft.FontWeight.W_500)],
                                  spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)))

    def build(self) -> ft.Container:
        return ft.Container(expand=True, bgcolor=K.FONDO, content=ft.Column([
            self.cabecera, self.cuerpo,
            ft.Container(bgcolor="white", padding=ft.Padding.symmetric(horizontal=8, vertical=6), content=self.barra,
                         shadow=ft.BoxShadow(blur_radius=10, color=ft.Colors.with_opacity(0.08, "#0F172A"), offset=ft.Offset(0, -2)))], spacing=0, expand=True))
