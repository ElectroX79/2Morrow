"""Voice check-in: browser microphone -> local Vosk transcription -> check-in fields.

The audio is streamed as raw PCM16 from the browser to this process, fed to Vosk and
discarded immediately. Nothing is written to disk or to Supabase.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable

import flet as ft

import theme_kairos as K

SAMPLE_RATE = 16000


def _voice_enabled() -> bool:
    """Local by default; disabled on Render unless explicitly overridden."""
    override = os.getenv("VOICE_CHECKIN")
    if override is not None:
        return override.strip().lower() not in ("0", "false", "no", "off")
    on_render = os.getenv("RENDER", "").strip().lower() in ("1", "true", "yes") or bool(os.getenv("RENDER_EXTERNAL_HOSTNAME"))
    return not on_render


VOICE_ENABLED = _voice_enabled()
MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "vosk-model-small-ca-0.4"

FATIGUE_WORDS = [
    (r"esgotad|rebentad|destrossad|no puc m[eé]s|agotad", 9),
    (r"molt cansad|molt cansat|fatal|muy cansad", 8),
    (r"cansad|cansat", 6),
    (r"una mica cansad|regular", 5),
    (r"\bb[eé]\b|bien|amb energia|genial|perfect", 2),
]
SYMPTOM_PATTERNS = {
    "parestesias": r"formigu|hormigue|adormi",
    "vision_borrosa": r"visi[oó]|veig borr|vista|no hi veig|veure-hi",
    "mareo_inestabilidad": r"equilibri|mare(g|j)|equilibrio",
    "dolor_ocular": r"(mal|dolor)[^.]{0,12}(ull|ulls|ojo|ojos)",
    "diplopia": r"doble",
    "problemas_vejiga": r"bufeta|pip[ií]|orinar|urg[eè]nc",
    "boira_mental": r"boira|mem[oò]ria|concentra|niebla",
    "debilidad_motora": r"debil|feblesa|cames fluixes|piernas",
}
URGENCY_PATTERNS = {
    "No puc moure un costat del cos": r"no puc moure|mitja cara|mig cos|un costat del cos",
    "Em costa parlar o empassar": r"em costa parlar|dificultat per parlar|empassar|trago",
    "Pèrdua sobtada de visió": r"perd(ut|re).{0,20}visi|no hi veig",
    "Febre alta i empitjorament": r"febre alta",
}
NUMBER_WORDS = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "dues": 2, "tres": 3, "quatre": 4, "cuatro": 4,
    "cinc": 5, "cinco": 5, "sis": 6, "seis": 6, "set": 7, "siete": 7, "vuit": 8, "ocho": 8,
    "nou": 9, "nueve": 9, "deu": 10, "diez": 10,
}
NUMBER = r"(\d+(?:[.,]\d+)?|" + "|".join(NUMBER_WORDS) + r")"

_MODEL = None
_MODEL_LOCK = threading.Lock()


def _load_model():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            import vosk

            vosk.SetLogLevel(-1)
            if not MODEL_DIR.exists():
                raise RuntimeError(f"Missing Vosk model at {MODEL_DIR}")
            _MODEL = vosk.Model(str(MODEL_DIR))
    return _MODEL


class _VoskSession:
    """Incremental recognizer over raw PCM16 chunks."""

    def __init__(self) -> None:
        import vosk

        self._rec = vosk.KaldiRecognizer(_load_model(), SAMPLE_RATE)
        self._parts: list[str] = []

    def feed(self, chunk: bytes) -> str:
        if self._rec.AcceptWaveform(chunk):
            self._parts.append(json.loads(self._rec.Result()).get("text", ""))
            return ""
        return json.loads(self._rec.PartialResult()).get("partial", "")

    def final(self) -> str:
        self._parts.append(json.loads(self._rec.FinalResult()).get("text", ""))
        return " ".join(" ".join(self._parts).split())


def _number(value: str) -> float:
    value = value.strip().lower()
    return float(NUMBER_WORDS.get(value, value.replace(",", ".")))


def _bucket(value: float, cuts: list[float], values: list[float]) -> float:
    for cut, result in zip(cuts, values):
        if value < cut:
            return result
    return values[-1]


def extract_fields(text: str) -> dict:
    """Free Catalan/Spanish text -> answers for the existing check-in questions."""
    text = text.lower()
    fields: dict = {}

    match = re.search(r"(cansament|fatiga|cansancio)[^0-9]{0,12}" + NUMBER, text)
    if match:
        fields["cansancio"] = _bucket(_number(match.group(2)), [4, 6, 9], [2, 4, 6, 9])
    else:
        for pattern, value in FATIGUE_WORDS:
            if re.search(pattern, text):
                fields["cansancio"] = _bucket(value, [4, 6, 9], [2, 4, 6, 9])
                break

    match = (re.search(NUMBER + r"\s*h(?:ores|oras)?\b[^.]{0,20}?(dormi|dorm)", text)
             or re.search(r"(?:dormit|dormido|dormir)[^0-9]{0,15}" + NUMBER, text))
    if match:
        fields["horas_sueno"] = _bucket(_number(match.group(1)), [5, 6, 7, 8], [4.5, 5.5, 6.5, 7.5, 8.5])
    elif re.search(r"dormit (fatal|malament|poc)|he dormido mal|no he dormit", text):
        fields["horas_sueno"] = 4.5

    if re.search(r"(molt|molta|mucha|mucho|bastant|super)\s*d?'?\s*estr[eèé]s|estressad[ao] del tot|agobiad", text):
        fields["nivel_estres"] = 3
    elif re.search(r"una mica d'estr|algo de estr|un poco de estr|estressad|estresad|força estr|bastante estr", text):
        fields["nivel_estres"] = 2
    elif re.search(r"sense estr|sin estr|tranquil|relaxad|relajad", text):
        fields["nivel_estres"] = 0
    elif re.search(r"estr[eèé]s", text):
        fields["nivel_estres"] = 1

    symptoms = [key for key, pattern in SYMPTOM_PATTERNS.items() if re.search(pattern, text)]
    if symptoms:
        fields["sintomas"] = symptoms
    urgency = [label for label, pattern in URGENCY_PATTERNS.items() if re.search(pattern, text)]
    if urgency:
        fields["urgencias"] = urgency
    return fields


def describe(fields: dict) -> str:
    from kairos_service import SYMPTOM_LABELS

    parts = []
    if "cansancio" in fields:
        parts.append({2: "poc cansament", 4: "una mica de cansament",
                      6: "força cansament", 9: "molt cansament"}[fields["cansancio"]])
    if "horas_sueno" in fields:
        parts.append(f"{fields['horas_sueno']:g} h de son")
    if "nivel_estres" in fields:
        parts.append(["sense estrès", "estrès normal", "força estrès", "molt estrès"][int(fields["nivel_estres"])])
    if fields.get("sintomas"):
        parts.append("símptomes: " + ", ".join(SYMPTOM_LABELS.get(s, s) for s in fields["sintomas"]))
    if fields.get("urgencias"):
        parts.append("urgència: " + ", ".join(fields["urgencias"]))
    return "He entès: " + "; ".join(parts) if parts else "No he tret cap dada. Corregeix el text o respon amb els botons."


class VoiceCheckIn:
    """Visible voice shortcut for the first check-in screen."""

    def __init__(self, page: ft.Page, on_result: Callable[[dict, str], None]) -> None:
        self.page = page
        self.on_result = on_result
        self._session: _VoskSession | None = None
        self._recorder = None
        self._far = None
        self._busy = False
        self._last_text = 0.0
        self.available = True
        self.enabled = VOICE_ENABLED
        self.error = ""

        if not self.enabled:
            self._far = None
            self.available = False
        else:
            try:
                import flet_audio_recorder as far

                self._far = far
            except Exception as exc:  # noqa: BLE001 - keep the manual check-in usable
                self.available = False
                self.error = str(exc)

        self.button = ft.Button("Parla ara", icon=ft.Icons.MIC_ROUNDED, on_click=self._toggle,
                                bgcolor=K.ORANGE, color="white", height=52)
        self.status = ft.Text("", size=14, color=K.GRAY, italic=True)
        self.live_text = ft.Text("", size=K.TEXT_SIZE, color=K.INK, italic=True)
        self.editor = ft.TextField(label="Què he entès (ho pots corregir)", value="", multiline=True,
                                   min_lines=2, max_lines=5, text_size=K.TEXT_SIZE)
        self.summary = ft.Text("", size=16, color=K.INK)
        self.review = ft.Column([
            self.editor, self.summary,
            ft.Row([
                ft.Button("Confirma", icon=ft.Icons.CHECK_ROUNDED, on_click=self._confirm,
                          bgcolor=K.GREEN, color="white", height=48),
                ft.OutlinedButton("Torna a analitzar", icon=ft.Icons.REFRESH_ROUNDED, on_click=self._analyze),
                ft.TextButton("Torna a gravar", icon=ft.Icons.MIC_ROUNDED, on_click=self._toggle),
            ], wrap=True, spacing=10, run_spacing=10),
        ], spacing=10, visible=False)
        self.fields: dict = {}

    def build(self) -> ft.Control:
        if not self.enabled:
            return K.card(
                K.section("O parla-ho (en català)"),
                K.text("Funció en desenvolupament (WIP). El check-in per veu només està disponible en local per motius d'escalabilitat."),
                K.text("De moment, respon amb els botons; la resta funciona igual.", 14, K.GRAY),
                bg=K.BRAND_LIGHT,
            )
        if not self.available:
            return K.card(K.section("O parla-ho (en català)"),
                          K.text("La veu no està disponible en aquest entorn. Pots respondre amb els botons.",
                                 color=K.GRAY), bg=K.ORANGE_LIGHT)
        return K.card(
            K.section("O parla-ho (en català)"),
            K.text("Prem el micro i explica com estàs. Després revisaràs el text abans de desar res."),
            ft.Row([self.button]), self.status, self.live_text, self.review,
            K.text("El so no es guarda: es transcriu al servidor i s'esborra.", 13, K.GRAY),
            bg=K.ORANGE_LIGHT,
        )

    # ---------- recording ----------
    async def _toggle(self, e=None) -> None:
        if self._busy:
            return
        self._busy = True
        try:
            if self._session is None:
                await self._start()
            else:
                await self._stop()
        finally:
            self._busy = False

    async def _start(self) -> None:
        if self._far is None:
            self._set_status("La veu no està disponible en aquest entorn.")
            return
        if self._recorder is None:
            try:
                self._recorder = self._far.AudioRecorder(
                    configuration=self._far.AudioRecorderConfiguration(
                        encoder=self._far.AudioEncoder.PCM16BITS, sample_rate=SAMPLE_RATE, channels=1
                    ),
                    on_stream=self._on_chunk,
                )
                self.page.services.append(self._recorder)
                self._update()
            except Exception as exc:  # noqa: BLE001
                self._set_status(f"No he pogut preparar el micròfon: {exc}")
                return
        self.review.visible = False
        self.editor.value = ""
        self.summary.value = ""
        self.live_text.value = ""
        self._last_text = 0.0
        self._set_status("Preparant el model de veu…")
        try:
            await asyncio.to_thread(_load_model)
            self._session = await asyncio.to_thread(_VoskSession)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"No he pogut preparar la veu: {exc}")
            return
        self._set_status("Preparant el micròfon…")
        try:
            started = await self._recorder.start_recording()
        except Exception as exc:  # noqa: BLE001
            self._session = None
            self._set_status(f"No he pogut obrir el micròfon: {exc}")
            return
        if not started:
            self._session = None
            self._set_status("No he pogut començar a gravar. Comprova el permís del micròfon.")
            return
        self.button.content = "Escoltant… prem per acabar"
        self.button.icon = ft.Icons.STOP_ROUNDED
        self.button.bgcolor = K.RED
        self._set_status("Escoltant en català. Parla amb tranquil·litat.")

    async def _stop(self) -> None:
        self._set_status("Acabant la transcripció…")
        try:
            await self._recorder.stop_recording()
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"No he pogut aturar la gravació: {exc}")
        await asyncio.sleep(0.25)  # let the last streamed chunks arrive
        session, self._session = self._session, None
        self._reset_button()
        text = ""
        if session is not None:
            try:
                text = session.final()
            except Exception as exc:  # noqa: BLE001
                self._set_status(f"No he pogut transcriure: {exc}")
                return
        if not text:
            self._set_status("No he sentit res. Torna-ho a provar o respon amb els botons.")
            self.live_text.value = ""
            self.page.update()
            return
        self._show_review(text)

    def _on_chunk(self, e) -> None:
        if self._session is None:
            return
        try:
            partial = self._session.feed(e.chunk)
        except Exception as exc:  # noqa: BLE001
            self._session = None
            self._set_status(f"Error de transcripció: {exc}")
            return
        now = time.monotonic()
        if partial and now - self._last_text > 0.25:
            self._last_text = now
            self.live_text.value = partial
            self._update()

    def _reset_button(self) -> None:
        self.button.content = "Parla ara"
        self.button.icon = ft.Icons.MIC_ROUNDED
        self.button.bgcolor = K.ORANGE

    # ---------- review ----------
    def _show_review(self, text: str) -> None:
        self.editor.value = text
        self.live_text.value = ""
        self.review.visible = True
        self._analyze()
        self._set_status("Revisa el text: si és correcte, prem Confirma; si no, corregeix-lo.")

    def _analyze(self, e=None) -> None:
        self.fields = extract_fields(self.editor.value or "")
        self.summary.value = describe(self.fields)
        self._update()

    def _confirm(self, e=None) -> None:
        self._analyze()
        if not self.fields:
            return
        fields, text = dict(self.fields), self.editor.value or ""
        self.review.visible = False
        self._set_status("Fet: he omplert les respostes. Revisa la pregunta i continua.")
        self._update()
        self.on_result(fields, text)

    # ---------- safe UI updates ----------
    def _set_status(self, message: str) -> None:
        self.status.value = message
        self._update()

    def _update(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass
