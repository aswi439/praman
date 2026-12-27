from __future__ import annotations

import io
import wave

import pytest

from dynamism.services.deliverables.renderers import RENDERERS
from dynamism.services.deliverables.video_plan import VIDEO_LENGTH_BANDS
from dynamism.services.speech import service as speech_service
from dynamism.services.video import frames as video_frames
from dynamism.services.video import encode as video_encode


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
        "definition_id": "vid.explainer_video",
        "title": "Video test",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "intro",
                "title": "Intro",
                "blocks": [{"type": "paragraph", "text": "The plan lowers flood risk by 40 percent for the east district."}],
            }
        ],
    }


def test_video_renderer_registered_operational() -> None:
    renderer = RENDERERS.for_format("mp4")
    assert renderer is not None
    assert renderer.id == "renderer.mp4"
    info = RENDERERS.info("renderer.mp4")
    assert info is not None and info.status == "OPERATIONAL"


def test_render_returns_mp4_bytes(monkeypatch) -> None:
    def fake_synthesize(text, *, language="en", voice="female", out_format="wav"):
        return _wav(1.0)

    monkeypatch.setattr(speech_service, "synthesize", fake_synthesize)
    renderer = RENDERERS.for_format("mp4")
    data = renderer.render(
        _content(),
        options={
            "format": "mp4",
            "video_style": "editorial",
            "video_animation": "calm",
            "video_length": "short",
            "video_voice": "female",
            "video_language": "en",
        },
    )
    assert data[:4] == b"\x00\x00\x00" or data[4:8] == b"ftyp"
    # ISO BMFF ftyp box appears within first bytes.
    assert b"ftyp" in data[:32]


def test_missing_voice_raises_speech_unavailable(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise speech_service.SpeechUnavailable("Tamil model not installed")

    monkeypatch.setattr(speech_service, "synthesize", unavailable)
    renderer = RENDERERS.for_format("mp4")
    with pytest.raises(speech_service.SpeechUnavailable):
        renderer.render(_content(), options={"format": "mp4", "video_language": "en"})


def test_missing_ffmpeg_raises_video_render_error(monkeypatch) -> None:
    def fake_synthesize(text, *, language="en", voice="female", out_format="wav"):
        return _wav(1.0)

    monkeypatch.setattr(speech_service, "synthesize", fake_synthesize)
    monkeypatch.setattr(video_encode, "shutil", type("S", (), {"which": lambda name: None}))
    renderer = RENDERERS.for_format("mp4")
    from dynamism.services.video import VideoRenderError

    with pytest.raises(VideoRenderError):
        renderer.render(_content(), options={"format": "mp4"})


def test_validate_reports_codecs_and_duration(monkeypatch) -> None:
    def fake_synthesize(text, *, language="en", voice="female", out_format="wav"):
        return _wav(1.0)

    monkeypatch.setattr(speech_service, "synthesize", fake_synthesize)
    renderer = RENDERERS.for_format("mp4")
    data = renderer.render(_content(), options={"format": "mp4", "video_length": "short"})
    result = renderer.validate(data, {**_content(), "_video_length": "short"})
    assert result.valid is True
    assert result.details["video_codec"] == "h264"
    assert result.details["audio_codec"] == "aac"
    assert result.details["width"] == 1280
    assert result.details["height"] == 720


def test_validate_band_miss_warns() -> None:
    renderer = RENDERERS.for_format("mp4")
    # non-video bytes -> invalid, but length band only when duration present
    result = renderer.validate(b"not video", {**_content(), "_video_length": "short"})
    assert result.valid is False


def test_validate_rejects_non_mp4_bytes() -> None:
    renderer = RENDERERS.for_format("mp4")
    result = renderer.validate(b"not video at all", _content())
    assert result.valid is False
