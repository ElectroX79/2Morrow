"""Shared Kairos styling and reusable UI pieces."""
from __future__ import annotations

from typing import Callable

import flet as ft

BRAND = "#0033A1"        # Hospital del Mar Research Institute logo blue
BRAND_MID = "#006CB7"    # web links and secondary actions
BRAND_DARK = "#004980"   # header/tab pressed state
BRAND_LIGHT = "#E7F0F9"  # soft blue background
ACCENT = "#F26A0F"       # Hospital del Mar orange accent
ORANGE = ACCENT
ORANGE_DARK = "#B4530C"
ORANGE_LIGHT = "#FDF0E7"
INK = "#1D2B36"
GRAY = "#5F6E79"
BACKGROUND = "#F6F3EE"
GREEN, AMBER, RED = "#2A9D8F", "#E9A23B", "#C0392B"
RISK_COLOR = {"bajo": GREEN, "medio": AMBER, "alto": RED}
RISK_INK = {"bajo": "#1E6E64", "medio": "#8A5A12", "alto": "#962D22"}  # dark text, readable on light backgrounds
RISK_TEXT = {"bajo": "Risc estimat baix", "medio": "Risc estimat mitjà", "alto": "Risc estimat alt"}
# Large type for patients (eyesight and hands): minimum 18 px and 60 px buttons
TEXT_SIZE, TEXT_LARGE, TEXT_TITLE = 18, 22, 28
BUTTON_HEIGHT = 60


def card(*controls: ft.Control, bg: str = "white", padding: int = 20) -> ft.Container:
    return ft.Container(bgcolor=bg, border_radius=18, padding=padding,
                        shadow=ft.BoxShadow(blur_radius=10, color=ft.Colors.with_opacity(0.07, "#0F172A"), offset=ft.Offset(0, 3)),
                        content=ft.Column(list(controls), spacing=10, tight=True))


def title(value: str, size: int = TEXT_TITLE) -> ft.Text:
    return ft.Text(value, size=size, weight=ft.FontWeight.BOLD, color=INK)


def text(value: str, size: int = TEXT_SIZE, color: str = INK, bold: bool = False) -> ft.Text:
    return ft.Text(value, size=size, color=color, weight=ft.FontWeight.BOLD if bold else None)


def big_button(value: str, on_click: Callable, selected: bool = False, color: str = ORANGE, expand: bool = True) -> ft.Container:
    return ft.Container(
        content=ft.Text(value, size=TEXT_SIZE, weight=ft.FontWeight.W_600, color="white" if selected else INK, text_align=ft.TextAlign.CENTER),
        height=BUTTON_HEIGHT, expand=expand, border_radius=16,
        alignment=ft.Alignment(0, 0) if expand else None,  # without expand: width of the text (otherwise it fails inside a Row)
        bgcolor=color if selected else "white", border=ft.Border.all(2, color if selected else "#DFE6E8"),
        on_click=on_click, padding=ft.Padding.symmetric(horizontal=14, vertical=6), ink=True)


def risk_chip(risk: str | None) -> ft.Container:
    color = RISK_COLOR.get(risk or "", GRAY)
    return ft.Container(content=ft.Text(RISK_TEXT.get(risk or "", "Sense dades"), size=14, weight=ft.FontWeight.BOLD,
                                        color=RISK_INK.get(risk or "", INK)),
                        bgcolor=ft.Colors.with_opacity(0.12, color), border_radius=99, padding=ft.Padding.symmetric(horizontal=12, vertical=4))


def section(value: str) -> ft.Text:
    """Small section label inside a card."""
    return ft.Text(value, size=15, color=GRAY, weight=ft.FontWeight.W_600)


def chip(value: str, active: bool, on_click: Callable, size: int = TEXT_SIZE) -> ft.Container:
    """Selectable pill (symptoms, activities, categories...)."""
    return ft.Container(content=ft.Text(value, size=size, color="white" if active else INK),
                        bgcolor=ORANGE if active else "white", border=ft.Border.all(2, ORANGE if active else "#DFE6E8"),
                        border_radius=99, padding=ft.Padding.symmetric(horizontal=16, vertical=10), on_click=on_click, ink=True)


def notice(heading: str, body: str, color: str = RED, *actions: ft.Control) -> ft.Container:
    """Alert card (symptoms > 24 h, urgency...)."""
    return card(ft.Row([ft.Icon(ft.Icons.WARNING_ROUNDED, color=color, size=30), text(heading, TEXT_LARGE, color, True)], wrap=True),
                text(body), *([ft.Row(list(actions), wrap=True, spacing=10, run_spacing=10)] if actions else []), bg="#FFF5F4")


def action_button(value: str, icon: ft.IconData, on_click: Callable | None = None, color: str = ORANGE, filled: bool = True, url: str | None = None) -> ft.Button:
    """Comfortably sized button with an icon (call, send, open a PDF...). With `url` it opens the link (tel:, /informes/...)."""
    return ft.Button(value, icon=icon, on_click=on_click, url=url, bgcolor=color if filled else "white", color="white" if filled else color,
                     height=52, style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=14), text_style=ft.TextStyle(size=16, weight=ft.FontWeight.W_600)))


def empty(value: str, icon: ft.IconData = ft.Icons.INBOX_ROUNDED) -> ft.Container:
    return card(ft.Row([ft.Icon(icon, color=GRAY), ft.Text(value, size=16, color=GRAY, expand=True)]))


def screen(*children: ft.Control, spacing: int = 14, padding: int = 20) -> ft.Container:
    """Standard container for a tab: a scrollable column."""
    return ft.Container(expand=True, padding=ft.Padding.symmetric(horizontal=padding, vertical=16),
                        content=ft.Column(list(children), spacing=spacing, scroll=ft.ScrollMode.AUTO, expand=True))


def refresh(control: ft.Control) -> None:
    """Safe update(): if the control is not mounted yet, it does nothing."""
    try:
        if control.page:
            control.update()
    except Exception:  # noqa: BLE001
        pass
