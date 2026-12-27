from __future__ import annotations

import io
import wave

import pytest

from dynamism.services.deliverables.audio_script import LENGTH_BANDS
from dynamism.services.deliverables.renderers import RENDERERS
from dynamism.services.speech import service as speech_service


def _wav(seconds: float, rate: int = 24000) -> bytes:
    frames = b"\x01\x00" * int(rate * seconds)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames)
    return buffer.getvalue()


def _content() -> dict:
    return {
        "definition_id": "aud.tts_narration",
        "title": "Audio test",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "script",
                "title": "Script",
                "blocks": [{"type": "paragraph", "text": "The plan lowers flood risk by 40 percent for the east district."}],
            }
        ],
    }


def test_audio_renderer_is_registered_operational_for_wav_and_mp3() -> None:
    for fmt in ("wav", "mp3"):
        renderer = RENDERERS.for_format(fmt)
        assert renderer is not None
        assert renderer.id == "renderer.wav_mp3"
    info = RENDERERS.info("renderer.wav_mp3")
    assert info is not None and info.status == "OPERATIONAL"


def test_render_wav_and_validate(monkeypatch) -> None:
    calls: list[dict] = []

    def fake_synthesize(text, *, language="en", voice="female", out_format="wav"):
        calls.append({"text": text, "language": language, "voice": voice, "out_format": out_format})
        return _wav(2.0)

    monkeypatch.setattr(speech_service, "synthesize", fake_synthesize)
    renderer = RENDERERS.for_format("wav")
    data = renderer.render(
        _content(),
        options={
            "format": "wav",
            "audio_style": "story",
            "audio_length": "short",
            "audio_voice": "male",
            "audio_language": "en",
        },
    )
    assert data[:4] == b"RIFF"
    assert calls[0]["voice"] == "male"
    result = renderer.validate(data, {**_content(), "_audio_style": "story", "_audio_length": "short"})
    assert result.valid is True
    assert result.details["duration_seconds"] == 2.0


def test_missing_model_raises_not_silent(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise speech_service.SpeechUnavailable("Tamil model not installed")

    monkeypatch.setattr(speech_service, "synthesize", unavailable)
    renderer = RENDERERS.for_format("wav")
    with pytest.raises(speech_service.SpeechUnavailable):
        renderer.render(_content(), options={"format": "wav", "audio_style": "story", "audio_language": "en"})


def test_summary_band_warns_when_duration_misses() -> None:
    renderer = RENDERERS.for_format("wav")
    low, high = LENGTH_BANDS["middle"]
    result = renderer.validate(_wav(30.0), {**_content(), "_audio_style": "summary", "_audio_length": "middle"})
    assert result.valid is True
    assert result.details["length_band"]["ok"] is False
    assert "warning" in result.details
    good = renderer.validate(_wav(150.0), {**_content(), "_audio_style": "summary", "_audio_length": "middle"})
    assert good.details["length_band"]["ok"] is True


def test_validate_rejects_non_audio_bytes() -> None:
    renderer = RENDERERS.for_format("wav")
    result = renderer.validate(b"not audio at all", _content())
    assert result.valid is False
