"""Rewrite a spoken script into the chosen audio language with the local model.

Only used when the audio language differs from the content language, or when a Hindi or
Tamil summary must be written in that language. The local Qwen model through the Model
Gateway does the rewrite. Numbers are never translated; the caller checks them against
the source content and drops a sentence that carries a number the source does not.
"""

from __future__ import annotations

import re
import uuid

from ...context import get_settings
from ..models.client import GatewayError, ModelGatewayClient
from .service import SpeechError

LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "ta": "Tamil"}
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")


def _trim_to_words(text: str, max_words: int | None) -> str:
    body = " ".join(str(text or "").split())
    if not max_words or len(body.split()) <= max_words:
        return body
    kept: list[str] = []
    total = 0
    for sentence in _SENTENCE.split(body):
        words = len(sentence.split())
        if kept and total + words > max_words:
            break
        kept.append(sentence)
        total += words
    return " ".join(kept) or " ".join(body.split()[:max_words])


def rewrite_for_audio(text: str, language: str, *, max_words: int | None = None) -> str:
    """Return ``text`` spoken in ``language``. Raises ``SpeechError`` on failure."""
    lang = (language or "en").strip().lower()
    name = LANGUAGE_NAMES.get(lang)
    if not name:
        raise SpeechError(f"Audio language must be one of: {', '.join(LANGUAGE_NAMES)}.")
    body = str(text or "").strip()
    if not body:
        return ""
    payload = {
        "request_id": f"inf_{uuid.uuid4().hex[:16]}",
        "capability": "text_generation",
        "priority": "normal",
        "messages": [
            {
                "role": "system",
                "content": (
                    f"You rewrite spoken narration into {name}. Keep every number exactly as written. "
                    "Keep the same order of ideas. Output only the spoken words: no headings, no lists, "
                    "no notes, no commentary, no quotation marks."
                ),
            },
            {"role": "user", "content": body[:16000]},
        ],
        "response_format": {"type": "text"},
        "constraints": {
            "max_output_tokens": max(768, min(2600, int((max_words or 500) * 4))),
            "temperature": 0.2,
        },
        "routing": {"allow_fallback": True, "exclude_models": []},
    }
    try:
        response = ModelGatewayClient(get_settings()).infer(payload, timeout=180.0)
    except GatewayError as exc:
        raise SpeechError(f"The local model could not rewrite the audio script: {exc.detail}") from exc
    except Exception as exc:  # noqa: BLE001 - a gateway outage is a clear failure here
        raise SpeechError("The local model gateway is not reachable for the audio rewrite.") from exc
    content = str((response.get("output") or {}).get("content") or "").strip()
    if not content:
        raise SpeechError("The local model returned an empty audio script.")
    return _trim_to_words(content, max_words)
