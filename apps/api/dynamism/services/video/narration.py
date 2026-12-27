"""Per-scene speech timing for the Video Overview deliverable.

Synthesizes each scene with the local speech service, measures its real audio length
and joins the scene WAVs with a short silent pause. The returned durations drive the
on-screen time of each slide.
"""

from __future__ import annotations

import io
import wave
from typing import Any

from ..speech import service as speech_service

PAUSE_SECONDS = 0.35
SAMPLE_RATE = 24_000


def _wav_duration(data: bytes) -> tuple[float, int]:
    with wave.open(io.BytesIO(data), "rb") as handle:
        rate = int(handle.getframerate() or SAMPLE_RATE)
        frames = int(handle.getnframes())
    return frames / float(rate or SAMPLE_RATE), rate


def synthesize_scenes(
    scenes: list[Any],
    *,
    language: str = "en",
    voice: str = "female",
) -> tuple[list[float], bytes]:
    """Return per-scene durations (seconds) and one joined mono 16-bit WAV."""
    lang = (language or "en").strip().lower()
    chosen_voice = (voice or "female").strip().lower()
    scene_wavs: list[bytes] = []
    durations: list[float] = []
    sample_rate = SAMPLE_RATE
    for scene in scenes:
        narration = str(getattr(scene, "narration", None) or (scene.get("narration") if isinstance(scene, dict) else "") or "").strip()
        if not narration:
            raise ValueError("A video scene has no narration to speak.")
        wav = speech_service.synthesize(narration, language=lang, voice=chosen_voice, out_format="wav")
        duration, rate = _wav_duration(wav)
        if rate != sample_rate and not scene_wavs:
            sample_rate = rate
        durations.append(float(duration))
        scene_wavs.append(wav)

    # Build one joined WAV at a common sample rate.
    if not scene_wavs:
        raise ValueError("There are no scenes to narrate.")
    pcm = bytearray()
    pause_frames = int(round(sample_rate * PAUSE_SECONDS))
    silence = b"\x00\x00" * pause_frames
    for index, wav in enumerate(scene_wavs):
        with wave.open(io.BytesIO(wav), "rb") as handle:
            rate = int(handle.getframerate() or sample_rate)
            channels = int(handle.getnchannels() or 1)
            sampwidth = int(handle.getsampwidth() or 2)
            frames = handle.readframes(handle.getnframes())
        # Normalize to mono 16-bit at sample_rate if needed (best effort).
        if sampwidth != 2:
            raise ValueError("Speech returned an unexpected sample width.")
        if channels != 1:
            # Down-mix interleaved channels to mono.
            import array

            values = array.array("h")
            values.frombytes(frames)
            mono = array.array("h")
            for offset in range(0, len(values), channels):
                chunk = values[offset : offset + channels]
                mono.append(int(sum(chunk) / max(1, len(chunk))))
            frames = mono.tobytes()
        if rate != sample_rate:
            # Simple nearest-neighbour resample to the common rate.
            import array

            src = array.array("h")
            src.frombytes(frames)
            if len(src) == 0:
                resampled = src
            else:
                ratio = sample_rate / float(rate)
                out_len = int(len(src) * ratio)
                resampled = array.array("h", [src[min(len(src) - 1, int(i / ratio))] for i in range(out_len)])
            frames = resampled.tobytes()
        pcm.extend(frames)
        if index < len(scene_wavs) - 1:
            pcm.extend(silence)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(pcm))
    return durations, buffer.getvalue()
