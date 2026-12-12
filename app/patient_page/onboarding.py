"""
Propósito:
    Alta del paciente la primera vez que entra (y edición desde Perfil): provincia (Cataluña), sexo, año de nacimiento,
    actividades que le gustan, hora del aviso diario y permisos. Se guarda como evento "perfil" en LogPatient.

Dependencias / Tablas: flet, theme_kairos, kairos_data (LogPatient "perfil"), weather_service.PROVINCIAS.

Contrato de Entrada/Salida:
    OnboardingPatient(page, db, perfil_usuario: dict, on_done: Callable[[], None], previo: dict | None = None)
        -> build() -> ft.Control ; al guardar llama on_done()
"""
from __future__ import annotations

from datetime import date
from typing import Callable

import flet as ft

import theme_kairos as K
from data_base import DatabaseManager
from kairos_data import guardar_evento
from weather_service import PROVINCIAS

ACTIVIDADES = ["Caminar por la mañana", "Nadar", "Siesta corta", "Yoga suave", "Fisioterapia", "Bici estática", "Estiramientos",
               "Meditar o respirar", "Leer", "Trabajar", "Tareas de casa", "Cocinar", "Hacer la compra", "Cuidar de otros",
               "Jardinería", "Salir con amigos", "Música o pintar"]
PERMISOS = [("meteo", "Usar el tiempo de mi provincia para la previsión"), ("unidad", "Compartir mis registros con mi unidad de EM"),
            ("familia", "Poder compartir mi previsión y avisos con mi familia")]


class OnboardingPatient:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil_usuario: dict, on_done: Callable[[], None], previo: dict | None = None) -> None:
        self.page, self.db, self.usuario, self.on_done = page, db, perfil_usuario, on_done
        p = previo or {}
        self.edicion = previo is not None
        self.datos: dict = {"provincia": p.get("provincia"), "sexo": p.get("sexo"), "anio_nacimiento": p.get("anio_nacimiento"),
                            "actividades": list(p.get("actividades") or []), "hora_aviso": p.get("hora_aviso", "21:00"),
                            "telefono": p.get("telefono", ""), "permisos": dict(p.get("permisos") or {k: True for k, _ in PERMISOS})}
        self.error = ""
        self.raiz = ft.Container(expand=True, bgcolor=K.FONDO)
        self.tel = ft.TextField(label="Móvil para el aviso diario (opcional)", value=self.datos["telefono"], keyboard_type=ft.KeyboardType.PHONE,
                                text_size=K.TXT, border_radius=12, bgcolor="white")

    def _set(self, k: str, v) -> None:
        self.datos[k] = v
        self.error = ""
        self._pintar()

    def _toggle_act(self, a: str) -> None:
        acts = set(self.datos["actividades"]) ^ {a}
        self.datos["actividades"] = [x for x in ACTIVIDADES if x in acts]
        self._pintar()

    def _permiso(self, k: str, v: bool) -> None:
        self.datos["permisos"][k] = v

    def _guardar(self, _=None) -> None:
        if not self.datos["provincia"] or not self.datos["sexo"] or not self.datos["anio_nacimiento"]:
            self.error = "Falta elegir provincia, sexo y año de nacimiento."
            self._pintar()
            return
        self.datos["telefono"] = (self.tel.value or "").strip()
        if guardar_evento(self.db, self.usuario.get("UUID", ""), "perfil", {**self.datos, "fecha": date.today().isoformat()}):
            self.on_done()
        else:
            self.error = "No se ha podido guardar. Revisa la conexión."
            self._pintar()

    def _pintar(self) -> None:
        d = self.datos
        nombre = (self.usuario.get("name") or "").split(" ")[0]
        anios = [str(a) for a in range(date.today().year - 18, 1929, -1)]
        hijos: list[ft.Control] = [
            K.titulo("Tus datos" if self.edicion else f"Bienvenida/o a Kairos, {nombre}"),
            K.texto("Kairos te ayuda a saber cómo estarás mañana y a repartir tu energía. Solo para personas con EM diagnosticada.", color=K.GRIS),
            K.tarjeta(K.seccion("¿Dónde vives? Por ahora Kairos funciona en Cataluña."),
                      ft.Row([K.chip(p, d["provincia"] == p, lambda e, p=p: self._set("provincia", p)) for p in PROVINCIAS], wrap=True, spacing=8, run_spacing=8)),
            K.tarjeta(K.seccion("Sobre ti"),
                      ft.Row([K.chip(s, d["sexo"] == s, lambda e, s=s: self._set("sexo", s)) for s in ("Femenino", "Masculino")], spacing=8),
                      ft.Dropdown(label="Año de nacimiento", value=str(d["anio_nacimiento"]) if d["anio_nacimiento"] else None, width=240,
                                  options=[ft.dropdown.Option(a) for a in anios], on_select=lambda e: self._set("anio_nacimiento", int(e.control.value)))),
            K.tarjeta(K.seccion("¿Qué te gusta hacer? Kairos solo te propondrá cosas de esta lista."),
                      ft.Row([K.chip(a, a in d["actividades"], lambda e, a=a: self._toggle_act(a), 16) for a in ACTIVIDADES], wrap=True, spacing=8, run_spacing=8)),
            K.tarjeta(K.seccion("Aviso diario para registrar tu día"),
                      ft.Row([K.chip(h, d["hora_aviso"] == h, lambda e, h=h: self._set("hora_aviso", h)) for h in ("20:00", "21:00", "22:00")], spacing=8),
                      self.tel, K.texto("Por WhatsApp con botones (3 preguntas). Lo que contestes aparece en la app.", 14, K.GRIS)),
            K.tarjeta(K.seccion("Tú decides qué datos usamos"),
                      *[ft.Switch(label=t, value=bool(d["permisos"].get(k, True)), active_color=K.NARANJA, label_text_style=ft.TextStyle(size=16),
                                  on_change=lambda e, k=k: self._permiso(k, e.control.value)) for k, t in PERMISOS]),
        ]
        if self.error:
            hijos.append(K.texto(self.error, color=K.ROJO, bold=True))
        hijos.append(ft.Row([K.boton_grande("Guardar" if self.edicion else "Empezar", self._guardar, seleccionado=True)]))
        if self.edicion:
            hijos.append(ft.Row([K.boton_grande("Cancelar", lambda e: self.on_done())]))
        self.raiz.content = K.pantalla(*hijos)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self._pintar()
        return self.raiz
