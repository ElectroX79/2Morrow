"""Veu → text.

- Transcripció: Grok Speech-to-Text (POST https://api.x.ai/v1/stt).
  Accepta WAV, MP3, OGG/Opus (notes de veu de WhatsApp), M4A, WebM...
- Gravació a l'ordinador (app Flet d'escriptori): `sounddevice`.
  Al mòbil caldria el control `flet-audio-recorder` i `flet build`.

Privacitat: després de transcriure, l'àudio s'esborra (només guardem el text).
"""
from __future__ import annotations

import logging
import threading
import wave
from pathlib import Path

import httpx

from .config import settings

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000  # freqüència nativa del model


class STTError(RuntimeError):
    pass


def transcribe(audio_path: str | Path, delete_after: bool = True) -> str:
    """Transcriu un fitxer d'àudio amb Grok STT i retorna el text."""
    path = Path(audio_path)
    if not settings.xai_api_key:
        raise STTError("Falta XAI_API_KEY per transcriure àudio")
    data = {"model": settings.stt_model}
    if settings.stt_language:
        data["language"] = settings.stt_language
    try:
        with path.open("rb") as f:
            # els camps d'opcions van abans; el fitxer, l'últim
            r = httpx.post(
                f"{settings.xai_base_url}/stt",
                headers={"Authorization": f"Bearer {settings.xai_api_key}"},
                data=data,
                files={"file": (path.name, f)},
                timeout=90,
            )
        if r.status_code >= 400:
            raise STTError(f"STT {r.status_code}: {r.text[:300]}")
        return (r.json().get("text") or "").strip()
    finally:
        if delete_after:
            path.unlink(missing_ok=True)


class Recorder:
    """Gravadora simple per a escriptori (mantén premut / torna a prémer)."""

    def __init__(self, max_seconds: int = 60):
        self.max_seconds = max_seconds
        self._frames: list = []
        self._stream = None
        self._lock = threading.Lock()

    @staticmethod
    def supported() -> bool:
        try:
            import sounddevice  # noqa: F401
            return True
        except Exception:  # PortAudio absent, etc.
            return False

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        import sounddevice as sd

        self._frames = []
        max_frames = self.max_seconds * SAMPLE_RATE

        def cb(indata, frames, time_info, status):  # noqa: ARG001
            with self._lock:
                if sum(len(x) for x in self._frames) < max_frames:
                    self._frames.append(indata.copy())

        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=cb)
        self._stream.start()

    def stop(self, out_path: str | Path) -> Path | None:
        import numpy as np

        if self._stream is None:
            return None
        self._stream.stop()
        self._stream.close()
        self._stream = None
        with self._lock:
            if not self._frames:
                return None
            audio = np.concatenate(self._frames)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(audio.tobytes())
        return out


class LiveTranscriber:
    """Transcripció en temps real amb Grok STT per WebSocket (wss://api.x.ai/v1/stt).

    Envia el micròfon en trames PCM16 mono de 16 kHz de 100 ms (3.200 bytes) i va
    cridant `on_text(text)` amb el text provisional mentre la persona parla.
    `on_level(0..1)` permet pintar un indicador de volum (per saber que el micro
    capta so). Tot s'executa dins el bucle asyncio de l'app.
    """

    FRAME_SAMPLES = SAMPLE_RATE // 10  # 100 ms

    def __init__(self, on_text, on_level=None, language: str | None = None):
        self.on_text = on_text
        self.on_level = on_level
        self.language = language if language is not None else settings.stt_language
        self.committed = ""
        self.locked = ""
        self.live = ""
        self.error: str | None = None
        self._ws = None
        self._stream = None
        self._queue = None
        self._ready = None
        self._tasks: list = []

    @property
    def text(self) -> str:
        return (self.committed + self.locked + self.live).strip()

    async def start(self) -> None:
        import asyncio
        from urllib.parse import urlencode

        import sounddevice as sd
        from websockets.asyncio.client import connect

        if not settings.xai_api_key:
            raise STTError("Falta XAI_API_KEY per transcriure en temps real")
        params = {"model": settings.stt_model, "sample_rate": str(SAMPLE_RATE), "encoding": "pcm",
                  "interim_results": "true"}
        if self.language:
            params["language"] = self.language
        ws_base = settings.xai_base_url.replace("https://", "wss://").replace("http://", "ws://")
        self._ws = await connect(f"{ws_base}/stt?{urlencode(params)}",
                                 additional_headers={"Authorization": f"Bearer {settings.xai_api_key}"},
                                 open_timeout=15)
        loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        self._ready = asyncio.Event()

        def cb(indata, frames, time_info, status):  # fil de PortAudio
            data = bytes(indata)
            loop.call_soon_threadsafe(self._queue.put_nowait, data)
            if self.on_level:
                import numpy as np

                rms = float(np.sqrt(np.mean(np.frombuffer(data, dtype=np.int16).astype(np.float32) ** 2)))
                loop.call_soon_threadsafe(self.on_level, min(1.0, rms / 6000))

        self._stream = sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                                         blocksize=self.FRAME_SAMPLES, callback=cb)
        self._stream.start()
        self._tasks = [asyncio.create_task(self._reader()), asyncio.create_task(self._sender())]

    async def _sender(self) -> None:
        import json

        await self._ready.wait()
        while True:
            chunk = await self._queue.get()
            if chunk is None:
                await self._ws.send(json.dumps({"type": "audio.done"}))
                return
            await self._ws.send(chunk)

    async def _reader(self) -> None:
        import json

        try:
            async for raw in self._ws:
                ev = json.loads(raw)
                kind = ev.get("type")
                if kind == "transcript.created":
                    self._ready.set()
                elif kind == "transcript.partial":
                    if ev.get("speech_final"):
                        self.committed += ev.get("text", "") + " "
                        self.locked = self.live = ""
                    elif ev.get("is_final"):
                        self.locked += ev.get("text", "") + " "
                        self.live = ""
                    else:
                        self.live = ev.get("text", "")
                    self.on_text(self.text)
                elif kind == "transcript.done":
                    if ev.get("text"):
                        self.committed, self.locked, self.live = ev["text"], "", ""
                    return
                elif kind == "error":
                    self.error = ev.get("message", "error de transcripció")
                    self._ready.set()
                    return
        except Exception as e:  # connexió tancada
            self.error = self.error or str(e)
            self._ready.set()

    async def stop(self, timeout: float = 8.0) -> str:
        import asyncio

        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if self._queue is not None:
            self._queue.put_nowait(None)
        try:
            await asyncio.wait_for(asyncio.gather(*self._tasks, return_exceptions=True), timeout)
        except asyncio.TimeoutError:
            pass
        if self._ws is not None:
            await self._ws.close()
        if self.error and not self.text:
            raise STTError(self.error)
        return self.text


def mic_level_probe(seconds: float = 0.5) -> float:
    """Volum màxim (0..1) captat en mig segon: serveix per diagnosticar el micro."""
    import numpy as np
    import sounddevice as sd

    rec = sd.rec(int(seconds * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="int16")
    sd.wait()
    return min(1.0, float(np.abs(rec).max()) / 32767)


# --- Vosk: transcripció local, en català i sense API key ----------------------------
VOSK_MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-ca-0.4.zip"


def vosk_ready() -> bool:
    return (settings.vosk_model_path / "am").exists() or (settings.vosk_model_path / "conf").exists()


def download_vosk_model() -> Path:
    """Baixa i descomprimeix el model català petit de Vosk (~40 MB) a ./models."""
    import io
    import zipfile

    dest = settings.vosk_model_path
    if vosk_ready():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Baixant {VOSK_MODEL_URL} …")
    r = httpx.get(VOSK_MODEL_URL, follow_redirects=True, timeout=300)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        z.extractall(dest.parent)
    if not vosk_ready():
        raise STTError(f"El zip no conté el model esperat a {dest}")
    print(f"Model llest a {dest}")
    return dest


_vosk_model = None


def _get_vosk_model():
    global _vosk_model
    if _vosk_model is None:
        import vosk

        vosk.SetLogLevel(-1)
        if not vosk_ready():
            raise STTError("Falta el model de Vosk. Executa: python -m agents.stt --download")
        _vosk_model = vosk.Model(str(settings.vosk_model_path))
    return _vosk_model


class VoskLiveTranscriber:
    """Mateixa interfície que LiveTranscriber, però tot en local amb Vosk.

    El micròfon va a una cua; un fil passa l'àudio a Vosk i va retornant el text
    parcial (mentre parles) i el definitiu (quan fas una pausa).
    """

    FRAME_SAMPLES = SAMPLE_RATE // 10

    def __init__(self, on_text, on_level=None):
        self.on_text = on_text
        self.on_level = on_level
        self.committed = ""
        self.live = ""
        self.error: str | None = None
        self._stream = None
        self._queue = None
        self._thread = None
        self._loop = None

    @property
    def text(self) -> str:
        return (self.committed + " " + self.live).strip()

    def _emit(self, fn, *args):
        if fn and self._loop:
            self._loop.call_soon_threadsafe(fn, *args)

    async def start(self) -> None:
        import asyncio
        import queue

        import sounddevice as sd

        model = await asyncio.to_thread(_get_vosk_model)  # el primer cop triga uns segons
        self._loop = asyncio.get_running_loop()
        self._queue = queue.Queue()
        self._thread = threading.Thread(target=self._worker, args=(model,), daemon=True)
        self._thread.start()

        def cb(indata, frames, time_info, status):  # fil de PortAudio
            data = bytes(indata)
            self._queue.put(data)
            if self.on_level:
                import numpy as np

                samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                self._emit(self.on_level, min(1.0, float(np.sqrt(np.mean(samples ** 2))) / 6000))

        self._stream = sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                                         blocksize=self.FRAME_SAMPLES, callback=cb)
        self._stream.start()

    def _worker(self, model) -> None:
        import json

        import vosk

        rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
        try:
            while True:
                data = self._queue.get()
                if data is None:
                    final = json.loads(rec.FinalResult()).get("text", "")
                    if final:
                        self.committed = (self.committed + " " + final).strip()
                    self.live = ""
                    self._emit(self.on_text, self.text)
                    return
                if rec.AcceptWaveform(data):
                    piece = json.loads(rec.Result()).get("text", "")
                    if piece:
                        self.committed = (self.committed + " " + piece).strip()
                    self.live = ""
                else:
                    self.live = json.loads(rec.PartialResult()).get("partial", "")
                self._emit(self.on_text, self.text)
        except Exception as e:
            self.error = str(e)

    async def stop(self, timeout: float = 8.0) -> str:
        import asyncio

        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if self._queue is not None:
            self._queue.put(None)
        if self._thread is not None:
            await asyncio.to_thread(self._thread.join, timeout)
        if self.error and not self.text:
            raise STTError(self.error)
        return self.text


def transcribe_wav_local(path: str | Path, delete_after: bool = True) -> str:
    """Transcriu un WAV (mono, 16 bits) amb Vosk. Per a OGG/MP3 cal la via de Grok o ffmpeg."""
    import json

    import vosk

    p = Path(path)
    try:
        with wave.open(str(p), "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                raise STTError("Vosk necessita un WAV mono de 16 bits")
            rec = vosk.KaldiRecognizer(_get_vosk_model(), w.getframerate())
            parts = []
            while True:
                data = w.readframes(4000)
                if not data:
                    break
                if rec.AcceptWaveform(data):
                    parts.append(json.loads(rec.Result()).get("text", ""))
            parts.append(json.loads(rec.FinalResult()).get("text", ""))
        return " ".join(x for x in parts if x).strip()
    finally:
        if delete_after:
            p.unlink(missing_ok=True)


def make_live_transcriber(on_text, on_level=None):
    """Tria el motor: Vosk (local) per defecte; Grok si STT_ENGINE=grok i hi ha clau."""
    if settings.stt_engine == "grok" and settings.xai_api_key:
        return LiveTranscriber(on_text, on_level)
    return VoskLiveTranscriber(on_text, on_level)


def transcribe_file(path: str | Path) -> str:
    """Fitxer d'àudio → text. WAV en local amb Vosk; altres formats amb Grok si hi ha clau."""
    p = Path(path)
    if p.suffix.lower() == ".wav" and vosk_ready() and settings.stt_engine != "grok":
        return transcribe_wav_local(p)
    if settings.xai_api_key:
        return transcribe(p)
    p.unlink(missing_ok=True)
    raise STTError("Sense clau només puc transcriure fitxers .wav en local (o grava directament amb el micro).")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Eines de veu de 2Morrow")
    ap.add_argument("--download", action="store_true", help="baixa el model català de Vosk")
    ap.add_argument("--mic", action="store_true", help="comprova si el micròfon capta so")
    a = ap.parse_args()
    if a.download:
        download_vosk_model()
    if a.mic:
        print(f"Nivell màxim captat: {mic_level_probe(1.0):.2f} (si és ~0.00, el micro no capta so)")
