"""Shared navigation frame: header, view and tab bar."""
from __future__ import annotations

from typing import Callable

import flet as ft

import theme_kairos as K


class ShellKairos:
    def __init__(self, page: ft.Page, name: str, subtitle: str, sections: list[dict],
                 on_logout: Callable | None = None, extra_header: list[ft.Control] | None = None) -> None:
        self.page, self.sections, self.on_logout = page, sections, on_logout
        self.index = 0
        self.body = ft.Container(expand=True)
        self.bar = ft.Row(alignment=ft.MainAxisAlignment.SPACE_AROUND, scroll=ft.ScrollMode.AUTO)
        actions = list(extra_header or [])
        if on_logout:
            actions.append(ft.IconButton(ft.Icons.LOGOUT_ROUNDED, icon_color="white", tooltip="Tanca la sessió", on_click=lambda e: on_logout()))
        self.header = ft.Container(
            bgcolor=K.ORANGE, padding=ft.Padding.symmetric(horizontal=18, vertical=10),
            content=ft.Row([ft.Row([ft.Icon(ft.Icons.WB_TWILIGHT_ROUNDED, color="white", size=28),
                                    ft.Column([ft.Text("Kairos", size=20, weight=ft.FontWeight.BOLD, color="white"),
                                               ft.Text(f"{name} · {subtitle}", size=13, color="white")], spacing=0, tight=True)], spacing=10),
                            ft.Row(actions, spacing=0)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN))
        self._render()

    def go_to(self, section_title: str) -> None:
        index = next((i for i, s in enumerate(self.sections) if s["title"] == section_title), None)
        if index is not None:
            self._switch_to(index, force=True)

    def refresh_current(self) -> None:
        self._switch_to(self.index, force=True)

    def _switch_to(self, index: int, force: bool = False) -> None:
        if index == self.index and not force:
            return
        self.index = index
        self._render()
        try:
            self.page.update()
        except Exception:  # noqa: BLE001 - page not mounted yet
            pass

    def _content(self, section: dict) -> ft.Control:
        try:
            return section["view"].build()
        except Exception as e:  # noqa: BLE001 - a broken view must not take down the app
            print(f"Error building {section['title']}: {e}")
            return K.screen(K.title(section["title"]), K.text(f"No s'ha pogut carregar aquesta secció: {e}", color=K.RED))

    def _render(self) -> None:
        self.body.content = self._content(self.sections[self.index])
        self.bar.controls = []
        for i, section in enumerate(self.sections):
            active = i == self.index
            color = K.ORANGE_DARK if active else K.GRAY
            self.bar.controls.append(ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=6), border_radius=14,
                bgcolor=ft.Colors.with_opacity(0.12, K.ORANGE) if active else None, on_click=lambda e, i=i: self._switch_to(i), ink=True,
                content=ft.Column([ft.Icon(section["icon"] if active else section["icon_out"], color=color, size=26),
                                   ft.Text(section["title"], size=13, color=color, weight=ft.FontWeight.BOLD if active else ft.FontWeight.W_500)],
                                  spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)))

    def build(self) -> ft.Container:
        return ft.Container(expand=True, bgcolor=K.BACKGROUND, content=ft.Column([
            self.header, self.body,
            ft.Container(bgcolor="white", padding=ft.Padding.symmetric(horizontal=8, vertical=6), content=self.bar,
                         shadow=ft.BoxShadow(blur_radius=10, color=ft.Colors.with_opacity(0.08, "#0F172A"), offset=ft.Offset(0, -2)))], spacing=0, expand=True))
