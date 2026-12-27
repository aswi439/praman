"""Voice table for local audio output.

A voice is a stable name plus the engine and speaker that produce it.

* English: Kokoro-82M through sherpa-onnx. Speaker ids follow the official Kokoro v1.0
  table: ``af_heart`` is 3 (warm female) and ``am_michael`` is 16 (male).
* Hindi and Tamil: Indic Tiny TTS (ONNX Runtime) with a ``female`` and a ``male`` voice.

Every language has a calm female voice (the default) and a male voice.
"""

from __future__ import annotations

from dataclasses import dataclass

AUDIO_LANGUAGES = {"en": "English", "hi": "Hindi", "ta": "Tamil"}
AUDIO_VOICES = ("female", "male")
DEFAULT_LANGUAGE = "en"
DEFAULT_VOICE = "female"


@dataclass(frozen=True)
class Voice:
    language: str
    gender: str
    engine: str
    speaker: str
    speaker_id: int | None = None
    lang_code: str = ""


VOICES: dict[str, dict[str, Voice]] = {
    "en": {
        "female": Voice("en", "female", "kokoro", "af_heart", 3, "en-us"),
        "male": Voice("en", "male", "kokoro", "am_michael", 16, "en-us"),
    },
    "hi": {
        "female": Voice("hi", "female", "indic_tiny", "female"),
        "male": Voice("hi", "male", "indic_tiny", "male"),
    },
    "ta": {
        "female": Voice("ta", "female", "indic_tiny", "female"),
        "male": Voice("ta", "male", "indic_tiny", "male"),
    },
}


def resolve_voice(language: str, gender: str = DEFAULT_VOICE) -> Voice:
    """Return the voice for a language and gender, or raise ``ValueError``."""
    lang = (language or DEFAULT_LANGUAGE).strip().lower()
    want = (gender or DEFAULT_VOICE).strip().lower()
    if lang not in VOICES:
        raise ValueError(f"Audio language must be one of: {', '.join(AUDIO_LANGUAGES)}.")
    options = VOICES[lang]
    voice = options.get(want)
    if voice is None:
        available = ", ".join(sorted(options))
        raise ValueError(
            f"No {want} voice is available for {AUDIO_LANGUAGES[lang]}. Available voices: {available}."
        )
    return voice


def voice_options() -> list[dict[str, str]]:
    """Public list of selectable language and voice pairs."""
    return [
        {"language": lang, "voice": gender, "speaker": voice.speaker}
        for lang, voices in VOICES.items()
        for gender, voice in voices.items()
    ]
