"""Interactive flashcard deck extraction and standalone HTML renderer.

The validated deliverable content carries one diagram block whose nodes are
flashcards: the node label is the question, detail is the answer, group is the
topic tag, and explanation is the short "why". This module turns that graph
(or ordinary section content when no diagram exists) into a colourful,
self-contained deck that matches the NotebookLM flashcard viewer.
"""

from __future__ import annotations

import base64
import html
import json
import re
from pathlib import Path
from typing import Any

MAX_CARDS = 60
ART_DIR = Path(__file__).resolve().with_name("flashcard_art")
ART_FILES = [
    "index-wood.jpg",
    "index-yellow.jpg",
    "polka-dots.jpg",
    "botanical.jpg",
    "question-arch.jpg",
    "watercolours.jpg",
    "school-doodle.jpg",
]
ART_NAMES = [
    "Lined index card",
    "Yellow lined card",
    "Polka dots",
    "Botanical leaves",
    "Question arch",
    "Watercolour floral",
    "School doodle",
]
FALLBACK_SECTIONS = {"notes", "references", "evidence_references", "production_notes", "gaps"}


def _clean(text: Any, limit: int) -> str:
    value = str(text or "").strip()
    value = re.sub(r"^(?:[-*\u2022\u00b7]\s+|\d+[.)]\s+)", "", value)
    value = value.replace("**", "").replace("__", "").replace("`", "")
    value = re.sub(r"\[(?:evd_[A-Za-z0-9_]+|\d+)\]", "", value)
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n.;:,")
    if len(value) > limit:
        cut = value[:limit]
        if " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        value = cut.rstrip(" ,;:-") + "\u2026"
    return value


def _load_art() -> list[str]:
    result: list[str] = []
    for name in ART_FILES:
        path = ART_DIR / name
        if not path.is_file():
            result.append("")
            continue
        result.append("data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii"))
    return result


def _sources(content: dict[str, Any]) -> list[str]:
    sources: list[str] = []
    seen: set[str] = set()
    for citation in content.get("citations") or []:
        if not isinstance(citation, dict):
            continue
        label = _clean(citation.get("label") or citation.get("source_id") or citation.get("evidence_id"), 120)
        if label and label.casefold() not in seen:
            seen.add(label.casefold())
            sources.append(label)
    return sources[:24]


def _title_base(content: dict[str, Any]) -> str:
    raw = _clean(content.get("title"), 140) or "Flashcards"
    stripped = re.sub(r"\s+flashcards?\s*$", "", raw, flags=re.I).strip()
    base = stripped or raw
    if base.casefold() in {"flashcards", "flashcard", "untitled", "new transformation", "root", "topic"}:
        base = raw
    return base or "Flashcards"


def _display_title(content: dict[str, Any]) -> str:
    base = _title_base(content)
    if re.search(r"flashcards?", base, re.I):
        return base
    return f"{base} Flashcards"


def _file_stem(content: dict[str, Any]) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", _title_base(content)).strip("-").lower() or "flashcards"


def _card_from_node(node: dict[str, Any], index: int) -> dict[str, Any] | None:
    if not isinstance(node, dict):
        return None
    question = _clean(
        node.get("label") or node.get("question") or node.get("front") or node.get("prompt"),
        180,
    )
    answer = _clean(
        node.get("detail") or node.get("answer") or node.get("back") or node.get("response"),
        420,
    )
    explanation = _clean(
        node.get("explanation") or node.get("why") or node.get("rationale"),
        260,
    )
    topic = _clean(node.get("group") or node.get("topic") or node.get("tag"), 40)
    if not question or not answer:
        return None
    if not question.endswith("?"):
        question = question.rstrip(".!") + "?"
    return {
        "id": str(node.get("id") or f"c{index + 1}").strip()[:40] or f"c{index + 1}",
        "question": question,
        "answer": answer,
        "explanation": explanation,
        "topic": topic or "Core",
        "design": index % len(ART_FILES),
    }


def _cards_from_diagram(content: dict[str, Any]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for section in content.get("sections") or []:
        if not isinstance(section, dict):
            continue
        for block in section.get("blocks") or []:
            if not isinstance(block, dict) or str(block.get("type") or "") != "diagram":
                continue
            for index, node in enumerate(block.get("nodes") or []):
                card = _card_from_node(node if isinstance(node, dict) else {}, len(cards) + index)
                if card is not None:
                    cards.append(card)
    return cards[:MAX_CARDS]


def _cards_from_blocks(content: dict[str, Any]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for section in content.get("sections") or []:
        if not isinstance(section, dict):
            continue
        for block in section.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            kind = str(block.get("type") or "")
            if kind in {"key_values", "metrics"}:
                for item in block.get("items") or []:
                    if not isinstance(item, dict):
                        continue
                    question = _clean(item.get("key") or item.get("label") or item.get("question"), 180)
                    answer = _clean(item.get("value") or item.get("answer"), 420)
                    if question and answer:
                        cards.append(
                            {
                                "id": f"c{len(cards) + 1}",
                                "question": question if question.endswith("?") else question + "?",
                                "answer": answer,
                                "explanation": _clean(item.get("explanation"), 260),
                                "topic": _clean(item.get("topic") or item.get("group"), 40) or "Core",
                                "design": (len(cards)) % len(ART_FILES),
                            }
                        )
            elif kind in {"list", "checklist", "steps"}:
                for item in block.get("items") or []:
                    text = item.get("text") if isinstance(item, dict) else item
                    text = _clean(text, 260)
                    if not text:
                        continue
                    if "?" in text:
                        left, right = text.split("?", 1)
                        question = _clean(left + "?", 180)
                        answer = _clean(right, 420)
                    else:
                        question = _clean(f"What is a key point from {section.get('title') or 'the source'}?", 180)
                        answer = text
                    if question and answer:
                        cards.append(
                            {
                                "id": f"c{len(cards) + 1}",
                                "question": question,
                                "answer": answer,
                                "explanation": "",
                                "topic": _clean(section.get("title"), 40) or "Core",
                                "design": (len(cards)) % len(ART_FILES),
                            }
                        )
    return cards[:MAX_CARDS]


def _fallback_cards(content: dict[str, Any]) -> list[dict[str, Any]]:
    cards = _cards_from_blocks(content)
    if cards:
        return cards
    cards = []
    for section in content.get("sections") or []:
        if not isinstance(section, dict):
            continue
        section_id = str(section.get("id") or "").strip().lower()
        if section_id in FALLBACK_SECTIONS:
            continue
        texts: list[str] = []
        for block in section.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            for line in _clean(str(block.get("text") or ""), 300).split("\u2026"):
                line = line.strip()
                if line:
                    texts.append(line)
            for item in block.get("items") or []:
                text = item.get("text") if isinstance(item, dict) else item
                cleaned = _clean(text, 180)
                if cleaned:
                    texts.append(cleaned)
        answer = _clean(" ".join(texts), 420)
        if answer:
            title = _clean(section.get("title") or section_id, 60) or "the source"
            cards.append(
                {
                    "id": f"c{len(cards) + 1}",
                    "question": f"What does {title} cover?",
                    "answer": answer,
                    "explanation": "",
                    "topic": title[:40],
                    "design": len(cards) % len(ART_FILES),
                }
            )
        if len(cards) >= MAX_CARDS:
            break
    subtitle = _clean(content.get("subtitle"), 260)
    if not cards and subtitle:
        cards.append(
            {
                "id": "c1",
                "question": "What is the main subject of this source?",
                "answer": subtitle,
                "explanation": "",
                "topic": "Core",
                "design": 0,
            }
        )
    return cards[:MAX_CARDS]


def extract_flashcards(content: dict[str, Any]) -> dict[str, Any]:
    """Return the display data for a validated flashcards deliverable."""
    cards = _cards_from_diagram(content)
    if len(cards) < 3:
        fallback = _fallback_cards(content)
        if len(fallback) > len(cards):
            cards = fallback
    if not cards:
        cards = _fallback_cards(content)

    for index, card in enumerate(cards):
        card["design"] = index % len(ART_FILES)
        card["id"] = f"c{index + 1}"

    difficulty = "medium"
    metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
    if isinstance(metadata, dict):
        difficulty = str(metadata.get("flashcard_difficulty") or difficulty).strip().lower() or difficulty

    return {
        "title": _display_title(content),
        "fileStem": _file_stem(content),
        "sources": _sources(content),
        "difficulty": difficulty if difficulty in {"easy", "medium", "hard"} else "medium",
        "cards": cards,
        "art": _load_art(),
        "artNames": ART_NAMES,
    }


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root {
    color-scheme: dark;
    --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
    --card-h: clamp(198px, calc(100vh - 252px), 372px);
    --card-w: min(780px, 86vw, calc(var(--card-h) * 2.20183));
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; background: #15161a; overflow: hidden; }
  body { font-family: Inter, "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif; color: #f2f3f6; -webkit-font-smoothing: antialiased; }
  .app { width: 100%; height: 100%; display: flex; flex-direction: column; background: radial-gradient(circle at 50% 35%, #1d1f26 0%, #15161a 72%); }
  .topbar { height: 58px; flex: 0 0 auto; display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 0 22px; border-bottom: 1px solid #2a2b31; background: rgba(21, 22, 26, 0.92); backdrop-filter: blur(8px); position: relative; z-index: 5; }
  .title-wrap { display: flex; align-items: center; gap: 12px; min-width: 0; }
  h1 { margin: 0; font-size: 16.5px; font-weight: 600; letter-spacing: -0.01em; color: #f5f6f8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chip { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 12px; border-radius: 8px; border: 1px solid #34363c; background: #26272b; color: #e4e6eb; font-size: 12px; font-weight: 500; white-space: nowrap; cursor: pointer; transition: background .16s ease, border-color .16s ease; }
  .chip:hover { background: #303238; border-color: #464852; }
  .top-actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
  .icon-btn { width: 34px; height: 34px; border-radius: 50%; border: none; background: transparent; color: #e6e8ed; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; transition: background .15s ease, transform .15s ease; padding: 0; }
  .icon-btn:hover { background: #32343a; transform: translateY(-1px); }
  .icon-btn svg { width: 18px; height: 18px; display: block; }
  .stage { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; padding: 14px 22px 18px; position: relative; overflow: hidden; }
  .hint { font-size: 12px; color: #9195a0; letter-spacing: .01em; }
  .filters { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; z-index: 3; }
  .filter { height: 31px; padding: 0 13px; border-radius: 999px; border: 1px solid #34363c; background: #23242a; color: #d8dae0; font-size: 12.5px; font-weight: 500; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; transition: background .2s var(--ease-out), color .2s var(--ease-out), border-color .2s ease, transform .15s ease; }
  .filter:hover { background: #2d2f37; transform: translateY(-1px); }
  .filter.active { background: #f4f4f5; color: #15161a; border-color: #f4f4f5; font-weight: 600; }
  .filter .count { font-variant-numeric: tabular-nums; opacity: .82; }
  .deck { width: 100%; max-width: 900px; display: flex; align-items: center; justify-content: center; gap: 18px; min-height: 0; position: relative; z-index: 2; }
  .arrow { width: 42px; height: 42px; border-radius: 50%; border: 1px solid #34363c; background: rgba(35, 36, 42, 0.92); color: #eceef2; font-size: 19px; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex: 0 0 auto; transition: background .18s ease, transform .18s var(--ease-out), border-color .18s ease, opacity .18s ease; }
  .arrow:disabled { opacity: .28; cursor: default; transform: none; }
  .arrow:hover:not(:disabled) { background: #31333b; border-color: #50535f; transform: scale(1.06); }
  .arrow:active:not(:disabled) { transform: scale(0.95); }

  /* 3D Perspective Stage & Stacked Card Depth (flat 2D at rest so text stays razor sharp in Chromium) */
  .card-wrap { position: relative; width: var(--card-w); height: auto; aspect-ratio: 960 / 436; flex: 0 1 auto; }
  .card-wrap.is-3d { perspective: 1800px; }
  .deck-ghost { position: absolute; inset: 0; border-radius: 22px; pointer-events: none; transition: transform .42s var(--ease-out), opacity .3s ease; border: 1px solid rgba(255,255,255,0.08); }
  .deck-ghost.g1 { background: #262932; transform: translateY(8px) scale(0.968) rotate(-0.85deg); z-index: 0; opacity: 0.72; box-shadow: 0 14px 32px rgba(0,0,0,0.34); }
  .deck-ghost.g2 { background: #1e2027; transform: translateY(15px) scale(0.935) rotate(0.95deg); z-index: -1; opacity: 0.45; box-shadow: 0 18px 36px rgba(0,0,0,0.28); }
  .card-wrap.single-left .deck-ghost { opacity: 0; transform: translateY(0) scale(0.95); }
  .card-wrap.two-left .deck-ghost.g2 { opacity: 0; }
  .card-wrap.advancing .deck-ghost.g1 { transform: translateY(2px) scale(0.992) rotate(0deg); opacity: 0.92; }

  .card { position: relative; width: 100%; height: 100%; z-index: 2; cursor: pointer; user-select: none; transform-style: flat; transition: transform .56s var(--ease-out), opacity .26s var(--ease-out); }
  .card.is-3d { transform-style: preserve-3d; }
  .card.no-anim { transition: none !important; }
  .card.flipped { transform: rotateY(180deg); }
  .card.leave-left { transform: translateX(-68px) rotate(-2.5deg) scale(0.95); opacity: 0; pointer-events: none; }
  .card.leave-right { transform: translateX(68px) rotate(2.5deg) scale(0.95); opacity: 0; pointer-events: none; }
  .card.enter-right { transform: translateX(68px) rotate(2.2deg) scale(0.95); opacity: 0; }
  .card.enter-left { transform: translateX(-68px) rotate(-2.2deg) scale(0.95); opacity: 0; }
  .card.swipe-know { transform: translateX(132px) translateY(-12px) rotate(7deg) scale(0.9); opacity: 0; pointer-events: none; }
  .card.swipe-dont { transform: translateX(-132px) translateY(10px) rotate(-7deg) scale(0.9); opacity: 0; pointer-events: none; }
  .card.swipe-unsure { transform: translateY(-24px) scale(0.94); opacity: 0; pointer-events: none; }
  .card.deal-up { transform: translateY(20px) scale(0.94); opacity: 0; }

  .card-face { position: absolute; inset: 0; border-radius: 22px; overflow: hidden; box-shadow: 0 24px 60px rgba(0,0,0,0.48), 0 0 0 1px rgba(255,255,255,0.12); display: flex; flex-direction: column; transition: box-shadow .22s ease; }
  .card-wrap:hover .card:not(.animating) .card-face { box-shadow: 0 28px 68px rgba(0,0,0,0.56), 0 0 0 1px rgba(255,255,255,0.2); }
  .card-back { display: none; }
  .card.is-3d .card-face { backface-visibility: hidden; -webkit-backface-visibility: hidden; }
  .card.is-3d .card-front { display: flex; transform: rotateY(0deg); }
  .card.is-3d .card-back { display: flex; transform: rotateY(180deg); }
  .card.resting-back .card-front { display: none; }
  .card.resting-back .card-back { display: flex; transform: none; }

  /* Full artwork fitted strictly at the natural 960x436 ratio with zero edge cropping */
  .card-art { position: absolute; inset: 0; background-size: 100% 100%; background-position: center; background-repeat: no-repeat; pointer-events: none; }
  .card-back .card-art { filter: saturate(0.9) brightness(0.9); }
  .card-tint { position: absolute; inset: 0; pointer-events: none; transition: opacity .3s ease; }
  .card-front .card-tint { background: linear-gradient(180deg, rgba(255,255,255,0.04) 0%, rgba(255,255,255,0.01) 100%); }
  .card-back .card-tint { background: linear-gradient(145deg, rgba(13, 18, 30, 0.84) 0%, rgba(18, 24, 38, 0.89) 100%); }

  /* Subtle specular light sweep during 3D flip */
  .card-sheen { position: absolute; inset: 0; background: linear-gradient(115deg, transparent 22%, rgba(255,255,255,0.22) 48%, transparent 74%); transform: translateX(-125%); pointer-events: none; z-index: 3; }
  .card.flipped .card-front .card-sheen { animation: sheen-sweep .55s var(--ease-out); }
  @keyframes sheen-sweep { from { transform: translateX(-120%); } to { transform: translateX(120%); } }

  /* Inner Safe Zones Tailored to Each of the 7 Card Designs */
  .card-body { position: relative; width: 100%; height: 100%; display: grid; grid-template-rows: auto minmax(0, 1fr) auto; padding: 18px 28px; z-index: 2; min-height: 0; }
  .card[data-design="0"] .card-body { padding: 20px 30px 18px 17%; }   /* Lined index card: stay on paper, clear wood strip */
  .card[data-design="1"] .card-body { padding: 24px 7.5% 26px 9.5%; }  /* Yellow ruled card: clear top clip & stacked corner */
  .card[data-design="2"] .card-body { padding: 18px 12%; }             /* Polka dots: stay inside white frame between borders */
  .card[data-design="3"] .card-body { padding: 20px 11%; }             /* Botanical leaves: clear corner foliage & side blobs */
  .card[data-design="4"] .card-body { padding: 18px 28px; }            /* Question arch: full arch visible; crisp soft text pill */
  .card[data-design="5"] .card-body { padding: 20px 11.5%; }           /* Watercolour floral: clear corner blooms */
  .card[data-design="6"] .card-body { padding: 26px 14%; }             /* School doodle: inside cream wave, clear book/pencil/ruler/bulb */

  /* Question arch gets a crisp floating sheet so text stays legible across stone + teal */
  .card[data-design="4"] .card-front .card-main-inner {
    background: rgba(255, 255, 255, 0.88);
    border: 1px solid rgba(255, 255, 255, 0.94);
    border-radius: 16px;
    padding: 12px 22px;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
  }
  .card[data-design="1"] .card-back .card-tint { background: linear-gradient(145deg, rgba(28, 22, 10, 0.82) 0%, rgba(20, 16, 8, 0.88) 100%); }
  .card[data-design="3"] .card-back .card-tint { background: linear-gradient(145deg, rgba(12, 26, 20, 0.82) 0%, rgba(16, 32, 25, 0.88) 100%); }
  .card[data-design="4"] .card-back .card-tint { background: linear-gradient(145deg, rgba(10, 32, 34, 0.82) 0%, rgba(14, 24, 30, 0.88) 100%); }

  .card-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex: 0 0 auto; }
  .counter { font-size: 11.5px; font-weight: 700; font-variant-numeric: tabular-nums; color: #334155; background: rgba(255,255,255,0.78); border: 1px solid rgba(15,23,42,0.08); padding: 3px 10px; border-radius: 999px; box-shadow: 0 1px 4px rgba(0,0,0,0.05); }
  .card-back .counter { color: #e2e8f0; background: rgba(255,255,255,0.14); border-color: rgba(255,255,255,0.16); }
  .top-right { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .topic { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .08em; color: #475569; background: rgba(255,255,255,0.7); padding: 3px 9px; border-radius: 999px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px; }
  .card-back .topic { color: #cbd5e1; background: rgba(255,255,255,0.12); }
  .card-menu { width: 28px; height: 28px; border-radius: 50%; border: 1px solid rgba(15,23,42,0.08); background: rgba(255,255,255,0.76); color: #334155; font-size: 15px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; transition: transform .15s ease, background .15s ease; }
  .card-menu:hover { background: rgba(255,255,255,0.95); transform: scale(1.06); }
  .card-back .card-menu { background: rgba(255,255,255,0.14); border-color: rgba(255,255,255,0.16); color: #e2e8f0; }
  .card-back .card-menu:hover { background: rgba(255,255,255,0.24); }

  .card-main { display: flex; align-items: center; justify-content: center; text-align: center; min-height: 0; overflow: hidden; padding: 6px 4px; }
  .card-main-inner { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; max-width: 100%; max-height: 100%; min-height: 0; }
  .question { font-size: clamp(18px, 2.5vw, 31px); line-height: 1.22; font-weight: 700; color: #111827; max-width: 100%; max-height: calc(100% - 30px); overflow: hidden; text-wrap: balance; transition: transform .25s var(--ease-out); }
  .answer { font-size: clamp(16px, 2.15vw, 27px); line-height: 1.3; font-weight: 600; color: #f8fafc; max-width: 100%; max-height: 100%; overflow: hidden; text-wrap: balance; }
  .see-answer { border: none; background: rgba(37, 99, 235, 0.1); color: #1d4ed8; font-size: 12.5px; font-weight: 600; border-radius: 999px; cursor: pointer; padding: 5px 14px; transition: background .16s ease, transform .15s ease; }
  .see-answer:hover { background: rgba(37, 99, 235, 0.18); transform: translateY(-1px); }
  .card-back .see-answer { background: rgba(147, 197, 253, 0.14); color: #bfdbfe; }
  .card-back .see-answer:hover { background: rgba(147, 197, 253, 0.24); }

  /* Smooth Explain Accordion */
  .explain-wrap { display: grid; grid-template-rows: 0fr; opacity: 0; transform: translateY(4px); transition: grid-template-rows .28s var(--ease-out), opacity .24s ease, transform .28s var(--ease-out); max-width: 92%; }
  .explain-wrap.show { grid-template-rows: 1fr; opacity: 1; transform: translateY(0); }
  .explain-inner { overflow: hidden; }
  .explanation { font-size: 12.5px; line-height: 1.42; color: #e2e8f0; background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.16); border-radius: 12px; padding: 7px 12px; margin-top: 2px; }

  .card-footer { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 26px; flex: 0 0 auto; }
  .flip-cue { font-size: 11px; color: rgba(30, 41, 59, 0.55); font-weight: 500; }
  .card-back .flip-cue { color: rgba(226, 232, 240, 0.58); }
  .explain { border: 1px solid rgba(255,255,255,0.3); background: rgba(255,255,255,0.12); color: #f8fafc; font-size: 12px; font-weight: 600; padding: 4px 12px; border-radius: 999px; cursor: pointer; display: inline-flex; align-items: center; gap: 5px; transition: background .16s ease, transform .15s ease; }
  .explain:hover { background: rgba(255,255,255,0.22); transform: translateY(-1px); }
  .explain[hidden] { display: none; }

  .feedback-overlay { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; z-index: 8; pointer-events: none; }
  .feedback-overlay[hidden] { display: none; }
  .feedback-overlay .pill { padding: 11px 22px; border-radius: 999px; font-size: 16px; font-weight: 700; color: #fff; box-shadow: 0 14px 34px rgba(0,0,0,0.42); animation: pill-pop .42s var(--ease-out); }
  @keyframes pill-pop { 0% { opacity: 0; transform: scale(0.76) translateY(8px); } 55% { opacity: 1; transform: scale(1.06) translateY(-2px); } 100% { opacity: 1; transform: scale(1) translateY(0); } }
  .feedback-overlay .pill.know { background: linear-gradient(135deg, #2563eb, #1d4ed8); }
  .feedback-overlay .pill.dont { background: linear-gradient(135deg, #f97316, #ea580c); }

  .actions { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; z-index: 3; }
  .action { height: 36px; padding: 0 18px; border-radius: 999px; border: 1px solid #34363c; background: #23242a; color: #e8e9ee; font-size: 13px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 7px; transition: background .16s ease, transform .16s var(--ease-out), border-color .16s ease; }
  .action.know { background: #2563eb; border-color: #2563eb; color: #fff; box-shadow: 0 6px 18px rgba(37,99,235,0.28); }
  .action:hover { background: #303238; transform: translateY(-1px); }
  .action:active { transform: translateY(0) scale(0.97); }
  .action.know:hover { background: #1d4ed8; }
  .empty { color: #9ea2ad; font-size: 14px; padding: 48px 0; }

  .bottombar { position: absolute; left: 20px; bottom: 14px; display: flex; align-items: center; gap: 8px; z-index: 4; }
  .bottombar button { display: inline-flex; align-items: center; gap: 7px; height: 32px; padding: 0 12px; border-radius: 10px; border: 1px solid #383a40; background: #25262a; color: #e8e9ee; font-size: 12px; font-weight: 500; cursor: pointer; font-family: inherit; transition: background .15s ease, border-color .15s ease; }
  .bottombar button.active { border-color: #8c86c9; background: #2e2c40; color: #f4f3ff; }
  .bottombar svg { width: 14px; height: 14px; }
  .fb-note { margin-left: 4px; font-size: 11.5px; color: #9ea2ad; opacity: 0; transition: opacity .25s ease; }
  .fb-note.show { opacity: 1; }
  .sources-pop { position: absolute; left: 22px; top: 54px; min-width: 230px; max-width: 360px; max-height: 240px; overflow: auto; padding: 10px 12px; border-radius: 12px; border: 1px solid #3a3c42; background: #26272b; box-shadow: 0 18px 44px rgba(0,0,0,.42); z-index: 12; display: none; }
  .sources-pop.open { display: block; }
  .sources-pop p { margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #9ea2ad; }
  .sources-pop ul { margin: 0; padding-left: 16px; font-size: 12px; line-height: 1.5; color: #e8e9ee; }
  .menu-pop { position: absolute; right: 24px; top: 70px; min-width: 180px; padding: 6px; border-radius: 12px; border: 1px solid #3a3c42; background: #26272b; box-shadow: 0 18px 44px rgba(0,0,0,.42); z-index: 12; display: none; }
  .menu-pop.open { display: block; }
  .menu-pop button { width: 100%; text-align: left; padding: 8px 10px; border: none; background: transparent; color: #e8e9ee; font-size: 12.5px; border-radius: 8px; cursor: pointer; font-family: inherit; }
  .menu-pop button:hover { background: #32343a; }
  .btn-close { display: none; }

  @media (max-height: 600px) {
    :root {
      --card-h: clamp(190px, calc(100vh - 204px), 340px);
    }
    .topbar { height: 48px; padding: 0 16px; }
    .stage { padding: 8px 16px 42px; gap: 8px; }
    .hint { font-size: 11px; }
    .filter { height: 28px; font-size: 12px; padding: 0 11px; }
    .action { height: 32px; font-size: 12px; padding: 0 15px; }
    .card-body { padding: 14px 20px; }
    .bottombar { left: 12px; bottom: 8px; }
    .bottombar button { height: 28px; font-size: 11px; padding: 0 10px; }
  }
  @media (max-width: 640px) {
    :root {
      --card-w: min(94vw, calc(var(--card-h) * 2.20183));
    }
    .stage { padding: 10px 10px 44px; gap: 10px; }
    .arrow { width: 34px; height: 34px; font-size: 16px; }
    .deck { gap: 8px; }
    .filters { gap: 6px; }
    .filter { height: 28px; font-size: 11.5px; padding: 0 10px; }
    .actions { gap: 8px; }
    .action { height: 34px; font-size: 12px; padding: 0 14px; }
    .bottombar { left: 10px; bottom: 8px; }
    .bottombar button { padding: 0 9px; font-size: 11px; }
  }
  @media (prefers-reduced-motion: reduce) {
    .card, .deck-ghost, .explain-wrap, .arrow, .filter, .action { transition: none !important; animation: none !important; }
  }
</style>
</head>
<body>
<div class="app">
  <header class="topbar">
    <div class="title-wrap">
      <h1 id="deck-title">__TITLE__</h1>
      <button type="button" class="chip" id="source-chip" title="Show sources">__CHIP__</button>
    </div>
    <div class="top-actions">
      <button type="button" class="icon-btn" id="btn-copy" title="Copy deck" aria-label="Copy deck">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15V6a2 2 0 0 1 2-2h9"></path></svg>
      </button>
      <button type="button" class="icon-btn" id="btn-print" title="Print deck" aria-label="Print deck">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9V4h12v5"></path><rect x="6" y="14" width="12" height="6" rx="1"></rect><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"></path></svg>
      </button>
      <button type="button" class="icon-btn" id="btn-fullscreen" title="Full screen" aria-label="Full screen">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 0-2-2v-3M16 21h3a2 2 0 0 1 2-2v-3"></path></svg>
      </button>
      <button type="button" class="icon-btn btn-close" id="btn-close" title="Close flashcards" aria-label="Close flashcards">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"></path></svg>
      </button>
    </div>
  </header>
  <div class="sources-pop" id="sources-pop" role="dialog" aria-label="Sources"><p>Sources</p><ul id="sources-list"></ul></div>
  <div class="menu-pop" id="menu-pop" role="menu">
    <button type="button" data-act="copy-card">Copy this card</button>
    <button type="button" data-act="copy-deck">Copy whole deck</button>
    <button type="button" data-act="reset">Reset progress</button>
  </div>
  <main class="stage" id="stage">
    <div class="hint">Press 'Space' to flip, '←' / '→' to navigate</div>
    <div class="filters" id="filters" role="tablist"></div>
    <div class="deck" id="deck">
      <button type="button" class="arrow" id="btn-prev" aria-label="Previous card">&#8592;</button>
      <div class="card-wrap" id="card-wrap">
        <div class="deck-ghost g2" aria-hidden="true"></div>
        <div class="deck-ghost g1" aria-hidden="true"></div>
        <div class="card" id="card" data-design="0">
          <div class="card-face card-front">
            <div class="card-art" id="card-art"></div>
            <div class="card-tint"></div>
            <div class="card-sheen"></div>
            <div class="card-body">
              <div class="card-top">
                <span class="counter" id="counter">1/1</span>
                <div class="top-right">
                  <span class="topic" id="topic"></span>
                  <button type="button" class="card-menu" id="card-menu" aria-label="Card menu" aria-haspopup="true">&#8942;</button>
                </div>
              </div>
              <div class="card-main">
                <div class="card-main-inner">
                  <div class="question" id="question"></div>
                  <button type="button" class="see-answer" id="see-answer">See answer</button>
                </div>
              </div>
              <div class="card-footer">
                <span class="flip-cue">Question · Click or press Space</span>
              </div>
            </div>
          </div>
          <div class="card-face card-back">
            <div class="card-art" id="card-art-back"></div>
            <div class="card-tint"></div>
            <div class="card-body">
              <div class="card-top">
                <span class="counter" id="counter-back">1/1</span>
                <div class="top-right">
                  <span class="topic" id="topic-back"></span>
                  <button type="button" class="card-menu" id="card-menu-back" aria-label="Card menu" aria-haspopup="true">&#8942;</button>
                </div>
              </div>
              <div class="card-main">
                <div class="card-main-inner">
                  <div class="answer" id="answer"></div>
                  <div class="explain-wrap" id="explain-wrap">
                    <div class="explain-inner">
                      <div class="explanation" id="explanation"></div>
                    </div>
                  </div>
                </div>
              </div>
              <div class="card-footer">
                <button type="button" class="explain" id="btn-explain">Explain</button>
                <button type="button" class="see-answer" id="see-question">See question</button>
              </div>
            </div>
          </div>
        </div>
        <div class="feedback-overlay" id="feedback-overlay" hidden>
          <span class="pill" id="feedback-pill"></span>
        </div>
      </div>
      <button type="button" class="arrow" id="btn-next" aria-label="Next card">&#8594;</button>
    </div>
    <div class="empty" id="empty" hidden>No cards in this set.</div>
    <div class="actions">
      <button type="button" class="action" id="btn-dontknow">&#10005; Don't know</button>
      <button type="button" class="action" id="btn-unsure">Not sure</button>
      <button type="button" class="action know" id="btn-know">&#10003; Know</button>
    </div>
  </main>
  <div class="bottombar">
    <button type="button" id="fb-good"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v10H4a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1h3Z"></path><path d="M7 11l4-7a2.2 2.2 0 0 1 3 2.4L13 10h5.4a2 2 0 0 1 2 2.4l-1.2 6a2 2 0 0 1-2 1.6H7"></path></svg>Good content</button>
    <button type="button" id="fb-bad"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17 14V4h3a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-3Z"></path><path d="M17 13l-4 7a2.2 2.2 0 0 1-3-2.4L11 14H5.6a2 2 0 0 1-2-2.4l1.2-6a2 2 0 0 1 2-1.6H17"></path></svg>Bad content</button>
    <span class="fb-note" id="fb-note" role="status"></span>
  </div>
</div>
<script id="flashcards-data" type="application/json">__DATA__</script>
<script>
(function () {
  "use strict";
  var DATA = JSON.parse(document.getElementById("flashcards-data").textContent);
  var cards = Array.isArray(DATA.cards) ? DATA.cards : [];
  var art = Array.isArray(DATA.art) ? DATA.art : [];
  var statusKey = "dynamism-flashcards-v1:" + (DATA.fileStem || "deck") + ":" + cards.length;
  var status = [];
  try {
    var stored = window.localStorage.getItem(statusKey);
    if (stored) {
      var parsed = JSON.parse(stored);
      if (Array.isArray(parsed) && parsed.length === cards.length) status = parsed;
    }
  } catch (e) {}
  if (!status.length) {
    for (var i = 0; i < cards.length; i++) status.push("unseen");
  }
  var filter = "today";
  var index = 0;
  var flipped = false;
  var isTransitioning = false;
  var flipTimer = 0;

  var cardWrap = document.getElementById("card-wrap");
  var cardEl = document.getElementById("card");
  var cardArt = document.getElementById("card-art");
  var cardArtBack = document.getElementById("card-art-back");
  var counterEl = document.getElementById("counter");
  var counterBackEl = document.getElementById("counter-back");
  var topicEl = document.getElementById("topic");
  var topicBackEl = document.getElementById("topic-back");
  var questionEl = document.getElementById("question");
  var answerEl = document.getElementById("answer");
  var explanationEl = document.getElementById("explanation");
  var explainWrap = document.getElementById("explain-wrap");
  var seeAnswerBtn = document.getElementById("see-answer");
  var seeQuestionBtn = document.getElementById("see-question");
  var explainBtn = document.getElementById("btn-explain");
  var emptyEl = document.getElementById("empty");
  var feedbackOverlay = document.getElementById("feedback-overlay");
  var feedbackPill = document.getElementById("feedback-pill");
  var prevBtn = document.getElementById("btn-prev");
  var nextBtn = document.getElementById("btn-next");
  var filtersEl = document.getElementById("filters");
  var sourcesPop = document.getElementById("sources-pop");
  var menuPop = document.getElementById("menu-pop");
  var fbNote = document.getElementById("fb-note");

  function saveStatus() {
    try { window.localStorage.setItem(statusKey, JSON.stringify(status)); } catch (e) {}
  }
  function counts() {
    var today = 0, dont = 0, know = 0;
    for (var i = 0; i < status.length; i++) {
      if (status[i] === "dontknow") dont++;
      else if (status[i] === "know") know++;
      else today++;
    }
    return { today: today, dont: dont, know: know, all: status.length };
  }
  function filtered() {
    return cards.map(function (card, i) { return { card: card, i: i }; }).filter(function (entry) {
      if (filter === "today") return status[entry.i] === "unseen" || status[entry.i] === "unsure";
      if (filter === "dontknow") return status[entry.i] === "dontknow";
      if (filter === "know") return status[entry.i] === "know";
      return true;
    });
  }
  function currentEntry() {
    var list = filtered();
    if (!list.length) return null;
    if (index >= list.length) index = list.length - 1;
    if (index < 0) index = 0;
    return list[index];
  }

  function fitText(el, maxPx, minPx) {
    if (!el || !el.parentElement) return;
    var containerH = el.parentElement.parentElement ? el.parentElement.parentElement.clientHeight : 0;
    el.style.fontSize = maxPx + "px";
    var guard = 0;
    while (guard < 80) {
      var cur = parseFloat(el.style.fontSize);
      if (cur <= minPx) break;
      var overSelf = el.scrollHeight > el.clientHeight + 2;
      var overBox = containerH > 20 && el.parentElement.scrollHeight > containerH - 2;
      if (!overSelf && !overBox) break;
      el.style.fontSize = (cur - 1) + "px";
      guard++;
    }
  }

  function fitBothFaces() {
    window.requestAnimationFrame(function () {
      fitText(questionEl, 30, 14);
      fitText(answerEl, 26, 13);
    });
  }

  function renderFilters() {
    var c = counts();
    var defs = [
      { key: "today", label: "Today's set", count: c.today },
      { key: "dontknow", label: "Don't know", count: c.dont },
      { key: "know", label: "Know", count: c.know },
      { key: "all", label: "All", count: c.all },
    ];
    filtersEl.innerHTML = "";
    for (var d = 0; d < defs.length; d++) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "filter" + (filter === defs[d].key ? " active" : "");
      btn.setAttribute("data-filter", defs[d].key);
      btn.innerHTML = defs[d].label + ' <span class="count">(' + defs[d].count + ")</span>";
      btn.addEventListener("click", (function (key) {
        return function () {
          if (filter === key || isTransitioning) return;
          filter = key;
          index = 0;
          dealCard("deal-up");
        };
      })(defs[d].key));
      filtersEl.appendChild(btn);
    }
  }

  function syncCardVisualState(entry, listLen) {
    var card = entry.card;
    cardEl.dataset.design = String(card.design || 0);
    var bgUrl = art[card.design] ? "url(" + art[card.design] + ")" : "";
    cardArt.style.backgroundImage = bgUrl;
    cardArtBack.style.backgroundImage = bgUrl;
    var counterText = (index + 1) + "/" + listLen;
    counterEl.textContent = counterText;
    counterBackEl.textContent = counterText;
    var topicText = card.topic || "";
    topicEl.textContent = topicText;
    topicBackEl.textContent = topicText;
    topicEl.style.display = topicText ? "" : "none";
    topicBackEl.style.display = topicText ? "" : "none";
    questionEl.textContent = card.question || "";
    answerEl.textContent = card.answer || "";
    var expText = card.explanation || "";
    explanationEl.textContent = expText;
    explainWrap.classList.remove("show");
    explainBtn.textContent = "Explain";
    explainBtn.hidden = !expText;
    prevBtn.disabled = index <= 0;
    nextBtn.disabled = index >= listLen - 1;
    cardWrap.classList.toggle("single-left", listLen <= 1);
    cardWrap.classList.toggle("two-left", listLen === 2);
    fitBothFaces();
  }

  function clearFlipState() {
    window.clearTimeout(flipTimer);
    flipped = false;
    cardWrap.classList.remove("is-3d");
    cardEl.classList.remove("is-3d", "flipped", "resting-back");
  }

  function render() {
    renderFilters();
    var list = filtered();
    if (index >= list.length) index = list.length > 0 ? list.length - 1 : 0;
    if (index < 0) index = 0;
    var entry = list.length ? list[index] : null;
    if (!entry) {
      cardWrap.hidden = true;
      emptyEl.hidden = false;
      prevBtn.disabled = true;
      nextBtn.disabled = true;
      return;
    }
    cardWrap.hidden = false;
    emptyEl.hidden = true;
    cardEl.classList.add("no-anim");
    clearFlipState();
    syncCardVisualState(entry, list.length);
    void cardEl.offsetWidth;
    cardEl.classList.remove("no-anim");
  }

  function dealCard(enterClass) {
    renderFilters();
    var list = filtered();
    if (index >= list.length) index = list.length > 0 ? list.length - 1 : 0;
    if (index < 0) index = 0;
    var entry = list.length ? list[index] : null;
    if (!entry) {
      cardWrap.hidden = true;
      emptyEl.hidden = false;
      prevBtn.disabled = true;
      nextBtn.disabled = true;
      isTransitioning = false;
      return;
    }
    cardWrap.hidden = false;
    emptyEl.hidden = true;
    cardEl.classList.add("no-anim");
    cardEl.classList.remove("leave-left", "leave-right", "swipe-know", "swipe-dont", "swipe-unsure", "animating");
    clearFlipState();
    syncCardVisualState(entry, list.length);
    cardEl.classList.add(enterClass);
    void cardEl.offsetWidth;
    cardEl.classList.remove("no-anim");
    window.requestAnimationFrame(function () {
      cardEl.classList.remove(enterClass);
      cardWrap.classList.remove("advancing");
      window.setTimeout(function () { isTransitioning = false; }, 320);
    });
  }

  function flip() {
    if (isTransitioning || cardWrap.hidden) return;
    window.clearTimeout(flipTimer);
    if (!flipped) {
      flipped = true;
      cardEl.classList.add("no-anim");
      cardEl.classList.remove("resting-back", "flipped");
      cardWrap.classList.add("is-3d");
      cardEl.classList.add("is-3d");
      void cardEl.offsetWidth;
      cardEl.classList.remove("no-anim");
      cardEl.classList.add("flipped");
      fitBothFaces();
      flipTimer = window.setTimeout(function () {
        if (!flipped) return;
        cardEl.classList.add("no-anim", "resting-back");
        cardWrap.classList.remove("is-3d");
        cardEl.classList.remove("is-3d", "flipped");
        void cardEl.offsetWidth;
        cardEl.classList.remove("no-anim");
        fitBothFaces();
      }, 570);
    } else {
      flipped = false;
      cardEl.classList.add("no-anim");
      cardEl.classList.remove("resting-back");
      cardWrap.classList.add("is-3d");
      cardEl.classList.add("is-3d", "flipped");
      void cardEl.offsetWidth;
      cardEl.classList.remove("no-anim");
      cardEl.classList.remove("flipped");
      fitBothFaces();
      flipTimer = window.setTimeout(function () {
        if (flipped) return;
        cardWrap.classList.remove("is-3d");
        cardEl.classList.remove("is-3d");
        fitBothFaces();
      }, 570);
    }
  }

  function move(delta) {
    if (isTransitioning) return;
    var list = filtered();
    if (!list.length) return;
    var next = index + delta;
    if (next < 0 || next >= list.length) return;
    isTransitioning = true;
    cardEl.classList.add("animating");
    cardWrap.classList.add("advancing");
    cardEl.classList.add(delta > 0 ? "leave-left" : "leave-right");
    window.setTimeout(function () {
      index = next;
      dealCard(delta > 0 ? "enter-right" : "enter-left");
    }, 200);
  }

  function transitionAfterMark(feedbackText, kind, swipeClass) {
    if (isTransitioning) return;
    isTransitioning = true;
    cardEl.classList.add("animating", swipeClass);
    cardWrap.classList.add("advancing");
    if (feedbackText) {
      feedbackPill.textContent = feedbackText;
      feedbackPill.className = "pill " + kind;
      feedbackOverlay.hidden = false;
    }
    window.setTimeout(function () {
      feedbackOverlay.hidden = true;
      dealCard("deal-up");
    }, 420);
  }

  function mark(statusValue, feedbackText, kind, swipeClass) {
    if (isTransitioning) return;
    var entry = currentEntry();
    if (!entry) return;
    status[entry.i] = statusValue;
    saveStatus();
    transitionAfterMark(feedbackText, kind, swipeClass);
  }

  seeAnswerBtn.addEventListener("click", function (ev) { ev.stopPropagation(); if (!flipped) flip(); });
  seeQuestionBtn.addEventListener("click", function (ev) { ev.stopPropagation(); if (flipped) flip(); });
  cardEl.addEventListener("click", function (ev) {
    if (ev.target && ev.target.closest && ev.target.closest("button")) return;
    flip();
  });
  prevBtn.addEventListener("click", function () { move(-1); });
  nextBtn.addEventListener("click", function () { move(1); });
  document.getElementById("btn-dontknow").addEventListener("click", function () {
    mark("dontknow", "Still learning", "dont", "swipe-dont");
  });
  document.getElementById("btn-unsure").addEventListener("click", function () {
    if (isTransitioning) return;
    var list = filtered();
    var entry = currentEntry();
    if (!entry) return;
    status[entry.i] = "unsure";
    saveStatus();
    index = list.length > 1 ? Math.min(index + 1, list.length - 1) : 0;
    transitionAfterMark("", "", "swipe-unsure");
  });
  document.getElementById("btn-know").addEventListener("click", function () {
    mark("know", "I know this", "know", "swipe-know");
  });
  explainBtn.addEventListener("click", function (ev) {
    ev.stopPropagation();
    if (explainWrap.classList.contains("show")) {
      explainWrap.classList.remove("show");
      explainBtn.textContent = "Explain";
    } else {
      explainWrap.classList.add("show");
      explainBtn.textContent = "Hide";
    }
    window.setTimeout(fitBothFaces, 180);
  });

  document.getElementById("btn-copy").addEventListener("click", function () {
    var lines = [];
    for (var i = 0; i < cards.length; i++) {
      lines.push("Q: " + cards[i].question);
      lines.push("A: " + cards[i].answer);
      if (cards[i].explanation) lines.push("Why: " + cards[i].explanation);
      lines.push("");
    }
    var text = lines.join("\n");
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); showNote("Deck copied."); } catch (e) { showNote("Could not copy deck."); }
      ta.remove();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showNote("Deck copied."); }, fallback);
    } else { fallback(); }
  });
  document.getElementById("btn-print").addEventListener("click", function () { window.print(); });
  document.getElementById("btn-fullscreen").addEventListener("click", function () {
    if (document.fullscreenElement) { document.exitFullscreen(); }
    else if (document.documentElement.requestFullscreen) { document.documentElement.requestFullscreen(); }
  });
  if (window.__EMBED_CLOSE__ === true && window.parent && window.parent !== window) {
    var closeBtn = document.getElementById("btn-close");
    closeBtn.style.display = "inline-flex";
    closeBtn.addEventListener("click", function () { window.parent.postMessage({ type: "dynamism-flashcards-close" }, "*"); });
  }

  var menuBtns = [document.getElementById("card-menu"), document.getElementById("card-menu-back")];
  for (var m = 0; m < menuBtns.length; m++) {
    if (menuBtns[m]) {
      menuBtns[m].addEventListener("click", function (ev) {
        ev.stopPropagation();
        menuPop.classList.toggle("open");
      });
    }
  }
  menuPop.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("button") : null;
    if (!btn) return;
    var act = btn.getAttribute("data-act");
    if (act === "copy-card") {
      var entry = currentEntry();
      if (entry) {
        var text = "Q: " + entry.card.question + "\nA: " + entry.card.answer;
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text);
        showNote("Card copied.");
      }
    } else if (act === "copy-deck") {
      document.getElementById("btn-copy").click();
    } else if (act === "reset") {
      for (var i = 0; i < status.length; i++) status[i] = "unseen";
      saveStatus();
      index = 0;
      flipped = false;
      render();
      showNote("Progress reset.");
    }
    menuPop.classList.remove("open");
  });
  document.addEventListener("click", function (ev) {
    var clickedMenu = menuBtns.some(function (b) { return b === ev.target; });
    if (!menuPop.contains(ev.target) && !clickedMenu) menuPop.classList.remove("open");
    if (sourcesPop.classList.contains("open") && !sourcesPop.contains(ev.target)) sourcesPop.classList.remove("open");
  });

  var sources = Array.isArray(DATA.sources) ? DATA.sources : [];
  var sourceChip = document.getElementById("source-chip");
  if (!sources.length) {
    sourceChip.style.display = "none";
  } else {
    var listEl = document.getElementById("sources-list");
    sources.forEach(function (label) {
      var li = document.createElement("li");
      li.textContent = label;
      listEl.appendChild(li);
    });
    sourceChip.addEventListener("click", function (ev) {
      ev.stopPropagation();
      sourcesPop.classList.toggle("open");
    });
  }

  function showNote(message) {
    fbNote.textContent = message;
    fbNote.classList.add("show");
    window.clearTimeout(showNote._t);
    showNote._t = window.setTimeout(function () { fbNote.classList.remove("show"); }, 2200);
  }

  var fbGood = document.getElementById("fb-good");
  var fbBad = document.getElementById("fb-bad");
  fbGood.addEventListener("click", function () {
    fbGood.classList.add("active"); fbBad.classList.remove("active"); showNote("Thanks - marked as good content.");
  });
  fbBad.addEventListener("click", function () {
    fbBad.classList.add("active"); fbGood.classList.remove("active"); showNote("Thanks - feedback noted.");
  });

  window.addEventListener("resize", fitBothFaces);
  document.addEventListener("keydown", function (ev) {
    var tag = ev.target && ev.target.tagName ? ev.target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "textarea") return;
    if (ev.code === "Space") { ev.preventDefault(); flip(); }
    else if (ev.key === "ArrowLeft") { ev.preventDefault(); move(-1); }
    else if (ev.key === "ArrowRight") { ev.preventDefault(); move(1); }
  });

  render();
})();
</script>
</body>
</html>
"""


def _source_chip(sources: list[str]) -> str:
    count = len(sources)
    if count == 0:
        return "View source"
    return f"View {count} source{'s' if count != 1 else ''}"


def render_flashcards_html(content: dict[str, Any], *, options: dict[str, Any] | None = None) -> str:
    data = extract_flashcards(content)
    title = html.escape(data["title"])
    payload = (
        json.dumps(data, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    chip = html.escape(_source_chip(data["sources"]))
    return (
        _HTML_TEMPLATE.replace("__TITLE__", title)
        .replace("__CHIP__", chip)
        .replace("__DATA__", payload)
    )


def validate_flashcards_html(data: bytes, content: dict[str, Any]) -> Any:
    from .renderers import ValidationResult

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ValidationResult(valid=False, method="html parse; utf-8 decode", details={"missing": ["utf-8"]})
    missing: list[str] = []
    if not text.lstrip().lower().startswith("<!doctype html"):
        missing.append("doctype")
    for marker in ('id="flashcards-data"', 'id="deck"', 'id="card"'):
        if marker not in text:
            missing.append(marker)
    title = html.escape(_display_title(content))
    if title and title not in text:
        missing.append("title")
    match = re.search(r'<script id="flashcards-data" type="application/json">(.*?)</script>', text, re.S)
    cards = 0
    if not match:
        missing.append("data")
    else:
        try:
            parsed = json.loads(match.group(1))
            cards_list = parsed.get("cards") if isinstance(parsed, dict) else None
            if isinstance(cards_list, list):
                cards = len(cards_list)
            else:
                missing.append("cards")
        except ValueError:
            missing.append("json")
    if cards < 1:
        missing.append("cards")
    if re.search(r"<script[^>]+src=", text, re.I):
        missing.append("external-script")
    if re.search(r'<link[^>]+href=["\']https?://', text, re.I):
        missing.append("external-link")
    return ValidationResult(
        valid=not missing,
        method="html parse; embedded flashcards data, deck and self-contained script check",
        details={"cards": cards, "missing": missing},
    )
