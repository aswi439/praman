from __future__ import annotations

import pytest

from dynamism.services.deliverables.audio_script import build_script


def _content() -> dict:
    sentence = "The river plan cuts flood risk by 40 percent for the east district."
    extra = " ".join([sentence] * 6)
    return {
        "definition_id": "aud.tts_narration",
        "title": "River plan narration",
        "metadata": {"language": "en"},
        "sections": [
            {"id": "script", "title": "Script", "blocks": [{"type": "paragraph", "text": extra}]},
            {"id": "notes", "title": "Production Notes", "blocks": [{"type": "paragraph", "text": "Read slowly."}]},
            {"id": "references", "title": "Evidence references", "blocks": [{"type": "paragraph", "text": "evd_123"}]},
        ],
        "citations": [{"evidence_id": "evd_123"}],
        "gaps": [{"section": "script", "reason": "none"}],
    }


def test_story_reads_every_section_and_skips_notes_and_references() -> None:
    script = build_script(_content(), style="story", length="short")
    assert script.startswith("River plan narration.")
    assert "40 percent" in script
    assert "Read slowly" not in script
    assert "evd_" not in script
    assert "Evidence references" not in script


def test_summary_short_keeps_budget_and_sentence_boundaries() -> None:
    script = build_script(_content(), style="summary", length="short")
    assert script
    assert script.endswith(".")
    assert len(script.split()) <= 130


def test_summary_lengths_grow_with_budget() -> None:
    content = _content()
    content["sections"][0]["blocks"][0]["text"] = " ".join(
        f"Point number {index} explains the district plan in clear words." for index in range(120)
    )
    short = len(build_script(content, style="summary", length="short").split())
    middle = len(build_script(content, style="summary", length="middle").split())
    indepth = len(build_script(content, style="summary", length="indepth").split())
    assert short <= 130 < middle <= 360 < indepth <= 500


def test_bad_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="Audio style"):
        build_script(_content(), style="podcast", length="short")
    with pytest.raises(ValueError, match="Audio length"):
        build_script(_content(), style="summary", length="long")
    with pytest.raises(ValueError, match="Audio language"):
        build_script(_content(), style="summary", length="short", language="fr")


def test_empty_content_is_rejected() -> None:
    with pytest.raises(ValueError, match="no text"):
        build_script({"title": "", "sections": [{"id": "script", "title": "Script", "blocks": []}]})


def test_rewriter_used_for_other_language_and_drops_unsupported_numbers() -> None:
    calls: list[tuple[str, str, int | None]] = []

    def fake_rewriter(text: str, language: str, max_words: int | None = None) -> str:
        calls.append((text, language, max_words))
        return "यह योजना 40 प्रतिशत जोखिम घटाती है। यह अतिरिक्त आंकड़ा 999 है।"

    script = build_script(_content(), style="summary", length="short", language="hi", rewriter=fake_rewriter)
    assert calls and calls[0][1] == "hi" and calls[0][2] == 130
    assert "40" in script
    assert "999" not in script


def test_story_too_long_is_rejected() -> None:
    content = _content()
    content["sections"][0]["blocks"][0]["text"] = "word " * 30_000
    with pytest.raises(ValueError, match="too long"):
        build_script(content, style="story", length="short")
