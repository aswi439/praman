"""Audio output integration tests: local speech renderer end to end (speech stubbed)."""

from __future__ import annotations

import io
import wave

from dynamism.paths import repo_root
from dynamism.services.deliverables.registry import load_deliverable_registry
from dynamism.services.speech import service as speech_service
from phase08_helpers import patched_router
from phase09_helpers import DeliverableRouter, seed_task, submit_transformation, wait_for


def _registry():
    return load_deliverable_registry(repo_root())


def _wav(seconds: float, rate: int = 24000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x01\x00" * int(rate * seconds))
    return buffer.getvalue()


def test_audio_narration_generates_wav_and_mp3(client, monkeypatch) -> None:
    fixture = seed_task(client, "Audio output")
    evidence_id = fixture["evidence_ids"][0]
    calls: list[dict] = []

    def fake_synthesize(text, *, language="en", voice="female", out_format="wav"):
        calls.append({"text": text, "language": language, "voice": voice, "out_format": out_format})
        return _wav(2.0)

    monkeypatch.setattr(speech_service, "synthesize", fake_synthesize)
    router = DeliverableRouter(_registry(), {}, evidence_id=evidence_id)
    with patched_router(router):
        response = submit_transformation(
            client,
            fixture,
            deliverable_ids=["aud.tts_narration"],
            formats={"aud.tts_narration": ["wav", "mp3"]},
            config={"audio_style": "story", "audio_length": "short", "audio_voice": "male", "audio_language": "en"},
        )
        assert response.status_code == 201, response.text
        final = wait_for(client, response.json()["id"])

    assert final["status"] in {"GENERATED", "GENERATED_WITH_WARNINGS"}, final
    output = final["outputs"][0]
    assert output["deliverable_id"] == "aud.tts_narration"
    assert {artifact["format"] for artifact in output["artifacts"]} == {"wav", "mp3"}
    assert len(calls) == 2
    assert calls[0]["voice"] == "male"
    assert "Revenue was 120 units" in calls[0]["text"]
    assert {artifact["mime_type"] for artifact in output["artifacts"]} == {"audio/wav", "audio/mpeg"}
    artifact = output["artifacts"][0]
    download = client.get(f"/api/v1/artifacts/{artifact['id']}/download")
    assert download.status_code == 200
    assert download.content[:4] in {b"RIFF", b"ID3\x01"[:3]}


def test_missing_voice_fails_with_reason_not_silent_audio(client, monkeypatch) -> None:
    fixture = seed_task(client, "Audio missing voice")

    def unavailable(*args, **kwargs):
        raise speech_service.SpeechUnavailable("Tamil model not installed")

    monkeypatch.setattr(speech_service, "synthesize", unavailable)
    router = DeliverableRouter(_registry(), {}, evidence_id=fixture["evidence_ids"][0])
    with patched_router(router):
        response = submit_transformation(
            client,
            fixture,
            deliverable_ids=["aud.tts_narration"],
            formats={"aud.tts_narration": ["wav"]},
            config={"audio_style": "summary", "audio_language": "en"},
        )
        assert response.status_code == 201, response.text
        final = wait_for(client, response.json()["id"])

    assert final["status"] in {"FAILED", "PARTIALLY_GENERATED", "BLOCKED"}, final
    assert final["artifact_count"] == 0
    assert "RENDER_FAILED" in " ".join(final["warnings"])
