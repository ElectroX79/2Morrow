"""
Propósito:
    Check-in por voz para la pestaña "Registrar": transcripción en tiempo real (en catalán, en local con Vosk y sin API key)
    y extracción de cansancio, sueño, estrés y síntomas para rellenar las preguntas del registro diario.
    El audio no se guarda: solo pasa por memoria mientras se transcribe.

Dependencias / Tablas:
    flet, theme_kairos, agents.stt (Vosk + sounddevice), agents.checkin (extracción por reglas). No escribe en la BD:
    devuelve los campos a RegistrarPatient, que los guarda con su flujo normal.

Contrato de Entrada/Salida:
    VozCheckin(page, on_result) -> build() -> ft.Control
    on_result(campos: dict, texto: str)   campos ⊂ {cansancio, horas_sueno, nivel_estres, sintomas: list[str]}
    (claves y valores de PREGUNTAS / SINTOMAS de registrar.py y prediction_models/fatigue_model.py)
"""
from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path
from typing import Callable

import flet as ft

import theme_kairos as K

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Síntomas de agents.checkin -> síntomas del modelo de Kairos
_MAPA_SINTOMAS = {"formigueig": "parestesias", "visio": "vision_borrosa", "equilibri": "mareo_inestabilidad",
                  "bufeta": "problemas_vejiga", "cognitiu": "boira_mental", "debilitat": "debilidad_motora"}
_EXTRA_SINTOMAS = {"diplopia": r"doble", "dolor_ocular": r"(mal|dolor)[^.]{0,12}(ull|ulls|ojo|ojos)"}
_ESTRES = [(r"(molt|mucho|molt d'|bastant|super)\s*estr[eèé]s|estressad[ao] del tot|agobiad", 3),
           (r"una mica d'estr|algo de estr|un poco de estr|estressad|estresad", 2),
           (r"sense estr|sin estr|tranquil|relaxad|relajad", 0),
           (r"estr[eèé]s", 2)]


def _cubeta(valor: float, cortes: list[float], valores: list[float]) -> float:
    for c, v in zip(cortes, valores):
        if valor < c:
            return v
    return valores[-1]


def extraer_campos(texto: str) -> dict:
    """Texto libre (catalán o castellano) -> campos de las preguntas del registro."""
    from agents import checkin

    t = texto.lower()
    camps = checkin.clean_fields(checkin.extract_rules(texto))
    out: dict = {}
    if "fatiga" in camps:
        out["cansancio"] = _cubeta(camps["fatiga"], [4, 6, 9], [2, 4, 6, 9])
    if "son_hores" in camps:
        out["horas_sueno"] = _cubeta(camps["son_hores"], [5, 6, 7, 8], [4.5, 5.5, 6.5, 7.5, 8.5])
    for patron, valor in _ESTRES:
        if re.search(patron, t):
            out["nivel_estres"] = valor
            break
    sint = {_MAPA_SINTOMAS[s] for s in camps.get("simptomes", []) if s in _MAPA_SINTOMAS}
    sint |= {s for s, p in _EXTRA_SINTOMAS.items() if re.search(p, t)}
    if sint:
        out["sintomas"] = sorted(sint)
    return out


def describir(campos: dict) -> str:
    partes = []
    if "cansancio" in campos:
        partes.append({2: "poco cansancio", 4: "algo de cansancio", 6: "bastante cansancio", 9: "muchísimo cansancio"}[campos["cansancio"]])
    if "horas_sueno" in campos:
        partes.append(f"unas {campos['horas_sueno']:g} h de sueño")
    if "nivel_estres" in campos:
        partes.append(["sin estrés", "estrés normal", "bastante estrés", "mucho estrés"][int(campos["nivel_estres"])])
    if campos.get("sintomas"):
        from kairos_service import SINTOMAS_ES
        partes.append("síntomas: " + ", ".join(SINTOMAS_ES.get(s, s) for s in campos["sintomas"]))
    return ", ".join(partes)


class VozCheckin:
    def __init__(self, page: ft.Page, on_result: Callable[[dict, str], None]) -> None:
        self.page, self.on_result = page, on_result
        self.live = None
        self.boton = ft.FilledButton("Pulsa y habla", icon=ft.Icons.MIC_ROUNDED, on_click=self._toggle,
                                     style=ft.ButtonStyle(bgcolor=K.NARANJA, color="white"), height=K.ALTO_BOTON)
        self.nivel = ft.ProgressBar(value=0, visible=False, color=K.VERDE, bgcolor="#ECEAE6", height=8, border_radius=8)
        self.texto_vivo = ft.Text("", size=K.TXT, italic=True, color=K.TINTA)
        self.estado = ft.Text("", size=14, italic=True, color=K.GRIS)
        # --- revisión: el paciente confirma o corrige lo transcrito antes de rellenar nada ---
        self.editor = ft.TextField(label="Lo que he entendido (puedes corregirlo)", multiline=True, min_lines=2, max_lines=5,
                                   text_size=K.TXT, bgcolor="white", border_color=K.NARANJA)
        self.resumen = ft.Text("", size=16, weight=ft.FontWeight.W_500, color=K.TINTA)
        self.revision = ft.Column([
            self.editor, self.resumen,
            ft.Row([ft.FilledButton("Confirmar", icon=ft.Icons.CHECK_ROUNDED, on_click=self._confirmar, height=K.ALTO_BOTON,
                                    style=ft.ButtonStyle(bgcolor=K.VERDE, color="white")),
                    ft.OutlinedButton("Volver a analizar", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._reanalizar, height=K.ALTO_BOTON),
                    ft.TextButton("Volver a grabar", icon=ft.Icons.MIC_ROUNDED, on_click=self._regrabar)],
                   wrap=True, spacing=10, run_spacing=10),
        ], spacing=10, visible=False)
        self.campos: dict = {}
        self._ocupado = False  # evita dobles clics mientras arranca o para el micro
        self.card = K.tarjeta(K.seccion("Cuéntamelo con la voz (en catalán)"),
                              K.texto("Ej.: «he dormit cinc hores, estic molt cansada i tinc formigueig»", 15, K.GRIS),
                              ft.Row([self.boton]), self.nivel, self.texto_vivo, self.estado, self.revision, bg=K.NARANJA_CLARO)

    # --- revisión ---
    def _analizar(self) -> None:
        self.campos = extraer_campos(self.editor.value or "")
        self.resumen.value = ("He entendido: " + describir(dict(self.campos)) + ".") if self.campos \
            else "No he sacado ningún dato. Corrige el texto o responde con los botones."

    def _mostrar_revision(self, texto: str) -> None:
        self.editor.value = texto
        self._analizar()
        self.texto_vivo.value = ""
        self.estado.value = "Revisa el texto: si está bien, pulsa Confirmar; si no, corrígelo y pulsa Volver a analizar."
        self.revision.visible = True
        self._update()

    def _reanalizar(self, e=None) -> None:
        self._analizar()
        self._update()

    def _confirmar(self, e=None) -> None:
        self._analizar()  # por si ha editado el texto sin volver a analizar
        if not self.campos:
            self._update()
            return
        campos, texto = dict(self.campos), self.editor.value or ""
        self.revision.visible = False
        self.estado.value = "Hecho: he rellenado las respuestas. Revisa y completa lo que falte."
        self._update()
        self.on_result(campos, texto)

    async def _regrabar(self, e=None) -> None:
        self.revision.visible = False
        self.campos = {}
        await self._toggle()

    # --- refresco seguro desde los callbacks del micro ---
    def _update(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass

    def _set_nivel(self, v: float) -> None:
        self.nivel.value = v
        self._update()

    def _set_texto(self, t: str) -> None:
        self.texto_vivo.value = t or "…"
        self._update()

    def _boton_reposo(self) -> None:
        self.boton.content, self.boton.icon = "Pulsa y habla", ft.Icons.MIC_ROUNDED
        self.boton.style = ft.ButtonStyle(bgcolor=K.NARANJA, color="white")
        self.nivel.visible = False

    async def _toggle(self, e=None) -> None:
        if self._ocupado:
            return
        self._ocupado = True
        try:
            await self._toggle_inner()
        finally:
            self._ocupado = False

    async def _toggle_inner(self) -> None:
        from agents import stt

        if self.live is None:
            self.revision.visible = False
            try:
                import sounddevice  # noqa: F401
            except Exception:  # noqa: BLE001
                self.estado.value = "No encuentro el micrófono (falta sounddevice)."
                self._update()
                return
            if not stt.vosk_ready():
                self.estado.value = "Descargando el modelo de voz en catalán (~40 MB, solo la primera vez)…"
                self._update()
                try:
                    await asyncio.to_thread(stt.download_vosk_model)
                except Exception as ex:  # noqa: BLE001
                    self.estado.value = f"No se ha podido descargar el modelo: {ex}"
                    self._update()
                    return
            self.estado.value = "Preparando el micrófono…"
            self._update()
            live = stt.make_live_transcriber(on_text=self._set_texto, on_level=self._set_nivel)
            try:
                await live.start()
            except Exception as ex:  # noqa: BLE001
                self.estado.value = f"No he podido empezar a escuchar: {ex}"
                self._update()
                return
            self.live = live
            self.boton.content, self.boton.icon = "Escuchando… pulsa para acabar", ft.Icons.STOP_ROUNDED
            self.boton.style = ft.ButtonStyle(bgcolor=K.ROJO, color="white")
            self.nivel.visible = True
            self.texto_vivo.value = "Habla ahora…"
            self.estado.value = "Transcripción local con Vosk (catalán). El audio no se guarda."
            self._update()
            return

        live, self.live = self.live, None
        self._boton_reposo()
        self.estado.value = "Acabando la transcripción…"
        self._update()
        try:
            texto = await live.stop()
        except Exception as ex:  # noqa: BLE001
            self.estado.value = f"No se ha podido transcribir: {ex}"
            self._update()
            return
        if not texto:
            self._mostrar_revision("")
            self.estado.value = "No he oído nada. Vuelve a grabar más cerca del micrófono, o escríbelo aquí y pulsa Volver a analizar."
            self._update()
            return
        self._mostrar_revision(texto)

    def build(self) -> ft.Control:
        return self.card
