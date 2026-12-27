from __future__ import annotations

import pytest

from dynamism.services.speech import service as speech_service
from dynamism.services.speech.voices import VOICES, resolve_voice


def test_every_language_has_female_and_male_voices() -> None:
    for language in ("en", "hi", "ta"):
        assert set(VOICES[language]) == {"female", "male"}


def test_resolve_voice_defaults_and_errors() -> None:
    assert resolve_voice("en").speaker == "af_heart"
    assert resolve_voice("en", "male").speaker == "am_michael"
    assert resolve_voice("hi", "female").engine == "indic_tiny"
    assert resolve_voice("ta", "male").speaker == "male"
    with pytest.raises(ValueError, match="Audio language"):
        resolve_voice("fr", "female")
    with pytest.raises(ValueError, match="No robot voice"):
        resolve_voice("en", "robot")


def test_availability_reports_missing_models(monkeypatch) -> None:
    monkeypatch.setattr(speech_service, "kokoro_dir", lambda: None)
    monkeypatch.setattr(speech_service, "indic_dir", lambda language: None)
    report = speech_service.availability()
    assert set(report) == {"en", "hi", "ta"}
    assert all(value != "ok" and "not installed" in value for value in report.values())


def test_synthesize_rejects_empty_long_and_bad_format() -> None:
    with pytest.raises(speech_service.SpeechError, match="no text"):
        speech_service.synthesize("   ")
    with pytest.raises(speech_service.SpeechError, match="too long"):
        speech_service.synthesize("word " * 30_000)
    with pytest.raises(ValueError, match="wav"):
        speech_service.synthesize("hello", out_format="flac")


def test_synthesize_reports_missing_model(monkeypatch) -> None:
    monkeypatch.setattr(speech_service, "kokoro_dir", lambda: None)
    with pytest.raises(speech_service.SpeechUnavailable, match="not installed"):
        speech_service.synthesize("Hello world.", language="en", voice="female", out_format="wav")


def test_paragraphs_are_split_to_short_chunks() -> None:
    chunks = speech_service._paragraphs("First one line.\n\n" + "word " * 200)
    assert chunks[0] == "First one line."
    assert all(len(chunk) <= speech_service.MAX_CHUNK_CHARS for chunk in chunks)


def test_estimate_seconds_is_about_140_words_per_minute() -> None:
    assert speech_service.estimate_seconds("word " * 140) == 60.0
