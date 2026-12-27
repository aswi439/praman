"""Mind map extraction and standalone interactive HTML renderer.

The validated deliverable content carries a single diagram block whose nodes and
edges describe a concept tree. This module turns that graph (or ordinary section
content when a diagram is missing) into a clean root -> branches -> children
tree and renders a self-contained, offline HTML page with smooth pan, zoom,
expand and collapse motion.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

MAX_NODES = 130
MAX_CHILDREN = 9
MAX_DEPTH = 4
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


def _raw_title(content: dict[str, Any]) -> str:
    return _clean(content.get("title"), 140) or "Mind Map"


def _root_title(content: dict[str, Any]) -> str:
    raw = _raw_title(content)
    stripped = re.sub(r"\s+mind\s*map\s*$", "", raw, flags=re.I).strip()
    return stripped or raw


def _display_title(content: dict[str, Any]) -> str:
    raw = _raw_title(content)
    if re.search(r"mind\s*map", raw, re.I):
        return raw
    return f"{raw} Mind Map"


def _title_base(content: dict[str, Any], tree: dict[str, Any] | None = None) -> str:
    """Use the content title unless the model returned a generic placeholder."""
    raw = _raw_title(content)
    if raw.casefold() in {"mind map", "mindmap", "mind maps", "untitled", "new transformation", "root"}:
        root_label = _clean((tree or {}).get("label"), 140)
        return root_label or raw
    return re.sub(r"\s+mind\s*map\s*$", "", raw, flags=re.I).strip() or raw


def _generated_title(content: dict[str, Any], tree: dict[str, Any] | None = None) -> str:
    base = _title_base(content, tree)
    if re.search(r"mind\s*map", base, re.I):
        return base
    return f"{base} Mind Map"


def _fallback_children(block: dict[str, Any], section_title: str) -> list[str]:
    kind = str(block.get("type") or "")
    out: list[str] = []
    if kind in {"list", "checklist", "steps"}:
        for item in block.get("items") or []:
            if isinstance(item, dict):
                text = item.get("text") or item.get("value") or ""
            else:
                text = item
            cleaned = _clean(text, 96)
            if cleaned:
                out.append(cleaned)
    elif kind in {"key_values", "metrics"}:
        for item in block.get("items") or []:
            if not isinstance(item, dict):
                continue
            left = item.get("key") or item.get("label") or ""
            right = item.get("value") if "value" in item else ""
            unit = item.get("unit") or ""
            text = f"{left}: {right} {unit}".strip() if left else ""
            cleaned = _clean(text, 96)
            if cleaned:
                out.append(cleaned)
    elif kind == "timeline":
        for event in block.get("events") or []:
            if isinstance(event, dict):
                text = " ".join(part for part in (str(event.get("when") or ""), str(event.get("label") or "")) if part)
                cleaned = _clean(text, 96)
                if cleaned:
                    out.append(cleaned)
    elif kind == "diagram":
        for node in block.get("nodes") or []:
            if isinstance(node, dict):
                cleaned = _clean(node.get("label"), 96)
                if cleaned:
                    out.append(cleaned)
    elif kind in {"paragraph", "quote"}:
        text = str(block.get("text") or "")
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if sentences:
            for sentence in sentences[:3]:
                cleaned = _clean(sentence, 96)
                if cleaned:
                    out.append(cleaned)
        elif block.get("title"):
            cleaned = _clean(block.get("title"), 96)
            if cleaned:
                out.append(cleaned)
    else:
        for line in str(block.get("text") or "").splitlines():
            cleaned = _clean(line, 96)
            if cleaned:
                out.append(cleaned)
    return out[:MAX_CHILDREN]


def _fallback_tree(content: dict[str, Any]) -> dict[str, Any]:
    root = {"id": "n0", "label": _root_title(content), "detail": _clean(content.get("subtitle"), 180), "group": "root", "children": []}
    branches = 0
    for section in content.get("sections") or []:
        if not isinstance(section, dict):
            continue
        section_id = str(section.get("id") or "").strip().lower()
        if section_id in FALLBACK_SECTIONS:
            continue
        branch_label = _clean(section.get("title") or section_id, 66)
        if not branch_label:
            continue
        kids: list[dict[str, Any]] = []
        seen: set[str] = set()
        for block in section.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            for text in _fallback_children(block, branch_label):
                key = text.casefold()
                if key in seen:
                    continue
                seen.add(key)
                kids.append({"label": text, "detail": "", "group": "leaf", "children": []})
                if len(kids) >= MAX_CHILDREN:
                    break
            if len(kids) >= MAX_CHILDREN:
                break
        if kids:
            branches += 1
            root["children"].append(
                {"label": branch_label, "detail": "", "group": "branch", "children": kids[:MAX_CHILDREN]}
            )
        if branches >= 10:
            break
    return root


def _diagram_tree(content: dict[str, Any]) -> dict[str, Any] | None:
    nodes: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    edges: list[tuple[str, str]] = []
    for section in content.get("sections") or []:
        if not isinstance(section, dict):
            continue
        for block in section.get("blocks") or []:
            if not isinstance(block, dict) or str(block.get("type") or "") != "diagram":
                continue
            for index, node in enumerate(block.get("nodes") or []):
                if not isinstance(node, dict):
                    continue
                label = _clean(node.get("label") or node.get("id"), 72)
                if not label:
                    continue
                node_id = str(node.get("id") or f"n{len(order) + 1}_{index}").strip()[:60]
                if node_id in nodes:
                    continue
                detail = _clean(node.get("detail"), 220)
                nodes[node_id] = {
                    "id": node_id,
                    "label": label,
                    "detail": "" if detail.casefold() == label.casefold() else detail,
                    "group": _clean(node.get("group"), 24).lower(),
                    "children": [],
                }
                order.append(node_id)
            for edge in block.get("edges") or []:
                if not isinstance(edge, dict):
                    continue
                source = str(edge.get("from") or "").strip()[:60]
                target = str(edge.get("to") or "").strip()[:60]
                if source and target and source != target:
                    edges.append((source, target))
    if len(nodes) < 2:
        return None

    edges = [(a, b) for a, b in edges if a in nodes and b in nodes]
    targets = {b for _, b in edges}
    roots = [node_id for node_id in order if node_id not in targets]
    root_id = ""
    if len(roots) == 1:
        root_id = roots[0]
    else:
        explicit = [node_id for node_id in roots if nodes[node_id]["group"] in {"root", "central", "core", "topic"}]
        if len(explicit) == 1:
            root_id = explicit[0]
        else:
            synthetic_id = "__root__"
            while synthetic_id in nodes:
                synthetic_id += "_"
            synthetic = {
                "id": synthetic_id,
                "label": _root_title(content),
                "detail": "",
                "group": "root",
                "children": [],
            }
            nodes[synthetic_id] = synthetic
            order.insert(0, synthetic_id)
            for candidate in roots or order[1:2]:
                if candidate != synthetic_id:
                    edges.append((synthetic_id, candidate))
            root_id = synthetic_id

    root = nodes[root_id]
    if len(nodes) > 2 and root_id != "__root__":
        # A single root node keeps its label; this only fills obviously generic labels.
        if root["label"].casefold() in {"mind map", "root", "central topic", "central idea", "topic"}:
            root["label"] = _root_title(content)

    children_map: dict[str, list[str]] = {node_id: [] for node_id in nodes}
    parent_map: dict[str, str] = {}
    for source, target in edges:
        if target in parent_map or source == target:
            continue
        parent_map[target] = source
        children_map[source].append(target)

    # Walk from the root, drop cycles and enforce depth/branch/node bounds.
    visited: set[str] = set()
    counter = 1

    def build(node_id: str, depth: int) -> dict[str, Any] | None:
        nonlocal counter
        if node_id in visited or counter > MAX_NODES:
            return None
        visited.add(node_id)
        counter += 1
        raw = nodes[node_id]
        result = {
            "label": raw["label"],
            "detail": raw["detail"],
            "group": raw["group"] or ("root" if depth == 0 else "branch" if depth == 1 else "leaf"),
            "children": [],
        }
        if depth < MAX_DEPTH - 1:
            for child_id in children_map.get(node_id, [])[:MAX_CHILDREN]:
                child = build(child_id, depth + 1)
                if child is not None:
                    result["children"].append(child)
        result["_id"] = node_id
        return result

    tree = build(root_id, 0)
    if tree is None:
        return None
    # Attach any leftover nodes (disconnected islands) under the root.
    for node_id in order:
        if node_id not in visited and len(tree["children"]) < MAX_CHILDREN:
            orphan = build(node_id, 1)
            if orphan is not None:
                orphan["group"] = "branch"
                tree["children"].append(orphan)
    tree.pop("_id", None)
    return tree


def _number_ids(node: dict[str, Any], counter: list[int]) -> None:
    node["id"] = f"n{counter[0]}"
    counter[0] += 1
    for child in node.get("children") or []:
        _number_ids(child, counter)


def _count_nodes(node: dict[str, Any]) -> int:
    return 1 + sum(_count_nodes(child) for child in node.get("children") or [])


def extract_mindmap(content: dict[str, Any]) -> dict[str, Any]:
    """Return the display data for a validated mind map deliverable."""
    fallback = _fallback_tree(content)
    tree = _diagram_tree(content)
    if tree is None or len(tree.get("children") or []) < 2:
        if len(fallback.get("children") or []) >= 2 or tree is None:
            tree = fallback
    if tree is None:
        tree = fallback
    tree["group"] = "root"
    for branch in tree.get("children") or []:
        branch["group"] = "branch"

    # Clean bounds once more and assign stable DOM ids.
    def trim(node: dict[str, Any], depth: int) -> None:
        node["label"] = _clean(node.get("label"), 72) or "Topic"
        detail = _clean(node.get("detail"), 220)
        node["detail"] = "" if detail.casefold() == node["label"].casefold() else detail
        if depth >= MAX_DEPTH - 1:
            node["children"] = []
        else:
            node["children"] = list(node.get("children") or [])[:MAX_CHILDREN]
            for child in node["children"]:
                child["group"] = "leaf" if depth >= 1 else "branch"
                trim(child, depth + 1)

    trim(tree, 0)
    _number_ids(tree, [0])

    sources: list[str] = []
    seen_sources: set[str] = set()
    for citation in content.get("citations") or []:
        if not isinstance(citation, dict):
            continue
        label = _clean(citation.get("label") or citation.get("source_id") or citation.get("evidence_id"), 120)
        if label and label.casefold() not in seen_sources:
            seen_sources.add(label.casefold())
            sources.append(label)

    return {
        "title": _generated_title(content, tree),
        "fileStem": re.sub(r"[^A-Za-z0-9]+", "-", _title_base(content, tree)).strip("-").lower() or "mind-map",
        "sources": sources[:24],
        "tree": tree,
    }


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; background: #1f2022; overflow: hidden; }
  body { font-family: Inter, "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif; color: #f2f3f6; -webkit-font-smoothing: antialiased; }
  .app { width: 100%; height: 100%; display: flex; flex-direction: column; background: #1f2022; }
  .topbar { height: 62px; flex: 0 0 auto; display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 0 22px; border-bottom: 1px solid #2e2f33; background: #1f2022; position: relative; z-index: 5; }
  .title-wrap { display: flex; align-items: center; gap: 14px; min-width: 0; }
  h1 { margin: 0; font-size: 17px; font-weight: 600; letter-spacing: -0.01em; color: #f5f6f8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chip { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 12px; border-radius: 8px; border: 1px solid #34363c; background: #26272b; color: #e4e6eb; font-size: 12px; font-weight: 500; white-space: nowrap; cursor: pointer; }
  .chip:hover { background: #303238; }
  .top-actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
  .icon-btn { width: 34px; height: 34px; border-radius: 50%; border: none; background: transparent; color: #e6e8ed; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; transition: background .15s ease; padding: 0; }
  .icon-btn:hover { background: #32343a; }
  .icon-btn svg { width: 18px; height: 18px; display: block; }
  .canvas-wrap { position: relative; flex: 1 1 auto; min-height: 0; overflow: hidden; background: radial-gradient(120% 120% at 46% 46%, #222326 0%, #1f2022 62%, #1d1e20 100%); touch-action: none; }
  #canvas { width: 100%; height: 100%; display: block; cursor: grab; user-select: none; -webkit-user-select: none; }
  #canvas.panning { cursor: grabbing; }
  .node { cursor: pointer; outline: none; }
  .node rect { transition: filter .16s ease; }
  .node:hover rect { filter: brightness(1.14); }
  .node:focus-visible rect { stroke: #ffffff; stroke-width: 2px; }
  .node text { pointer-events: none; user-select: none; -webkit-user-select: none; }
  .node .toggle { transition: opacity .2s ease; }
  .node:hover .toggle { opacity: 1; }
  .zoom-stack { position: absolute; right: 18px; top: 50%; transform: translateY(-50%); display: flex; flex-direction: column; gap: 7px; z-index: 4; }
  .zoom-stack button { width: 38px; height: 38px; border-radius: 50%; border: 1px solid #3a3c42; background: #2a2b2f; color: #eceef2; font-size: 19px; line-height: 1; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; transition: background .15s ease, transform .15s ease; padding: 0; }
  .zoom-stack button:hover { background: #383a40; }
  .zoom-stack button:active { transform: scale(0.94); }
  .zoom-stack button:disabled { opacity: .4; cursor: default; }
  .zoom-stack svg { width: 17px; height: 17px; display: block; }
  .feedback { position: absolute; left: 20px; bottom: 16px; display: flex; align-items: center; gap: 8px; z-index: 4; }
  .feedback button { display: inline-flex; align-items: center; gap: 7px; height: 34px; padding: 0 13px; border-radius: 11px; border: 1px solid #383a40; background: #25262a; color: #e8e9ee; font-size: 12px; font-weight: 500; cursor: pointer; transition: background .15s ease, border-color .15s ease; font-family: inherit; }
  .feedback button:hover { background: #2f3136; border-color: #4a4d55; }
  .feedback button.active { border-color: #8c86c9; background: #2e2c40; color: #f4f3ff; }
  .feedback svg { width: 14px; height: 14px; }
  .fb-note { margin-left: 4px; font-size: 11.5px; color: #9ea2ad; opacity: 0; transition: opacity .25s ease; }
  .fb-note.show { opacity: 1; }
  .hint { position: absolute; left: 50%; bottom: 22px; transform: translateX(-50%); font-size: 11px; letter-spacing: .01em; color: #7f838d; pointer-events: none; white-space: nowrap; z-index: 2; }
  .sources-pop { position: absolute; left: 22px; top: 54px; min-width: 230px; max-width: 360px; max-height: 240px; overflow: auto; padding: 10px 12px; border-radius: 12px; border: 1px solid #3a3c42; background: #26272b; box-shadow: 0 18px 44px rgba(0,0,0,.42); z-index: 9; display: none; }
  .sources-pop.open { display: block; }
  .sources-pop p { margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #9ea2ad; }
  .sources-pop ul { margin: 0; padding-left: 16px; font-size: 12px; line-height: 1.5; color: #e8e9ee; }
  @media (max-width: 640px) {
    .topbar { padding: 0 12px; height: 54px; }
    h1 { font-size: 14px; max-width: 42vw; }
    .hint { display: none; }
    .feedback { left: 10px; bottom: 10px; }
    .feedback button { padding: 0 9px; font-size: 11px; }
    .zoom-stack { right: 10px; }
    .zoom-stack button { width: 34px; height: 34px; }
  }
</style>
</head>
<body>
<div class="app">
  <header class="topbar">
    <div class="title-wrap">
      <h1 id="map-title">__TITLE__</h1>
      <button type="button" class="chip" id="source-chip" title="Show sources">__CHIP__</button>
    </div>
    <div class="top-actions">
      <button type="button" class="icon-btn" id="btn-copy" title="Copy outline" aria-label="Copy outline">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15V6a2 2 0 0 1 2-2h9"></path></svg>
      </button>
      <button type="button" class="icon-btn" id="btn-download" title="Download PNG" aria-label="Download PNG">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11"></path><path d="m7.5 10.5 4.5 4.5 4.5-4.5"></path><path d="M5 19h14"></path></svg>
      </button>
      <button type="button" class="icon-btn" id="btn-close" title="Close mind map" aria-label="Close mind map" style="display:none">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"></path></svg>
      </button>
    </div>
  </header>
  <div class="sources-pop" id="sources-pop" role="dialog" aria-label="Sources"><p>Sources</p><ul id="sources-list"></ul></div>
  <main class="canvas-wrap" id="canvas-wrap">
    <svg id="canvas" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 720" role="img" aria-label="Interactive mind map">
      <g id="world"><g id="edges"></g><g id="nodes"></g></g>
    </svg>
    <div class="zoom-stack" aria-label="Zoom controls">
      <button type="button" data-act="fit" title="Fit to screen" aria-label="Fit to screen">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m8 9 4-4 4 4"></path><path d="m8 15 4 4 4-4"></path></svg>
      </button>
      <button type="button" data-act="in" title="Zoom in" aria-label="Zoom in">+</button>
      <button type="button" data-act="out" title="Zoom out" aria-label="Zoom out">&#8722;</button>
      <button type="button" data-act="png" title="Download PNG" aria-label="Download PNG">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11"></path><path d="m7.5 10.5 4.5 4.5 4.5-4.5"></path><path d="M5 19h14"></path></svg>
      </button>
    </div>
    <div class="feedback">
      <button type="button" id="fb-good"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v10H4a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1h3Z"></path><path d="M7 11l4-7a2.2 2.2 0 0 1 3 2.4L13 10h5.4a2 2 0 0 1 2 2.4l-1.2 6a2 2 0 0 1-2 1.6H7"></path></svg>Good content</button>
      <button type="button" id="fb-bad"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17 14V4h3a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-3Z"></path><path d="M17 13l-4 7a2.2 2.2 0 0 1-3-2.4L11 14H5.6a2 2 0 0 1-2-2.4l1.2-6a2 2 0 0 1 2-1.6H17"></path></svg>Bad content</button>
      <span class="fb-note" id="fb-note" role="status"></span>
    </div>
    <div class="hint">Drag to pan &middot; Scroll to zoom &middot; Click a node to expand</div>
  </main>
</div>
<script id="mindmap-data" type="application/json">__DATA__</script>
<script>
(function () {
  "use strict";
  var DATA = JSON.parse(document.getElementById("mindmap-data").textContent);
  var root = DATA.tree;
  var svg = document.getElementById("canvas");
  var world = document.getElementById("world");
  var edgeLayer = document.getElementById("edges");
  var nodeLayer = document.getElementById("nodes");
  var wrapEl = document.getElementById("canvas-wrap");
  var sourcesPop = document.getElementById("sources-pop");
  var fbNote = document.getElementById("fb-note");
  var NS = "http://www.w3.org/2000/svg";
  var FONT_FAMILY = 'Inter, "Segoe UI", system-ui, -apple-system, sans-serif';
  var measureCanvas = document.createElement("canvas");
  var mctx = measureCanvas.getContext("2d");
  var GAP_Y = 16, GAP_X = 74, GAP_X_ROOT = 86, PAD_X = 14, LINE_H = 17, MIN_W = 86, MAX_TEXT_W = 268;
  var W = 1200, H = 720;

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function ease(p) { return 1 - Math.pow(1 - p, 4); }
  function fontFor(depth) { return (depth === 0 ? "600 14px " : "500 13.5px ") + FONT_FAMILY; }
  function textWidth(s, depth) { mctx.font = fontFor(depth); return mctx.measureText(s).width; }
  function nodeColor(depth) {
    if (depth === 0) return "#8c86c9";
    if (depth === 1) return "#3f4a56";
    if (depth === 2) return "#3f7355";
    return "#487e5f";
  }
  function wrapLines(text, depth, maxW) {
    var words = String(text || "").split(/\s+/).filter(Boolean);
    if (!words.length) return ["Untitled"];
    var full = words.join(" ");
    if (textWidth(full, depth) <= maxW) return [full];
    var lines = [], line = "";
    for (var i = 0; i < words.length; i++) {
      var test = line ? line + " " + words[i] : words[i];
      if (textWidth(test, depth) <= maxW || !line) { line = test; }
      else { lines.push(line); line = words[i]; }
    }
    if (line) lines.push(line);
    if (lines.length > 2) {
      var second = lines.slice(1).join(" ");
      while (second.length > 1 && textWidth(second + "\u2026", depth) > maxW) second = second.slice(0, -1);
      second = second.replace(/\s+\S*$/, "") + "\u2026";
      lines = [lines[0], second];
    }
    return lines;
  }
  function prepare(node, depth) {
    node._depth = depth;
    node.children = Array.isArray(node.children) ? node.children : [];
    node._lines = wrapLines(node.label, depth, depth === 0 ? 250 : MAX_TEXT_W);
    var tw = 0;
    for (var i = 0; i < node._lines.length; i++) tw = Math.max(tw, textWidth(node._lines[i], depth));
    node._hasKids = node.children.length > 0;
    node._w = Math.ceil(Math.max(depth === 0 ? 118 : MIN_W, tw + PAD_X * 2 + 4)) + (node._hasKids ? 10 : 0);
    node._h = node._lines.length > 1 ? 50 : 34;
    node._expanded = depth === 0;
    for (var j = 0; j < node.children.length; j++) {
      node.children[j]._parent = node;
      prepare(node.children[j], depth + 1);
    }
  }

  var views = new Map();
  var edgeViews = new Map();
  var cam = { x: 0, y: 0, k: 1 };
  var camAnim = null;
  var rafId = 0;
  var dragging = false, dragX = 0, dragY = 0;

  function now() { return performance.now(); }
  function applyCam() {
    world.setAttribute("transform", "translate(" + cam.x.toFixed(2) + " " + cam.y.toFixed(2) + ") scale(" + cam.k.toFixed(4) + ")");
  }
  function layoutTree() {
    var colW = [], maxD = 0;
    function sub(n, d) {
      n._d = d;
      if (d > maxD) maxD = d;
      colW[d] = Math.max(colW[d] || 0, n._w);
      var kids = n._expanded ? n.children : [];
      var total = 0;
      for (var i = 0; i < kids.length; i++) {
        sub(kids[i], d + 1);
        total += kids[i]._subH + (i ? GAP_Y : 0);
      }
      n._visKids = kids;
      n._kidsH = total;
      n._subH = Math.max(n._h, total);
    }
    sub(root, 0);
    var colX = [0];
    for (var d = 1; d <= maxD; d++) {
      colX[d] = colX[d - 1] + colW[d - 1] + (d === 1 ? GAP_X_ROOT : GAP_X);
    }
    var list = [];
    function place(n, top) {
      var kids = n._visKids;
      var cy;
      if (!kids.length) {
        cy = top + n._subH / 2;
      } else {
        var childTop = top + (n._subH - n._kidsH) / 2;
        var firstCy = 0, lastCy = 0;
        for (var i = 0; i < kids.length; i++) {
          var kcy = place(kids[i], childTop);
          childTop += kids[i]._subH + GAP_Y;
          if (i === 0) firstCy = kcy;
          lastCy = kcy;
        }
        cy = (firstCy + lastCy) / 2;
      }
      n._cy = cy;
      n._x = colX[n._d];
      n._y = cy - n._h / 2;
      list.push(n);
      return cy;
    }
    place(root, 0);
    list.sort(function (a, b) { return a._d - b._d || a._y - b._y; });
    return list;
  }
  function visibleSubtree(n) {
    var out = [n];
    if (n._expanded) {
      for (var i = 0; i < n.children.length; i++) out = out.concat(visibleSubtree(n.children[i]));
    }
    return out;
  }
  function ancestorsWith(target) {
    var path = [];
    function walk(n) {
      if (n === target) { path.push(n); return true; }
      var kids = n.children || [];
      for (var i = 0; i < kids.length; i++) {
        if (walk(kids[i])) { path.push(n); return true; }
      }
      return false;
    }
    walk(root);
    return path;
  }
  function bboxOf(list) {
    var minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (var i = 0; i < list.length; i++) {
      var n = list[i];
      if (!n) continue;
      minX = Math.min(minX, n._x);
      minY = Math.min(minY, n._y);
      maxX = Math.max(maxX, n._x + n._w + 12);
      maxY = Math.max(maxY, n._y + n._h);
    }
    if (!isFinite(minX)) return { minX: 0, minY: 0, maxX: 1, maxY: 1 };
    return { minX: minX, minY: minY, maxX: maxX, maxY: maxY };
  }
  function computeFit(list, opts) {
    var b = bboxOf(list);
    var bw = Math.max(1, b.maxX - b.minX), bh = Math.max(1, b.maxY - b.minY);
    var pl = opts.left || 86, pr = opts.right || 130, pt = opts.top || 74, pb = opts.bottom || 96;
    var k = Math.min((W - pl - pr) / bw, (H - pt - pb) / bh);
    k = clamp(k, 0.25, opts.maxK || 1.12);
    return { k: k, x: (W - bw * k) / 2 - b.minX * k, y: (H - bh * k) / 2 - b.minY * k };
  }
  function animateCam(to, dur) {
    camAnim = { from: { x: cam.x, y: cam.y, k: cam.k }, to: to, start: now(), dur: dur || 560 };
    scheduleFrame();
  }
  function fitTo(list, opts, animated, dur) {
    var target = computeFit(list, opts);
    if (animated) animateCam(target, dur || 600);
    else { camAnim = null; cam.x = target.x; cam.y = target.y; cam.k = target.k; applyCam(); }
  }
  function fitAllOpts() { return { left: 86, right: 140, top: 78, bottom: 102, maxK: 1.1 }; }

  function buildNodeEl(node) {
    var g = document.createElementNS(NS, "g");
    g.setAttribute("class", "node");
    g.setAttribute("data-id", node.id);
    g.setAttribute("tabindex", "0");
    g.setAttribute("role", "button");
    var rect = document.createElementNS(NS, "rect");
    rect.setAttribute("width", String(node._w));
    rect.setAttribute("height", String(node._h));
    rect.setAttribute("rx", "10");
    rect.setAttribute("fill", nodeColor(node._depth));
    g.appendChild(rect);
    var text = document.createElementNS(NS, "text");
    text.setAttribute("font-family", FONT_FAMILY);
    text.setAttribute("font-size", node._depth === 0 ? "14" : "13.5");
    text.setAttribute("font-weight", node._depth === 0 ? "600" : "500");
    text.setAttribute("fill", "#f7f7fb");
    var startY = node._h / 2 - ((node._lines.length - 1) * LINE_H) / 2 + 4.8;
    for (var i = 0; i < node._lines.length; i++) {
      var ts = document.createElementNS(NS, "tspan");
      ts.setAttribute("x", String(PAD_X));
      ts.setAttribute("y", String(startY + i * LINE_H));
      ts.textContent = node._lines[i];
      text.appendChild(ts);
    }
    g.appendChild(text);
    if (node._hasKids) {
      var tg = document.createElementNS(NS, "g");
      tg.setAttribute("class", "toggle");
      var cx = node._w - 1, cy = node._h / 2;
      var circle = document.createElementNS(NS, "circle");
      circle.setAttribute("cx", String(cx));
      circle.setAttribute("cy", String(cy));
      circle.setAttribute("r", "9");
      circle.setAttribute("fill", "#22252b");
      circle.setAttribute("stroke", "rgba(255,255,255,.38)");
      circle.setAttribute("stroke-width", "1");
      tg.appendChild(circle);
      var chev = document.createElementNS(NS, "path");
      chev.setAttribute("d", "M " + (cx - 2.2) + " " + (cy - 4) + " L " + (cx + 2.6) + " " + cy + " L " + (cx - 2.2) + " " + (cy + 4));
      chev.setAttribute("fill", "none");
      chev.setAttribute("stroke", "#f3f4f6");
      chev.setAttribute("stroke-width", "1.8");
      chev.setAttribute("stroke-linecap", "round");
      chev.setAttribute("stroke-linejoin", "round");
      tg.appendChild(chev);
      g.appendChild(tg);
      node._chev = chev;
    }
    if (node.detail) {
      var tip = document.createElementNS(NS, "title");
      tip.textContent = node.detail;
      g.appendChild(tip);
    }
    g.addEventListener("click", function (ev) { ev.stopPropagation(); toggleNode(node); });
    g.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); ev.stopPropagation(); toggleNode(node); }
    });
    return g;
  }
  function updateToggleVisual(node, el) {
    if (!node._hasKids) { el.setAttribute("tabindex", "-1"); el.removeAttribute("aria-expanded"); return; }
    el.setAttribute("tabindex", "0");
    el.setAttribute("aria-expanded", node._expanded ? "true" : "false");
    el.setAttribute("aria-label", node.label + (node._expanded ? " — collapse" : " — expand"));
    if (node._chev) {
      var cx = node._w - 1, cy = node._h / 2;
      node._chev.setAttribute("transform", node._expanded ? "rotate(180 " + cx + " " + cy + ")" : "");
    }
  }

  function updateScene() {
    var list = layoutTree();
    var visible = new Set();
    for (var i = 0; i < list.length; i++) visible.add(list[i].id);
    var t0 = now();

    views.forEach(function (v, id) {
      if (!visible.has(id) && !v.leaving) {
        var parentNode = v.node._parent;
        var pv = parentNode ? views.get(parentNode.id) : null;
        v.leaving = true;
        v.from = { x: v.x, y: v.y, op: v.opacity, sc: v.scale };
        v.to = { x: pv ? pv.to.x + pv.to.w / 2 : v.x, y: pv ? pv.to.y + pv.to.h / 2 - v.h / 2 : v.y, op: 0, sc: 0.86 };
        v.start = t0;
        v.delay = 0;
        v.dur = 300;
      }
    });

    for (var j = 0; j < list.length; j++) {
      var n = list[j];
      var v = views.get(n.id);
      var p = n._parent;
      var pv2 = p ? views.get(p.id) : null;
      if (!v) {
        var sx = pv2 ? pv2.to.x + pv2.w + 6 : n._x;
        var sy = pv2 ? pv2.to.y + pv2.h / 2 - n._h / 2 : n._y;
        var el = buildNodeEl(n);
        nodeLayer.appendChild(el);
        v = { id: n.id, node: n, el: el, x: sx, y: sy, w: n._w, h: n._h, opacity: 0, scale: 0.92, leaving: false };
        views.set(n.id, v);
        v.from = { x: sx, y: sy, op: 0, sc: 0.92 };
        var sibIndex = p ? p.children.indexOf(n) : 0;
        v.delay = p ? 55 + Math.max(0, sibIndex) * 42 : 0;
        v.dur = p ? 540 : 430;
        v.isNew = true;
      } else {
        v.leaving = false;
        v.node = n;
        v.from = { x: v.x, y: v.y, op: v.opacity, sc: v.scale };
        v.to = { x: n._x, y: n._y, op: 1, sc: 1 };
        v.start = t0;
        v.delay = 0;
        v.dur = 580;
      }
      v.to = { x: n._x, y: n._y, op: 1, sc: 1 };
      if (v.isNew) { v.start = t0; }
      updateToggleVisual(n, v.el);
    }
    syncEdges(list, t0);
    scheduleFrame();
    return list;
  }

  function syncEdges(list, t0) {
    var wanted = new Map();
    for (var i = 0; i < list.length; i++) {
      var n = list[i];
      if (n._expanded) {
        for (var j = 0; j < n.children.length; j++) {
          var k = n.children[j];
          wanted.set(n.id + ">" + k.id, { p: n.id, c: k.id });
        }
      }
    }
    wanted.forEach(function (pair, key) {
      if (!edgeViews.has(key)) {
        var path = document.createElementNS(NS, "path");
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", "rgba(150,168,220,.82)");
        path.setAttribute("stroke-width", "1.75");
        path.setAttribute("stroke-linecap", "round");
        edgeLayer.appendChild(path);
        edgeViews.set(key, { el: path, key: key, p: pair.p, c: pair.c, leaving: false, removeAt: 0, len: 0 });
      }
    });
    edgeViews.forEach(function (e, key) {
      if (!wanted.has(key) && !e.leaving) {
        e.leaving = true;
        e.removeAt = t0 + 320;
      } else if (wanted.has(key)) {
        e.leaving = false;
      }
    });
  }

  function scheduleFrame() {
    if (!rafId) rafId = requestAnimationFrame(frame);
  }
  function frame(ts) {
    rafId = 0;
    var t = ts || now();
    var busy = false;

    if (camAnim) {
      var cp = clamp((t - camAnim.start) / camAnim.dur, 0, 1);
      var ce = ease(cp);
      cam.x = camAnim.from.x + (camAnim.to.x - camAnim.from.x) * ce;
      cam.y = camAnim.from.y + (camAnim.to.y - camAnim.from.y) * ce;
      cam.k = camAnim.from.k + (camAnim.to.k - camAnim.from.k) * ce;
      applyCam();
      if (cp < 1) busy = true;
      else camAnim = null;
    }

    views.forEach(function (v, id) {
      var elapsed = t - (v.start + v.delay);
      var p = clamp(elapsed / Math.max(1, v.dur), 0, 1);
      var e = ease(p);
      v.x = v.from.x + (v.to.x - v.from.x) * e;
      v.y = v.from.y + (v.to.y - v.from.y) * e;
      v.opacity = v.from.op + (v.to.op - v.from.op) * e;
      v.scale = v.from.sc + (v.to.sc - v.from.sc) * e;
      var tx = v.x + v.w / 2, ty = v.y + v.h / 2;
      v.el.setAttribute("transform", "translate(" + tx.toFixed(2) + " " + ty.toFixed(2) + ") scale(" + v.scale.toFixed(3) + ") translate(" + (-v.w / 2).toFixed(2) + " " + (-v.h / 2).toFixed(2) + ")");
      v.el.setAttribute("opacity", v.opacity.toFixed(3));
      if (p < 1) busy = true;
      else if (v.leaving) {
        v.el.remove();
        views.delete(id);
      }
    });

    edgeViews.forEach(function (e, key) {
      var pv = views.get(e.p);
      var cv = views.get(e.c);
      if (!pv || !cv) {
        if (e.leaving || t > e.removeAt) {
          e.el.remove();
          edgeViews.delete(key);
        }
        return;
      }
      var sx = pv.x + pv.w + 6;
      var sy = pv.y + pv.h / 2;
      var ex = cv.x;
      var ey = cv.y + cv.h / 2;
      var dx = Math.max(30, (ex - sx) * 0.52);
      var d = "M " + sx.toFixed(2) + " " + sy.toFixed(2) + " C " + (sx + dx).toFixed(2) + " " + sy.toFixed(2) + ", " + (ex - dx).toFixed(2) + " " + ey.toFixed(2) + ", " + ex.toFixed(2) + " " + ey.toFixed(2);
      e.el.setAttribute("d", d);
      var op = Math.min(pv.opacity, cv.opacity) * 0.9;
      if (cv.isNew) {
        var ep = clamp((t - (cv.start + cv.delay + 40)) / 430, 0, 1);
        var ee = ease(ep);
        var len = e.el.getTotalLength ? e.el.getTotalLength() : 100;
        if (len && isFinite(len)) {
          e.el.style.strokeDasharray = len.toFixed(1) + " " + len.toFixed(1);
          e.el.style.strokeDashoffset = (len * (1 - ee)).toFixed(2);
        }
        op *= ee;
        if (ep < 1) busy = true;
      } else if (e.el.style.strokeDasharray) {
        e.el.style.strokeDasharray = "";
        e.el.style.strokeDashoffset = "";
      }
      if (e.leaving) {
        var lp = clamp((e.removeAt - t) / 280, 0, 1);
        op *= lp;
        if (t < e.removeAt) busy = true;
        else { e.el.remove(); edgeViews.delete(key); return; }
      }
      e.el.setAttribute("opacity", op.toFixed(3));
    });

    /* Clear the "new" flag once its draw animation ends. */
    views.forEach(function (v) {
      if (v.isNew && t > v.start + v.delay + v.dur) v.isNew = false;
    });

    if (busy) scheduleFrame();
  }

  function toggleNode(node) {
    if (!node._hasKids) return;
    node._expanded = !node._expanded;
    var list = updateScene();
    if (node._expanded) {
      fitTo(ancestorsWith(node).concat(visibleSubtree(node)), { left: 96, right: 150, top: 84, bottom: 100, maxK: 1.34 }, true, 620);
    } else {
      fitTo(list, fitAllOpts(), true, 600);
    }
  }

  /* Pan and zoom */
  function pointInCanvas(ev) {
    var r = wrapEl.getBoundingClientRect();
    return { x: ev.clientX - r.left, y: ev.clientY - r.top };
  }
  function zoomAt(factor, px, py, animated) {
    var nk = clamp(cam.k * factor, 0.22, 2.6);
    var wx = (px - cam.x) / cam.k;
    var wy = (py - cam.y) / cam.k;
    var target = { k: nk, x: px - wx * nk, y: py - wy * nk };
    if (animated) animateCam(target, 240);
    else { camAnim = null; cam.x = target.x; cam.y = target.y; cam.k = target.k; applyCam(); }
  }
  svg.addEventListener("pointerdown", function (ev) {
    if (ev.button !== 0 && ev.pointerType === "mouse") return;
    if (ev.target && ev.target.closest && ev.target.closest(".node")) return;
    dragging = true;
    dragX = ev.clientX;
    dragY = ev.clientY;
    svg.classList.add("panning");
    if (svg.setPointerCapture) { try { svg.setPointerCapture(ev.pointerId); } catch (e) {} }
  });
  svg.addEventListener("pointermove", function (ev) {
    if (!dragging) return;
    camAnim = null;
    cam.x += ev.clientX - dragX;
    cam.y += ev.clientY - dragY;
    dragX = ev.clientX;
    dragY = ev.clientY;
    applyCam();
  });
  function endPan(ev) {
    if (!dragging) return;
    dragging = false;
    svg.classList.remove("panning");
    if (svg.releasePointerCapture && ev && ev.pointerId !== undefined) { try { svg.releasePointerCapture(ev.pointerId); } catch (e) {} }
  }
  svg.addEventListener("pointerup", endPan);
  svg.addEventListener("pointercancel", endPan);
  svg.addEventListener("pointerleave", endPan);
  wrapEl.addEventListener("wheel", function (ev) {
    ev.preventDefault();
    var p = pointInCanvas(ev);
    var factor = Math.exp(-ev.deltaY * 0.00125);
    zoomAt(factor, p.x, p.y, false);
  }, { passive: false });

  function showNote(message) {
    fbNote.textContent = message;
    fbNote.classList.add("show");
    window.clearTimeout(showNote._t);
    showNote._t = window.setTimeout(function () { fbNote.classList.remove("show"); }, 2200);
  }
  function rerenderAll() {
    var list = layoutTree();
    for (var i = 0; i < list.length; i++) updateToggleVisual(list[i], views.get(list[i].id).el);
  }
  function exportPng() {
    try {
      var clone = svg.cloneNode(true);
      clone.setAttribute("xmlns", NS);
      clone.setAttribute("width", String(W));
      clone.setAttribute("height", String(H));
      var bg = document.createElementNS(NS, "rect");
      bg.setAttribute("width", String(W));
      bg.setAttribute("height", String(H));
      bg.setAttribute("fill", "#1f2022");
      clone.insertBefore(bg, clone.firstChild);
      var data = new XMLSerializer().serializeToString(clone);
      var blob = new Blob([data], { type: "image/svg+xml;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var img = new Image();
      img.onload = function () {
        var sc = 2;
        var c = document.createElement("canvas");
        c.width = Math.round(W * sc);
        c.height = Math.round(H * sc);
        var cx = c.getContext("2d");
        cx.fillStyle = "#1f2022";
        cx.fillRect(0, 0, c.width, c.height);
        cx.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (png) {
          if (!png) { showNote("Could not export the image."); return; }
          var a = document.createElement("a");
          var pngUrl = URL.createObjectURL(png);
          a.href = pngUrl;
          a.download = (DATA.fileStem || "mind-map") + ".png";
          document.body.appendChild(a);
          a.click();
          a.remove();
          window.setTimeout(function () { URL.revokeObjectURL(pngUrl); }, 4000);
          showNote("Mind map image downloaded.");
        }, "image/png");
      };
      img.onerror = function () { URL.revokeObjectURL(url); showNote("Could not export the image."); };
      img.src = url;
    } catch (e) { showNote("Could not export the image."); }
  }
  function copyOutline() {
    var lines = [];
    (function walk(n, d) {
      lines.push(new Array(d + 1).join("  ") + (d === 0 ? "" : "- ") + n.label);
      (n.children || []).forEach(function (k) { walk(k, d + 1); });
    })(root, 0);
    var text = lines.join("\n");
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); showNote("Outline copied."); } catch (e) { showNote("Could not copy outline."); }
      ta.remove();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showNote("Outline copied."); }, fallback);
    } else { fallback(); }
  }

  /* Controls */
  document.getElementById("btn-copy").addEventListener("click", copyOutline);
  document.getElementById("btn-download").addEventListener("click", exportPng);
  if (window.__EMBED_CLOSE__ === true && window.parent && window.parent !== window) {
    var closeBtn = document.getElementById("btn-close");
    closeBtn.style.display = "inline-flex";
    closeBtn.addEventListener("click", function () { window.parent.postMessage({ type: "dynamism-mindmap-close" }, "*"); });
  }
  var zoomStack = document.querySelector(".zoom-stack");
  zoomStack.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("button") : null;
    if (!btn) return;
    var act = btn.getAttribute("data-act");
    if (act === "fit") { layoutTree(); fitTo(layoutTree(), fitAllOpts(), true, 560); }
    else if (act === "in") { zoomAt(1.25, W / 2, H / 2, true); }
    else if (act === "out") { zoomAt(0.8, W / 2, H / 2, true); }
    else if (act === "png") { exportPng(); }
  });
  var fbGood = document.getElementById("fb-good");
  var fbBad = document.getElementById("fb-bad");
  fbGood.addEventListener("click", function () {
    fbGood.classList.add("active"); fbBad.classList.remove("active"); showNote("Thanks — marked as good content.");
  });
  fbBad.addEventListener("click", function () {
    fbBad.classList.add("active"); fbGood.classList.remove("active"); showNote("Thanks — feedback noted.");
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
    document.addEventListener("click", function (ev) {
      if (!sourcesPop.contains(ev.target)) sourcesPop.classList.remove("open");
    });
  }

  /* Layout bootstrap */
  function resize(initial) {
    var r = wrapEl.getBoundingClientRect();
    var nw = Math.max(320, Math.round(r.width || 0));
    var nh = Math.max(240, Math.round(r.height || 0));
    if (!initial && nw === W && nh === H) return;
    W = nw;
    H = nh;
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    var list = layoutTree();
    if (initial) {
      fitTo(list, fitAllOpts(), false);
    } else if (!views.size) {
      fitTo(list, fitAllOpts(), false);
    }
  }

  prepare(root, 0);
  resize(true);
  var firstList = updateScene();
  fitTo(firstList, fitAllOpts(), false);
  if (typeof ResizeObserver !== "undefined") {
    var ro = new ResizeObserver(function () {
      var prevW = W, prevH = H;
      resize(false);
      if (prevW !== W || prevH !== H) {
        fitTo(layoutTree(), fitAllOpts(), false);
        /* Reposition visible nodes to the new fit without replaying arrival. */
        if (!rafId) { views.forEach(function (v) { v.to.x = v.node._x; v.to.y = v.node._y; v.x = v.node._x; v.y = v.node._y; v.el.setAttribute("transform", "translate(" + (v.x + v.w / 2).toFixed(2) + " " + (v.y + v.h / 2).toFixed(2) + ") translate(" + (-v.w / 2).toFixed(2) + " " + (-v.h / 2).toFixed(2) + ")"); }); scheduleFrame(); }
      }
    });
    ro.observe(wrapEl);
  }
  window.addEventListener("resize", function () { resize(false); });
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


def render_mindmap_html(content: dict[str, Any], *, options: dict[str, Any] | None = None) -> str:
    """Render the self-contained interactive mind map HTML page."""
    data = extract_mindmap(content)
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


def validate_mindmap_html(data: bytes, content: dict[str, Any]) -> Any:
    from .renderers import ValidationResult

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ValidationResult(valid=False, method="html parse; utf-8 decode", details={"missing": ["utf-8"]})
    missing: list[str] = []
    if not text.lstrip().lower().startswith("<!doctype html"):
        missing.append("doctype")
    for marker in ('id="mindmap-data"', 'id="canvas"', 'id="world"'):
        if marker not in text:
            missing.append(marker)
    title = html.escape(_display_title(content))
    if title and title not in text:
        missing.append("title")
    match = re.search(r'<script id="mindmap-data" type="application/json">(.*?)</script>', text, re.S)
    nodes = 0
    if not match:
        missing.append("data")
    else:
        try:
            parsed = json.loads(match.group(1))
            tree = parsed.get("tree") if isinstance(parsed, dict) else None
            if isinstance(tree, dict):
                nodes = _count_nodes(tree)
            else:
                missing.append("tree")
        except ValueError:
            missing.append("json")
    if nodes < 2:
        missing.append("nodes")
    if re.search(r"<script[^>]+src=", text, re.I):
        missing.append("external-script")
    if re.search(r'<link[^>]+href=["\']https?://', text, re.I):
        missing.append("external-link")
    return ValidationResult(
        valid=not missing,
        method="html parse; embedded mind map data, canvas and self-contained script check",
        details={"nodes": nodes, "missing": missing},
    )
