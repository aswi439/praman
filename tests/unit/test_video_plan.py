from __future__ import annotations

import pytest

from dynamism.services.deliverables.video_plan import (
    MAX_VIDEO_SCRIPT_CHARS,
    VIDEO_WORD_BUDGETS,
    build_scenes,
)


def _content() -> dict:
    return {
        "definition_id": "vid.explainer_video",
        "title": "River plan overview",
        "subtitle": "Flood safety in the east district",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "summary",
                "title": "Summary",
                "blocks": [
                    {
                        "type": "paragraph",
                        "text": "The river plan cuts flood risk by 40 percent for the east district. "
                        "It adds two new pumps and one early warning siren.",
                    },
                    {
                        "type": "metrics",
                        "items": [
                            {"label": "Flood risk", "value": "40", "unit": "percent"},
                            {"label": "Pumps", "value": "2", "unit": ""},
                        ],
                    },
                ],
            },
            {
                "id": "steps",
                "title": "Steps",
                "blocks": [
                    {
                        "type": "steps",
                        "items": [
                            {"text": "Survey the river bank."},
                            {"text": "Install two pumps."},
                            {"text": "Test the warning siren."},
                        ],
                    }
                ],
            },
            {
                "id": "costs",
                "title": "Costs",
                "blocks": [
                    {
                        "type": "chart",
                        "chart_type": "bar",
                        "labels": ["Pumps", "Sirens"],
                        "values": [120, 80],
                    }
                ],
            },
            {
                "id": "options",
                "title": "Options",
                "blocks": [
                    {"type": "list", "items": ["Pumps protect homes.", "Sirens warn people early."]},
                    {"type": "list", "items": ["Gates are slow to close.", "Walls cost more money."]},
                ],
            },
            {
                "id": "notes",
                "title": "Production Notes",
                "blocks": [{"type": "paragraph", "text": "Read slowly."}],
            },
            {
                "id": "references",
                "title": "Evidence references",
                "blocks": [{"type": "paragraph", "text": "evd_123 shows the cost table."}],
            },
        ],
        "citations": [{"evidence_id": "evd_123"}],
        "gaps": [{"section": "summary", "reason": "none"}],
    }


def test_title_scene_comes_first() -> None:
    scenes = build_scenes(_content(), length="indepth")
    assert scenes[0].kind == "title"
    assert scenes[0].visual["title"] == "River plan overview"
    assert scenes[0].visual["subtitle"] == "Flood safety in the east district"
    assert "River plan overview" in scenes[0].narration


def test_sections_map_to_scene_kinds() -> None:
    scenes = build_scenes(_content(), length="indepth")
    kinds = [scene.kind for scene in scenes]
    assert kinds[0] == "title"
    statement = next(scene for scene in scenes if scene.kind == "statement")
    assert "40" in statement.visual["numbers"]
    assert "flood risk" in statement.visual["text"].lower()
    metrics = next(scene for scene in scenes if scene.kind == "metrics")
    assert metrics.visual["items"][0] == {"label": "Flood risk", "value": "40", "unit": "percent"}
    steps = next(scene for scene in scenes if scene.kind == "steps")
    assert steps.visual["timeline"] is True
    assert len(steps.visual["items"]) == 3
    chart = next(scene for scene in scenes if scene.kind == "chart")
    assert chart.visual["labels"] == ["Pumps", "Sirens"]
    assert chart.visual["values"] == [120.0, 80.0]
    comparison = next(scene for scene in scenes if scene.kind == "comparison")
    assert comparison.visual["left"] == ["Pumps protect homes.", "Sirens warn people early."]
    assert len(comparison.visual["right"]) == 2


def test_notes_and_references_are_skipped() -> None:
    scenes = build_scenes(_content(), length="indepth")
    narration = " ".join(scene.narration for scene in scenes)
    assert "Read slowly" not in narration
    assert "shows the cost table" not in narration
    assert "evd_" not in narration


def test_list_scene_is_not_a_timeline() -> None:
    content = {
        "title": "List test",
        "metadata": {"language": "en"},
        "sections": [
            {"id": "points", "title": "Points", "blocks": [{"type": "list", "items": ["One point.", "Two point."]}]}
        ],
    }
    scenes = build_scenes(content, length="short")
    steps = next(scene for scene in scenes if scene.kind == "steps")
    assert steps.visual["timeline"] is False


def test_code_is_shown_only_when_alone_in_section() -> None:
    content = {
        "title": "Code test",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "script",
                "title": "Script",
                "blocks": [
                    {"type": "paragraph", "text": "The plan starts now."},
                    {"type": "code", "text": "print('plan')\nprint('done')"},
                ],
            },
            {
                "id": "snippet",
                "title": "Snippet",
                "blocks": [{"type": "code", "text": "alpha = 1\nbeta = 2\ngamma = 3\ndelta = 4\nepsilon = 5\nzeta = 6\neta = 7"}],
            },
        ],
    }
    scenes = build_scenes(content, length="indepth")
    code_scenes = [scene for scene in scenes if scene.visual.get("code")]
    assert len(code_scenes) == 1
    assert code_scenes[0].title == "Snippet"
    assert len(code_scenes[0].visual["text"].splitlines()) == 6
    assert code_scenes[0].narration.endswith(".")


def test_lengths_control_the_word_budget() -> None:
    sentence = "The district plan lowers flood risk for homes near the river."
    content = {
        "title": "Budget test",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "script",
                "title": "Script",
                "blocks": [{"type": "paragraph", "text": " ".join([sentence] * 80)}],
            }
        ],
    }
    counts = {}
    for length in ("short", "middle", "indepth"):
        scenes = build_scenes(content, length=length)
        words = sum(len(scene.narration.split()) for scene in scenes)
        assert words <= VIDEO_WORD_BUDGETS[length]
        assert scenes[-1].narration.endswith(".")
        counts[length] = words
    assert counts["short"] < counts["middle"] < counts["indepth"]
    assert counts["short"] >= 100


def test_rewrite_grounds_numbers_and_drops_empty_scenes() -> None:
    content = {
        "title": "River plan",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "script",
                "title": "Script",
                "blocks": [
                    {"type": "paragraph", "text": "The river plan cuts flood risk by 40 percent for the east district."},
                    {"type": "paragraph", "text": "It adds two new pumps and one early warning siren."},
                ],
            }
        ],
    }
    calls: list[tuple[str, str, int | None]] = []

    def fake_rewriter(text: str, language: str, max_words: int | None = None) -> str:
        calls.append((text, language, max_words))
        return "योजना 999 अंक दिखाती है। यह योजना 40 प्रतिशत जोखिम घटाती है।"

    scenes = build_scenes(content, length="short", language="hi", rewriter=fake_rewriter)
    assert calls and calls[0][1] == "hi" and calls[0][2] == 130
    narration = " ".join(scene.narration for scene in scenes)
    assert "999" not in narration
    assert "40" in narration
    assert len(scenes) == 1


def test_rewrite_returns_nothing_usable_raises() -> None:
    def empty_rewriter(text: str, language: str, max_words: int | None = None) -> str:
        return "कोई भी 777 अंक यहाँ नहीं है।"

    with pytest.raises(ValueError, match="empty"):
        build_scenes(_content(), length="short", language="hi", rewriter=empty_rewriter)


def test_bad_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="Video length"):
        build_scenes(_content(), length="long")
    with pytest.raises(ValueError, match="Video language"):
        build_scenes(_content(), length="short", language="fr")


def test_video_format_and_focus_change_the_plan() -> None:
    content = _content()
    explainer = build_scenes(content, length="middle", video_format="explainer")
    assert all(scene.visual.get("format") == "explainer" for scene in explainer)
    assert explainer[-1].title == "Key takeaways"
    assert explainer[-1].narration.endswith(".")
    cinematic = build_scenes(content, length="short", video_format="cinematic")
    assert all(scene.visual.get("format") == "cinematic" for scene in cinematic)
    focused = build_scenes(content, length="short", video_format="short", focus="technical")
    assert focused[0].kind == "title"
    assert len(focused) >= 1
    custom = build_scenes(content, length="short", video_format="short", focus="custom", focus_note="pumps and siren warning")
    assert custom[0].kind == "title"
    with pytest.raises(ValueError, match="Video format"):
        build_scenes(content, length="short", video_format="podcast")
    with pytest.raises(ValueError, match="Video focus"):
        build_scenes(content, length="short", focus="weather")


def test_empty_content_is_rejected() -> None:
    with pytest.raises(ValueError, match="no text"):
        build_scenes({"title": "", "sections": [{"id": "script", "title": "Script", "blocks": []}]})


def test_too_long_content_is_rejected() -> None:
    content = {
        "title": "Big test",
        "metadata": {"language": "en"},
        "sections": [
            {
                "id": "script",
                "title": "Script",
                "blocks": [
                    {
                        "type": "paragraph",
                        "text": " ".join(["internationalization"] * 450) + ".",
                    }
                ],
            }
        ],
    }
    with pytest.raises(ValueError, match="too long"):
        build_scenes(content, length="indepth")
    assert MAX_VIDEO_SCRIPT_CHARS == 8000
