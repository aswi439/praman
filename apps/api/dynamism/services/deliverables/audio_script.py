"""Build the spoken script for an audio deliverable.

Styles:

* ``story`` — narrates the full deliverable content, every section in order.
* ``summary`` — keeps the key statements in section order, trimmed to the word budget
  of the chosen length.

Lengths (calm pace, about 140 words per minute):

* ``short`` — up to 1 minute, about 130 words.
* ``middle`` — 2 to 3 minutes, about 360 words.
* ``indepth`` — 3 to 4 minutes, about 500 words.

The script is built from the validated deliverable content, so grounding stays the same
as the written deliverable. Citation lists, gap notes and production notes are never
read aloud. When the audio language differs from the content language (or the content
is English and the audio is Hindi or Tamil), an optional ``rewriter`` callable turns
the script into the audio language; numbers are checked against the source content.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from ...services.speech.service import MAX_SCRIPT_CHARS

AUDIO_STYLES = ("story", "summary")
AUDIO_LENGTHS = ("short", "middle", "indepth")
AUDIO_VOICES = ("female", "male")
AUDIO_LANGUAGES = ("en", "hi", "ta")

# About 140 spoken words per minute at a calm pace.
WORD_BUDGETS = {"short": 130, "middle": 360, "indepth": 500}
# Accepted audio duration in seconds per Summary length.
LENGTH_BANDS = {"short": (5, 70), "middle": (105, 200), "indepth": (195, 260)}
LENGTH_LABELS = {
    "short": "Short (up to 1 min)",
    "middle": "Middle (2 to 3 min)",
    "indepth": "In-depth (3 to 4 min)",
}
SKIP_SECTION_IDS = {
    "notes",
    "production_notes",
    "references",
    "reference",
    "evidence",
    "evidence_references",
    "citations",
    "gaps",
    "gaps_and_limitations",
}
SKIP_TITLE_WORDS = (
    "reference",
    "evidence",
    "gap",
    "limitation",
    "production note",
    "speaker note",
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?।।])\s+")
_NUMBER_TOKEN = re.compile(r"(?<![A-Za-z0-9])\d+(?:[.,]\d+)*%?(?![A-Za-z0-9])")

Rewriter = Callable[..., str]


def _sections(content: dict[str, Any]) -> list[dict[str, Any]]:
    sections = content.get("sections")
    return [item for item in sections if isinstance(item, dict)] if isinstance(sections, list) else []


def _skip_section(section: dict[str, Any]) -> bool:
    section_id = str(section.get("id") or "").strip().lower()
    if section_id in SKIP_SECTION_IDS:
        return True
    title = str(section.get("title") or "").strip().lower()
    return any(word in title for word in SKIP_TITLE_WORDS)


def _sentence(text: Any) -> str:
    body = " ".join(str(text or "").split())
    if not body:
        return ""
    body = re.sub(r"\[([0-9]+)\]", "", body).strip()
    body = re.sub(r"\bevd_[A-Za-z0-9_]+\b", "", body).strip()
    body = " ".join(body.split())
    if not body:
        return ""
    return body if body[-1] in ".!?।" else body + "."


def _block_lines(block: dict[str, Any]) -> list[str]:
    kind = str(block.get("type") or "")
    if kind in {"paragraph", "quote"}:
        return [_sentence(block.get("text"))]
    if kind in {"list", "checklist", "steps"}:
        lines: list[str] = []
        for item in block.get("items") or []:
            if isinstance(item, dict):
                lines.append(_sentence(item.get("text") or item.get("value")))
            else:
                lines.append(_sentence(item))
        return lines
    if kind in {"key_values", "metrics"}:
        lines = []
        for item in block.get("items") or []:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or item.get("label") or "").strip()
            value = str(item.get("value") or "").strip()
            unit = str(item.get("unit") or "").strip()
            if unit:
                value = f"{value} {unit}".strip()
            lines.append(_sentence(f"{key}: {value}" if key and value else key or value))
        return lines
    return []


def _section_text(section: dict[str, Any], *, fallback_code: bool = False) -> str:
    parts: list[str] = []
    blocks = section.get("blocks")
    for block in blocks if isinstance(blocks, list) else []:
        if not isinstance(block, dict):
            continue
        lines = [line for line in _block_lines(block) if line]
        parts.extend(lines)
    if not parts and fallback_code:
        for block in blocks if isinstance(blocks, list) else []:
            if isinstance(block, dict) and block.get("type") == "code":
                parts.append(_sentence(block.get("text")))
        parts = [part for part in parts if part]
    return " ".join(parts)


def _story_text(content: dict[str, Any]) -> str:
    title = _sentence(content.get("title"))
    paragraphs: list[str] = [title] if title else []
    for section in _sections(content):
        if _skip_section(section):
            continue
        text = _section_text(section, fallback_code=True)
        if text:
            paragraphs.append(text)
    return "\n\n".join(paragraphs)


def _summary_text(content: dict[str, Any], max_words: int) -> str:
    title = _sentence(content.get("title"))
    lines: list[str] = []
    if title:
        lines.extend(_SENTENCE_SPLIT.split(title))
    for section in _sections(content):
        if _skip_section(section):
            continue
        text = _section_text(section)
        if not text:
            continue
        lines.extend(_SENTENCE_SPLIT.split(text))
    kept: list[str] = []
    total = 0
    for sentence in lines:
        body = sentence.strip()
        if not body:
            continue
        words = len(body.split())
        if kept and total + words > max_words:
            break
        kept.append(body)
        total += words
    return " ".join(kept)


def _source_numbers(content: dict[str, Any]) -> str:
    parts = [str(content.get("title") or "")]
    for section in _sections(content):
        if _skip_section(section):
            continue
        blocks = section.get("blocks")
        for block in blocks if isinstance(blocks, list) else []:
            if isinstance(block, dict):
                parts.append(" ".join(_block_lines(block)))
    return " ".join(parts)


def _number_supported(token: str, source: str, source_numbers: set[str]) -> bool:
    variants = {token, token.replace(",", ""), token.replace("%", ""), token.rstrip("%").replace(",", "")}
    if any(variant and variant in source for variant in variants):
        return True
    digits = re.sub(r"\D", "", token)
    return bool(digits) and digits in source_numbers


def _ground_numbers(text: str, content: dict[str, Any]) -> str:
    source = _source_numbers(content)
    source_numbers = {re.sub(r"\D", "", match.group()) for match in _NUMBER_TOKEN.finditer(source)}
    kept: list[str] = []
    for sentence in _SENTENCE_SPLIT.split(text):
        body = sentence.strip()
        if not body:
            continue
        numbers = [match.group() for match in _NUMBER_TOKEN.finditer(body)]
        if all(_number_supported(token, source, source_numbers) for token in numbers):
            kept.append(body)
    return " ".join(kept)


def _trim_words(text: str, max_words: int | None) -> str:
    body = " ".join(str(text or "").split())
    if not max_words or len(body.split()) <= max_words:
        return body
    kept: list[str] = []
    total = 0
    for sentence in _SENTENCE_SPLIT.split(body):
        words = len(sentence.split())
        if kept and total + words > max_words:
            break
        kept.append(sentence)
        total += words
    return " ".join(kept) or " ".join(body.split()[:max_words])


def build_script(
    content: dict[str, Any],
    *,
    style: str = "summary",
    length: str = "short",
    language: str = "en",
    rewriter: Rewriter | None = None,
) -> str:
    """Return the spoken script for ``content``. Raises ``ValueError`` for bad input."""
    chosen_style = (style or "summary").strip().lower()
    chosen_length = (length or "short").strip().lower()
    chosen_language = (language or "en").strip().lower()
    if chosen_style not in AUDIO_STYLES:
        raise ValueError(f"Audio style must be one of: {', '.join(AUDIO_STYLES)}.")
    if chosen_length not in AUDIO_LENGTHS:
        raise ValueError(f"Audio length must be one of: {', '.join(AUDIO_LENGTHS)}.")
    if chosen_language not in AUDIO_LANGUAGES:
        raise ValueError(f"Audio language must be one of: {', '.join(AUDIO_LANGUAGES)}.")
    if not isinstance(content, dict):
        raise ValueError("The deliverable content is not usable.")

    if chosen_style == "story":
        script = _story_text(content)
        budget: int | None = None
    else:
        budget = WORD_BUDGETS[chosen_length]
        script = _summary_text(content, budget)
    if not script.strip():
        raise ValueError("The deliverable has no text that can be read aloud.")
    if len(script) > MAX_SCRIPT_CHARS:
        raise ValueError(
            f"The full narration is too long ({len(script)} characters). Use Summary style, "
            f"or a shorter source. The limit is {MAX_SCRIPT_CHARS} characters."
        )

    content_language = str((content.get("metadata") or {}).get("language") or "en").strip().lower()
    needs_rewrite = chosen_language != content_language or chosen_language != "en"
    if needs_rewrite and rewriter is not None:
        script = rewriter(script, chosen_language, max_words=budget)
        script = _ground_numbers(str(script or ""), content)
        script = _trim_words(script, budget)
    if not script.strip():
        raise ValueError("The audio script is empty after language and grounding checks.")
    return script
