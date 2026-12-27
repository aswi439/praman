"""Local speech synthesis.

One public call: ``synthesize(text, language=..., voice=..., out_format=...)``. It picks
the engine for the language, synthesizes each paragraph, joins the audio with a short
pause, and returns WAV bytes (or MP3 bytes encoded with the local ``ffmpeg``).

Engines:

* English — Kokoro-82M through ``sherpa_onnx`` (calm delivery, speed 0.9).
* Hindi and Tamil — Indic Tiny TTS through ``onnxruntime`` with a female and a male
  voice (CC-BY-4.0 weights, MIT code, no espeak and no GPU needed).

The models are never downloaded here. If a model is missing, ``SpeechUnavailable`` says
which folder is missing and how to fetch it. The caller turns that into a clear failed
render, never into silent audio.
"""

from __future__ import annotations

import gc
import io
import shutil
import subprocess
import sys
import threading
import wave
from array import array
from pathlib import Path
from typing import Any

from .voices import AUDIO_LANGUAGES, Voice, resolve_voice

MAX_SCRIPT_CHARS = 25_000
MAX_CHUNK_CHARS = 320
PAUSE_SECONDS = 0.3
SAMPLE_RATE_FALLBACK = 24_000
KOKORO_SPEED = 0.9  # Calm delivery: slightly slower than the model default.
INDIAN_SPEED = 0.9  # Calm delivery for Hindi and Tamil.
KOKORO_THREADS = 4

_LOCK = threading.Lock()
_KOKORO: dict[str, Any] = {}
_INDIC: dict[str, Any] = {}


class SpeechError(Exception):
    """Speech synthesis failed for a reason the caller must report."""


class SpeechUnavailable(SpeechError):
    """The requested voice cannot run on this machine yet."""


# --------------------------------------------------------------------------- paths
def _models_root() -> Path:
    from ...paths import models_dir

    return Path(models_dir())


def _tts_root() -> Path:
    return _models_root() / "tts"


def kokoro_dir() -> Path | None:
    """Return the installed Kokoro directory, or None."""
    for name in ("kokoro", "kokoro-int8-multi-lang-v1_0", "kokoro-int8-multi-lang-v1_1"):
        candidate = _tts_root() / name
        if (
            (candidate / "model.int8.onnx").is_file()
            and (candidate / "voices.bin").is_file()
            and (candidate / "tokens.txt").is_file()
        ):
            return candidate
    return None


def indic_dir(language: str) -> Path | None:
    """Return the installed Indic Tiny TTS directory for a language, or None."""
    candidate = _tts_root() / f"indic-tiny-{language}"
    if (candidate / "onnx" / "text_encoder.onnx").is_file() and (candidate / "indic_tiny_tts").is_dir():
        return candidate
    return None


def _lexicons(directory: Path) -> list[Path]:
    return sorted(path for path in directory.glob("lexicon*.txt") if path.is_file())


def availability() -> dict[str, str]:
    """Report each audio language as ``ok`` or a plain reason it cannot run yet."""
    result: dict[str, str] = {}
    directory = kokoro_dir()
    if directory is None or not _lexicons(directory):
        result["en"] = "The Kokoro speech model is not installed. Run scripts/fetch_tts_model.py."
    else:
        result["en"] = "ok"
    for code in ("hi", "ta"):
        if indic_dir(code) is None:
            result[code] = (
                f"The {AUDIO_LANGUAGES[code]} speech model is not installed. "
                "Run scripts/fetch_tts_model.py --indian."
            )
        else:
            result[code] = "ok"
    return result


# --------------------------------------------------------------------------- helpers
def estimate_seconds(text: str, words_per_minute: int = 140) -> float:
    words = len(str(text or "").split())
    return round(words / max(1, words_per_minute) * 60, 1)


def _paragraphs(text: str) -> list[str]:
    chunks: list[str] = []
    for paragraph in str(text or "").split("\n\n"):
        body = " ".join(paragraph.split())
        if not body:
            continue
        while len(body) > MAX_CHUNK_CHARS:
            cut = body.rfind(". ", 0, MAX_CHUNK_CHARS)
            if cut < 80:
                cut = body.rfind(" ", 0, MAX_CHUNK_CHARS)
            if cut < 40:
                cut = MAX_CHUNK_CHARS
            chunks.append(body[: cut + 1].strip())
            body = body[cut + 1 :].strip()
        if body:
            chunks.append(body)
    return chunks


def _wav_bytes(samples: list[float], sample_rate: int) -> bytes:
    if not samples:
        raise SpeechError("Speech synthesis returned no audio.")
    pcm = array("h", (int(max(-1.0, min(1.0, value)) * 32767) for value in samples))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _mp3_bytes(wav: bytes) -> bytes:
    binary = shutil.which("ffmpeg")
    if not binary:
        raise SpeechUnavailable("ffmpeg is not installed, so MP3 cannot be written. WAV still works.")
    result = subprocess.run(  # noqa: S603 - fixed local binary, fixed arguments
        [
            binary,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "wav",
            "-i",
            "pipe:0",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "64k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=wav,
        capture_output=True,
        timeout=900,
        check=False,
    )
    if result.returncode != 0 or not result.stdout:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[:300]
        raise SpeechError(f"MP3 encoding failed: {detail or 'ffmpeg returned no audio.'}")
    return result.stdout


def _unload_other(engine: str) -> None:
    if engine != "kokoro" and _KOKORO:
        _KOKORO.clear()
        gc.collect()
    if engine != "indic_tiny" and _INDIC:
        _INDIC.clear()
        gc.collect()


# --------------------------------------------------------------------------- engines
def _load_kokoro(directory: Path, lang_code: str) -> Any:
    key = str(directory)
    if key in _KOKORO:
        return _KOKORO[key]
    try:
        import sherpa_onnx
    except Exception as exc:  # noqa: BLE001 - missing runtime is a clear unavailability
        raise SpeechUnavailable("sherpa-onnx is not installed.") from exc
    lexicon = ",".join(str(path) for path in _lexicons(directory))
    config = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                model=str(directory / "model.int8.onnx"),
                voices=str(directory / "voices.bin"),
                tokens=str(directory / "tokens.txt"),
                lexicon=lexicon,
                length_scale=KOKORO_SPEED,
                lang=lang_code,
            ),
            num_threads=KOKORO_THREADS,
            provider="cpu",
        ),
        max_num_sentences=1,
        silence_scale=0.2,
    )
    try:
        model = sherpa_onnx.OfflineTts(config)
    except Exception as exc:  # noqa: BLE001
        raise SpeechUnavailable(f"The Kokoro speech model could not load: {type(exc).__name__}.") from exc
    _KOKORO[key] = model
    return model


def _load_indic(language: str) -> Any:
    directory = indic_dir(language)
    if directory is None:
        raise SpeechUnavailable(
            f"The {AUDIO_LANGUAGES[language]} speech model is not installed. "
            "Run scripts/fetch_tts_model.py --indian."
        )
    key = str(directory)
    if key in _INDIC:
        return _INDIC[key]
    try:
        import onnxruntime  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        raise SpeechUnavailable("onnxruntime is not installed.") from exc
    package_root = str(directory)
    if package_root not in sys.path:
        sys.path.insert(0, package_root)
    try:
        from indic_tiny_tts import TinyTTSOnnx
    except Exception as exc:  # noqa: BLE001
        raise SpeechUnavailable(
            f"The Indic Tiny TTS package for {AUDIO_LANGUAGES[language]} could not load: {type(exc).__name__}."
        ) from exc
    try:
        model = TinyTTSOnnx.from_pretrained(package_root)
    except Exception as exc:  # noqa: BLE001
        raise SpeechUnavailable(
            f"The {AUDIO_LANGUAGES[language]} speech model files could not load: {type(exc).__name__}."
        ) from exc
    _INDIC[key] = model
    return model


def _kokoro_samples(voice: Voice, chunks: list[str]) -> tuple[list[float], int]:
    directory = kokoro_dir()
    if directory is None or not _lexicons(directory):
        raise SpeechUnavailable("The Kokoro speech model is not installed. Run scripts/fetch_tts_model.py.")
    if voice.speaker_id is None:
        raise SpeechUnavailable(f"The {AUDIO_LANGUAGES[voice.language]} voice is not configured.")
    model = _load_kokoro(directory, voice.lang_code)
    samples: list[float] = []
    rate = SAMPLE_RATE_FALLBACK
    for chunk in chunks:
        audio = model.generate(chunk, sid=voice.speaker_id, speed=1.0)
        rate = int(getattr(audio, "sample_rate", 0) or rate)
        values = list(getattr(audio, "samples", []) or [])
        if not values:
            raise SpeechUnavailable(
                f"The {AUDIO_LANGUAGES[voice.language]} voice could not speak this text."
            )
        samples.extend(float(value) for value in values)
        samples.extend([0.0] * int(rate * PAUSE_SECONDS))
    return samples, rate


def _indic_samples(voice: Voice, chunks: list[str]) -> tuple[list[float], int]:
    model = _load_indic(voice.language)
    rate = int(getattr(model, "sample_rate", 0) or SAMPLE_RATE_FALLBACK)
    samples: list[float] = []
    for chunk in chunks:
        try:
            audio = model.synthesize(chunk, voice=voice.speaker, speed=INDIAN_SPEED)
        except TypeError:
            audio = model.synthesize(chunk, voice=voice.speaker)
        except Exception as exc:  # noqa: BLE001
            raise SpeechError(
                f"The {AUDIO_LANGUAGES[voice.language]} voice failed to speak this text: {type(exc).__name__}."
            ) from exc
        values = [float(value) for value in (audio if audio is not None else [])]
        if not values:
            raise SpeechUnavailable(
                f"The {AUDIO_LANGUAGES[voice.language]} voice could not speak this text."
            )
        samples.extend(values)
        samples.extend([0.0] * int(rate * PAUSE_SECONDS))
    return samples, rate


# --------------------------------------------------------------------------- public
def synthesize(
    text: str,
    *,
    language: str = "en",
    voice: str = "female",
    out_format: str = "wav",
) -> bytes:
    """Synthesize ``text`` into WAV or MP3 bytes with a local voice."""
    fmt = (out_format or "wav").strip().lower()
    if fmt not in {"wav", "mp3"}:
        raise ValueError("Audio format must be 'wav' or 'mp3'.")
    script = str(text or "").strip()
    if not script:
        raise SpeechError("There is no text to speak.")
    if len(script) > MAX_SCRIPT_CHARS:
        raise SpeechError(
            f"The audio script is too long ({len(script)} characters). "
            f"The limit is {MAX_SCRIPT_CHARS} characters."
        )
    chosen = resolve_voice(language, voice)
    chunks = _paragraphs(script)
    if not chunks:
        raise SpeechError("There is no speakable text in this deliverable.")
    with _LOCK:
        _unload_other(chosen.engine)
        if chosen.engine == "kokoro":
            samples, rate = _kokoro_samples(chosen, chunks)
        else:
            samples, rate = _indic_samples(chosen, chunks)
    wav = _wav_bytes(samples, rate)
    return _mp3_bytes(wav) if fmt == "mp3" else wav
