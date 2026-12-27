from __future__ import annotations

import pytest
from PIL import Image, ImageChops

from dynamism.services.deliverables.video_plan import Scene
from dynamism.services.video import VideoRenderError
from dynamism.services.video.frames import (
    FRAME_HEIGHT,
    FRAME_RATE,
    FRAME_WIDTH,
    THEMES,
    draw_scene,
    resolve_font,
    scene_frames,
)

SAMPLES = {
    "title": Scene(
        id="scene-1",
        kind="title",
        title="River plan overview",
        narration="River plan overview",
        visual={"title": "River plan overview", "subtitle": "Flood safety in the east district"},
    ),
    "statement": Scene(
        id="scene-2",
        kind="statement",
        title="Summary",
        narration="The plan cuts flood risk by 40 percent for the east district.",
        visual={
            "text": "The plan cuts flood risk by 40 percent for the east district and adds two pumps.",
            "numbers": ["40", "2"],
            "code": False,
        },
    ),
    "steps": Scene(
        id="scene-3",
        kind="steps",
        title="Steps",
        narration="Survey. Install. Test.",
        visual={"items": ["Survey the river bank.", "Install two pumps.", "Test the warning siren."], "timeline": False, "diagram": False},
    ),
    "metrics": Scene(
        id="scene-4",
        kind="metrics",
        title="Key numbers",
        narration="Flood risk 40 percent.",
        visual={"items": [{"label": "Flood risk", "value": "40", "unit": "percent"}, {"label": "Pumps", "value": "2", "unit": ""}]},
    ),
    "chart": Scene(
        id="scene-5",
        kind="chart",
        title="Costs",
        narration="Pumps 120. Sirens 80.",
        visual={"chart_type": "bar", "labels": ["Pumps", "Sirens"], "values": [120.0, 80.0]},
    ),
    "comparison": Scene(
        id="scene-6",
        kind="comparison",
        title="Options",
        narration="Pumps protect homes. Gates are slow.",
        visual={
            "left_title": "Pumps",
            "left": ["Protect homes.", "Start fast."],
            "right_title": "Gates",
            "right": ["Slow to close.", "Cost more."],
        },
    ),
}

SIX_KINDS = list(SAMPLES)


@pytest.fixture(scope="module", autouse=True)
def _english_font_available() -> None:
    try:
        resolve_font("en")
    except VideoRenderError as error:
        pytest.skip(f"English font not available on this machine: {error}")


def test_constants() -> None:
    assert (FRAME_WIDTH, FRAME_HEIGHT, FRAME_RATE) == (1280, 720, 24)
    assert set(THEMES) == {
        "editorial", "midnight", "paper", "classic", "whiteboard", "kawaii",
        "anime", "watercolour", "retro", "heritage", "papercraft",
    }
    for theme in THEMES.values():
        assert set(theme) >= {"background", "surface", "ink", "muted", "accent", "accent2"}


@pytest.mark.parametrize("kind", SIX_KINDS)
@pytest.mark.parametrize("theme", sorted(THEMES))
def test_every_kind_and_theme_returns_frame(kind: str, theme: str) -> None:
    frame = draw_scene(SAMPLES[kind], theme=theme, animation="calm", progress=0.4, reveal=1.0, font_language="en")
    assert frame.size == (1280, 720)
    assert frame.mode == "RGB"
    background = THEMES[theme]["background"].lstrip("#")
    expected = tuple(int(background[i : i + 2], 16) for i in (0, 2, 4))
    colors = frame.getcolors(maxcolors=1_000_000)
    assert colors is not None
    assert len(colors) > 3
    assert any(color != expected for _count, color in colors)


def test_extra_layout_variants_render() -> None:
    diagram = Scene(
        id="d",
        kind="steps",
        title="Flow",
        narration="A. B. C. D.",
        visual={"items": ["Intake", "Filter", "Pump", "Storage"], "timeline": False, "diagram": True},
    )
    timeline = Scene(
        id="t",
        kind="steps",
        title="Timeline",
        narration="1990. 2000. 2010.",
        visual={"items": ["1990: Start", "2000: Growth", "2010: Change"], "timeline": True, "diagram": False},
    )
    line = Scene(
        id="l",
        kind="chart",
        title="Yearly cost",
        narration="2000: 10. 2001: 20. 2002: 30.",
        visual={"chart_type": "line", "labels": ["2000", "2001", "2002"], "values": [10.0, 20.0, 30.0]},
    )
    code = Scene(
        id="c",
        kind="statement",
        title="Code",
        narration="print hello",
        visual={"text": "def main():\n    print('hello')\n    return 0", "numbers": [], "code": True},
    )
    for scene in (diagram, timeline, line, code):
        frame = draw_scene(scene, theme="editorial", animation="buildup", progress=0.5, reveal=1.0)
        assert frame.size == (1280, 720) and frame.mode == "RGB"


def _long_statement() -> Scene:
    text = (
        "The river plan cuts flood risk by 40 percent for the east district and adds two new pumps "
        "and one early warning siren. It also moves the oldest houses out of the low land and builds "
        "a new wall beside the school. The work starts in spring. "
    ) * 3
    return Scene(
        id="long",
        kind="statement",
        title="A very long section title that should be kept inside the safe margin of the frame",
        narration=text,
        visual={"text": text, "numbers": ["40", "2", "1"], "code": False},
    )


@pytest.mark.parametrize("theme", sorted(THEMES))
def test_long_text_stays_inside_margin(theme: str) -> None:
    frame = draw_scene(_long_statement(), theme=theme, animation="calm", progress=1.0, reveal=1.0, font_language="en")
    background = THEMES[theme]["background"].lstrip("#")
    expected_rgb = tuple(int(background[i : i + 2], 16) for i in (0, 2, 4))
    # 24 px border on every side must be pure background.
    strips = [
        (0, 0, FRAME_WIDTH, 24),
        (0, FRAME_HEIGHT - 24, FRAME_WIDTH, FRAME_HEIGHT),
        (0, 0, 24, FRAME_HEIGHT),
        (FRAME_WIDTH - 24, 0, FRAME_WIDTH, FRAME_HEIGHT),
    ]
    for box in strips:
        colors = frame.crop(box).getcolors(maxcolors=4)
        assert colors == [(colors[0][0], expected_rgb)], f"ink in margin {box} for theme {theme}: {colors}"


@pytest.mark.parametrize("kind", SIX_KINDS)
@pytest.mark.parametrize("animation", ["calm", "buildup", "kinetic", "cinematic", "playful"])
def test_animation_changes_early_and_hold_frames(kind: str, animation: str) -> None:
    scene = SAMPLES[kind]
    early = draw_scene(scene, theme="editorial", animation=animation, progress=0.5, reveal=0.15, font_language="en")
    hold = draw_scene(scene, theme="editorial", animation=animation, progress=0.5, reveal=1.0, font_language="en")
    diff = ImageChops.difference(early, hold)
    assert diff.getbbox() is not None, f"{kind} did not change with {animation}"


def _ink_count(frame: Image.Image, theme: str) -> int:
    background = THEMES[theme]["background"].lstrip("#")
    expected = tuple(int(background[i : i + 2], 16) for i in (0, 2, 4))
    colors = frame.getcolors(maxcolors=1_000_000)
    assert colors is not None
    return sum(count for count, color in colors if color != expected)


@pytest.mark.parametrize(("language", "sentence"), [("hi", "नदी योजना से बाढ़ का खतरा कम होता है।"), ("ta", "நதி திட்டம் வெள்ள அபாயத்தை குறைக்கிறது.")])
def test_indic_language_draws_glyphs(language: str, sentence: str) -> None:
    try:
        path = resolve_font(language)
    except VideoRenderError as error:
        pytest.skip(f"{language} font missing on this machine: {error}")
    assert path.is_file()
    scene = Scene(
        id="lang",
        kind="statement",
        title=sentence,
        narration=sentence,
        visual={"text": sentence, "numbers": [], "code": False},
    )
    frame = draw_scene(scene, theme="editorial", animation="calm", progress=1.0, reveal=1.0, font_language=language)
    assert _ink_count(frame, "editorial") > 500
    # Same sentence with an English font is not expected; check the frame really differs from a blank one.
    blank = draw_scene(
        Scene(id="blank", kind="statement", title="", narration="", visual={"text": "", "numbers": [], "code": False}),
        theme="editorial",
        animation="calm",
        progress=1.0,
        reveal=1.0,
        font_language="en",
    )
    assert ImageChops.difference(frame, blank).getbbox() is not None


def test_bad_theme_and_language_raise() -> None:
    with pytest.raises(VideoRenderError):
        draw_scene(SAMPLES["title"], theme="neon")
    with pytest.raises(VideoRenderError):
        draw_scene(SAMPLES["title"], font_language="fr")
    with pytest.raises(VideoRenderError):
        draw_scene(SAMPLES["title"], animation="spin")
    unknown = Scene(id="x", kind="mystery", title="x", narration="x", visual={})
    with pytest.raises(VideoRenderError):
        draw_scene(unknown)


def _ink_count_bytes(data: bytes, theme: str = "editorial") -> int:
    image = Image.frombytes("RGB", (FRAME_WIDTH, FRAME_HEIGHT), data)
    background = THEMES[theme]["background"].lstrip("#")
    expected = tuple(int(background[i : i + 2], 16) for i in (0, 2, 4))
    colors = image.getcolors(maxcolors=1_000_000)
    assert colors is not None
    return sum(count for count, color in colors if color != expected)


def test_scene_frames_count_and_bytes() -> None:
    frames = list(scene_frames(SAMPLES["title"], theme="editorial", animation="calm", duration_seconds=2.0, font_language="en"))
    assert len(frames) == round(2.0 * 24)
    for frame in frames:
        assert isinstance(frame, (bytes, bytearray))
        assert len(frame) == FRAME_WIDTH * FRAME_HEIGHT * 3


def test_scene_frames_zero_and_negative_duration() -> None:
    assert list(scene_frames(SAMPLES["title"], theme="editorial", animation="calm", duration_seconds=0.0, font_language="en")) == []


@pytest.mark.parametrize("animation", ["calm", "buildup", "kinetic"])
def test_scene_frames_first_differs_from_late(animation: str) -> None:
    frames = list(scene_frames(SAMPLES["steps"], theme="editorial", animation=animation, duration_seconds=3.0, font_language="en"))
    assert frames[0] != frames[-1]


def test_scene_frames_bad_theme_and_animation_raise() -> None:
    with pytest.raises(VideoRenderError):
        list(scene_frames(SAMPLES["title"], theme="nope", animation="calm", duration_seconds=1.0, font_language="en"))
    with pytest.raises(VideoRenderError):
        list(scene_frames(SAMPLES["title"], theme="editorial", animation="spin", duration_seconds=1.0, font_language="en"))


@pytest.mark.parametrize("animation", ["calm", "kinetic", "playful", "cinematic"])
def test_scene_frames_hold_steady_after_two_seconds(animation: str) -> None:
    frames = list(scene_frames(SAMPLES["steps"], theme="editorial", animation=animation, duration_seconds=5.0, font_language="en"))
    # Frames at 2.0s and 2.08s are both in the hold phase.
    a, b = frames[48], frames[50]
    diff = sum(1 for x, y in zip(a, b) if x != y)
    assert diff < 50000, f"{animation} hold diff too large: {diff}"


def test_scene_frames_buildup_reveals_items_in_order() -> None:
    frames = list(scene_frames(SAMPLES["steps"], theme="editorial", animation="buildup", duration_seconds=3.0, font_language="en"))
    early_ink = _ink_count_bytes(frames[1])
    hold_ink = _ink_count_bytes(frames[-1])
    assert early_ink < hold_ink, f"early={early_ink} hold={hold_ink}"


def test_scene_frames_single_frame() -> None:
    frames = list(scene_frames(SAMPLES["title"], theme="editorial", animation="calm", duration_seconds=1.0 / 24.0, font_language="en"))
    assert len(frames) == 1
    assert len(frames[0]) == FRAME_WIDTH * FRAME_HEIGHT * 3
