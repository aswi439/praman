from __future__ import annotations

import io
import wave

from dynamism.services.deliverables.renderers import RENDERERS
from dynamism.services.security.inspection import inspect_bytes


def _mp4() -> bytes:
    import dynamism.services.speech.service as ss

    def fake(text, *, language="en", voice="female", out_format="wav"):
        rate = 24000
        frames = b"\x01\x00" * rate
        buf = io.BytesIO()
        with wave.open(buf, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(frames)
        return buf.getvalue()

    ss.synthesize = fake
    renderer = RENDERERS.for_format("mp4")
    content = {
        "definition_id": "vid.explainer_video",
        "title": "T",
        "metadata": {"language": "en"},
        "sections": [{"id": "s", "title": "S", "blocks": [{"type": "paragraph", "text": "Hello."}]}],
    }
    return renderer.render(content, options={"format": "mp4", "video_length": "short"})


def test_valid_mp4_passes() -> None:
    data = _mp4()
    result = inspect_bytes("mp4", data)
    assert result.status == "COMPLETE"
    assert result.checks["content_read"] == "passed"
    assert result.checks["executable_content"] == "none"


def test_non_mp4_is_incomplete() -> None:
    assert inspect_bytes("mp4", b"not video").status == "INCOMPLETE"


def test_truncated_is_incomplete() -> None:
    data = _mp4()
    assert inspect_bytes("mp4", data[:-100]).status == "INCOMPLETE"


def test_box_size_larger_than_file_is_incomplete() -> None:
    data = bytearray(_mp4())
    import struct

    data[0:4] = struct.pack(">I", len(data) + 1000)
    assert inspect_bytes("mp4", bytes(data)).status == "INCOMPLETE"


def test_secret_keyword_in_moov_produces_finding() -> None:
    ftyp = b"\x00\x00\x00\x14ftypisom\x00\x00\x00\x00isom"
    moov_payload = b"password = mysecret123"
    moov_size = 8 + len(moov_payload)
    moov = moov_size.to_bytes(4, "big") + b"moov" + moov_payload
    mdat_payload = b"\x00" * 16
    mdat_size = 8 + len(mdat_payload)
    mdat = mdat_size.to_bytes(4, "big") + b"mdat" + mdat_payload
    data = ftyp + moov + mdat
    result = inspect_bytes("mp4", data)
    assert result.status == "COMPLETE"
    assert result.findings
