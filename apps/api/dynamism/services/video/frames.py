"""Draw 1280x720 slide frames for the Video Overview deliverable.

``draw_scene`` is a pure function: one ``Scene`` from ``video_plan.py``, a theme
name, an animation name, the scene ``progress`` (0..1) and the entry ``reveal``
(0..1) give one RGB Pillow image. Nothing here touches the network, downloads a
model or writes a file.

The look is built from three layers:

* a cached painted backdrop per theme (one visual style per theme: classic,
  whiteboard, kawaii, anime, watercolour, retro, heritage, paper-craft, dark
  midnight and warm paper),
* small moving decorations and doodles that keep the scene alive,
* a cached RGBA content layer with cards, highlights, animated counters, charts
  and diagrams, plus live subtitles synced to the scene timeline.

The outer 24 px of every frame stay pure theme background, so content always
sits inside the safe margin.
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..deliverables.infographics import _hex_to_rgb, _mix_rgb
from ..deliverables.video_plan import Scene
from . import VideoRenderError

FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
FRAME_RATE = 24

SAFE_MARGIN = 48
CONTENT_LEFT = 64
CONTENT_RIGHT = FRAME_WIDTH - 64
CONTENT_WIDTH = CONTENT_RIGHT - CONTENT_LEFT
CONTENT_TOP = 140
CONTENT_BOTTOM = 632

# --------------------------------------------------------------------------- Themes
# Every value is a hex colour so ``theme_palette`` can convert the whole table.
THEMES: dict[str, dict[str, str]] = {
    "editorial": {
        "background": "#FFFFFF",
        "surface": "#F2F5FB",
        "ink": "#111827",
        "muted": "#5B6472",
        "accent": "#1D4ED8",
        "accent2": "#0F766E",
        "accent3": "#F59E0B",
        "line": "#DCE3F0",
    },
    "midnight": {
        "background": "#0B1220",
        "surface": "#15213A",
        "ink": "#F1F5F9",
        "muted": "#94A3B8",
        "accent": "#FBBF24",
        "accent2": "#2DD4BF",
        "accent3": "#FB7185",
        "line": "#263452",
    },
    "paper": {
        "background": "#F7F1E3",
        "surface": "#FFFBF0",
        "ink": "#2B2A26",
        "muted": "#6E6557",
        "accent": "#B45309",
        "accent2": "#4D7C5F",
        "accent3": "#D97706",
        "line": "#E3D7C0",
    },
    "classic": {
        "background": "#FBFBF9",
        "surface": "#FFFFFF",
        "ink": "#14161A",
        "muted": "#5B616E",
        "accent": "#1D4ED8",
        "accent2": "#E11D48",
        "accent3": "#F59E0B",
        "line": "#E4E4E7",
    },
    "whiteboard": {
        "background": "#F7F8F4",
        "surface": "#FFFFFF",
        "ink": "#1F2933",
        "muted": "#5B6770",
        "accent": "#2563EB",
        "accent2": "#DC2626",
        "accent3": "#16A34A",
        "line": "#D9DEE2",
    },
    "kawaii": {
        "background": "#FFF4F8",
        "surface": "#FFFFFF",
        "ink": "#4A2545",
        "muted": "#8A6480",
        "accent": "#F472B6",
        "accent2": "#38BDF8",
        "accent3": "#FBBF24",
        "line": "#FBCFE8",
    },
    "anime": {
        "background": "#141A3A",
        "surface": "#1F2757",
        "ink": "#F8FAFF",
        "muted": "#B7C0E8",
        "accent": "#FF5D8F",
        "accent2": "#48D6FF",
        "accent3": "#FFD166",
        "line": "#33407C",
    },
    "watercolour": {
        "background": "#F5F8F4",
        "surface": "#FFFFFF",
        "ink": "#2F3E3B",
        "muted": "#6A7C77",
        "accent": "#5B8FB9",
        "accent2": "#7FA88B",
        "accent3": "#E6A4A0",
        "line": "#DCE6E0",
    },
    "retro": {
        "background": "#F6E7CE",
        "surface": "#FFF6E5",
        "ink": "#2F2A24",
        "muted": "#7A6652",
        "accent": "#D9542B",
        "accent2": "#1F7A7A",
        "accent3": "#E3A72F",
        "line": "#E3C9A2",
    },
    "heritage": {
        "background": "#F5EBDD",
        "surface": "#FFF9EF",
        "ink": "#3A1F1A",
        "muted": "#7D6257",
        "accent": "#9E2B25",
        "accent2": "#C78B2C",
        "accent3": "#2F6B63",
        "line": "#E2CFB8",
    },
    "papercraft": {
        "background": "#EFE5D2",
        "surface": "#FFF9EE",
        "ink": "#2D3A2E",
        "muted": "#6D7263",
        "accent": "#C96A3B",
        "accent2": "#557A5E",
        "accent3": "#E0A23C",
        "line": "#D8C9B0",
    },
}

THEME_ALIASES = {"auto": "classic"}

STYLE_FAMILIES: dict[str, str] = {
    "editorial": "classic",
    "classic": "classic",
    "midnight": "midnight",
    "paper": "papercraft",
    "papercraft": "papercraft",
    "whiteboard": "whiteboard",
    "kawaii": "kawaii",
    "anime": "anime",
    "watercolour": "watercolour",
    "retro": "retro",
    "heritage": "heritage",
}

ANIMATIONS = ("calm", "buildup", "kinetic", "cinematic", "playful")

_KIND_VARIANT = {"title": 0, "statement": 1, "steps": 2, "metrics": 3, "chart": 4, "comparison": 5}

# Entry animation length in seconds (kept inside the 1.2-1.8 s band).
ENTRY_ANIMATION_SECONDS = 1.5

# --------------------------------------------------------------------------- Fonts
_FONT_DIRS = [
    Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
    Path("/usr/share/fonts/truetype/noto"),
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts"),
]

_FONT_CANDIDATES: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {
        "regular": ("segoeui.ttf", "bahnschrift.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"),
        "bold": ("segoeuib.ttf", "bahnschrift.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"),
    },
    "hi": {
        "regular": ("Nirmala.ttc", "Nirmala.ttf", "NotoSansDevanagari-Regular.ttf", "NotoSansDevanagariUI-Regular.ttf"),
        "bold": ("Nirmala.ttc", "NirmalaB.ttf", "NotoSansDevanagari-Bold.ttf"),
    },
    "ta": {
        "regular": ("Nirmala.ttc", "Nirmala.ttf", "NotoSansTamil-Regular.ttf", "NotoSansTamilUI-Regular.ttf"),
        "bold": ("Nirmala.ttc", "NirmalaB.ttf", "NotoSansTamil-Bold.ttf"),
    },
}

# Base letters only (no combining marks alone) so the glyph check is reliable.
_GLYPH_SAMPLE = {
    "en": "AaBbGgQq0123456789",
    "hi": "अआइईकखगचजतदनपबभमयरलवशसह",
    "ta": "அஆஇஈகசஞடணதநபமயரலவழளறனஜஷஸஹ",
}

_FONT_MISSING_MSG = (
    "No installed font can show {language} text. Install Nirmala UI on Windows "
    "or Noto Sans Devanagari / Noto Sans Tamil on other systems, then try again."
)


def _find_font_path(name: str) -> Path | None:
    for directory in _FONT_DIRS:
        if not directory.exists():
            continue
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def _face_index(path: Path, bold: bool) -> int:
    """Pick the face inside a .ttc collection (0 for plain .ttf files)."""
    if path.suffix.lower() not in {".ttc", ".otc"}:
        return 0
    for index in range(12):
        try:
            face = ImageFont.truetype(str(path), 24, index=index)
        except Exception:
            break
        style = (face.getname()[1] or "").lower()
        if bold:
            if "bold" in style and "semi" not in style:
                return index
        elif style.startswith("regular"):
            return index
    return 0


@lru_cache(maxsize=64)
def _load_face(path_str: str, bold: bool, size: int) -> ImageFont.FreeTypeFont:
    path = Path(path_str)
    return ImageFont.truetype(path_str, max(8, int(size)), index=_face_index(path, bold))


def _has_glyphs(path: Path, language: str, bold: bool) -> bool:
    """True when every sample letter draws a real glyph, not the .notdef box."""
    try:
        face = _load_face(str(path), bold, 28)
    except Exception:
        return False
    missing = face.getmask("\uE000")
    missing_bytes = bytes(missing)
    missing_size = missing.size
    if not missing_bytes or not any(missing_bytes):
        return False
    for ch in _GLYPH_SAMPLE[language]:
        mask = face.getmask(ch)
        data = bytes(mask)
        if not data or not any(data):
            return False
        if mask.size == missing_size and data == missing_bytes:
            return False
    return True


@lru_cache(maxsize=32)
def resolve_font(language: str, *, bold: bool = False) -> Path:
    """Return the font file for ``language``; raise ``VideoRenderError`` if none fits."""
    lang = (language or "en").strip().lower()
    if lang not in _FONT_CANDIDATES:
        raise VideoRenderError(f"Video language is not supported for fonts: {language!r}.")
    names = _FONT_CANDIDATES[lang]["bold" if bold else "regular"]
    for name in names:
        path = _find_font_path(name)
        if path is not None and _has_glyphs(path, lang, bold):
            return path
    raise VideoRenderError(_FONT_MISSING_MSG.format(language=lang))


@lru_cache(maxsize=256)
def _font(language: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = resolve_font(language, bold=bold)
    return _load_face(str(path), bold, int(size))


@lru_cache(maxsize=32)
def _mono_font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("consola.ttf", "consolab.ttf", "DejaVuSansMono.ttf", "LiberationMono-Regular.ttf"):
        path = _find_font_path(name)
        if path is not None:
            try:
                return ImageFont.truetype(str(path), max(8, int(size)))
            except Exception:
                continue
    return _font("en", int(size))


# --------------------------------------------------------------------------- Helpers
@lru_cache(maxsize=16)
def theme_palette(theme: str) -> dict[str, tuple[int, int, int]]:
    resolved = THEME_ALIASES.get(theme, theme)
    if resolved not in THEMES:
        raise VideoRenderError(f"Unknown video theme: {theme!r}.")
    return {key: _hex_to_rgb(value) for key, value in THEMES[resolved].items()}


def _resolve_theme(theme: str) -> str:
    name = (theme or "editorial").strip().lower()
    name = THEME_ALIASES.get(name, name)
    if name not in THEMES:
        raise VideoRenderError(f"Unknown video theme: {theme!r}.")
    return name


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _c(rgb: tuple[int, int, int], alpha: float = 1.0) -> tuple[int, int, int, int]:
    return (rgb[0], rgb[1], rgb[2], int(round(255 * _clamp(alpha))))


def ease_out_cubic(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out(t: float) -> float:
    t = _clamp(t)
    return 3 * t * t - 2 * t * t * t


def ease_out_back(t: float) -> float:
    t = _clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    lines: list[str] = []
    for paragraph in str(text or "").split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = ""
        for word in words:
            trial = word if not current else f"{current} {word}"
            if font.getlength(trial) <= max_width:
                current = trial
                continue
            if current:
                lines.append(current)
            piece = ""
            for ch in word:
                if piece and font.getlength(piece + ch) > max_width:
                    lines.append(piece)
                    piece = ch
                else:
                    piece += ch
            current = piece
        if current:
            lines.append(current)
    return lines


def _truncate(text: str, font: ImageFont.FreeTypeFont, max_width: float) -> str:
    text = str(text or "")
    if font.getlength(text) <= max_width:
        return text
    cut = text
    while cut and font.getlength(cut + "...") > max_width:
        cut = cut[:-1]
    return (cut.rstrip() + "...") if cut else ""


def _fit_paragraph(
    text: str, language: str, max_width: float, max_height: float, sizes: tuple[int, ...]
) -> tuple[ImageFont.FreeTypeFont, list[str], int, int]:
    chosen: tuple[ImageFont.FreeTypeFont, list[str], int, int] | None = None
    for size in sizes:
        font = _font(language, size)
        lines = _wrap_text(text, font, max_width)
        line_height = int(round(size * 1.28))
        if len(lines) * line_height <= max_height:
            chosen = (font, lines, size, line_height)
            break
    if chosen is None:
        size = sizes[-1]
        font = _font(language, size)
        line_height = int(round(size * 1.28))
        lines = _wrap_text(text, font, max_width)
        limit = max(1, int(max_height // line_height))
        lines = lines[:limit]
        if lines and len(_wrap_text(text, font, max_width)) > limit:
            lines[-1] = _truncate(lines[-1] + "...", font, max_width)
        chosen = (font, lines, size, line_height)
    return chosen


def _item_state(reveal: float, index: int, count: int, animation: str) -> tuple[float, float, float]:
    """Return ``(alpha, dx, dy)`` for item ``index`` of ``count`` at ``reveal``."""
    r = _clamp(reveal)
    if animation == "buildup":
        count = max(1, count)
        span = 1.0 / count
        local = _clamp((r - index * span) / max(span, 0.05))
        eased = ease_out_cubic(local)
        return eased, 0.0, (1.0 - eased) * 16.0
    if animation == "kinetic":
        eased = ease_out_cubic(_clamp((r - index * 0.09) / 0.5))
        return eased, -(1.0 - eased) * 86.0, (1.0 - eased) * 10.0
    if animation == "cinematic":
        eased = ease_in_out(_clamp((r - index * 0.12) / 0.8))
        return eased, 0.0, (1.0 - eased) * 26.0
    if animation == "playful":
        local = _clamp((r - index * 0.08) / 0.55)
        eased = ease_out_back(local)
        bounce = math.sin(local * math.pi * 2.0) * 6.0 * (1.0 - local)
        return _clamp(ease_out_cubic(local)), 0.0, (1.0 - ease_out_back(local)) * 30.0 + bounce
    eased = ease_out_cubic(_clamp((r - index * 0.1) / 0.6))
    return eased, 0.0, (1.0 - eased) * 22.0


_NUMBER_LEADING = re.compile(r"^([^\d\-+]*?)(-?\d+(?:[.,]\d+)?)(.*)$")


def _animated_number(text: str, amount: float) -> str:
    """Count a leading number in ``text`` up to its final value as ``amount`` reaches 1."""
    if amount >= 0.999:
        return text
    match = _NUMBER_LEADING.match(str(text or "").strip())
    if not match:
        return text
    prefix, number, suffix = match.groups()
    try:
        value = float(number.replace(",", ""))
    except ValueError:
        return text
    decimals = len(number.split(".")[1]) if "." in number else 0
    current = value * ease_out_cubic(amount)
    if decimals:
        shown = f"{current:.{decimals}f}"
    else:
        shown = f"{int(round(current))}"
    if "," in number and decimals == 0:
        shown = f"{int(round(current)):,}"
    return f"{prefix}{shown}{suffix}"


def _format_value(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    color: Any,
    *,
    points: int = 4,
    inner: float = 0.42,
) -> None:
    if r <= 0.5:
        return
    verts = []
    for index in range(points * 2):
        angle = -math.pi / 2 + index * math.pi / points
        radius = r if index % 2 == 0 else r * inner
        verts.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
    draw.polygon(verts, fill=color)


def _heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, color: Any) -> None:
    if size <= 0.5:
        return
    draw.ellipse((cx - size * 0.95, cy - size * 0.75, cx + size * 0.05, cy + size * 0.25), fill=color)
    draw.ellipse((cx - size * 0.05, cy - size * 0.75, cx + size * 0.95, cy + size * 0.25), fill=color)
    draw.polygon(
        [(cx - size * 0.82, cy + size * 0.02), (cx + size * 0.82, cy + size * 0.02), (cx, cy + size * 1.05)],
        fill=color,
    )


def _cloud(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    fill: Any,
    *,
    face: Any | None = None,
    blush: Any | None = None,
) -> None:
    if size <= 0.5:
        return
    draw.ellipse((cx - 1.45 * size, cy - 0.35 * size, cx - 0.15 * size, cy + 0.78 * size), fill=fill)
    draw.ellipse((cx - 0.55 * size, cy - 0.98 * size, cx + 0.62 * size, cy + 0.5 * size), fill=fill)
    draw.ellipse((cx + 0.12 * size, cy - 0.42 * size, cx + 1.42 * size, cy + 0.78 * size), fill=fill)
    draw.rounded_rectangle(
        (cx - 1.3 * size, cy + 0.08 * size, cx + 1.3 * size, cy + 0.8 * size),
        radius=int(max(2, 0.32 * size)),
        fill=fill,
    )
    if face is not None:
        eye = max(1.5, size * 0.13)
        draw.ellipse((cx - size * 0.42 - eye, cy + size * 0.02 - eye, cx - size * 0.42 + eye, cy + size * 0.02 + eye), fill=face)
        draw.ellipse((cx + size * 0.42 - eye, cy + size * 0.02 - eye, cx + size * 0.42 + eye, cy + size * 0.02 + eye), fill=face)
        draw.arc(
            (cx - size * 0.26, cy + size * 0.02, cx + size * 0.26, cy + size * 0.4),
            start=15,
            end=165,
            fill=face,
            width=max(1, int(size * 0.1)),
        )
        if blush is not None:
            draw.ellipse((cx - size * 0.78, cy + size * 0.14, cx - size * 0.46, cy + size * 0.34), fill=blush)
            draw.ellipse((cx + size * 0.46, cy + size * 0.14, cx + size * 0.78, cy + size * 0.34), fill=blush)


def _leaf(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, color: Any, angle: float = -0.6) -> None:
    if size <= 0.5:
        return
    ca, sa = math.cos(angle), math.sin(angle)
    tip_x, tip_y = cx + ca * size, cy + sa * size
    base_x, base_y = cx - ca * size, cy - sa * size
    nx, ny = -sa * size * 0.45, ca * size * 0.45
    draw.polygon([(base_x, base_y), (cx + nx, cy + ny), (tip_x, tip_y), (cx - nx, cy - ny)], fill=color)


def _scene_seed(scene: Scene) -> int:
    return zlib.crc32(f"{scene.id}|{scene.title}".encode("utf-8")) & 0xFFFF


# --------------------------------------------------------------------------- Backdrop
@lru_cache(maxsize=64)
def _backdrop(theme: str, variant: int) -> Image.Image:
    """Painted backdrop larger than the frame so entry motion can drift the camera."""
    palette = theme_palette(theme)
    family = STYLE_FAMILIES[theme]
    width, height = FRAME_WIDTH + 32, FRAME_HEIGHT + 24
    bg = palette["background"]

    # Soft vertical gradient from the background to a lighter surface tone.
    top = bg
    bottom = _mix_rgb(bg, palette["surface"], 0.55)
    column = Image.new("RGB", (1, 64))
    for y in range(64):
        column.putpixel((0, y), _mix_rgb(top, bottom, y / 63.0))
    base = column.resize((width, height)).convert("RGB")

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    blur = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    soft = ImageDraw.Draw(blur)
    rng = random.Random(zlib.crc32(f"{theme}:{variant}".encode("utf-8")) & 0xFFFFFFFF)
    ink = palette["ink"]
    accent, accent2, accent3 = palette["accent"], palette["accent2"], palette["accent3"]
    line = palette["line"]

    if family == "classic":
        soft.ellipse((width - 430, -180, width + 120, 360), fill=_c(accent, 0.16))
        soft.ellipse((-180, height - 330, 320, height + 140), fill=_c(accent2, 0.12))
        for gx in range(48, width - 40, 64):
            for gy in range(44, height - 30, 64):
                draw.ellipse((gx - 1.5, gy - 1.5, gx + 1.5, gy + 1.5), fill=_c(line, 0.9))
        draw.line((width - 360, 30, width - 180, height - 20), fill=_c(accent, 0.08), width=3)
        draw.line((width - 260, 30, width - 80, height - 20), fill=_c(accent2, 0.06), width=2)
        draw.rounded_rectangle((width - 290, 62, width - 64, 70), radius=4, fill=_c(accent, 0.18))
        draw.rounded_rectangle((width - 250, 82, width - 80, 88), radius=3, fill=_c(accent3, 0.22))
    elif family == "midnight":
        soft.ellipse((width - 420, -160, width + 80, 320), fill=_c(accent2, 0.16))
        soft.ellipse((-200, height - 320, 300, height + 100), fill=_c(accent, 0.12))
        for _ in range(90):
            sx = rng.uniform(30, width - 30)
            sy = rng.uniform(26, height - 26)
            sr = rng.choice((1.2, 1.6, 2.2, 2.8))
            draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=_c(palette["ink"], rng.uniform(0.25, 0.8)))
        for _ in range(7):
            sx = rng.uniform(40, width - 40)
            sy = rng.uniform(40, height - 80)
            _star(draw, sx, sy, rng.uniform(4, 8), _c(accent, 0.5), points=4)
        draw.arc((-160, height - 200, 420, height + 300), start=200, end=340, fill=_c(accent2, 0.2), width=3)
    elif family in {"papercraft"}:
        # Grain and torn layered paper shapes.
        for _ in range(240):
            gx = rng.uniform(26, width - 26)
            gy = rng.uniform(26, height - 26)
            length = rng.uniform(2, 8)
            draw.line((gx, gy, gx + length, gy + rng.uniform(-1.5, 1.5)), fill=_c(ink, 0.06), width=1)
        soft.ellipse((width - 340, 40, width - 40, 340), fill=_c(accent3, 0.26))
        soft.ellipse((-140, height - 260, 280, height + 80), fill=_c(accent2, 0.24))
        for layer, (color, rise) in enumerate(((accent2, 108), (accent3, 78), (accent, 48))):
            points = [(0, height)]
            for x in range(0, width + 40, 40):
                wave = math.sin(x * 0.012 + layer * 1.7) * 16 + math.sin(x * 0.031 + layer) * 7
                points.append((x, height - rise - 34 + wave))
            points.append((width, height))
            draw.polygon(points, fill=_c(color, 0.18))
        _star(draw, width - 140, 96, 16, _c(accent, 0.3), points=5, inner=0.45)
        _star(draw, 110, 120, 12, _c(accent2, 0.32), points=5, inner=0.45)
    elif family == "whiteboard":
        for gy in range(120, height - 80, 74):
            draw.line((34, gy, width - 34, gy + rng.uniform(-2, 2)), fill=_c(line, 0.7), width=2)
        soft.ellipse((width - 360, 30, width - 40, 330), fill=_c(accent2, 0.10))
        soft.ellipse((20, height - 300, 340, height + 20), fill=_c(accent, 0.10))
        # Doodled stars, arrows and circles in marker colours.
        _star(draw, width - 130, 96, 22, _c(accent, 0.4), points=5, inner=0.45)
        _star(draw, width - 196, 60, 10, _c(accent2, 0.35), points=4)
        _star(draw, 112, 92, 15, _c(accent3, 0.45), points=5, inner=0.45)
        draw.arc((38, height - 170, 190, height - 30), start=30, end=250, fill=_c(accent2, 0.35), width=4)
        for step in range(4):
            draw.line((width - 320 + step * 24, height - 84 - step * 8, width - 244 + step * 24, height - 84 - step * 8), fill=_c(accent, 0.3), width=3)
        draw.line((width - 330, 100, width - 250, 114), fill=_c(accent3, 0.4), width=3)
        draw.line((width - 250, 114, width - 314, 124), fill=_c(accent3, 0.4), width=3)
    elif family == "kawaii":
        soft.ellipse((-160, -140, 420, 380), fill=_c(accent, 0.26))
        soft.ellipse((width - 420, height - 360, width + 140, height + 120), fill=_c(accent2, 0.24))
        soft.ellipse((width - 420, -120, width + 60, 320), fill=_c(accent3, 0.20))
        for _ in range(64):
            px = rng.uniform(36, width - 36)
            py = rng.uniform(36, height - 36)
            pr = rng.uniform(2, 4.5)
            draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=_c(accent, 0.18))
        for _ in range(10):
            px = rng.uniform(60, width - 60)
            py = rng.uniform(70, height - 90)
            if rng.random() < 0.5:
                _heart(draw, px, py, rng.uniform(5, 9), _c(rng.choice((accent, accent2)), 0.28))
            else:
                _star(draw, px, py, rng.uniform(5, 9), _c(accent3, 0.4), points=4)
        _cloud(draw, 150, height - 96, 26, _c(palette["surface"], 0.95), face=_c(accent, 0.32), blush=_c(accent, 0.25))
        _cloud(draw, width - 120, 64, 20, _c(palette["surface"], 0.95), face=_c(accent2, 0.35), blush=_c(accent, 0.25))
    elif family == "anime":
        soft.ellipse((width - 360, -140, width + 60, 280), fill=_c(accent, 0.40))
        soft.ellipse((-160, height - 320, 300, height + 60), fill=_c(accent2, 0.26))
        for index in range(6):
            x = 40 + index * 210 + rng.uniform(-30, 30)
            draw.polygon([(x, 0), (x + 74, 0), (x - 60, height), (x - 134, height)], fill=_c(accent2, 0.06 + 0.015 * index))
        draw.ellipse((width - 250, 52, width - 130, 172), fill=_c(accent3, 0.32))
        draw.ellipse((width - 226, 76, width - 154, 148), fill=_c(accent, 0.35))
        for _ in range(12):
            px = rng.uniform(40, width - 40)
            py = rng.uniform(50, height - 80)
            _star(draw, px, py, rng.uniform(3, 7), _c(palette["ink"], 0.35), points=4)
        for _ in range(7):
            px = rng.uniform(50, width - 50)
            py = rng.uniform(60, height - 100)
            draw.ellipse((px - 7, py - 4, px + 7, py + 4), fill=_c(accent, 0.3))
    elif family == "watercolour":
        for color, box in (
            (accent, (width - 420, -120, width + 80, 360)),
            (accent2, (-180, height - 330, 320, height + 120)),
            (accent3, (width - 430, height - 300, width + 100, height + 100)),
            (accent, (-100, -130, 280, 240)),
        ):
            soft.ellipse(box, fill=_c(color, 0.42))
        for _ in range(28):
            px = rng.uniform(40, width - 40)
            py = rng.uniform(40, height - 40)
            pr = rng.uniform(1.5, 4.5)
            draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=_c(rng.choice((accent, accent2, accent3)), 0.28))
        for side in (0, 1):
            cx = 92 if side == 0 else width - 92
            for step in range(4):
                cy = 120 + step * 46
                ang = (-0.5 if side == 0 else math.pi + 0.5) + step * 0.28 * (1 if side == 0 else -1)
                _leaf(draw, cx + step * 6 * (1 if side == 0 else -1), cy, 18, _c(accent2, 0.34), ang)
                draw.line((cx, cy + 12, cx + 8 * (1 if side == 0 else -1), cy + 20), fill=_c(accent2, 0.25), width=2)
    elif family == "retro":
        center_x, center_y = width - 170, 40
        for ray in range(9):
            angle = math.pi * 0.14 + ray * (math.pi * 0.08)
            x1 = center_x + math.cos(angle) * 460
            y1 = center_y + math.sin(angle) * 460
            draw.line((center_x, center_y, x1, y1), fill=_c(accent3, 0.22), width=16 - ray)
        draw.pieslice((center_x - 120, center_y - 120, center_x + 120, center_y + 120), start=0, end=180, fill=_c(accent, 0.36))
        for _ in range(58):
            px = rng.uniform(34, width - 34)
            py = rng.uniform(34, height - 34)
            pr = 2.2 if (px + py) % 2 < 1.4 else 3.4
            if py > height - 150 or px > width - 380:
                draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=_c(accent2, 0.22))
        for step in range(5):
            y = height - 60 - step * 12
            draw.line((30, y, width - 30, y), fill=_c(accent, 0.10), width=4)
        draw.rounded_rectangle((48, 40, 212, 84), radius=22, outline=_c(accent, 0.28), width=4)
    elif family == "heritage":
        # Ornamental arches, dotted circles and a fine double frame.
        draw.rectangle((34, 34, width - 34, height - 34), outline=_c(accent2, 0.45), width=3)
        draw.rectangle((44, 44, width - 44, height - 44), outline=_c(line, 0.9), width=2)
        for cx, cy, flip in ((78, 78, 1), (width - 78, 78, -1), (78, height - 78, 1), (width - 78, height - 78, -1)):
            draw.arc((cx - 34, cy - 34, cx + 34, cy + 34), start=0, end=270, fill=_c(accent2, 0.4), width=3)
            for k in range(3):
                draw.ellipse((cx - 12 + k * 12, cy - 6, cx - 5 + k * 12, cy + 1), fill=_c(accent, 0.35))
        for ring in range(3):
            r = 190 + ring * 44
            draw.arc(
                (width // 2 - r, 40 - r, width // 2 + r, 40 + r),
                start=10,
                end=170,
                fill=_c(accent2, 0.16 - ring * 0.03),
                width=2,
            )
        for gx in range(120, width - 100, 56):
            draw.ellipse((gx - 2, height - 96, gx + 2, height - 92), fill=_c(accent, 0.25))
        soft.ellipse((width - 360, 30, width - 20, 320), fill=_c(accent3, 0.14))
        soft.ellipse((-120, height - 300, 260, height + 40), fill=_c(accent, 0.12))

    composite = Image.alpha_composite(overlay, blur.filter(ImageFilter.GaussianBlur(22)))
    return Image.alpha_composite(base.convert("RGBA"), composite).convert("RGB")


def _crop_backdrop(theme: str, variant: int, reveal: float) -> Image.Image:
    backdrop = _backdrop(theme, variant)
    eased = ease_out_cubic(reveal)
    ox = int(round(28 * eased))
    oy = int(round(20 * eased))
    return backdrop.crop((ox, oy, ox + FRAME_WIDTH, oy + FRAME_HEIGHT))


# --------------------------------------------------------------------------- Ambient motion
_AMBIENT_PARTICLES: dict[str, tuple[tuple[str, str, float, float, float, float], ...]] = {
    "classic": (("ring", "accent", 1210, 104, 16, 0.1), ("dot", "accent2", 86, 606, 7, 0.4), ("star", "accent3", 1186, 590, 9, 0.7), ("dot", "accent", 72, 110, 5, 0.9)),
    "midnight": (("star", "accent", 1190, 86, 10, 0.2), ("star", "accent2", 1080, 62, 6, 0.6), ("dot", "accent3", 90, 610, 5, 0.35), ("star", "accent", 1210, 610, 7, 0.8)),
    "papercraft": (("triangle", "accent2", 1186, 96, 12, 0.3), ("dot", "accent", 84, 604, 6, 0.5), ("triangle", "accent3", 1222, 580, 9, 0.8), ("dot", "accent2", 64, 100, 5, 0.1)),
    "whiteboard": (("star", "accent", 1200, 96, 12, 0.25), ("star", "accent3", 1130, 70, 7, 0.7), ("dot", "accent2", 88, 600, 7, 0.45), ("ring", "accent", 1214, 592, 10, 0.9)),
    "kawaii": (("heart", "accent", 1130, 86, 8, 0.15), ("heart", "accent2", 1214, 150, 6, 0.55), ("star", "accent3", 84, 600, 8, 0.35), ("dot", "accent", 70, 96, 5, 0.8)),
    "anime": (("petal", "accent", 1160, 92, 8, 0.2), ("petal", "accent2", 1216, 176, 6, 0.55), ("star", "accent3", 96, 592, 8, 0.4), ("petal", "accent", 72, 96, 5, 0.8)),
    "watercolour": (("leaf", "accent2", 1200, 104, 13, 0.2), ("dot", "accent", 84, 604, 6, 0.5), ("leaf", "accent", 1226, 580, 10, 0.75), ("dot", "accent3", 66, 104, 5, 0.1)),
    "retro": (("dot", "accent", 1060, 60, 6, 0.15), ("star", "accent2", 1204, 112, 10, 0.5), ("dot", "accent3", 86, 608, 7, 0.35), ("ring", "accent", 1216, 600, 11, 0.85)),
    "heritage": (("diamond", "accent2", 1198, 96, 9, 0.25), ("diamond", "accent", 1100, 62, 6, 0.65), ("dot", "accent3", 86, 606, 6, 0.4), ("diamond", "accent2", 1210, 600, 8, 0.85)),
}


def _draw_ambient(
    image: Image.Image,
    theme: str,
    scene: Scene,
    progress: float,
    reach: float,
    palette: dict[str, tuple[int, int, int]],
) -> None:
    """Small moving decorations that keep the frame feeling alive."""
    family = STYLE_FAMILIES[theme]
    bg = palette["background"]
    draw = ImageDraw.Draw(image)
    t = progress
    intro = ease_out_cubic(_clamp(reach * 1.3))

    for shape, key, bx, by, size, phase in _AMBIENT_PARTICLES[family]:
        color = palette[key]
        x = bx + math.sin((t * 0.85 + phase) * 2 * math.pi) * 9.0
        y = by + math.cos((t * 0.65 + phase * 1.7) * 2 * math.pi) * 7.0
        shimmer = 0.42 + 0.26 * math.sin((t * 1.6 + phase * 3.1) * 2 * math.pi)
        alpha = shimmer * intro
        fill = _mix_rgb(bg, color, alpha)
        if shape == "dot":
            draw.ellipse((x - size, y - size, x + size, y + size), fill=fill)
        elif shape == "ring":
            draw.ellipse((x - size, y - size, x + size, y + size), outline=fill, width=2)
        elif shape == "star":
            _star(draw, x, y, size, fill, points=4)
        elif shape == "heart":
            _heart(draw, x, y, size * 0.75, fill)
        elif shape == "triangle":
            draw.polygon([(x, y - size), (x + size, y + size * 0.8), (x - size, y + size * 0.8)], fill=fill)
        elif shape == "diamond":
            draw.polygon([(x, y - size), (x + size * 0.7, y), (x, y + size), (x - size * 0.7, y)], fill=fill)
        elif shape == "petal":
            draw.ellipse((x - size, y - size * 0.45, x + size, y + size * 0.45), fill=fill)
        elif shape == "leaf":
            _leaf(draw, x, y, size, fill, 0.7)

    # Style mascots: tiny cute characters and motifs.
    if family == "kawaii":
        bob = math.sin(t * 2.2 * math.pi) * 3.0
        cx, cy = 1224, 100 + bob
        _star(draw, cx, cy, 19, _mix_rgb(bg, palette["accent3"], 0.85 * intro), points=5, inner=0.5)
        face = _mix_rgb(bg, palette["ink"], 0.85 * intro)
        draw.ellipse((cx - 6, cy - 3, cx - 3, cy), fill=face)
        draw.ellipse((cx + 3, cy - 3, cx + 6, cy), fill=face)
        draw.arc((cx - 5, cy - 1, cx + 5, cy + 7), start=20, end=160, fill=face, width=2)
        blush = _mix_rgb(bg, palette["accent"], 0.55 * intro)
        draw.ellipse((cx - 11, cy + 2, cx - 7, cy + 5), fill=blush)
        draw.ellipse((cx + 7, cy + 2, cx + 11, cy + 5), fill=blush)
    elif family == "midnight":
        bob = math.sin(t * 1.6 * math.pi) * 2.0
        cx, cy = 1206, 92 + bob
        draw.ellipse((cx - 20, cy - 20, cx + 20, cy + 20), fill=_mix_rgb(bg, palette["accent"], 0.9 * intro))
        draw.ellipse((cx - 8, cy - 24, cx + 28, cy + 12), fill=_mix_rgb(bg, palette["background"], 1.0))
    elif family == "retro":
        cx, cy = 1198, 96
        draw.ellipse((cx - 20, cy - 20, cx + 20, cy + 20), fill=_mix_rgb(bg, palette["accent"], 0.85 * intro))
        for index in range(8):
            angle = index * math.pi / 4 + t * 0.5
            pulse = 26 + 5 * math.sin((t * 2.4 + index * 0.3) * math.pi)
            draw.line(
                (cx + math.cos(angle) * 23, cy + math.sin(angle) * 23, cx + math.cos(angle) * pulse, cy + math.sin(angle) * pulse),
                fill=_mix_rgb(bg, palette["accent3"], 0.75 * intro),
                width=3,
            )
    elif family == "anime":
        for index, (px, py, size, phase) in enumerate(((1186, 120, 9, 0.2), (1232, 210, 7, 0.55), (1110, 82, 6, 0.8))):
            x = px + math.sin((t * 0.7 + phase) * 2 * math.pi) * 8
            y = py + math.cos((t * 0.55 + phase) * 2 * math.pi) * 6
            draw.ellipse((x - size, y - size * 0.45, x + size, y + size * 0.45), fill=_mix_rgb(bg, palette[index % 2 and "accent" or "accent2"], 0.72 * intro))
    elif family == "watercolour":
        cx, cy = 1212, 96 + math.sin(t * 1.8 * math.pi) * 3
        _leaf(draw, cx, cy, 16, _mix_rgb(bg, palette["accent2"], 0.65 * intro), 0.9)
        _leaf(draw, cx - 14, cy + 10, 12, _mix_rgb(bg, palette["accent2"], 0.45 * intro), -0.6)
    elif family == "heritage":
        cx, cy = 1206, 96
        draw.arc((cx - 16, cy - 16, cx + 16, cy + 16), start=0, end=300, fill=_mix_rgb(bg, palette["accent2"], 0.75 * intro), width=3)
        draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=_mix_rgb(bg, palette["accent"], 0.75 * intro))
    elif family == "papercraft":
        bob = math.sin(t * 1.7 * math.pi) * 3.0
        cx, cy = 1194, 94 + bob
        color = _mix_rgb(bg, palette["accent"], 0.78 * intro)
        draw.polygon([(cx - 24, cy + 8), (cx + 24, cy - 10), (cx - 12, cy + 18)], fill=color)
        draw.line((cx - 12, cy + 18, cx + 8, cy + 10), fill=_mix_rgb(bg, palette["ink"], 0.5 * intro), width=2)


# --------------------------------------------------------------------------- Content helpers
def _card(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    *,
    fill: Any,
    outline: Any | None = None,
    width: int = 2,
    radius: int = 20,
    shadow: tuple[int, int, int] | None = None,
    shadow_alpha: float = 0.16,
) -> None:
    if box[2] <= box[0] or box[3] <= box[1]:
        return
    if shadow is not None and shadow_alpha > 0.01:
        offset = 9
        draw.rounded_rectangle(
            (box[0], box[1] + offset, box[2], box[3] + offset),
            radius=radius,
            fill=_c(shadow, shadow_alpha),
        )
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width if outline is not None else 0)


def _text_block(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    *,
    x: float,
    y: float,
    font: ImageFont.FreeTypeFont,
    fill: Any,
    line_height: int,
    center: bool = False,
    anchor: str | None = None,
) -> float:
    for line in lines:
        if anchor:
            draw.text((x, y), line, font=font, fill=fill, anchor=anchor)
        elif center:
            draw.text((x, y), line, font=font, fill=fill, anchor="ma")
        else:
            draw.text((x, y), line, font=font, fill=fill, anchor="la")
        y += line_height
    return y


def _header(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    language: str,
    reveal: float,
) -> None:
    title = str(scene.title or "").strip()
    if not title:
        return
    alpha = ease_out_cubic(_clamp(reveal * 2.4))
    if alpha <= 0.01:
        return
    font = _font(language, 24, True)
    text = _truncate(title, font, CONTENT_WIDTH - 150)
    width = font.getlength(text) + 46
    draw.rounded_rectangle(
        (CONTENT_LEFT, 50, CONTENT_LEFT + width, 96),
        radius=23,
        fill=_c(palette["surface"], 0.94 * alpha),
        outline=_c(palette["line"], 0.9 * alpha),
        width=2,
    )
    draw.ellipse((CONTENT_LEFT + 16, 67, CONTENT_LEFT + 28, 79), fill=_c(palette["accent"], alpha))
    draw.text((CONTENT_LEFT + 36, 73), text, font=font, fill=_c(palette["ink"], alpha), anchor="lm")
    # Scene number on the right.
    digits = re.sub(r"[^0-9]", "", str(scene.id or ""))
    if digits:
        badge_font = _font(language, 20, True)
        label = digits.zfill(2)[-2:]
        draw.rounded_rectangle(
            (CONTENT_RIGHT - 64, 54, CONTENT_RIGHT, 92),
            radius=19,
            fill=_c(palette["accent"], 0.14 * alpha),
        )
        draw.text((CONTENT_RIGHT - 32, 73), label, font=badge_font, fill=_c(palette["accent"], alpha), anchor="mm")


# --------------------------------------------------------------------------- Layouts
def _draw_title(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    visual = scene.visual or {}
    title = str(visual.get("title") or scene.title or "")
    subtitle = str(visual.get("subtitle") or "")
    bg = palette["background"]
    halo = ease_out_cubic(_clamp(reveal * 1.5))

    # Soft decorative halo and floating stars.
    draw.ellipse((FRAME_WIDTH / 2 - 360, 120, FRAME_WIDTH / 2 + 360, 630), fill=_c(palette["accent"], 0.07 * halo))
    draw.ellipse((FRAME_WIDTH / 2 - 260, 190, FRAME_WIDTH / 2 + 260, 560), fill=_c(palette["accent2"], 0.07 * halo))
    for sx, sy, sr, key, phase in (
        (220, 196, 16, "accent", 0.0),
        (1064, 236, 11, "accent2", 1.1),
        (292, 542, 10, "accent3", 2.0),
        (990, 536, 14, "accent", 0.6),
        (168, 360, 7, "accent2", 1.7),
        (1112, 420, 8, "accent3", 2.6),
    ):
        bob = math.sin(reveal * 2.6 + phase) * 7.0
        _star(draw, sx, sy + bob, sr * (0.65 + 0.35 * halo), _c(palette[key], 0.72 * halo), points=4)

    # Kicker pill.
    fmt = str(visual.get("format") or "explainer").strip().lower()
    kicker_alpha, _, kicker_dy = _item_state(reveal, 0, 3, animation)
    kicker = {"cinematic": "CINEMATIC FILM", "short": "SHORT OVERVIEW"}.get(fmt, "EXPLAINER")
    if language == "en":
        kicker_font = _font(language, 18, True)
        kicker_w = kicker_font.getlength(kicker) + 44
        ky = 176 + int(round(kicker_dy))
        draw.rounded_rectangle(
            (FRAME_WIDTH / 2 - kicker_w / 2, ky, FRAME_WIDTH / 2 + kicker_w / 2, ky + 38),
            radius=19,
            fill=_c(palette["accent"], 0.14 * kicker_alpha),
            outline=_c(palette["accent"], 0.4 * kicker_alpha),
            width=2,
        )
        draw.text((FRAME_WIDTH / 2, ky + 19), kicker, font=kicker_font, fill=_c(palette["accent"], kicker_alpha), anchor="mm")
    else:
        for index in range(3):
            draw.ellipse(
                (FRAME_WIDTH / 2 - 22 + index * 20, 190 + int(round(kicker_dy)), FRAME_WIDTH / 2 - 12 + index * 20, 200 + int(round(kicker_dy))),
                fill=_c(palette["accent"], 0.65 * kicker_alpha),
            )

    alpha, dx, dy = _item_state(reveal, 1, 3, animation)
    off_x, off_y = int(round(dx)), int(round(dy))
    max_width = 1000
    chosen = None
    for size in (68, 60, 52, 46, 40, 34):
        font = _font(language, size, True)
        lines = _wrap_text(title, font, max_width)
        line_height = int(round(size * 1.18))
        if len(lines) <= 3 and len(lines) * line_height <= 240:
            chosen = (font, lines, line_height)
            break
    if chosen is None:
        font = _font(language, 30, True)
        chosen = (font, _wrap_text(title, font, max_width)[:4], 38)
    font, lines, line_height = chosen
    block_h = len(lines) * line_height
    top = 326 - block_h / 2 + off_y
    _text_block(
        draw,
        lines,
        x=FRAME_WIDTH / 2 + off_x,
        y=top,
        font=font,
        fill=_c(palette["ink"], alpha),
        line_height=line_height,
        center=True,
    )
    # Sweeping underline.
    underline_w = int(round(190 * ease_out_cubic(_clamp(reveal * 1.15))))
    if underline_w > 8:
        uy = 326 + block_h / 2 + 22
        draw.rounded_rectangle(
            (FRAME_WIDTH / 2 - underline_w, uy, FRAME_WIDTH / 2 + underline_w, uy + 8),
            radius=4,
            fill=_c(palette["accent"], alpha),
        )
        draw.rounded_rectangle(
            (FRAME_WIDTH / 2 - underline_w * 0.45, uy + 14, FRAME_WIDTH / 2 + underline_w * 0.45, uy + 19),
            radius=3,
            fill=_c(palette["accent2"], 0.8 * alpha),
        )
    if subtitle:
        sub_alpha, sub_dx, sub_dy = _item_state(reveal, 2, 3, animation)
        sub_font = _font(language, 29)
        sub_lines = _wrap_text(subtitle, sub_font, 920)[:2]
        _text_block(
            draw,
            sub_lines,
            x=FRAME_WIDTH / 2 + int(round(sub_dx)),
            y=326 + block_h / 2 + 58 + int(round(sub_dy)),
            font=sub_font,
            fill=_c(palette["muted"], sub_alpha),
            line_height=38,
            center=True,
        )


def _draw_statement(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    visual = scene.visual or {}
    text = str(visual.get("text") or scene.narration or "")
    numbers = [str(value) for value in (visual.get("numbers") or [])][:3]
    is_code = bool(visual.get("code"))
    top, bottom = CONTENT_TOP, CONTENT_BOTTOM
    count = 1 + len(numbers)
    alpha, dx, dy = _item_state(reveal, 0, max(2, count), animation)
    off_x, off_y = int(round(dx)), int(round(dy))
    _card(
        draw,
        (CONTENT_LEFT + off_x, top + off_y, CONTENT_RIGHT + off_x, bottom + off_y),
        fill=_c(palette["surface"], 0.96 * alpha),
        outline=_c(palette["line"], alpha),
        shadow=palette["ink"],
        shadow_alpha=0.12 * alpha,
        radius=24,
    )
    # Decorative corner accent.
    draw.ellipse((CONTENT_RIGHT - 150 + off_x, top - 50 + off_y, CONTENT_RIGHT + 30 + off_x, top + 130 + off_y), fill=_c(palette["accent"], 0.08 * alpha))
    draw.rounded_rectangle(
        (CONTENT_LEFT + 22 + off_x, top + 34 + off_y, CONTENT_LEFT + 32 + off_x, top + 112 + off_y),
        radius=5,
        fill=_c(palette["accent"], alpha),
    )
    if is_code:
        panel = (CONTENT_LEFT + 48 + off_x, top + 34 + off_y, CONTENT_RIGHT - 44 + off_x, bottom - 34 + off_y)
        draw.rounded_rectangle(panel, radius=18, fill=_c(palette["ink"], 0.95 * alpha))
        font = _mono_font(23)
        lines = [line.rstrip() for line in text.splitlines() if line.strip()][:7]
        y = panel[1] + 22
        for index, line in enumerate(lines):
            line_alpha = ease_out_cubic(_clamp(reveal * 3.0 - index * 0.22))
            draw.text((panel[0] + 52, y), f"{index + 1:>2}", font=_mono_font(18), fill=_c(palette["muted"], 0.7 * line_alpha))
            draw.text(
                (panel[0] + 96, y),
                _truncate(line, font, panel[2] - panel[0] - 132),
                font=font,
                fill=_c(palette["background"], line_alpha),
            )
            y += 40
        return
    numbers_h = 126 if numbers else 0
    x_text = CONTENT_LEFT + 58
    text_width = CONTENT_RIGHT - 58 - x_text
    available_h = (bottom - 34) - (top + 36) - numbers_h
    font, lines, _size, line_height = _fit_paragraph(
        text, language, text_width, available_h, (44, 40, 36, 32, 28, 24)
    )
    y = top + 36 + off_y
    total_lines = max(1, len(lines))
    for index, line in enumerate(lines):
        line_alpha = ease_out_cubic(_clamp((reveal * (total_lines + 2.0) - index) / 2.0))
        draw.text((x_text + off_x, y + (1.0 - line_alpha) * 8), line, font=font, fill=_c(palette["ink"], alpha * line_alpha), anchor="la")
        y += line_height
    if not numbers:
        return
    chip_gap = 22
    chip_h = 106
    chip_w = min(300.0, (CONTENT_WIDTH - 120 - chip_gap * (len(numbers) - 1)) / len(numbers))
    total = chip_w * len(numbers) + chip_gap * (len(numbers) - 1)
    start_x = CONTENT_LEFT + (CONTENT_WIDTH - total) / 2
    chip_y = bottom - 30 - chip_h
    for index, number in enumerate(numbers):
        chip_alpha, _, chip_dy = _item_state(reveal, 1 + index, max(2, count), animation)
        bx = start_x + index * (chip_w + chip_gap)
        by = chip_y + chip_dy
        key = ("accent", "accent2", "accent3")[index % 3]
        _card(
            draw,
            (bx, by, bx + chip_w, by + chip_h),
            fill=_c(_mix_rgb(palette["surface"], palette[key], 0.1), 0.96 * chip_alpha),
            outline=_c(palette[key], 0.45 * chip_alpha),
            shadow=palette["ink"],
            shadow_alpha=0.10 * chip_alpha,
            radius=18,
        )
        draw.rounded_rectangle((bx + 18, by + 14, bx + 62, by + 20), radius=3, fill=_c(palette[key], chip_alpha))
        shown = _animated_number(number, chip_alpha)
        number_font = _font(language, 46, True)
        for size in (46, 40, 34, 28, 24):
            number_font = _font(language, size, True)
            if number_font.getlength(shown) <= chip_w - 32:
                break
        draw.text(
            (bx + chip_w / 2, by + 60),
            _truncate(shown, number_font, chip_w - 24),
            font=number_font,
            fill=_c(palette[key], chip_alpha),
            anchor="mm",
        )


def _arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[float, float],
    end: tuple[float, float],
    color: Any,
    *,
    width: int = 4,
    progress: float = 1.0,
) -> None:
    progress = _clamp(progress)
    if progress <= 0.02:
        return
    ex = start[0] + (end[0] - start[0]) * progress
    ey = start[1] + (end[1] - start[1]) * progress
    draw.line((start[0], start[1], ex, ey), fill=color, width=width)
    if progress < 0.75:
        return
    size = 13
    if abs(end[0] - start[0]) >= abs(end[1] - start[1]):
        direction = 1 if end[0] >= start[0] else -1
        draw.polygon(
            [(ex, ey), (ex - direction * size, ey - size * 0.72), (ex - direction * size, ey + size * 0.72)],
            fill=color,
        )
    else:
        direction = 1 if end[1] >= start[1] else -1
        draw.polygon(
            [(ex, ey), (ex - size * 0.72, ey - direction * size), (ex + size * 0.72, ey - direction * size)],
            fill=color,
        )


def _draw_diagram(
    draw: ImageDraw.ImageDraw,
    items: list[str],
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    count = len(items)
    cols = count if count <= 3 else (2 if count == 4 else 3)
    rows = (count + cols - 1) // cols
    gap_x, gap_y = 52, 44
    area_h = CONTENT_BOTTOM - CONTENT_TOP
    width = CONTENT_WIDTH
    box_w = (width - gap_x * (cols - 1)) / cols
    box_h = min(196.0, (area_h - gap_y * (rows - 1)) / rows)
    grid_h = box_h * rows + gap_y * (rows - 1)
    top = CONTENT_TOP + (area_h - grid_h) / 2
    boxes: list[tuple[float, float, float, float]] = []
    for row in range(rows):
        in_row = min(cols, count - row * cols)
        row_w = in_row * box_w + gap_x * (in_row - 1)
        start_x = CONTENT_LEFT + (width - row_w) / 2
        for col in range(in_row):
            x0 = start_x + col * (box_w + gap_x)
            y0 = top + row * (box_h + gap_y)
            boxes.append((x0, y0, x0 + box_w, y0 + box_h))
    states = [_item_state(reveal, index, count, animation) for index in range(count)]
    connector = _c(palette["accent2"], 0.8)
    for index in range(count - 1):
        first, second = boxes[index], boxes[index + 1]
        if abs(first[1] - second[1]) < 1:
            start = (first[2] + 5, (first[1] + first[3]) / 2)
            end = (second[0] - 5, (second[1] + second[3]) / 2)
        else:
            start = ((first[0] + first[2]) / 2, first[3] + 4)
            end = ((second[0] + second[2]) / 2, second[1] - 4)
        _arrow(draw, start, end, connector, width=4, progress=states[index + 1][0])
    for index, (item, box) in enumerate(zip(items, boxes)):
        alpha, _, dy = states[index]
        if alpha <= 0.01:
            continue
        x0, y0, x1, y1 = box[0], box[1] + dy, box[2], box[3] + dy
        key = ("accent", "accent2", "accent3")[index % 3]
        _card(
            draw,
            (x0, y0, x1, y1),
            fill=_c(palette["surface"], 0.96 * alpha),
            outline=_c(palette[key], 0.75 * alpha),
            shadow=palette["ink"],
            shadow_alpha=0.10 * alpha,
            radius=20,
            width=3,
        )
        # Numbered bubble at the top centre.
        bx, by = (x0 + x1) / 2, y0 + 28
        draw.ellipse((bx - 17, by - 17, bx + 17, by + 17), fill=_c(palette[key], alpha))
        draw.text((bx, by), str(index + 1), font=_font(language, 18, True), fill=_c(palette["background"], alpha), anchor="mm")
        font = _font(language, 23, True)
        max_w = box_w - 30
        lines = _wrap_text(item, font, max_w)
        line_height = 30
        limit = max(1, int((box_h - 62) // line_height))
        if len(lines) > limit:
            lines = lines[:limit]
            lines[-1] = _truncate(lines[-1] + "...", font, max_w)
        text_y = y0 + 56 + max(0.0, ((box_h - 62) - len(lines) * line_height) / 2)
        _text_block(
            draw,
            lines,
            x=(x0 + x1) / 2,
            y=text_y,
            font=font,
            fill=_c(palette["ink"], alpha),
            line_height=line_height,
            center=True,
        )


def _draw_steps(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    visual = scene.visual or {}
    items = [str(item) for item in (visual.get("items") or []) if str(item).strip()][:6]
    if not items:
        return
    if visual.get("diagram"):
        _draw_diagram(draw, items, palette, animation, reveal, language)
        return
    timeline = bool(visual.get("timeline"))
    count = len(items)
    gap = 13
    area_h = CONTENT_BOTTOM - CONTENT_TOP
    row_h = min(88.0, (area_h - gap * (count - 1)) / count)
    total_h = row_h * count + gap * (count - 1)
    y0 = CONTENT_TOP + (area_h - total_h) / 2
    card_x0 = 152 if timeline else CONTENT_LEFT
    badge_x = 96 if timeline else CONTENT_LEFT + 42
    text_x = (card_x0 + 30) if timeline else (badge_x + 58)
    if timeline and count > 1:
        line_alpha = ease_out_cubic(reveal)
        first_y = y0 + row_h / 2
        last_y = y0 + (count - 1) * (row_h + gap) + row_h / 2
        draw.line((badge_x, first_y, badge_x, first_y + (last_y - first_y) * line_alpha), fill=_c(palette["accent2"], 0.55), width=4)
        draw.ellipse((badge_x - 5, first_y - 5, badge_x + 5, first_y + 5), fill=_c(palette["accent2"], 0.8))
        if line_alpha >= 0.99:
            draw.ellipse((badge_x - 5, last_y - 5, badge_x + 5, last_y + 5), fill=_c(palette["accent2"], 0.8))
    for index, item in enumerate(items):
        alpha, dx, dy = _item_state(reveal, index, count, animation)
        if alpha <= 0.01:
            continue
        off_x, off_y = int(round(dx)), int(round(dy))
        y = y0 + index * (row_h + gap) + off_y
        key = "accent2" if timeline else ("accent", "accent2", "accent3")[index % 3]
        _card(
            draw,
            (card_x0 + off_x, y, CONTENT_RIGHT + off_x, y + row_h),
            fill=_c(palette["surface"], 0.96 * alpha),
            outline=_c(palette["line"], alpha),
            shadow=palette["ink"],
            shadow_alpha=0.10 * alpha,
            radius=18,
        )
        draw.rounded_rectangle((card_x0 + off_x, y + 14, card_x0 + 5 + off_x, y + row_h - 14), radius=3, fill=_c(palette[key], alpha))
        cx = badge_x + off_x
        cy = y + row_h / 2
        pulse = 1.0 + 0.05 * math.sin(reveal * math.pi * 3 + index)
        radius = 20 * pulse
        draw.ellipse((cx - radius - 3, cy - radius - 3, cx + radius + 3, cy + radius + 3), outline=_c(palette[key], 0.35 * alpha), width=2)
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=_c(palette[key], alpha))
        draw.text((cx, cy), str(index + 1), font=_font(language, 21, True), fill=_c(palette["background"], alpha), anchor="mm")
        font = _font(language, 27)
        max_w = CONTENT_RIGHT - text_x - 30
        lines = _wrap_text(item, font, max_w)
        line_height = 33
        limit = max(1, int((row_h - 12) // line_height))
        if len(lines) > limit:
            lines = lines[:limit]
            lines[-1] = _truncate(lines[-1] + "...", font, max_w)
        text_y = y + (row_h - len(lines) * line_height) / 2
        _text_block(
            draw,
            lines,
            x=text_x + off_x,
            y=text_y,
            font=font,
            fill=_c(palette["ink"], alpha),
            line_height=line_height,
        )


def _draw_metrics(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    visual = scene.visual or {}
    items = [item for item in (visual.get("items") or []) if isinstance(item, dict)][:6]
    if not items:
        return
    count = len(items)
    cols = 2 if count <= 4 else 3
    rows = (count + cols - 1) // cols
    gap = 24
    area_h = CONTENT_BOTTOM - CONTENT_TOP
    card_w = (CONTENT_WIDTH - gap * (cols - 1)) / cols
    card_h = min(300.0, (area_h - gap * (rows - 1)) / rows)
    grid_h = card_h * rows + gap * (rows - 1)
    top = CONTENT_TOP + (area_h - grid_h) / 2
    for index, item in enumerate(items):
        alpha, dx, dy = _item_state(reveal, index, count, animation)
        if alpha <= 0.01:
            continue
        row, col = divmod(index, cols)
        in_row = min(cols, count - row * cols)
        row_w = in_row * card_w + gap * (in_row - 1)
        start_x = CONTENT_LEFT + (CONTENT_WIDTH - row_w) / 2
        x0 = start_x + col * (card_w + gap) + dx
        y0 = top + row * (card_h + gap) + dy
        key = ("accent", "accent2", "accent3")[index % 3]
        _card(
            draw,
            (x0, y0, x0 + card_w, y0 + card_h),
            fill=_c(palette["surface"], 0.96 * alpha),
            outline=_c(palette["line"], alpha),
            shadow=palette["ink"],
            shadow_alpha=0.12 * alpha,
            radius=22,
        )
        draw.rounded_rectangle((x0 + 24, y0 + 18, x0 + 96, y0 + 25), radius=4, fill=_c(palette[key], alpha))
        value = str(item.get("value") or "").strip()
        unit = str(item.get("unit") or "").strip()
        label = str(item.get("label") or "").strip()
        display = f"{value} {unit}".strip() or label
        shown = _animated_number(display, alpha)
        value_font = _font(language, 58, True)
        for size in (58, 48, 40, 32, 26):
            value_font = _font(language, size, True)
            if value_font.getlength(shown) <= card_w - 44:
                break
        draw.text(
            (x0 + card_w / 2, y0 + card_h * 0.42),
            _truncate(shown, value_font, card_w - 32),
            font=value_font,
            fill=_c(palette[key], alpha),
            anchor="mm",
        )
        draw.rounded_rectangle(
            (x0 + card_w / 2 - 28, y0 + card_h * 0.42 + 36, x0 + card_w / 2 + 28, y0 + card_h * 0.42 + 41),
            radius=2,
            fill=_c(palette["muted"], 0.5 * alpha),
        )
        label_font = _font(language, 23)
        label_lines = _wrap_text(label, label_font, card_w - 44)[:2]
        _text_block(
            draw,
            label_lines,
            x=x0 + card_w / 2,
            y=y0 + card_h * 0.66,
            font=label_font,
            fill=_c(palette["muted"], alpha),
            line_height=30,
            center=True,
        )
        # Tiny decorative pulse bars in the lower corner.
        base_y = y0 + card_h - 24
        for bar in range(3):
            bar_h = 6 + bar * 4
            draw.rounded_rectangle(
                (x0 + 24 + bar * 9, base_y - bar_h, x0 + 28 + bar * 9, base_y),
                radius=2,
                fill=_c(palette[key], 0.35 * alpha),
            )


def _draw_chart(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    visual = scene.visual or {}
    labels = [str(label) for label in (visual.get("labels") or [])][:12]
    raw_values = list(visual.get("values") or [])[: len(labels)]
    values: list[float] = []
    for value in raw_values:
        try:
            values.append(float(value))
        except (TypeError, ValueError):
            return
    if not labels or len(labels) != len(values):
        return
    chart_type = str(visual.get("chart_type") or "bar").strip().lower()
    count = len(values)
    panel_alpha = ease_out_cubic(_clamp(reveal * (2.6 if animation != "buildup" else 99.0)))
    _card(
        draw,
        (CONTENT_LEFT, CONTENT_TOP, CONTENT_RIGHT, CONTENT_BOTTOM),
        fill=_c(palette["surface"], 0.96 * panel_alpha),
        outline=_c(palette["line"], panel_alpha),
        shadow=palette["ink"],
        shadow_alpha=0.12 * panel_alpha,
        radius=24,
    )
    left, right = CONTENT_LEFT + 92, CONTENT_RIGHT - 64
    top, bottom = CONTENT_TOP + 54, CONTENT_BOTTOM - 92
    high = max(max(values), 0.0)
    low = min(min(values), 0.0)
    if high == low:
        high = low + 1.0
    span = high - low

    def value_y(value: float) -> float:
        return bottom - (value - low) / span * (bottom - top)

    # Light gridlines for depth.
    for step in range(1, 4):
        gy = top + (bottom - top) * step / 4.0
        draw.line((left - 12, gy, right + 8, gy), fill=_c(palette["line"], 0.75 * panel_alpha), width=1)
    zero_y = value_y(0.0)
    axis_color = _c(_mix_rgb(palette["surface"], palette["muted"], 0.45), panel_alpha)
    draw.line((left, zero_y, right, zero_y), fill=axis_color, width=2)
    slot = (right - left) / count
    value_font = _font(language, 22, True)
    label_font = _font(language, 20)
    ink_color = _c(palette["ink"], panel_alpha)
    accent_color = _c(palette["accent"], panel_alpha)
    muted_color = _c(palette["muted"], panel_alpha)
    states = [_item_state(reveal, index, count, animation) for index in range(count)]

    if chart_type == "line":
        fraction = ease_out_cubic(_clamp((reveal - 0.12) / 0.8))
        points = [(left + slot * (index + 0.5), value_y(value)) for index, value in enumerate(values)]
        reached = fraction * (count - 1)
        reached_index = int(math.floor(reached))
        # Soft area fill under the drawn part of the line.
        if reached > 0.01:
            area = [(points[0][0], zero_y)]
            for index in range(min(count - 1, reached_index) + 1):
                if index <= reached:
                    area.append(points[index])
            if reached_index < count - 1:
                local = reached - reached_index
                px = points[reached_index][0] + (points[reached_index + 1][0] - points[reached_index][0]) * local
                py = points[reached_index][1] + (points[reached_index + 1][1] - points[reached_index][1]) * local
                area.append((px, py))
            area.append((area[-1][0], zero_y))
            if len(area) >= 3:
                draw.polygon(area, fill=_c(palette["accent"], 0.14 * panel_alpha))
        for index in range(count - 1):
            if reached <= index:
                break
            start_pt, end_pt = points[index], points[index + 1]
            if reached >= index + 1:
                draw.line((start_pt[0], start_pt[1], end_pt[0], end_pt[1]), fill=accent_color, width=5)
            else:
                local = reached - index
                ex = start_pt[0] + (end_pt[0] - start_pt[0]) * local
                ey = start_pt[1] + (end_pt[1] - start_pt[1]) * local
                draw.line((start_pt[0], start_pt[1], ex, ey), fill=accent_color, width=5)
        for index, (px, py) in enumerate(points):
            label_alpha = _clamp(states[index][0])
            if reached + 0.02 < index or label_alpha <= 0.01:
                continue
            draw.ellipse((px - 9, py - 9, px + 9, py + 9), fill=_c(palette["accent2"], label_alpha))
            draw.ellipse((px - 5, py - 5, px + 5, py + 5), fill=_c(palette["surface"], label_alpha))
            draw.text(
                (px, py - 16),
                _animated_number(_format_value(values[index]), label_alpha),
                font=value_font,
                fill=_c(palette["ink"], label_alpha),
                anchor="md",
            )
            wrapped = _wrap_text(labels[index], label_font, slot - 12)[:2]
            _text_block(
                draw,
                wrapped,
                x=px,
                y=bottom + 16,
                font=label_font,
                fill=_c(palette["muted"], label_alpha),
                line_height=26,
                center=True,
            )
        return

    bar_width = min(88.0, slot * 0.56)
    for index, value in enumerate(values):
        alpha = states[index][0]
        if alpha <= 0.01:
            continue
        cx = left + slot * (index + 0.5)
        x0, x1 = cx - bar_width / 2, cx + bar_width / 2
        ey = value_y(value)
        target_y = zero_y + (ey - zero_y) * ease_out_cubic(alpha)
        top_y, bottom_y = min(zero_y, target_y), max(zero_y, target_y)
        if bottom_y - top_y > 2:
            draw.rounded_rectangle(
                (x0 + 5, top_y + 6, x1 + 5, bottom_y + 6),
                radius=min(10, int((bottom_y - top_y) / 2)),
                fill=_c(palette["ink"], 0.08 * alpha),
            )
            key = ("accent", "accent2", "accent3")[index % 3]
            draw.rounded_rectangle(
                (x0, top_y, x1, bottom_y),
                radius=min(10, int((bottom_y - top_y) / 2)),
                fill=_c(palette[key], alpha),
            )
            highlight = min(18.0, (bottom_y - top_y) * 0.3)
            draw.rounded_rectangle(
                (x0 + 4, top_y + 4, x1 - 4, top_y + 4 + highlight),
                radius=min(7, int(max(2, highlight / 2))),
                fill=_c(palette["surface"], 0.28 * alpha),
            )
        draw.text(
            (cx, top_y - 10),
            _animated_number(_format_value(value), alpha),
            font=value_font,
            fill=_c(palette["ink"], alpha),
            anchor="md",
        )
        wrapped = _wrap_text(labels[index], label_font, slot - 12)[:2]
        _text_block(
            draw,
            wrapped,
            x=cx,
            y=bottom + 16,
            font=label_font,
            fill=_c(palette["muted"], alpha),
            line_height=26,
            center=True,
        )


def _draw_comparison(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    animation: str,
    reveal: float,
    language: str,
) -> None:
    visual = scene.visual or {}
    left_items = [str(item) for item in (visual.get("left") or []) if str(item).strip()][:4]
    right_items = [str(item) for item in (visual.get("right") or []) if str(item).strip()][:4]
    if not left_items and not right_items:
        return
    columns = [
        (str(visual.get("left_title") or "Option A"), left_items, palette["accent"], 0, -1),
        (str(visual.get("right_title") or "Option B"), right_items, palette["accent2"], len(left_items), 1),
    ]
    total = len(left_items) + len(right_items)
    gap = 44
    col_w = (CONTENT_WIDTH - gap) / 2
    top, bottom = CONTENT_TOP, CONTENT_BOTTOM
    panel_alpha = ease_out_cubic(_clamp(reveal * (2.5 if animation != "buildup" else 99.0)))
    slide = (1.0 - ease_out_cubic(_clamp(reveal * 1.4))) * (44 if animation in {"kinetic", "playful"} else 20)
    for column_index, (title, items, accent, offset, direction) in enumerate(columns):
        x0 = CONTENT_LEFT + column_index * (col_w + gap) + direction * slide
        x1 = x0 + col_w
        _card(
            draw,
            (x0, top, x1, bottom),
            fill=_c(palette["surface"], 0.96 * panel_alpha),
            outline=_c(palette["line"], panel_alpha),
            shadow=palette["ink"],
            shadow_alpha=0.12 * panel_alpha,
            radius=22,
        )
        draw.rounded_rectangle((x0, top, x1, top + 86), radius=22, fill=_c(accent, 0.12 * panel_alpha))
        draw.rounded_rectangle((x0 + 24, top + 26, x0 + 31, top + 62), radius=3, fill=_c(accent, panel_alpha))
        title_font = _font(language, 29, True)
        draw.text(
            (x0 + 48, top + 42),
            _truncate(title, title_font, col_w - 76),
            font=title_font,
            fill=_c(accent, panel_alpha),
            anchor="lm",
        )
        if not items:
            continue
        items_top = top + 106
        area_h = bottom - 24 - items_top
        row_h = min(96.0, area_h / len(items))
        font = _font(language, 24)
        for index, item in enumerate(items):
            alpha, dx, dy = _item_state(reveal, offset + index, max(2, total), animation)
            if alpha <= 0.01:
                continue
            y = items_top + index * row_h + dy
            cx = x0 + 44 + dx
            cy = y + 17
            draw.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=_c(accent, 0.22 * alpha))
            draw.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=_c(accent, alpha))
            max_w = col_w - 56 - 48
            lines = _wrap_text(item, font, max_w)
            line_height = 31
            limit = max(1, int((row_h - 10) // line_height))
            if len(lines) > limit:
                lines = lines[:limit]
                lines[-1] = _truncate(lines[-1] + "...", font, max_w)
            _text_block(
                draw,
                lines,
                x=x0 + 64 + dx,
                y=y,
                font=font,
                fill=_c(palette["ink"], alpha),
                line_height=line_height,
            )
    # Centre versus badge.
    if reveal > 0.25:
        badge_alpha = ease_out_cubic(_clamp((reveal - 0.25) / 0.5))
        cx, cy = FRAME_WIDTH / 2, (top + bottom) / 2
        ring = 30 + 5 * math.sin(reveal * math.pi * 3)
        draw.ellipse((cx - ring - 3, cy - ring - 3, cx + ring + 3, cy + ring + 3), fill=_c(palette["surface"], 0.9 * badge_alpha))
        draw.ellipse((cx - ring, cy - ring, cx + ring, cy + ring), fill=_c(palette["ink"], badge_alpha))
        draw.text((cx, cy), "VS", font=_font(language, 21, True), fill=_c(palette["background"], badge_alpha), anchor="mm")


_LAYOUTS = {
    "title": _draw_title,
    "statement": _draw_statement,
    "steps": _draw_steps,
    "metrics": _draw_metrics,
    "chart": _draw_chart,
    "comparison": _draw_comparison,
}


# --------------------------------------------------------------------------- Live captions and chrome
_CAPTION_SPLIT = re.compile(r"(?<=[.!?।।])\s+")


@lru_cache(maxsize=256)
def _caption_chunks(text: str) -> tuple[str, ...]:
    """Split narration into short on-screen caption chunks of at most ~10 words."""
    body = " ".join(str(text or "").split())
    if not body:
        return ()
    sentences = [part.strip() for part in _CAPTION_SPLIT.split(body) if part.strip()]
    merged: list[str] = []
    current = ""
    for sentence in sentences:
        words = sentence.split()
        if len(words) > 10:
            if current:
                merged.append(current)
                current = ""
            for index in range(0, len(words), 10):
                merged.append(" ".join(words[index : index + 10]))
            continue
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate.split()) > 10:
            merged.append(current)
            current = sentence
        else:
            current = candidate
        if len(current.split()) >= 6:
            merged.append(current)
            current = ""
    if current:
        merged.append(current)
    return tuple(merged[:14])


def _draw_captions(
    draw: ImageDraw.ImageDraw,
    scene: Scene,
    palette: dict[str, tuple[int, int, int]],
    progress: float,
    language: str,
    reach: float,
) -> None:
    if scene.kind in {"title", "statement"}:
        return
    chunks = _caption_chunks(str(scene.narration or ""))
    if not chunks:
        return
    index = min(len(chunks) - 1, int(_clamp(progress) * len(chunks)))
    text = chunks[index]
    alpha = ease_out_cubic(_clamp(reach * 1.8))
    if alpha <= 0.01:
        return
    font = _font(language, 21)
    lines = _wrap_text(text, font, 880)[:2]
    if not lines:
        return
    line_height = 27
    pill_h = len(lines) * line_height + 16
    max_w = max(font.getlength(line) for line in lines)
    pill_w = min(FRAME_WIDTH - 160, max_w + 54)
    x0 = (FRAME_WIDTH - pill_w) / 2
    y1 = 666
    y0 = y1 - pill_h
    pill = _c(palette["ink"], 0.9 * alpha)
    draw.rounded_rectangle((x0, y0, x0 + pill_w, y1), radius=min(22, pill_h // 2), fill=pill)
    draw.rounded_rectangle((x0 + 14, y0 + 12, x0 + 19, y1 - 12), radius=2, fill=_c(palette["accent"], alpha))
    _text_block(
        draw,
        lines,
        x=FRAME_WIDTH / 2,
        y=y0 + 8,
        font=font,
        fill=_c(palette["background"], alpha),
        line_height=line_height,
        center=True,
    )


def _draw_cinematic_bars(draw: ImageDraw.ImageDraw, palette: dict[str, tuple[int, int, int]], alpha: float) -> None:
    bar = _c(palette["ink"], 0.92 * alpha)
    draw.rectangle((24, 24, FRAME_WIDTH - 24, 44), fill=bar)
    draw.rectangle((24, 678, FRAME_WIDTH - 24, FRAME_HEIGHT - 24), fill=bar)
    draw.rectangle((24, 44, FRAME_WIDTH - 24, 46), fill=_c(palette["accent"], 0.65 * alpha))
    draw.rectangle((24, 676, FRAME_WIDTH - 24, 678), fill=_c(palette["accent"], 0.65 * alpha))


def _draw_progress_bar(
    draw: ImageDraw.ImageDraw,
    palette: dict[str, tuple[int, int, int]],
    background: tuple[int, int, int],
    progress: float,
    cinematic: bool = False,
) -> None:
    y = 686
    if cinematic:
        track = _mix_rgb(palette["ink"], palette["muted"], 0.35)
    else:
        track = _mix_rgb(background, palette["muted"], 0.25)
    draw.rounded_rectangle((CONTENT_LEFT, y, CONTENT_RIGHT, y + 4), radius=2, fill=track)
    width = int(round(CONTENT_WIDTH * _clamp(progress)))
    if width > 2:
        draw.rounded_rectangle((CONTENT_LEFT, y, CONTENT_LEFT + width, y + 4), radius=2, fill=palette["accent"])


def _stamp_border(draw: ImageDraw.ImageDraw, background: tuple[int, int, int]) -> None:
    """Keep the outer 24 px pure background so content never leaves the safe area."""
    edge = 24
    draw.rectangle((0, 0, FRAME_WIDTH, edge), fill=background)
    draw.rectangle((0, FRAME_HEIGHT - edge, FRAME_WIDTH, FRAME_HEIGHT), fill=background)
    draw.rectangle((0, 0, edge, FRAME_HEIGHT), fill=background)
    draw.rectangle((FRAME_WIDTH - edge, 0, FRAME_WIDTH, FRAME_HEIGHT), fill=background)


# --------------------------------------------------------------------------- Content layer
def _visual_key(scene: Scene) -> str:
    return json.dumps([scene.kind, scene.title, scene.narration, scene.visual], sort_keys=True, default=str)


def _draw_content_layer(
    scene: Scene, theme: str, animation: str, reveal: float, language: str
) -> Image.Image:
    palette = theme_palette(theme)
    layer = Image.new("RGBA", (FRAME_WIDTH, FRAME_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    if scene.kind != "title":
        _header(draw, scene, palette, language, reveal)
    layout = _LAYOUTS.get(scene.kind)
    if layout is None:
        raise VideoRenderError(f"Unknown scene kind: {scene.kind!r}.")
    layout(draw, scene, palette, animation, _clamp(reveal), language)
    return layer


@lru_cache(maxsize=6)
def _hold_layer(
    key: str,
    kind: str,
    title: str,
    narration: str,
    visual_json: str,
    theme: str,
    animation: str,
    language: str,
) -> Image.Image:
    scene = Scene(id="", kind=kind, title=title, narration=narration, visual=json.loads(visual_json))
    return _draw_content_layer(scene, theme, animation, 1.0, language)


def _content_layer_for(scene: Scene, theme: str, animation: str, reveal: float, language: str) -> Image.Image:
    if reveal >= 0.999:
        key = _visual_key(scene)
        return _hold_layer(
            key,
            scene.kind,
            scene.title,
            scene.narration,
            json.dumps(scene.visual, sort_keys=True, default=str),
            theme,
            animation,
            language,
        )
    return _draw_content_layer(scene, theme, animation, reveal, language)


# --------------------------------------------------------------------------- Public API
def draw_scene(
    scene: Scene,
    *,
    theme: str = "editorial",
    animation: str = "calm",
    progress: float = 0.0,
    reveal: float = 1.0,
    font_language: str = "en",
) -> Image.Image:
    """Draw one 1280x720 RGB frame for ``scene``. Pure function."""
    resolved_theme = _resolve_theme(theme)
    if animation not in ANIMATIONS:
        raise VideoRenderError(f"Unknown video animation: {animation!r}.")
    language = (font_language or "en").strip().lower()
    if language not in _FONT_CANDIDATES:
        raise VideoRenderError(f"Video language is not supported for fonts: {font_language!r}.")
    if scene.kind not in _LAYOUTS:
        raise VideoRenderError(f"Unknown scene kind: {scene.kind!r}.")
    palette = theme_palette(resolved_theme)
    progress_value = _clamp(progress)
    reveal_value = _clamp(reveal)
    variant = _KIND_VARIANT.get(scene.kind, 0)

    image = _crop_backdrop(resolved_theme, variant, reveal_value)
    _draw_ambient(image, resolved_theme, scene, progress_value, reveal_value, palette)
    layer = _content_layer_for(scene, resolved_theme, animation, reveal_value, language)
    image.paste(layer, (0, 0), layer)

    draw = ImageDraw.Draw(image)
    cinematic = str((scene.visual or {}).get("format") or "").strip().lower() == "cinematic"
    if cinematic:
        _draw_cinematic_bars(draw, palette, ease_out_cubic(_clamp(reveal_value * 2.5)))
    _draw_captions(draw, scene, palette, progress_value, language, reveal_value)
    _draw_progress_bar(draw, palette, palette["background"], progress_value, cinematic=cinematic)
    _stamp_border(draw, palette["background"])
    return image


def scene_frames(
    scene: Scene,
    *,
    theme: str = "editorial",
    animation: str = "calm",
    duration_seconds: float,
    fps: int = FRAME_RATE,
    font_language: str = "en",
) -> Iterator[bytes]:
    """Yield ``round(duration_seconds * fps)`` raw RGB24 frames for ``scene``.

    The entry animation runs for the first ``ENTRY_ANIMATION_SECONDS`` seconds
    (reveal 0 -> 1); after that the scene holds with reveal = 1 and the bottom
    progress bar, captions and small decorations advance with scene time. Each
    yielded item is exactly ``FRAME_WIDTH * FRAME_HEIGHT * 3`` bytes.
    """
    _resolve_theme(theme)
    if animation not in ANIMATIONS:
        raise VideoRenderError(f"Unknown video animation: {animation!r}.")
    total = int(round(float(duration_seconds) * int(fps)))
    if total < 0:
        total = 0
    entry_frames = max(1, int(round(ENTRY_ANIMATION_SECONDS * int(fps))))
    for index in range(total):
        progress = index / (total - 1) if total > 1 else (1.0 if total == 1 else 0.0)
        if index < entry_frames:
            reveal = index / (entry_frames - 1) if entry_frames > 1 else 1.0
        else:
            reveal = 1.0
        frame = draw_scene(
            scene,
            theme=theme,
            animation=animation,
            progress=_clamp(progress),
            reveal=_clamp(reveal),
            font_language=font_language,
        )
        yield frame.tobytes()
