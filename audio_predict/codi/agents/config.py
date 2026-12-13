"""Configuració central: llegeix el fitxer .env un sol cop."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "si", "sí")


@dataclass(frozen=True)
class Settings:
    # Grok (xAI)
    xai_api_key: str = os.getenv("XAI_API_KEY", "")
    xai_base_url: str = os.getenv("XAI_BASE_URL", "https://api.x.ai/v1")
    xai_model: str = os.getenv("XAI_MODEL", "")  # buit = es tria automàticament
    stt_model: str = os.getenv("XAI_STT_MODEL", "grok-voice-transcribe-2.0")
    stt_language: str = os.getenv("STT_LANGUAGE", "")  # buit = autodetecció
    # Veu: "vosk" = local, en català i sense clau (per defecte) · "grok" = API de xAI
    stt_engine: str = os.getenv("STT_ENGINE", "vosk")
    vosk_model_path: Path = Path(os.getenv("VOSK_MODEL_PATH", str(ROOT / "models" / "vosk-model-small-ca-0.4")))

    # WhatsApp Cloud API (Meta)
    wa_token: str = os.getenv("WHATSAPP_TOKEN", "")
    wa_phone_number_id: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    wa_verify_token: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "2morrow-verify")
    wa_graph_version: str = os.getenv("WHATSAPP_GRAPH_VERSION", "v23.0")

    # Dades
    storage: str = os.getenv("STORAGE", "local")  # local | supabase
    data_dir: Path = ROOT / "data"
    default_lat: float = float(os.getenv("DEFAULT_LAT", "41.3874"))  # Barcelona
    default_lon: float = float(os.getenv("DEFAULT_LON", "2.1686"))
    offline: bool = _bool("OFFLINE", False)  # força el mode sense IA

    @property
    def llm_enabled(self) -> bool:
        return bool(self.xai_api_key) and not self.offline

    @property
    def whatsapp_enabled(self) -> bool:
        return bool(self.wa_token and self.wa_phone_number_id)


settings = Settings()
