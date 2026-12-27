from __future__ import annotations

import pytest

from dynamism.errors import DynamismError
from dynamism.services.deliverables.service import normalize_config


def test_video_config_defaults() -> None:
    config = normalize_config({})
    assert config["video_style"] == "editorial"
    assert config["video_animation"] == "calm"
    assert config["video_length"] == "short"
    assert config["video_format"] == "explainer"
    assert config["video_focus"] == "auto"
    assert config["video_focus_note"] == ""
    assert config["video_voice"] == "female"
    assert config["video_language"] == "en"


def test_video_config_accepts_valid_values() -> None:
    config = normalize_config(
        {
            "video_style": "Midnight",
            "video_animation": "kinetic",
            "video_length": "indepth",
            "video_format": "cinematic",
            "video_focus": "technical",
            "video_focus_note": "focus on the sensors",
            "video_voice": "male",
            "video_language": "ta",
        }
    )
    assert config["video_style"] == "midnight"
    assert config["video_animation"] == "kinetic"
    assert config["video_length"] == "indepth"
    assert config["video_format"] == "cinematic"
    assert config["video_focus"] == "technical"
    assert config["video_focus_note"] == "focus on the sensors"
    assert config["video_voice"] == "male"
    assert config["video_language"] == "ta"


def test_video_config_accepts_new_styles() -> None:
    for style in ("auto", "classic", "whiteboard", "kawaii", "anime", "watercolour", "retro", "heritage", "papercraft"):
        assert normalize_config({"video_style": style})["video_style"] == style


@pytest.mark.parametrize(
    ("field", "value", "needle"),
    [
        ("video_style", "neon", "Video style"),
        ("video_animation", "spin", "Video animation"),
        ("video_length", "long", "Video length"),
        ("video_format", "podcast", "Video format"),
        ("video_focus", "weather", "Video focus"),
        ("video_voice", "robot", "Video voice"),
        ("video_language", "fr", "Video language"),
    ],
)
def test_video_config_rejects_bad_values(field: str, value: str, needle: str) -> None:
    with pytest.raises(DynamismError) as caught:
        normalize_config({field: value})
    error = caught.value
    assert error.fields
    assert error.fields[0]["field"] == field
    assert needle in error.fields[0]["reason"]
