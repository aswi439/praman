"""Local speech synthesis for audio deliverables.

Two engines, chosen by language:

* ``kokoro`` — Kokoro-82M through ``sherpa_onnx`` for English and Hindi.
* ``indic_parler`` — AI4Bharat Indic Parler-TTS through ``transformers`` for Tamil.

Everything runs on this machine. If a model or ``ffmpeg`` is missing, the call raises
``SpeechUnavailable`` with a plain reason; it never returns silent or placeholder audio.
"""

from .service import (
    SpeechError,
    SpeechUnavailable,
    availability,
    estimate_seconds,
    synthesize,
)
from .voices import AUDIO_LANGUAGES, AUDIO_VOICES, VOICES, Voice, resolve_voice

__all__ = [
    "AUDIO_LANGUAGES",
    "AUDIO_VOICES",
    "VOICES",
    "SpeechError",
    "SpeechUnavailable",
    "Voice",
    "availability",
    "estimate_seconds",
    "resolve_voice",
    "synthesize",
]
