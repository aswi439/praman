"""Build the scene plan for a Video Overview deliverable.

The plan is deterministic and comes only from the validated deliverable content.
Each scene is one on-screen slide with its own narration. The renderer speaks each
scene with the local voice and holds the slide for the exact narration time.

Scene kinds and their ``visual`` payload:

* ``title``     — ``{"title": str, "subtitle": str}``
* ``statement`` — ``{"text": str, "numbers": [str], "code": bool}``
* ``steps``     — ``{"items": [str], "timeline": bool, "diagram": bool}``
* ``metrics``   — ``{"items": [{"label", "value", "unit"}]}``
* ``chart``     — ``{"chart_type": str, "labels": [str], "values": [float]}``
* ``comparison`` — ``{"left_title": str, "left": [str], "right_title": str, "right": [str]}``

Sections are skipped with the same rules as audio (citations, gaps, production notes,
evidence references). When the video language differs from the content language, or
the video is Hindi or Tamil, one ``rewriter`` call turns the full narration into that
language; every number must exist in the source content, otherwise that sentence is
dropped. The rewritten sentences are then spread back over the scenes by each scene's
original word budget.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .audio_script import (
    _NUMBER_TOKEN,
    _SENTENCE_SPLIT,
    _block_lines,
    _ground_numbers,
    _sentence,
    _skip_section,
    _trim_words,
)

VIDEO_STYLES = (
    "auto",
    "classic",
    "whiteboard",
    "kawaii",
    "anime",
    "watercolour",
    "retro",
    "heritage",
    "papercraft",
    "editorial",
    "midnight",
    "paper",
)
VIDEO_ANIMATIONS = ("calm", "buildup", "kinetic", "cinematic", "playful")
VIDEO_LENGTHS = ("short", "middle", "indepth")
VIDEO_FORMATS = ("auto", "explainer", "cinematic", "short")
VIDEO_FOCUS = ("auto", "business", "technical", "future", "custom")
VIDEO_VOICES = ("female", "male")
VIDEO_LANGUAGES = ("en", "hi", "ta")

# Keywords used to pick and emphasise the parts a viewer cares about most.
FOCUS_KEYWORDS: dict[str, tuple[str, ...]] = {
    "business": (
        "business", "cost", "costs", "revenue", "profit", "market", "customer", "customers",
        "stakeholder", "strategy", "growth", "investment", "budget", "price", "sales", "risk",
        "return", "roi", "funding", "commercial", "demand", "supply", "team", "operation",
    ),
    "technical": (
        "technical", "technology", "architecture", "system", "systems", "model", "models", "data",
        "algorithm", "process", "method", "methodology", "design", "implementation", "specification",
        "api", "performance", "security", "infrastructure", "code", "software", "hardware", "sensor",
        "network", "protocol", "experiment", "measurement", "analysis",
    ),
    "future": (
        "future", "outlook", "roadmap", "next", "plan", "plans", "vision", "trend", "trends",
        "opportunity", "forecast", "long-term", "upcoming", "phase", "phase two", "scale", "scaling",
        "launch", "expand", "growth", "road map", "target", "milestone",
    ),
}


def _focus_keywords(focus: str, focus_note: str) -> set[str]:
    chosen = (focus or "auto").strip().lower()
    if chosen == "custom":
        return {
            token
            for token in _SENTENCE_SPLIT.split(focus_note or "")[0].casefold().split()
            if len(token.strip(".,;:!?()")) >= 4 and token.strip(".,;:!?()") not in {"that", "this", "with", "from", "about", "into", "more", "less", "video", "focus"}
        }
    return set(FOCUS_KEYWORDS.get(chosen, ()))


def _focus_score(scene: "Scene", keywords: set[str]) -> int:
    if not keywords:
        return 0
    text = " ".join([scene.title, scene.narration, str(scene.visual.get("text") or "")]).casefold()
    return sum(1 for word in keywords if word in text)


def _apply_focus(scenes: list["Scene"], focus: str, focus_note: str, budget: int) -> list["Scene"]:
    """Keep the title and prefer scenes that match the chosen focus within the budget."""
    keywords = _focus_keywords(focus, focus_note)
    if not keywords or len(scenes) <= 2:
        return scenes
    title_scenes = [scene for scene in scenes if scene.kind == "title"]
    body = [(index, scene) for index, scene in enumerate(scenes) if scene.kind != "title"]
    if not body:
        return scenes
    scores = {index: _focus_score(scene, keywords) for index, scene in body}
    remaining = budget - sum(len(scene.narration.split()) for scene in title_scenes)
    picked: set[int] = set()
    for index, scene in sorted(body, key=lambda item: (-scores[item[0]], item[0])):
        words = len(scene.narration.split())
        if scores[index] > 0 and words <= remaining:
            picked.add(index)
            remaining -= words
    if not picked:
        return scenes
    for index, scene in body:
        if index in picked:
            continue
        words = len(scene.narration.split())
        if words <= remaining:
            picked.add(index)
            remaining -= words
    return [scene for index, scene in enumerate(scenes) if scene.kind == "title" or index in picked]

# About 140 spoken words per minute at a calm pace, same as Audio Summary.
VIDEO_WORD_BUDGETS = {"short": 130, "middle": 360, "indepth": 500}
# Accepted video duration in seconds per length (includes short scene entry times).
VIDEO_LENGTH_BANDS = {"short": (5, 75), "middle": (100, 215), "indepth": (190, 275)}
MAX_VIDEO_SCRIPT_CHARS = 8000

STATEMENT_MAX_WORDS = 32
MAX_STATEMENT_NUMBERS = 3
MAX_CODE_LINES = 6

Rewriter = Callable[..., str]


@dataclass
class Scene:
    id: str
    kind: str
    title: str
    narration: str
    visual: dict[str, Any] = field(default_factory=dict)
    word_budget: int = 0


def _sections(content: dict[str, Any]) -> list[dict[str, Any]]:
    sections = content.get("sections")
    return [item for item in sections if isinstance(item, dict)] if isinstance(sections, list) else []


def _blocks(section: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = section.get("blocks")
    return [item for item in blocks if isinstance(item, dict)] if isinstance(blocks, list) else []


def _item_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("text") or item.get("value") or item.get("label") or "").strip()
    return str(item or "").strip()


def _sentences(text: str) -> list[str]:
    body = _sentence(text)
    return [part.strip() for part in _SENTENCE_SPLIT.split(body) if part.strip()]


def _paragraph_chunks(text: str) -> list[str]:
    """Split one paragraph into narration chunks of at most ~32 words."""
    chunks: list[str] = []
    current: list[str] = []
    words = 0
    for sentence in _sentences(text):
        count = len(sentence.split())
        if current and words + count > STATEMENT_MAX_WORDS:
            chunks.append(" ".join(current))
            current = []
            words = 0
        current.append(sentence)
        words += count
    if current:
        chunks.append(" ".join(current))
    return chunks


def _numbers_in(text: str) -> list[str]:
    seen: list[str] = []
    for match in _NUMBER_TOKEN.finditer(text):
        token = match.group()
        if token not in seen:
            seen.append(token)
    return seen[:MAX_STATEMENT_NUMBERS]


def _number_label(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _format_chart_value(value: Any) -> str:
    return _number_label(value)


def _statement(section_title: str, text: str, *, code: bool = False) -> Scene:
    body = _sentence(text)
    visual = {"text": body, "numbers": [] if code else _numbers_in(body), "code": code}
    return Scene(id="", kind="statement", title=section_title, narration=body, visual=visual)


def _steps_scene(section_title: str, items: list[str], *, timeline: bool, diagram: bool = False) -> Scene | None:
    cleaned = [item for item in items if item]
    if not cleaned:
        return None
    narration = " ".join(_sentence(item) for item in cleaned if _sentence(item))
    if not narration:
        return None
    return Scene(
        id="",
        kind="steps",
        title=section_title,
        narration=narration,
        visual={"items": cleaned, "timeline": timeline, "diagram": diagram},
    )


def _metrics_scene(section_title: str, block: dict[str, Any]) -> Scene | None:
    items: list[dict[str, str]] = []
    for entry in block.get("items") or []:
        if not isinstance(entry, dict):
            continue
        label = str(entry.get("label") or entry.get("key") or "").strip()
        value = str(entry.get("value") or "").strip()
        unit = str(entry.get("unit") or "").strip()
        if not label and not value:
            continue
        items.append({"label": label, "value": value, "unit": unit})
    if not items:
        return None
    lines = [line for line in _block_lines({"type": block.get("type"), "items": block.get("items")}) if line]
    narration = " ".join(lines).strip()
    if not narration:
        return None
    return Scene(
        id="",
        kind="metrics",
        title=section_title,
        narration=narration,
        visual={"items": items},
    )


def _chart_scene(section_title: str, block: dict[str, Any]) -> Scene | None:
    labels = [str(label).strip() for label in (block.get("labels") or []) if str(label).strip()]
    raw_values = block.get("values") or []
    if not labels or not isinstance(raw_values, list) or len(labels) != len(raw_values):
        return None
    values: list[float] = []
    for value in raw_values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        values.append(float(value))
    narration = " ".join(_sentence(f"{label}: {_format_chart_value(value)}") for label, value in zip(labels, values))
    return Scene(
        id="",
        kind="chart",
        title=section_title,
        narration=narration,
        visual={
            "chart_type": str(block.get("chart_type") or "bar").strip().lower() or "bar",
            "labels": labels,
            "values": values,
        },
    )


def _comparison_scene(section_title: str, left_block: dict[str, Any], right_block: dict[str, Any]) -> Scene | None:
    left = [_item_text(item) for item in (left_block.get("items") or [])]
    right = [_item_text(item) for item in (right_block.get("items") or [])]
    left = [item for item in left if item]
    right = [item for item in right if item]
    if not left or not right:
        return None
    narration = " ".join(_sentence(item) for item in [*left, *right])
    return Scene(
        id="",
        kind="comparison",
        title=section_title,
        narration=narration,
        visual={
            "left_title": str(left_block.get("title") or "Option A").strip() or "Option A",
            "left": left,
            "right_title": str(right_block.get("title") or "Option B").strip() or "Option B",
            "right": right,
        },
    )


def _timeline_items(events: list[Any]) -> list[str]:
    items: list[str] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        when = str(event.get("when") or "").strip()
        label = str(event.get("label") or "").strip()
        detail = str(event.get("detail") or "").strip()
        head = ": ".join(part for part in (when, label) if part)
        text = ". ".join(part for part in (head, detail) if part)
        if text:
            items.append(text)
    return items


def _diagram_items(nodes: list[Any]) -> list[str]:
    items: list[str] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        label = str(node.get("label") or "").strip()
        detail = str(node.get("detail") or "").strip()
        text = ". ".join(part for part in (label, detail) if part)
        if text:
            items.append(text)
    return items


def _section_scenes(section: dict[str, Any]) -> list[Scene]:
    title = str(section.get("title") or section.get("id") or "Section").strip() or "Section"
    blocks = _blocks(section)
    scenes: list[Scene] = []

    # A section with two lists becomes one side-by-side comparison scene.
    list_blocks = [block for block in blocks if block.get("type") in {"list", "checklist"}]
    compared: set[int] = set()
    if len(list_blocks) >= 2:
        pair = _comparison_scene(title, list_blocks[0], list_blocks[1])
        if pair is not None:
            scenes.append(pair)
            compared = {id(list_blocks[0]), id(list_blocks[1])}

    executable_or_media = {"code", "table", "media", "chart", "metrics", "key_values", "diagram", "timeline", "steps"}
    has_readable = any(
        block.get("type") in {"paragraph", "quote", "list", "checklist"} for block in blocks
    )
    only_code = (not has_readable) and all(block.get("type") in executable_or_media for block in blocks)

    for block in blocks:
        kind = str(block.get("type") or "").strip()
        if id(block) in compared:
            continue
        if kind in {"paragraph", "quote"}:
            for chunk in _paragraph_chunks(block.get("text")):
                scenes.append(_statement(title, chunk))
        elif kind in {"list", "checklist"}:
            items = [_sentence(_item_text(item)) for item in (block.get("items") or [])]
            scene = _steps_scene(title, [item for item in items if item], timeline=False)
            if scene is not None:
                scenes.append(scene)
        elif kind == "steps":
            items = [_sentence(_item_text(item)) for item in (block.get("items") or [])]
            scene = _steps_scene(title, [item for item in items if item], timeline=True)
            if scene is not None:
                scenes.append(scene)
        elif kind == "timeline":
            scene = _steps_scene(title, _timeline_items(block.get("events") or []), timeline=True)
            if scene is not None:
                scenes.append(scene)
        elif kind == "diagram":
            scene = _steps_scene(title, _diagram_items(block.get("nodes") or []), timeline=False, diagram=True)
            if scene is not None:
                scenes.append(scene)
        elif kind in {"key_values", "metrics"}:
            scene = _metrics_scene(title, block)
            if scene is not None:
                scenes.append(scene)
        elif kind == "chart":
            scene = _chart_scene(title, block)
            if scene is not None:
                scenes.append(scene)
        elif kind == "code" and only_code:
            lines = str(block.get("text") or "").splitlines()
            code = "\n".join(line.rstrip() for line in lines if line.strip())[:600]
            if code.strip():
                body = _sentence(" ".join(code.split()[: STATEMENT_MAX_WORDS]))
                scenes.append(
                    Scene(
                        id="",
                        kind="statement",
                        title=title,
                        narration=body,
                        visual={"text": "\n".join(lines[:MAX_CODE_LINES]), "numbers": [], "code": True},
                    )
                )
    return scenes


def _trim_to_budget(scenes: list[Scene], budget: int) -> list[Scene]:
    """Keep scenes in order until the word budget is reached; never cut a sentence."""
    kept: list[Scene] = []
    total = 0
    for scene in scenes:
        if not scene.narration.strip():
            continue
        remaining = budget - total
        words = len(scene.narration.split())
        if words > remaining:
            if remaining <= 0:
                break
            picked: list[str] = []
            used = 0
            for sentence in _SENTENCE_SPLIT.split(scene.narration):
                body = sentence.strip()
                if not body:
                    continue
                count = len(body.split())
                if used + count > remaining:
                    break
                picked.append(body)
                used += count
            if not picked:
                break
            scene.narration = " ".join(picked)
            words = used
            kept.append(scene)
            total += words
            break
        kept.append(scene)
        total += words
    return kept


def _redistribute(scenes: list[Scene], script: str) -> list[Scene]:
    """Spread rewritten narration sentences back over scenes by their word budgets."""
    sentences = [part.strip() for part in _SENTENCE_SPLIT.split(script) if part.strip()]
    if not sentences:
        return []
    result: list[Scene] = []
    cursor = 0
    for index, scene in enumerate(scenes):
        if cursor >= len(sentences):
            break
        if index == len(scenes) - 1:
            assigned = sentences[cursor:]
            cursor = len(sentences)
        else:
            target = max(1, scene.word_budget)
            assigned = []
            used = 0
            while cursor < len(sentences) and (not assigned or used < target):
                assigned.append(sentences[cursor])
                used += len(sentences[cursor].split())
                cursor += 1
        if assigned:
            scene.narration = " ".join(assigned)
            result.append(scene)
    return result


def build_scenes(
    content: dict[str, Any],
    *,
    length: str = "short",
    language: str = "en",
    rewriter: Rewriter | None = None,
    video_format: str = "explainer",
    focus: str = "auto",
    focus_note: str = "",
) -> list[Scene]:
    """Return the ordered scene plan for ``content``. Raises ``ValueError`` for bad input."""
    chosen_length = (length or "short").strip().lower()
    chosen_language = (language or "en").strip().lower()
    chosen_format = (video_format or "explainer").strip().lower()
    chosen_focus = (focus or "auto").strip().lower()
    if chosen_length not in VIDEO_LENGTHS:
        raise ValueError(f"Video length must be one of: {', '.join(VIDEO_LENGTHS)}.")
    if chosen_language not in VIDEO_LANGUAGES:
        raise ValueError(f"Video language must be one of: {', '.join(VIDEO_LANGUAGES)}.")
    if chosen_format not in VIDEO_FORMATS:
        raise ValueError(f"Video format must be one of: {', '.join(VIDEO_FORMATS)}.")
    if chosen_focus not in VIDEO_FOCUS:
        raise ValueError(f"Video focus must be one of: {', '.join(VIDEO_FOCUS)}.")
    if chosen_format == "auto":
        chosen_format = "short" if chosen_length == "short" else "explainer"
    if not isinstance(content, dict):
        raise ValueError("The deliverable content is not usable.")

    candidates: list[Scene] = []
    title_text = str(content.get("title") or "").strip()
    if title_text:
        title_line = _sentence(title_text)
        if title_line:
            candidates.append(
                Scene(
                    id="",
                    kind="title",
                    title=title_text,
                    narration=title_line,
                    visual={
                        "title": title_text,
                        "subtitle": str(content.get("subtitle") or "").strip(),
                    },
                )
            )
    for section in _sections(content):
        if _skip_section(section):
            continue
        candidates.extend(_section_scenes(section))
    candidates = [scene for scene in candidates if scene.narration.strip()]
    if not candidates:
        raise ValueError("The deliverable has no text that can be shown in a video.")

    for scene in candidates:
        scene.word_budget = len(scene.narration.split())
        if not scene.id:
            scene.id = f"scene-{len(candidates)}"

    budget = VIDEO_WORD_BUDGETS[chosen_length]
    if chosen_format == "short":
        budget = min(budget, 150)
    candidates = _apply_focus(candidates, chosen_focus, focus_note, budget)
    scenes = _trim_to_budget(candidates, budget)
    if not scenes:
        raise ValueError("The deliverable has no text that can be shown in a video.")

    # The explainer and middle/long videos end with a short recap of the key ideas.
    if (
        chosen_format == "explainer"
        and chosen_length in ("middle", "indepth")
        and chosen_language == "en"
        and len(scenes) >= 2
    ):
        used = sum(len(scene.narration.split()) for scene in scenes)
        recap_items: list[str] = []
        for scene in scenes:
            title = str(scene.title or "").strip()
            if scene.kind != "title" and title and title.casefold() != "key takeaways" and title not in recap_items:
                recap_items.append(title[:60])
            if len(recap_items) >= 4:
                break
        if recap_items:
            recap_narration = ". ".join(recap_items) + "."
            if used + len(recap_narration.split()) <= budget:
                scenes.append(
                    Scene(
                        id="",
                        kind="steps",
                        title="Key takeaways",
                        narration=recap_narration,
                        visual={"items": recap_items, "timeline": False, "diagram": False},
                    )
                )

    for scene in scenes:
        scene.visual["format"] = chosen_format

    full_script = " ".join(scene.narration for scene in scenes).strip()
    if len(full_script) > MAX_VIDEO_SCRIPT_CHARS:
        raise ValueError(
            f"The video script is too long ({len(full_script)} characters). Use a shorter source "
            f"or a shorter length. The limit is {MAX_VIDEO_SCRIPT_CHARS} characters."
        )

    content_language = str((content.get("metadata") or {}).get("language") or "en").strip().lower()
    needs_rewrite = chosen_language != content_language or chosen_language != "en"
    if needs_rewrite and rewriter is not None:
        rewritten = rewriter(full_script, chosen_language, max_words=budget)
        grounded = _ground_numbers(str(rewritten or ""), content)
        trimmed = _trim_words(grounded, budget)
        scenes = _redistribute(scenes, trimmed)
        scenes = [scene for scene in scenes if scene.narration.strip()]
    if not scenes:
        raise ValueError("The video script is empty after language and grounding checks.")

    for index, scene in enumerate(scenes, 1):
        scene.id = f"scene-{index}"
    return scenes
