"""Client de Grok (API de xAI, compatible amb el SDK d'OpenAI).

La clau XAI_API_KEY només viu al .env de l'ordinador/servidor. Si no hi és,
la resta d'agents funcionen en "mode sense IA" amb regles simples, perquè la
demo no depengui de la xarxa.
"""
from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any

from .config import settings

log = logging.getLogger(__name__)


class LLMUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _client():
    if not settings.llm_enabled:
        raise LLMUnavailable("No hi ha XAI_API_KEY (o OFFLINE=1)")
    from openai import OpenAI

    return OpenAI(api_key=settings.xai_api_key, base_url=settings.xai_base_url, timeout=40)


@lru_cache(maxsize=1)
def model_name() -> str:
    """Model de xat. Si XAI_MODEL és buit, en tria un de ràpid de /v1/models."""
    if settings.xai_model:
        return settings.xai_model
    ids = [m.id for m in _client().models.list().data]
    chat_ids = [i for i in ids if i.startswith("grok") and not any(x in i for x in ("image", "imagine", "vision", "stt", "tts", "voice", "embed"))]
    for pref in ("fast-non-reasoning", "fast"):
        for i in sorted(chat_ids, reverse=True):
            if pref in i:
                return i
    if not chat_ids:
        raise LLMUnavailable(f"No he trobat cap model de xat a la llista: {ids}")
    return sorted(chat_ids, reverse=True)[0]


def available() -> bool:
    try:
        _client()
        return True
    except LLMUnavailable:
        return False


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.4):
    kwargs: dict[str, Any] = {"model": model_name(), "messages": messages, "temperature": temperature}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    return _client().chat.completions.create(**kwargs).choices[0].message


def complete_json(system: str, user: str) -> dict:
    """Demana a Grok una resposta JSON i la retorna com a dict."""
    resp = _client().chat.completions.create(
        model=model_name(),
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0,
        response_format={"type": "json_object"},
    )
    return parse_json(resp.choices[0].message.content or "{}")


def parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else {}
