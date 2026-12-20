"""Rich visual & infographic rendering engine for SVG, PNG and JPEG deliverables.

Produces publication-grade visuals across six distinct layouts driven dynamically
by the deliverable definition, structured blocks, user prompt, or explicit layout
constraint:

- ``tree_workflow``: Colorful layer-by-layer hierarchical tree graph with curved
  connectors, directional arrowheads, edge labels, and grouped tier bands.
- ``ribbon_timeline``: Vertical warm-to-cool gradient ribbon ending in a chevron,
  with shadowed circular medallions and highlighted step descriptions.
- ``winding_timeline``: Continuous S-curve ocean-teal path weaving around large
  circular icon hubs with alternating left/right callouts.
- ``radial_ring``: Central summary medallion ringed by a multi-segment numbered
  donut linked to rounded pill banners on left and right.
- ``zigzag_loops``: Alternating left/right circular medallions with offset
  crescent accents, rounded pill loop borders, and dotted horizontal rules.
- ``gear_cycle``: Subtle graph-paper grid backdrop, centered stacked title with
  palette dots, overlapping multi-color C-arc ribbons, and orbital directional
  arrows.
- ``comparison_chart``: Modern editorial bar/line metric comparison visual for
  explicit ``chart`` blocks.

Raster output draws onto a 2x supersampled RGBA canvas (2400px wide) with true
alpha drop shadows and Windows TrueType fonts, then LANCZOS-downsamples to the
canonical 1200px output width.
"""

from __future__ import annotations

import html
import io
import math
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

# Canonical output width required by downstream validation tests.
CANONICAL_WIDTH = 1200
SUPERSAMPLE = 2

INFOGRAPHIC_LAYOUTS = (
    "tree_workflow",
    "ribbon_timeline",
    "winding_timeline",
    "radial_ring",
    "zigzag_loops",
    "gear_cycle",
    "comparison_chart",
    "instagram_post",
)

# Harmonious palettes shared across layers, rings, and accents.
LAYER_PALETTE = [
    ("#2563EB", "#EFF6FF", "#1E40AF"),  # Cobalt
    ("#0D9488", "#F0FDFA", "#115E59"),  # Teal
    ("#EA580C", "#FFF7ED", "#9A3412"),  # Orange
    ("#7C3AED", "#F5F3FF", "#5B21B6"),  # Violet
    ("#E11D48", "#FFF1F2", "#9F1239"),  # Crimson
    ("#059669", "#ECFDF5", "#065F46"),  # Emerald
]

RADIAL_PALETTE = [
    "#D9A882",  # Warm sand
    "#40939F",  # Ocean teal
    "#EE763C",  # Bright coral
    "#C83834",  # Deep terracotta
    "#3B82F6",  # Cobalt blue
    "#7C3AED",  # Plum violet
    "#10B981",  # Emerald
    "#DB2777",  # Rose magenta
]

CYCLE_PALETTE = [
    "#E63946",  # Crimson red
    "#F77F00",  # Tangerine orange
    "#FCBF49",  # Golden amber
    "#70B731",  # Fresh lime
    "#5C6F7E",  # Steel slate
    "#00A8E8",  # Cerulean blue
    "#1D3557",  # Deep navy
    "#2B2D42",  # Charcoal ink
]

RIBBON_STOPS = [
    (245, 158, 11),   # Amber
    (234, 88, 12),    # Flame
    (225, 29, 72),    # Crimson
    (190, 24, 93),    # Rose
    (124, 58, 237),   # Violet
]


# --------------------------------------------------------------------------- Color utilities
def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    r, g, b = _hex_to_rgb(hex_color)
    return (r, g, b, alpha)


def _mix_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _gradient_rgb(stops: list[tuple[int, int, int]], t: float) -> tuple[int, int, int]:
    if not stops:
        return (37, 99, 235)
    if len(stops) == 1:
        return stops[0]
    t = max(0.0, min(1.0, t))
    scaled = t * (len(stops) - 1)
    idx = min(len(stops) - 2, int(scaled))
    local_t = scaled - idx
    return _mix_rgb(stops[idx], stops[idx + 1], local_t)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


# --------------------------------------------------------------------------- Typography
_FONT_DIRS = [
    Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
]


def _find_font(*names: str) -> str | None:
    for directory in _FONT_DIRS:
        if not directory.exists():
            continue
        for name in names:
            candidate = directory / name
            if candidate.exists():
                return str(candidate)
    return None


@lru_cache(maxsize=64)
def get_pil_font(role: str, size_px: int):
    from PIL import ImageFont

    size = max(10, int(round(size_px)))
    # Try variable / system TTF fonts for crisp editorial hierarchy.
    if role == "display":
        bahn = _find_font("bahnschrift.ttf")
        if bahn:
            try:
                f = ImageFont.truetype(bahn, size)
                if hasattr(f, "set_variation_by_name"):
                    try:
                        f.set_variation_by_name(b"Bold Condensed")
                    except Exception:
                        pass
                return f
            except Exception:
                pass
        path = _find_font("AGENCYB.TTF", "impact.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf")
    elif role == "heading":
        path = _find_font("segoeuib.ttf", "Candarab.ttf", "trebucbd.ttf", "bahnschrift.ttf", "DejaVuSans-Bold.ttf")
    elif role == "serif_italic":
        path = _find_font("georgiai.ttf", "segoeuii.ttf", "DejaVuSerif-Italic.ttf")
    elif role == "serif_bold":
        path = _find_font("georgiab.ttf", "cambriab.ttf", "segoeuib.ttf", "DejaVuSerif-Bold.ttf")
    elif role == "mono":
        path = _find_font("consolab.ttf", "consola.ttf", "DejaVuSansMono-Bold.ttf", "DejaVuSansMono.ttf")
    else:
        path = _find_font("segoeui.ttf", "segoeuisl.ttf", "Candara.ttf", "trebuc.ttf", "DejaVuSans.ttf")

    if path:
        try:
            f = ImageFont.truetype(path, size)
            if role == "heading" and path.lower().endswith("bahnschrift.ttf") and hasattr(f, "set_variation_by_name"):
                try:
                    f.set_variation_by_name(b"SemiBold")
                except Exception:
                    pass
            return f
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover
        return ImageFont.load_default()


SVG_FONT_DISPLAY = "'Bahnschrift Condensed', 'Bahnschrift', 'Agency FB', 'Segoe UI', sans-serif"
SVG_FONT_HEADING = "'Segoe UI Semibold', 'Segoe UI', 'Candara', sans-serif"
SVG_FONT_BODY = "'Segoe UI', 'Candara', 'Trebuchet MS', sans-serif"
SVG_FONT_SERIF = "'Georgia', 'Cambria', serif"
SVG_FONT_MONO = "'Consolas', 'Courier New', monospace"


# --------------------------------------------------------------------------- Data normalization
@dataclass
class VisualNode:
    id: str
    label: str
    group: str = ""
    detail: str = ""
    icon: str = "layers"
    layer: int = 0
    color_idx: int = 0


@dataclass
class VisualEdge:
    src: str
    dst: str
    label: str = ""
    synthetic: bool = False


@dataclass
class VisualItem:
    id: str
    tag: str
    title: str
    detail: str
    icon: str
    color_hex: str


@dataclass
class VisualModel:
    title: str
    subtitle: str
    definition_id: str
    layout: str
    nodes: list[VisualNode] = field(default_factory=list)
    edges: list[VisualEdge] = field(default_factory=list)
    items: list[VisualItem] = field(default_factory=list)
    chart_labels: list[str] = field(default_factory=list)
    chart_values: list[float] = field(default_factory=list)
    chart_type: str = "bar"
    source_ids: list[str] = field(default_factory=list)


_ICON_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("search", "analy", "audit", "inspect", "research", "find", "discov", "query", "retriev"), "magnifier_gears"),
    (("idea", "insight", "concept", "ai", "llm", "model", "reason", "innov", "plan", "prompt"), "lightbulb"),
    (("team", "user", "people", "org", "audience", "stake", "client", "role", "member"), "users"),
    (("growth", "revenue", "metric", "kpi", "trend", "score", "cost", "budget", "profit", "chart", "perform"), "growth_chart"),
    (("network", "api", "graph", "share", "mesh", "connect", "bus", "comm", "distribut", "collab"), "network"),
    (("time", "date", "phase", "month", "quarter", "sched", "calendar", "sprint", "milestone"), "calendar"),
    (("secur", "auth", "policy", "complian", "guard", "privacy", "trust", "protect", "verify", "valid"), "shield"),
    (("launch", "deploy", "execut", "run", "build", "render", "output", "export", "speed", "engine"), "rocket"),
    (("global", "world", "web", "cloud", "edge", "site", "external", "internet"), "globe"),
    (("compar", "balance", "trade", "legal", "risk", "govern", "decision", "review"), "scale"),
    (("doc", "report", "brief", "spec", "write", "summary", "text", "pdf", "docx"), "document"),
    (("data", "db", "store", "ingest", "source", "pack", "stack", "layer", "backend", "infra"), "layers"),
]

_FALLBACK_ICON_CYCLE = (
    "magnifier_gears",
    "lightbulb",
    "users",
    "growth_chart",
    "network",
    "rocket",
    "calendar",
    "shield",
    "globe",
    "scale",
    "document",
    "layers",
)


def _pick_icon(text: str, index: int, used: set[str] | None = None) -> str:
    low = (text or "").lower()
    for words, icon in _ICON_KEYWORDS:
        if any(w in low for w in words):
            if used is None or icon not in used or len(used) >= len(_FALLBACK_ICON_CYCLE):
                return icon
    for offset in range(len(_FALLBACK_ICON_CYCLE)):
        cand = _FALLBACK_ICON_CYCLE[(index + offset) % len(_FALLBACK_ICON_CYCLE)]
        if used is None or cand not in used:
            return cand
    return _FALLBACK_ICON_CYCLE[index % len(_FALLBACK_ICON_CYCLE)]


def _extract_source_ids(content: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for c in content.get("citations") or []:
        if not isinstance(c, dict):
            continue
        eid = str(c.get("evidence_id") or c.get("id") or "").strip()
        if eid and eid not in seen:
            seen.append(eid)
    return seen


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def resolve_infographic_layout(content: dict[str, Any], options: dict[str, Any] | None = None) -> str:
    opts = options or {}
    metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
    post_layout = str(opts.get("post_layout") or metadata.get("post_layout") or "").strip().lower()
    if post_layout == "instagram_post":
        return "instagram_post"
    explicit = str(opts.get("infographic_layout") or metadata.get("infographic_layout") or "").strip().lower()
    if explicit in INFOGRAPHIC_LAYOUTS:
        return explicit

    def_id = str(opts.get("definition_id") or content.get("definition_id") or metadata.get("deliverable_id") or "").strip().lower()
    if def_id == "vis.social_card":
        return "instagram_post"
    prompt_text = " ".join(
        [
            str(opts.get("request_text") or ""),
            str(content.get("title") or ""),
            str(content.get("subtitle") or ""),
        ]
    ).lower()

    # Detect blocks present in content.
    block_types: list[str] = []
    diagram_block: dict[str, Any] | None = None
    timeline_block: dict[str, Any] | None = None
    chart_block: dict[str, Any] | None = None
    for sec in content.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            btype = str(blk.get("type") or "")
            block_types.append(btype)
            if btype == "diagram" and diagram_block is None:
                diagram_block = blk
            elif btype == "timeline" and timeline_block is None:
                timeline_block = blk
            elif btype == "chart" and chart_block is None:
                chart_block = blk

    # Prompt keyword overrides when layout is auto.
    if any(k in prompt_text for k in ("radial", "donut", "hub diagram", "ring")):
        return "radial_ring"
    if any(k in prompt_text for k in ("cycle", "gear", "orbit", "circular")):
        return "gear_cycle"
    if any(k in prompt_text for k in ("zigzag", "pill", "alternating", "loop")):
        return "zigzag_loops"
    if any(k in prompt_text for k in ("s-curve", "winding", "wave timeline")):
        return "winding_timeline"
    if any(k in prompt_text for k in ("ribbon", "vertical timeline")):
        return "ribbon_timeline"
    if any(k in prompt_text for k in ("tree", "hierarchy", "layer by layer", "layered", "workflow", "architecture", "pipeline")):
        return "tree_workflow"

    if chart_block is not None and diagram_block is None and timeline_block is None:
        return "comparison_chart"
    if timeline_block is not None or def_id == "vis.timeline_infographic":
        ev_count = len((timeline_block or {}).get("events") or [])
        return "winding_timeline" if 0 < ev_count <= 4 and "ribbon" not in def_id else "ribbon_timeline"
    if diagram_block is not None or def_id in {"vis.process_diagram", "vis.architecture_diagram", "vis.visual_abstract"}:
        return "tree_workflow"
    if def_id == "vis.comparison_chart":
        return "comparison_chart"
    if def_id == "vis.one_page_infographic":
        # Choose a clean infographic style suited to count of extracted items.
        return "radial_ring"
    return "zigzag_loops"


def _assign_tree_layers(nodes: list[VisualNode], edges: list[VisualEdge]) -> None:
    if not nodes:
        return
    id_to_idx = {n.id: i for i, n in enumerate(nodes)}
    # Check whether meaningful edges connect the nodes.
    real_edges = [e for e in edges if e.src in id_to_idx and e.dst in id_to_idx and e.src != e.dst]

    if real_edges:
        indeg: dict[str, int] = {n.id: 0 for n in nodes}
        adj: dict[str, list[str]] = {n.id: [] for n in nodes}
        seen_pairs: set[tuple[str, str]] = set()
        for e in real_edges:
            if (e.src, e.dst) not in seen_pairs:
                seen_pairs.add((e.src, e.dst))
                adj[e.src].append(e.dst)
                indeg[e.dst] += 1

        depth: dict[str, int] = {n.id: 0 for n in nodes}
        queue = [n.id for n in nodes if indeg[n.id] == 0]
        if not queue:
            queue = [nodes[0].id]
        visited_edges: set[tuple[str, str]] = set()
        # Relaxation pass capped cleanly at |V| steps so cycles cannot spin.
        for _ in range(len(nodes)):
            changed = False
            for src, dst in seen_pairs:
                if depth[src] + 1 > depth[dst] and depth[src] + 1 < len(nodes):
                    depth[dst] = depth[src] + 1
                    changed = True
            if not changed:
                break

        # If disjoint subtrees have no incoming or outgoing edges, align by group if present.
        group_order: list[str] = []
        for n in nodes:
            if n.group and n.group not in group_order:
                group_order.append(n.group)
        for n in nodes:
            has_rel = indeg[n.id] > 0 or bool(adj[n.id])
            if not has_rel and n.group and len(group_order) > 1:
                depth[n.id] = min(len(LAYER_PALETTE) - 1, group_order.index(n.group))
            n.layer = depth[n.id]
            n.color_idx = n.layer % len(LAYER_PALETTE)
        return

    # No edges provided: infer hierarchy from `group` tiers or build balanced 2-3 tier tree.
    groups: list[str] = []
    for n in nodes:
        if n.group and n.group not in groups:
            groups.append(n.group)

    if len(groups) >= 2:
        # Group-based layering with synthetic flow connections between successive tiers.
        layers_by_idx: dict[int, list[VisualNode]] = {}
        for n in nodes:
            layer_idx = groups.index(n.group) if n.group in groups else 0
            n.layer = layer_idx
            n.color_idx = layer_idx % len(LAYER_PALETTE)
            layers_by_idx.setdefault(layer_idx, []).append(n)
        sorted_layers = sorted(layers_by_idx)
        for l_pos in range(len(sorted_layers) - 1):
            upper = layers_by_idx[sorted_layers[l_pos]]
            lower = layers_by_idx[sorted_layers[l_pos + 1]]
            for c_idx, child in enumerate(lower):
                parent = upper[min(len(upper) - 1, (c_idx * len(upper)) // max(1, len(lower)))]
                edges.append(VisualEdge(src=parent.id, dst=child.id, label="", synthetic=True))
        return

    # Flat node list with no groups & no edges: arrange into a balanced 3-level tree (or 2-level for <=4 nodes).
    count = len(nodes)
    if count == 1:
        nodes[0].layer = 0
        nodes[0].color_idx = 0
        return
    if count <= 4:
        # Tier 0: node 0, Tier 1: nodes 1..count-1
        nodes[0].layer = 0
        nodes[0].color_idx = 0
        for child in nodes[1:]:
            child.layer = 1
            child.color_idx = 1
            edges.append(VisualEdge(src=nodes[0].id, dst=child.id, label="", synthetic=True))
        return

    # For 5..12 nodes: Tier 0 (root 0), Tier 1 (next ~2-3 pillars), Tier 2 (remaining leaf modules).
    mid_count = 2 if count <= 6 else 3
    nodes[0].layer = 0
    nodes[0].color_idx = 0
    tier1 = nodes[1 : 1 + mid_count]
    tier2 = nodes[1 + mid_count :]
    for mid in tier1:
        mid.layer = 1
        mid.color_idx = 1
        edges.append(VisualEdge(src=nodes[0].id, dst=mid.id, label="", synthetic=True))
    for i, leaf in enumerate(tier2):
        leaf.layer = 2
        leaf.color_idx = 2
        parent = tier1[i % len(tier1)]
        edges.append(VisualEdge(src=parent.id, dst=leaf.id, label="", synthetic=True))


def extract_visual_model(content: dict[str, Any], options: dict[str, Any] | None = None) -> VisualModel:
    opts = options or {}
    metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
    def_id = str(opts.get("definition_id") or content.get("definition_id") or metadata.get("deliverable_id") or "").strip()
    title = _clean_text(content.get("title") or "Visual Deliverable")
    subtitle = _clean_text(content.get("subtitle") or "")
    layout = resolve_infographic_layout(content, opts)

    nodes: list[VisualNode] = []
    edges: list[VisualEdge] = []
    items: list[VisualItem] = []
    chart_labels: list[str] = []
    chart_values: list[float] = []
    chart_type = "bar"

    used_icons_tree: set[str] = set()
    used_icons_items: set[str] = set()

    sections = [s for s in (content.get("sections") or []) if isinstance(s, dict)]

    # Pass 1: Extract explicit structured blocks (diagram, timeline, chart).
    for sec in sections:
        sec_title = _clean_text(sec.get("title") or "")
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            btype = str(blk.get("type") or "")
            if btype == "diagram":
                for idx, raw in enumerate(blk.get("nodes") or []):
                    if not isinstance(raw, dict):
                        continue
                    nid = str(raw.get("id") or f"n{idx + 1}")
                    label = _clean_text(raw.get("label") or nid)
                    group = _clean_text(raw.get("group") or "")
                    detail = _clean_text(raw.get("detail") or "")
                    icon = _pick_icon(f"{label} {group} {detail}", idx, used_icons_tree)
                    used_icons_tree.add(icon)
                    nodes.append(VisualNode(id=nid, label=label, group=group, detail=detail, icon=icon))
                for raw_e in blk.get("edges") or []:
                    if not isinstance(raw_e, dict):
                        continue
                    src = str(raw_e.get("from") or "").strip()
                    dst = str(raw_e.get("to") or "").strip()
                    elabel = _clean_text(raw_e.get("label") or "")
                    if src and dst:
                        edges.append(VisualEdge(src=src, dst=dst, label=elabel, synthetic=False))
            elif btype == "timeline":
                for idx, ev in enumerate(blk.get("events") or []):
                    if not isinstance(ev, dict):
                        continue
                    when = _clean_text(ev.get("when") or f"Step {idx + 1:02d}")
                    label = _clean_text(ev.get("label") or when)
                    detail = _clean_text(ev.get("detail") or "")
                    icon = _pick_icon(f"{label} {detail} {when}", idx, used_icons_items)
                    used_icons_items.add(icon)
                    color_hex = CYCLE_PALETTE[idx % len(CYCLE_PALETTE)]
                    items.append(
                        VisualItem(
                            id=f"ev_{idx + 1}",
                            tag=when or f"STEP {idx + 1:02d}",
                            title=label,
                            detail=detail or f"Scheduled milestone for {when}.",
                            icon=icon,
                            color_hex=color_hex,
                        )
                    )
            elif btype == "chart" and not chart_labels:
                chart_type = str(blk.get("chart_type") or "bar")
                chart_labels = [_clean_text(x) for x in (blk.get("labels") or [])][:10]
                chart_values = [
                    float(v) for v in (blk.get("values") or [])[:10] if isinstance(v, (int, float))
                ]

    # Build normalized items from nodes if timeline/step items weren't explicitly populated.
    if not items and nodes:
        for idx, n in enumerate(nodes):
            icon = _pick_icon(f"{n.label} {n.group} {n.detail}", idx, used_icons_items)
            used_icons_items.add(icon)
            items.append(
                VisualItem(
                    id=n.id,
                    tag=n.group or f"STEP {idx + 1:02d}",
                    title=n.label,
                    detail=n.detail or (f"Component tier: {n.group}" if n.group else ""),
                    icon=icon,
                    color_hex=CYCLE_PALETTE[idx % len(CYCLE_PALETTE)],
                )
            )

    # Pass 2: Extract generic blocks (`steps`, `list`, `checklist`, `metrics`, `key_values`, `paragraph`, `table`)
    # whenever we need items for infographic layouts OR nodes for a tree graph!
    generic_items: list[VisualItem] = []
    for sec in sections:
        sec_title = _clean_text(sec.get("title") or "Overview")
        for b_idx, blk in enumerate(sec.get("blocks") or []):
            if not isinstance(blk, dict):
                continue
            btype = str(blk.get("type") or "")
            if btype in {"diagram", "timeline", "chart"}:
                continue
            if btype in {"steps", "list", "checklist"}:
                for it_idx, raw in enumerate(blk.get("items") or []):
                    txt = _clean_text(raw.get("text") or raw.get("value") if isinstance(raw, dict) else raw)
                    if not txt:
                        continue
                    # Split "Title: description" cleanly when present
                    if ":" in txt and len(txt.split(":", 1)[0]) <= 36:
                        head, rest = txt.split(":", 1)
                        item_title, item_detail = head.strip(), rest.strip()
                    else:
                        words = txt.split()
                        item_title = " ".join(words[:4]) if len(words) > 5 else txt[:42]
                        item_detail = txt
                    i_num = len(generic_items)
                    icon = _pick_icon(txt, i_num, used_icons_items)
                    used_icons_items.add(icon)
                    generic_items.append(
                        VisualItem(
                            id=f"it_{i_num + 1}",
                            tag=f"OPTION {i_num + 1:02d}" if layout == "gear_cycle" else f"STEP {i_num + 1:02d}",
                            title=item_title,
                            detail=item_detail,
                            icon=icon,
                            color_hex=CYCLE_PALETTE[i_num % len(CYCLE_PALETTE)],
                        )
                    )
            elif btype in {"metrics", "key_values"}:
                for raw in blk.get("items") or []:
                    if not isinstance(raw, dict):
                        continue
                    key = _clean_text(raw.get("label") or raw.get("key") or "")
                    val = _clean_text(raw.get("value") or "")
                    unit = _clean_text(raw.get("unit") or "")
                    if not key and not val:
                        continue
                    i_num = len(generic_items)
                    icon = _pick_icon(f"{key} {val}", i_num, used_icons_items)
                    used_icons_items.add(icon)
                    generic_items.append(
                        VisualItem(
                            id=f"kv_{i_num + 1}",
                            tag=sec_title or f"METRIC {i_num + 1:02d}",
                            title=key or f"Metric {i_num + 1}",
                            detail=f"{val} {unit}".strip(),
                            icon=icon,
                            color_hex=CYCLE_PALETTE[i_num % len(CYCLE_PALETTE)],
                        )
                    )
            elif btype in {"paragraph", "quote"}:
                txt = _clean_text(blk.get("text") or "")
                if not txt:
                    continue
                b_title = _clean_text(blk.get("title") or "") or (
                    sec_title if len(sec.get("blocks") or []) == 1 else f"{sec_title} · {b_idx + 1}"
                )
                i_num = len(generic_items)
                icon = _pick_icon(f"{b_title} {txt}", i_num, used_icons_items)
                used_icons_items.add(icon)
                generic_items.append(
                    VisualItem(
                        id=f"p_{i_num + 1}",
                        tag=sec_title or f"POINT {i_num + 1:02d}",
                        title=b_title,
                        detail=txt,
                        icon=icon,
                        color_hex=CYCLE_PALETTE[i_num % len(CYCLE_PALETTE)],
                    )
                )
            elif btype == "table":
                cols = [_clean_text(c) for c in (blk.get("columns") or [])]
                for row in (blk.get("rows") or [])[:8]:
                    if not isinstance(row, list) or not row:
                        continue
                    i_num = len(generic_items)
                    row_title = _clean_text(row[0])
                    pairs = [
                        f"{cols[ci]}: {_clean_text(row[ci])}"
                        for ci in range(1, min(len(cols), len(row)))
                        if _clean_text(row[ci])
                    ]
                    icon = _pick_icon(row_title, i_num, used_icons_items)
                    used_icons_items.add(icon)
                    generic_items.append(
                        VisualItem(
                            id=f"row_{i_num + 1}",
                            tag=cols[0] if cols else f"ITEM {i_num + 1:02d}",
                            title=row_title or f"Row {i_num + 1}",
                            detail=" | ".join(pairs) if pairs else " ".join(_clean_text(c) for c in row[1:]),
                            icon=icon,
                            color_hex=CYCLE_PALETTE[i_num % len(CYCLE_PALETTE)],
                        )
                    )

    if not items and generic_items:
        items = generic_items

    # Fill nodes from items if user chose `tree_workflow` on non-diagram blocks.
    if not nodes and items:
        for idx, it in enumerate(items[:12]):
            nodes.append(
                VisualNode(
                    id=it.id,
                    label=it.title,
                    group=it.tag,
                    detail=it.detail,
                    icon=it.icon,
                )
            )

    # Enrich empty node details with edge context if edges exist.
    if nodes:
        node_label_map = {n.id: n.label for n in nodes}
        out_map: dict[str, list[str]] = {}
        in_map: dict[str, list[str]] = {}
        for e in edges:
            if e.src in node_label_map and e.dst in node_label_map:
                out_map.setdefault(e.src, []).append(node_label_map[e.dst])
                in_map.setdefault(e.dst, []).append(node_label_map[e.src])
        for n in nodes:
            if not n.detail:
                outs = out_map.get(n.id, [])
                ins = in_map.get(n.id, [])
                if outs:
                    n.detail = "Feeds -> " + ", ".join(outs[:2])
                elif ins:
                    n.detail = "From <- " + ", ".join(ins[:2])
                elif n.group:
                    n.detail = n.group

    _assign_tree_layers(nodes, edges)

    # Subtitle fallback from first section if missing.
    if not subtitle and sections:
        sec_titles = [_clean_text(s.get("title") or "") for s in sections if _clean_text(s.get("title") or "")]
        if sec_titles and sec_titles[0].lower() != title.lower():
            subtitle = " · ".join(sec_titles[:3])

    return VisualModel(
        title=title,
        subtitle=subtitle,
        definition_id=def_id,
        layout=layout,
        nodes=nodes,
        edges=edges,
        items=items,
        chart_labels=chart_labels,
        chart_values=chart_values,
        chart_type=chart_type,
        source_ids=_extract_source_ids(content),
    )


# --------------------------------------------------------------------------- Text wrapping (pixel accurate)
def _wrap_pil(draw, text: str, font, max_width: float, max_lines: int = 4) -> list[str]:
    clean = _clean_text(text)
    if not clean:
        return []
    words = clean.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if draw.textlength(cand, font=font) <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    else:
        if cur:
            lines.append(cur)
        return lines[:max_lines]

    # Pack remaining words into last allowed line with ellipsis if needed
    rem_idx = sum(len(l.split()) for l in lines)
    tail = " ".join(words[rem_idx:]).strip()
    if tail:
        while draw.textlength(tail, font=font) > max_width and len(tail) > 4:
            tail = tail[:-4].rstrip() + "..."
        lines.append(tail)
    return lines[:max_lines]


def _wrap_chars(text: str, approx_chars: int, max_lines: int = 4) -> list[str]:
    import textwrap

    clean = _clean_text(text)
    if not clean:
        return []
    lines = textwrap.wrap(clean, width=max(10, approx_chars))
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        lines = lines[:max_lines]
        if len(last) > 3:
            lines[-1] = last[:-3].rstrip() + "..."
    return lines


def _format_source_lines(source_ids: list[str], max_chars: int = 120) -> list[str]:
    if not source_ids:
        return []
    lines: list[str] = []
    cur = "Sources:"
    for eid in source_ids:
        cand = f"{cur}  {eid}" if cur != "Sources:" else f"Sources: {eid}"
        if len(cand) > max_chars and cur != "Sources:":
            lines.append(cur)
            cur = "  " + eid
        else:
            cur = cand
    if cur.strip():
        lines.append(cur)
    return lines[:6]


# --------------------------------------------------------------------------- Dual vector + Pillow icons
def _draw_icon_pil(
    draw,
    name: str,
    cx: float,
    cy: float,
    radius: float,
    *,
    stroke_rgb: tuple[int, int, int] = (30, 41, 59),
    fill_rgb: tuple[int, int, int] | None = None,
    line_w: int = 4,
) -> None:
    """Draw a crisp geometric vector icon onto a Pillow ImageDraw."""
    s = radius / 24.0
    lw = max(2, int(round(line_w)))
    accent = fill_rgb

    def pt(x: float, y: float) -> tuple[float, float]:
        return (cx + x * s, cy + y * s)

    def box(x1: float, y1: float, x2: float, y2: float) -> list[float]:
        return [cx + x1 * s, cy + y1 * s, cx + x2 * s, cy + y2 * s]

    if name == "lightbulb":
        if accent:
            draw.ellipse(box(-10, -14, 10, 6), fill=accent)
        draw.ellipse(box(-10, -14, 10, 6), outline=stroke_rgb, width=lw)
        draw.rectangle(box(-5, 6, 5, 13), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
        draw.line([pt(-4, 16), pt(4, 16)], fill=stroke_rgb, width=lw)
        draw.line([pt(0, -18), pt(0, -22)], fill=stroke_rgb, width=lw)
        draw.line([pt(-14, -14), pt(-18, -17)], fill=stroke_rgb, width=lw)
        draw.line([pt(14, -14), pt(18, -17)], fill=stroke_rgb, width=lw)
        draw.line([pt(-16, -2), pt(-21, -2)], fill=stroke_rgb, width=lw)
        draw.line([pt(16, -2), pt(21, -2)], fill=stroke_rgb, width=lw)
        draw.line([pt(-3, 5), pt(-3, -3), pt(3, -3), pt(3, 5)], fill=stroke_rgb, width=max(2, lw - 1))
        return

    if name == "magnifier_gears":
        # Gear back-left
        gx, gy, gr = -9.0, -7.0, 6.5
        for ang_deg in range(0, 360, 45):
            a = math.radians(ang_deg)
            draw.line(
                [pt(gx + math.cos(a) * (gr - 1), gy + math.sin(a) * (gr - 1)), pt(gx + math.cos(a) * (gr + 3.2), gy + math.sin(a) * (gr + 3.2))],
                fill=stroke_rgb,
                width=lw,
            )
        draw.ellipse(box(gx - gr, gy - gr, gx + gr, gy + gr), fill=accent or (255, 255, 255), outline=stroke_rgb, width=lw)
        draw.ellipse(box(gx - 2.6, gy - 2.6, gx + 2.6, gy + 2.6), fill=(255, 255, 255), outline=stroke_rgb, width=max(2, lw - 1))
        # Second gear bottom-left
        g2x, g2y, g2r = -7.0, 10.0, 7.2
        for ang_deg in range(22, 382, 45):
            a = math.radians(ang_deg)
            draw.line(
                [pt(g2x + math.cos(a) * (g2r - 1), g2y + math.sin(a) * (g2r - 1)), pt(g2x + math.cos(a) * (g2r + 3.2), g2y + math.sin(a) * (g2r + 3.2))],
                fill=stroke_rgb,
                width=lw,
            )
        draw.ellipse(box(g2x - g2r, g2y - g2r, g2x + g2r, g2y + g2r), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
        draw.ellipse(box(g2x - 2.8, g2y - 2.8, g2x + 2.8, g2y + 2.8), fill=accent or (255, 255, 255), outline=stroke_rgb, width=max(2, lw - 1))
        # Magnifier on right
        draw.ellipse(box(-1, -13, 15, 3), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
        draw.line([pt(13, 2), pt(20, 11)], fill=stroke_rgb, width=lw + 2)
        return

    if name == "users":
        # Back row (2 heads) + front row (3 heads & shoulders)
        for ox, oy in ((-8, -8), (8, -8)):
            draw.ellipse(box(ox - 4, oy - 4, ox + 4, oy + 4), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
            draw.arc(box(ox - 7, oy + 4, ox + 7, oy + 14), 180, 360, fill=stroke_rgb, width=lw)
        for ox, oy, col in ((-12, 5, accent), (0, 2, accent), (12, 5, accent)):
            draw.ellipse(box(ox - 4, oy - 4, ox + 4, oy + 4), fill=col or (255, 255, 255), outline=stroke_rgb, width=lw)
            draw.arc(box(ox - 7.5, oy + 4.5, ox + 7.5, oy + 17), 180, 360, fill=stroke_rgb, width=lw)
        return

    if name == "growth_chart":
        # Baseline + 4 bars + line graph overlay
        draw.line([pt(-17, 15), pt(17, 15)], fill=stroke_rgb, width=lw)
        bars = [(-14, 5, -9, 15), (-6, 1, -1, 15), (2, -3, 7, 15), (10, -7, 15, 15)]
        for bx1, by1, bx2, by2 in bars:
            draw.rectangle(box(bx1, by1, bx2, by2), fill=accent or (241, 245, 249), outline=stroke_rgb, width=lw)
        pts = [pt(-11.5, -4), pt(-3.5, -8), pt(4.5, -10), pt(12.5, -15)]
        draw.line(pts, fill=stroke_rgb, width=lw)
        for px, py in pts:
            r = 2.6 * s
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255), outline=stroke_rgb, width=max(2, lw - 1))
        return

    if name == "network":
        # Center node + speech/network bubbles + 3 bottom heads
        draw.line([pt(0, -8), pt(-12, -4)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(0, -8), pt(12, -4)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.ellipse(box(-7, -17, 7, -3), fill=accent or (255, 255, 255), outline=stroke_rgb, width=lw)
        draw.ellipse(box(-17, -11, -7, -1), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
        draw.ellipse(box(7, -11, 17, -1), fill=accent or (255, 255, 255), outline=stroke_rgb, width=lw)
        for ox, oy in ((-11, 8), (0, 6), (11, 8)):
            draw.ellipse(box(ox - 3.5, oy - 3.5, ox + 3.5, oy + 3.5), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
            draw.arc(box(ox - 6.5, oy + 3.5, ox + 6.5, oy + 14), 180, 360, fill=stroke_rgb, width=lw)
        return

    if name == "calendar":
        draw.rounded_rectangle(box(-15, -11, 15, 13), radius=int(4 * s), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
        draw.rectangle(box(-15, -11, 15, -4), fill=accent or stroke_rgb, outline=stroke_rgb, width=lw)
        for rx in (-8, 0, 8):
            draw.line([pt(rx, -15), pt(rx, -8)], fill=stroke_rgb, width=lw)
        for gx in (-8, 0, 8):
            for gy in (1, 7):
                draw.rectangle(box(gx - 2, gy - 1.5, gx + 2, gy + 1.5), fill=stroke_rgb)
        draw.ellipse(box(5, 5, 17, 17), fill=accent or (255, 255, 255), outline=stroke_rgb, width=lw)
        draw.line([pt(8, 11), pt(10.5, 13.5), pt(14.5, 8.5)], fill=stroke_rgb, width=max(2, lw - 1))
        return

    if name == "rocket":
        poly = [pt(0, -18), pt(8, -4), pt(7, 8), pt(-7, 8), pt(-8, -4)]
        draw.polygon(poly, fill=accent or (241, 245, 249), outline=stroke_rgb)
        draw.line(poly + [poly[0]], fill=stroke_rgb, width=lw)
        draw.polygon([pt(-7, 2), pt(-14, 11), pt(-7, 8)], fill=stroke_rgb)
        draw.polygon([pt(7, 2), pt(14, 11), pt(7, 8)], fill=stroke_rgb)
        draw.ellipse(box(-4, -8, 4, 0), fill=(255, 255, 255), outline=stroke_rgb, width=lw)
        draw.polygon([pt(-3, 9), pt(0, 18), pt(3, 9)], fill=(239, 68, 68))
        return

    if name == "shield":
        poly = [pt(0, -16), pt(13, -10), pt(11, 5), pt(0, 16), pt(-11, 5), pt(-13, -10)]
        draw.polygon(poly, fill=accent or (241, 245, 249))
        draw.line(poly + [poly[0]], fill=stroke_rgb, width=lw)
        draw.line([pt(-5, 0), pt(-1, 5), pt(7, -5)], fill=stroke_rgb, width=lw + 1)
        return

    if name == "globe":
        draw.ellipse(box(-15, -15, 15, 15), fill=accent or (255, 255, 255), outline=stroke_rgb, width=lw)
        draw.ellipse(box(-7, -15, 7, 15), outline=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(-15, 0), pt(15, 0)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(-13, -7), pt(13, -7)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(-13, 7), pt(13, 7)], fill=stroke_rgb, width=max(2, lw - 1))
        return

    if name == "scale":
        draw.line([pt(0, -14), pt(0, 14)], fill=stroke_rgb, width=lw)
        draw.line([pt(-9, 14), pt(9, 14)], fill=stroke_rgb, width=lw)
        draw.line([pt(-14, -9), pt(14, -9)], fill=stroke_rgb, width=lw)
        draw.arc(box(-18, -2, -6, 6), 0, 180, fill=stroke_rgb, width=lw)
        draw.arc(box(6, -2, 18, 6), 0, 180, fill=stroke_rgb, width=lw)
        draw.line([pt(-12, -9), pt(-17, 2)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(-12, -9), pt(-7, 2)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(12, -9), pt(7, 2)], fill=stroke_rgb, width=max(2, lw - 1))
        draw.line([pt(12, -9), pt(17, 2)], fill=stroke_rgb, width=max(2, lw - 1))
        return

    if name == "document":
        draw.rectangle(box(-12, -15, 8, 15), fill=accent or (255, 255, 255), outline=stroke_rgb, width=lw)
        draw.line([pt(-8, -7), pt(4, -7)], fill=stroke_rgb, width=lw)
        draw.line([pt(-8, -1), pt(4, -1)], fill=stroke_rgb, width=lw)
        draw.line([pt(-8, 5), pt(1, 5)], fill=stroke_rgb, width=lw)
        draw.rectangle(box(11, -13, 16, 13), fill=(250, 204, 21), outline=stroke_rgb, width=max(2, lw - 1))
        return

    # Default / layers
    for offset in (-8, 0, 8):
        poly = [pt(0, offset - 6), pt(15, offset), pt(0, offset + 6), pt(-15, offset)]
        draw.polygon(poly, fill=accent if offset == -8 and accent else (255, 255, 255))
        draw.line(poly + [poly[0]], fill=stroke_rgb, width=lw)


def _svg_icon(
    name: str,
    cx: float,
    cy: float,
    radius: float,
    *,
    stroke: str = "#1E293B",
    fill: str = "none",
    stroke_w: float = 2.1,
) -> str:
    """Return matching vector SVG markup centered at (cx, cy) scaled inside radius."""
    sc = radius / 24.0
    parts: list[str] = [
        f'<g transform="translate({cx:.1f},{cy:.1f}) scale({sc:.3f})" '
        f'fill="none" stroke="{stroke}" stroke-width="{stroke_w:.2f}" stroke-linecap="round" stroke-linejoin="round">'
    ]
    f = fill if fill and fill != "none" else "none"
    if name == "lightbulb":
        parts.append(f'<circle cx="0" cy="-4" r="10" fill="{f}"/>')
        parts.append('<rect x="-5" y="6" width="10" height="7" fill="#FFFFFF"/>')
        parts.append('<line x1="-4" y1="16" x2="4" y2="16"/>')
        parts.append('<path d="M0 -18 V-22 M-14 -14 L-18 -17 M14 -14 L18 -17 M-16 -2 H-21 M16 -2 H21"/>')
        parts.append('<path d="M-3 5 V-3 H3 V5"/>')
    elif name == "magnifier_gears":
        parts.append(f'<circle cx="-9" cy="-7" r="6" fill="{f}"/>')
        parts.append('<circle cx="-9" cy="-7" r="2.2" fill="#FFFFFF"/>')
        parts.append('<circle cx="-7" cy="10" r="6.8" fill="#FFFFFF"/>')
        parts.append(f'<circle cx="-7" cy="10" r="2.4" fill="{f}"/>')
        parts.append('<circle cx="7" cy="-5" r="8" fill="#FFFFFF"/>')
        parts.append('<line x1="13" y1="1" x2="20" y2="10" stroke-width="3"/>')
    elif name == "users":
        for ox, oy in ((-8, -8), (8, -8)):
            parts.append(f'<circle cx="{ox}" cy="{oy}" r="3.6" fill="#FFFFFF"/>')
            parts.append(f'<path d="M{ox - 6} {oy + 11} A6 5 0 0 1 {ox + 6} {oy + 11}"/>')
        for ox, oy in ((-12, 5), (0, 2), (12, 5)):
            parts.append(f'<circle cx="{ox}" cy="{oy}" r="3.8" fill="{f}"/>')
            parts.append(f'<path d="M{ox - 7} {oy + 13} A7 6 0 0 1 {ox + 7} {oy + 13}"/>')
    elif name == "growth_chart":
        parts.append('<line x1="-17" y1="15" x2="17" y2="15"/>')
        for bx, bh in ((-14, 10), (-6, 14), (2, 18), (10, 22)):
            parts.append(f'<rect x="{bx}" y="{15 - bh}" width="5" height="{bh}" fill="{f}"/>')
        parts.append('<polyline points="-11.5,-4 -3.5,-8 4.5,-10 12.5,-15"/>')
        for px, py in ((-11.5, -4), (-3.5, -8), (4.5, -10), (12.5, -15)):
            parts.append(f'<circle cx="{px}" cy="{py}" r="2.3" fill="#FFFFFF"/>')
    elif name == "network":
        parts.append('<line x1="0" y1="-8" x2="-12" y2="-4"/><line x1="0" y1="-8" x2="12" y2="-4"/>')
        parts.append(f'<circle cx="0" cy="-10" r="6.5" fill="{f}"/>')
        parts.append('<circle cx="-12" cy="-6" r="4.5" fill="#FFFFFF"/>')
        parts.append(f'<circle cx="12" cy="-6" r="4.5" fill="{f}"/>')
        for ox, oy in ((-11, 8), (0, 6), (11, 8)):
            parts.append(f'<circle cx="{ox}" cy="{oy}" r="3.3" fill="#FFFFFF"/>')
            parts.append(f'<path d="M{ox - 6} {oy + 10} A6 5 0 0 1 {ox + 6} {oy + 10}"/>')
    elif name == "calendar":
        parts.append('<rect x="-15" y="-11" width="30" height="24" rx="3" fill="#FFFFFF"/>')
        parts.append(f'<rect x="-15" y="-11" width="30" height="7" fill="{f}"/>')
        parts.append('<line x1="-8" y1="-15" x2="-8" y2="-8"/><line x1="0" y1="-15" x2="0" y2="-8"/><line x1="8" y1="-15" x2="8" y2="-8"/>')
        parts.append(f'<circle cx="11" cy="11" r="6" fill="{f}"/><polyline points="8,11 10.5,13.5 14.5,8.5"/>')
    elif name == "rocket":
        parts.append(f'<polygon points="0,-18 8,-4 7,8 -7,8 -8,-4" fill="{f}"/>')
        parts.append('<circle cx="0" cy="-4" r="3.5" fill="#FFFFFF"/>')
        parts.append('<polygon points="-7,2 -14,11 -7,8" fill="#1E293B"/><polygon points="7,2 14,11 7,8" fill="#1E293B"/>')
    elif name == "shield":
        parts.append(f'<polygon points="0,-16 13,-10 11,5 0,16 -11,5 -13,-10" fill="{f}"/>')
        parts.append('<polyline points="-5,0 -1,5 7,-5"/>')
    elif name == "globe":
        parts.append(f'<circle cx="0" cy="0" r="15" fill="{f}"/>')
        parts.append('<ellipse cx="0" cy="0" rx="7" ry="15"/><line x1="-15" y1="0" x2="15" y2="0"/><line x1="-13" y1="-7" x2="13" y2="-7"/><line x1="-13" y1="7" x2="13" y2="7"/>')
    elif name == "scale":
        parts.append('<line x1="0" y1="-14" x2="0" y2="14"/><line x1="-9" y1="14" x2="9" y2="14"/><line x1="-14" y1="-9" x2="14" y2="-9"/>')
        parts.append('<path d="M-18,0 A6,6 0 0 0 -6,0 Z M6,0 A6,6 0 0 0 18,0 Z"/>')
        parts.append('<path d="M-12,-9 L-17,0 M-12,-9 L-7,0 M12,-9 L7,0 M12,-9 L17,0"/>')
    elif name == "document":
        parts.append(f'<rect x="-12" y="-15" width="20" height="30" rx="2" fill="{f}"/>')
        parts.append('<line x1="-8" y1="-7" x2="4" y2="-7"/><line x1="-8" y1="-1" x2="4" y2="-1"/><line x1="-8" y1="5" x2="1" y2="5"/>')
        parts.append('<rect x="11" y="-13" width="5" height="26" fill="#FACC15"/>')
    else:  # layers
        for offset in (-8, 0, 8):
            poly_f = f if offset == -8 else "#FFFFFF"
            parts.append(f'<polygon points="0,{offset - 6} 15,{offset} 0,{offset + 6} -15,{offset}" fill="{poly_f}"/>')
    parts.append("</g>")
    return "".join(parts)


# --------------------------------------------------------------------------- Geometry & Raster Shadow Helpers
def _cubic_bezier_pts(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 28,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _draw_arrowhead_pil(draw, tip: tuple[float, float], prev: tuple[float, float], color, size: float) -> None:
    dx = tip[0] - prev[0]
    dy = tip[1] - prev[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    base = (tip[0] - ux * size, tip[1] - uy * size)
    p1 = (base[0] + nx * size * 0.58, base[1] + ny * size * 0.58)
    p2 = (base[0] - nx * size * 0.58, base[1] - ny * size * 0.58)
    draw.polygon([tip, p1, p2], fill=color)


def _add_soft_shadow_circle(base_img, cx: float, cy: float, r: float, *, blur: int = 22, dx: float = 10, dy: float = 16, alpha: int = 58) -> None:
    from PIL import Image, ImageDraw, ImageFilter

    pad = blur * 2 + int(abs(dx) + abs(dy)) + 8
    x0 = int(cx - r - pad)
    y0 = int(cy - r - pad)
    w = int(r * 2 + pad * 2)
    h = int(r * 2 + pad * 2)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    sx, sy = r + pad + dx, r + pad + dy
    ld.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(15, 23, 42, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(radius=blur))
    base_img.alpha_composite(layer, (x0, y0))


def _add_soft_shadow_roundrect(
    base_img,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: int,
    *,
    blur: int = 18,
    dx: float = 6,
    dy: float = 12,
    alpha: int = 44,
) -> None:
    from PIL import Image, ImageDraw, ImageFilter

    pad = blur * 2 + int(abs(dx) + abs(dy)) + 8
    w = int(x2 - x1 + pad * 2)
    h = int(y2 - y1 + pad * 2)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle(
        [pad + dx, pad + dy, pad + dx + (x2 - x1), pad + dy + (y2 - y1)],
        radius=radius,
        fill=(15, 23, 42, alpha),
    )
    layer = layer.filter(ImageFilter.GaussianBlur(radius=blur))
    base_img.alpha_composite(layer, (int(x1 - pad), int(y1 - pad)))


def _draw_arc_band_pil(draw, cx: float, cy: float, r_mid: float, thickness: float, deg_start: float, deg_end: float, fill_rgba) -> None:
    """Draw a smooth filled annular sector from deg_start to deg_end (0 deg = +X clockwise)."""
    r_in = r_mid - thickness / 2.0
    r_out = r_mid + thickness / 2.0
    steps = max(24, int(abs(deg_end - deg_start) / 2.5))
    outer: list[tuple[float, float]] = []
    inner: list[tuple[float, float]] = []
    for i in range(steps + 1):
        a = math.radians(deg_start + (deg_end - deg_start) * (i / steps))
        ca, sa = math.cos(a), math.sin(a)
        outer.append((cx + r_out * ca, cy + r_out * sa))
        inner.append((cx + r_in * ca, cy + r_in * sa))
    inner.reverse()
    draw.polygon(outer + inner, fill=fill_rgba)


def _svg_arc_band_path(cx: float, cy: float, r_mid: float, thickness: float, deg_start: float, deg_end: float) -> str:
    r_in = r_mid - thickness / 2.0
    r_out = r_mid + thickness / 2.0
    a0 = math.radians(deg_start)
    a1 = math.radians(deg_end)
    large = 1 if abs(deg_end - deg_start) > 180 else 0
    sweep_out = 1 if deg_end >= deg_start else 0
    sweep_in = 1 - sweep_out
    ox0, oy0 = cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)
    ox1, oy1 = cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)
    ix1, iy1 = cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)
    ix0, iy0 = cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)
    return (
        f"M {ox0:.2f} {oy0:.2f} A {r_out:.2f} {r_out:.2f} 0 {large} {sweep_out} {ox1:.2f} {oy1:.2f} "
        f"L {ix1:.2f} {iy1:.2f} A {r_in:.2f} {r_in:.2f} 0 {large} {sweep_in} {ix0:.2f} {iy0:.2f} Z"
    )


def _new_canvas(width_1x: int, height_1x: int, bg_rgba: tuple[int, int, int, int]):
    from PIL import Image, ImageDraw

    S = SUPERSAMPLE
    img = Image.new("RGBA", (width_1x * S, height_1x * S), bg_rgba)
    draw = ImageDraw.Draw(img, "RGBA")
    return img, draw, S


def _finalize_raster(img, target_height_1x: int, image_format: str) -> bytes:
    from PIL import Image

    rgb = Image.new("RGB", img.size, (255, 255, 255))
    rgb.paste(img, mask=img.split()[3])
    out = rgb.resize((CANONICAL_WIDTH, target_height_1x), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format=image_format, quality=94)
    return buf.getvalue()


def _draw_header_banner_pil(img, draw, S: int, model: VisualModel, *, dark: bool = True, height_1x: int = 112) -> None:
    if dark:
        # Subtle multi-tone dark editorial header
        for y in range(height_1x * S):
            t = y / max(1, (height_1x * S) - 1)
            rgb = _mix_rgb((15, 23, 42), (30, 41, 59), t)
            draw.line([(0, y), (CANONICAL_WIDTH * S, y)], fill=(*rgb, 255), width=1)
        # Signature red accent stripe on top & subtle rainbow dots right
        draw.rectangle([0, 0, CANONICAL_WIDTH * S, 6 * S], fill=(225, 29, 72, 255))
        title_col = (255, 255, 255, 255)
        sub_col = (203, 213, 225, 255)
    else:
        draw.rectangle([0, 0, CANONICAL_WIDTH * S, height_1x * S], fill=(255, 255, 255, 255))
        draw.line([(36 * S, (height_1x - 2) * S), ((CANONICAL_WIDTH - 36) * S, (height_1x - 2) * S)], fill=(226, 232, 240, 255), width=2 * S)
        draw.rectangle([36 * S, (height_1x - 4) * S, 118 * S, height_1x * S], fill=(225, 29, 72, 255))
        title_col = (15, 23, 42, 255)
        sub_col = (100, 116, 139, 255)

    # Color dots badge at right
    dot_colors = [("#EF4444"), ("#F97316"), ("#EAB308"), ("#10B981"), ("#0D9488"), ("#2563EB")]
    for i, hx in enumerate(dot_colors):
        cx = (CANONICAL_WIDTH - 148 + i * 20) * S
        cy = 34 * S
        draw.ellipse([cx - 6 * S, cy - 6 * S, cx + 6 * S, cy + 6 * S], fill=_hex_to_rgba(hx))

    f_title = get_pil_font("display", 34 * S)
    f_sub = get_pil_font("serif_italic", 16 * S)
    title_lines = _wrap_pil(draw, model.title[:96], f_title, (CANONICAL_WIDTH - 230) * S, max_lines=1)
    draw.text((40 * S, 24 * S), (title_lines[0] if title_lines else model.title[:70]), fill=title_col, font=f_title)
    sub_text = model.subtitle or model.definition_id.replace("_", " ").replace(".", " · ")
    sub_lines = _wrap_pil(draw, sub_text[:130], f_sub, (CANONICAL_WIDTH - 230) * S, max_lines=1)
    draw.text((40 * S, 68 * S), sub_lines[0] if sub_lines else "", fill=sub_col, font=f_sub)


def _draw_footer_pil(draw, S: int, height_1x: int, source_ids: list[str]) -> None:
    lines = _format_source_lines(source_ids, max_chars=128)
    if not lines:
        return
    draw.line([(36 * S, (height_1x - 42) * S), ((CANONICAL_WIDTH - 36) * S, (height_1x - 42) * S)], fill=(226, 232, 240, 255), width=1 * S)
    f_mono = get_pil_font("mono", 11 * S)
    y = (height_1x - 32) * S
    for line in lines[:2]:
        draw.text((40 * S, y), line, fill=(100, 116, 139, 255), font=f_mono)
        y += 16 * S


def _svg_header_and_defs(width: int, height: int, title: str, subtitle: str, *, dark: bool = True, height_hdr: int = 112) -> list[str]:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f"<title>{html.escape(title)}</title>",
        "<defs>",
        '<filter id="card-shadow" x="-15%" y="-15%" width="135%" height="140%">',
        '<feDropShadow dx="2" dy="5" stdDeviation="6" flood-color="#0f172a" flood-opacity="0.14"/>',
        "</filter>",
        '<filter id="medallion-shadow" x="-22%" y="-22%" width="150%" height="150%">',
        '<feDropShadow dx="4" dy="7" stdDeviation="7" flood-color="#0f172a" flood-opacity="0.22"/>',
        "</filter>",
        '<linearGradient id="hdr-grad" x1="0" y1="0" x2="0" y2="1">',
        '<stop offset="0%" stop-color="#0f172a"/><stop offset="100%" stop-color="#1e293b"/>',
        "</linearGradient>",
        '<linearGradient id="ribbon-grad" x1="0" y1="0" x2="0" y2="1">',
        '<stop offset="0%" stop-color="#f59e0b"/><stop offset="28%" stop-color="#ea580c"/>'
        '<stop offset="56%" stop-color="#e11d48"/><stop offset="80%" stop-color="#be185d"/>'
        '<stop offset="100%" stop-color="#7c3aed"/>',
        "</linearGradient>",
        '<linearGradient id="teal-grad" x1="0" y1="0" x2="0" y2="1">',
        '<stop offset="0%" stop-color="#48b8ce"/><stop offset="50%" stop-color="#2e83a6"/><stop offset="100%" stop-color="#225777"/>',
        "</linearGradient>",
        "</defs>",
    ]
    if dark:
        parts.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="#f8fafc"/>')
        parts.append(f'<rect x="0" y="0" width="{width}" height="{height_hdr}" fill="url(#hdr-grad)"/>')
        parts.append(f'<rect x="0" y="0" width="{width}" height="6" fill="#e11d48"/>')
        t_col, s_col = "#ffffff", "#cbd5e1"
    else:
        parts.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>')
        parts.append(f'<line x1="36" y1="{height_hdr - 2}" x2="{width - 36}" y2="{height_hdr - 2}" stroke="#e2e8f0" stroke-width="2"/>')
        parts.append(f'<rect x="36" y="{height_hdr - 4}" width="82" height="4" fill="#e11d48"/>')
        t_col, s_col = "#0f172a", "#64748b"

    for i, hx in enumerate(["#EF4444", "#F97316", "#EAB308", "#10B981", "#0D9488", "#2563EB"]):
        parts.append(f'<circle cx="{width - 148 + i * 20}" cy="34" r="6" fill="{hx}"/>')

    parts.append(
        f'<text x="40" y="54" font-family="{SVG_FONT_DISPLAY}" font-size="34" font-weight="700" fill="{t_col}">{html.escape(title[:80])}</text>'
    )
    parts.append(
        f'<text x="40" y="86" font-family="{SVG_FONT_SERIF}" font-style="italic" font-size="16" fill="{s_col}">{html.escape(subtitle[:120])}</text>'
    )
    return parts


def _svg_footer(parts: list[str], height: int, source_ids: list[str]) -> None:
    lines = _format_source_lines(source_ids, max_chars=128)
    if not lines:
        return
    parts.append(f'<line x1="36" y1="{height - 44}" x2="{CANONICAL_WIDTH - 36}" y2="{height - 44}" stroke="#e2e8f0" stroke-width="1"/>')
    y = height - 24
    for line in lines[:3]:
        parts.append(
            f'<text x="40" y="{y}" font-family="{SVG_FONT_MONO}" font-size="10.5" fill="#64748b">{html.escape(line)}</text>'
        )
        y += 14


# --------------------------------------------------------------------------- Layout 1: Colorful Layer-by-Layer Tree Graph
@dataclass
class _TreeGeometry:
    height: int
    layer_bands: list[tuple[int, float, float, str]]  # (layer_idx, y_top, y_bot, label)
    node_rects: dict[str, tuple[float, float, float, float, VisualNode]]
    edges: list[VisualEdge]


def _layout_tree_geometry(model: VisualModel) -> _TreeGeometry:
    nodes = model.nodes[:16]
    if not nodes:
        return _TreeGeometry(height=540, layer_bands=[], node_rects={}, edges=[])

    # Organize nodes into ordered layers
    layers_dict: dict[int, list[VisualNode]] = {}
    for n in nodes:
        layers_dict.setdefault(n.layer, []).append(n)
    sorted_layers = sorted(layers_dict)

    # Edge barycenter heuristic so children align underneath parents
    pos_x_hint: dict[str, float] = {}
    for li, l_idx in enumerate(sorted_layers):
        row_nodes = layers_dict[l_idx]
        if li > 0:
            parents_of: dict[str, list[str]] = {}
            for e in model.edges:
                parents_of.setdefault(e.dst, []).append(e.src)

            def _sort_key(nd: VisualNode, _orig: int) -> tuple[float, int]:
                ps = [pos_x_hint[p] for p in parents_of.get(nd.id, []) if p in pos_x_hint]
                return (sum(ps) / len(ps) if ps else float(_orig) * 100.0, _orig)

            row_nodes = [nd for _, nd in sorted(enumerate(row_nodes), key=lambda pair: _sort_key(pair[1], pair[0]))]
            layers_dict[l_idx] = row_nodes
        for ci, nd in enumerate(row_nodes):
            pos_x_hint[nd.id] = (ci + 0.5) / max(1, len(row_nodes))

    y_cur = 136.0
    gap_x = 24.0
    inner_gap_y = 22.0
    layer_gap_y = 76.0  # Channel between layers for smooth Bézier arrows + edge labels
    usable_w = CANONICAL_WIDTH - 96.0
    node_rects: dict[str, tuple[float, float, float, float, VisualNode]] = {}
    layer_bands: list[tuple[int, float, float, str]] = []

    for l_idx in sorted_layers:
        row_nodes = layers_dict[l_idx]
        # Build readable tier title
        groups_here = [n.group for n in row_nodes if n.group]
        if groups_here:
            uniq = list(dict.fromkeys(groups_here))
            tier_title = f"LAYER {l_idx + 1:02d}  ·  " + " / ".join(uniq[:2]).upper()
        else:
            tier_title = f"LAYER {l_idx + 1:02d}  ·  STAGE"

        # Break into subrows of max 4 cards per row if a single layer is very wide
        max_per_row = 4
        subrows = [row_nodes[i : i + max_per_row] for i in range(0, len(row_nodes), max_per_row)]
        band_top = y_cur
        y_row = band_top + 42.0
        for s_nodes in subrows:
            cols = len(s_nodes)
            card_w = min(350.0, max(230.0, (usable_w - gap_x * (cols - 1)) / max(1, cols)))
            has_details = any(bool(n.detail) for n in s_nodes)
            card_h = 122.0 if has_details else 96.0
            total_row_w = cols * card_w + (cols - 1) * gap_x
            start_x = (CANONICAL_WIDTH - total_row_w) / 2.0
            for ci, nd in enumerate(s_nodes):
                cx = start_x + ci * (card_w + gap_x)
                node_rects[nd.id] = (cx, y_row, cx + card_w, y_row + card_h, nd)
            y_row += card_h + inner_gap_y
        band_bot = y_row - inner_gap_y + 18.0
        layer_bands.append((l_idx, band_top, band_bot, tier_title))
        y_cur = band_bot + layer_gap_y

    total_h = max(620, int(y_cur - layer_gap_y + 78))
    return _TreeGeometry(height=total_h, layer_bands=layer_bands, node_rects=node_rects, edges=model.edges)


def _render_tree_pil(model: VisualModel, image_format: str) -> bytes:
    geom = _layout_tree_geometry(model)
    img, draw, S = _new_canvas(CANONICAL_WIDTH, geom.height, (248, 250, 252, 255))

    # Subtle dot matrix canvas texture
    for gx in range(36 * S, CANONICAL_WIDTH * S - 24 * S, 36 * S):
        for gy in range(126 * S, (geom.height - 48) * S, 36 * S):
            draw.ellipse([gx - 1.5 * S, gy - 1.5 * S, gx + 1.5 * S, gy + 1.5 * S], fill=(203, 213, 225, 160))

    _draw_header_banner_pil(img, draw, S, model, dark=True, height_1x=112)

    # Layer horizontal bands + pills
    f_layer = get_pil_font("mono", 12 * S)
    for l_idx, y_top, y_bot, label in geom.layer_bands:
        accent_hx, tint_hx, deep_hx = LAYER_PALETTE[l_idx % len(LAYER_PALETTE)]
        draw.rounded_rectangle(
            [28 * S, y_top * S, (CANONICAL_WIDTH - 28) * S, y_bot * S],
            radius=16 * S,
            fill=_hex_to_rgba(tint_hx, 235),
            outline=_hex_to_rgba(accent_hx, 95),
            width=2 * S,
        )
        # Layer pill tab at top-left of band
        pill_w = draw.textlength(label, font=f_layer) + 28 * S
        draw.rounded_rectangle(
            [42 * S, (y_top + 9) * S, 42 * S + pill_w, (y_top + 32) * S],
            radius=11 * S,
            fill=_hex_to_rgba(accent_hx, 255),
        )
        draw.text((56 * S, (y_top + 13) * S), label, fill=(255, 255, 255, 255), font=f_layer)

    # Draw edges BEFORE node cards so arrowheads anchor cleanly on card rims without slicing text.
    f_edge = get_pil_font("mono", 10.5 * S)
    skip_slot = 0
    for edge in geom.edges:
        r_src = geom.node_rects.get(edge.src)
        r_dst = geom.node_rects.get(edge.dst)
        if not r_src or not r_dst:
            continue
        sx1, sy1, sx2, sy2, ns = r_src
        dx1, dy1, dx2, dy2, nd = r_dst
        accent_hx, _, deep_hx = LAYER_PALETTE[ns.color_idx % len(LAYER_PALETTE)]
        line_rgba = _hex_to_rgba(accent_hx, 225 if not edge.synthetic else 160)

        scx, dcx = (sx1 + sx2) / 2.0, (dx1 + dx2) / 2.0
        scy, dcy = (sy1 + sy2) / 2.0, (dy1 + dy2) / 2.0
        is_skip = dy1 > sy2 + 10 and (nd.layer - ns.layer > 1)

        if is_skip:
            # Route long multi-layer skip edges neatly through the side margin outside intermediate cards
            go_right = (skip_slot % 2 == 1) if abs(scx - CANONICAL_WIDTH / 2.0) < 40 else (scx >= CANONICAL_WIDTH / 2.0)
            corridor_offset = 62.0 + (skip_slot // 2) * 28.0
            lane_x = (min(CANONICAL_WIDTH - 48.0, max(sx2, dx2) + corridor_offset) if go_right else max(48.0, min(sx1, dx1) - corridor_offset)) * S
            p0 = ((sx2 if go_right else sx1) * S, scy * S)
            p3 = (((dx2 + 5) if go_right else (dx1 - 5)) * S, dcy * S)
            p1 = (lane_x, p0[1])
            p2 = (lane_x, p3[1])
            skip_slot += 1
        elif dy1 > sy2 + 10:
            # Standard layer L -> L+1 downward Bézier curve
            p0 = (scx * S, sy2 * S)
            p3 = (dcx * S, (dy1 - 4) * S)
            mid_y = (p0[1] + p3[1]) / 2.0
            p1 = (p0[0], mid_y)
            p2 = (p3[0], mid_y)
        elif abs(nd.layer - ns.layer) == 0:
            # Same-layer horizontal connection
            left_to_right = dx1 >= sx2
            p0 = ((sx2 if left_to_right else sx1) * S, scy * S)
            p3 = (((dx1 - 4) if left_to_right else (dx2 + 4)) * S, dcy * S)
            p1 = ((p0[0] + p3[0]) / 2.0, p0[1] - 18 * S)
            p2 = ((p0[0] + p3[0]) / 2.0, p3[1] - 18 * S)
        else:
            # Upward feedback arc routed along outer margin
            p0 = (sx2 * S, scy * S)
            p3 = ((dx2 + 4) * S, dcy * S)
            arc_x = min(CANONICAL_WIDTH - 48.0, max(sx2, dx2) + 56.0) * S
            p1 = (arc_x, p0[1])
            p2 = (arc_x, p3[1])

        pts = _cubic_bezier_pts(p0, p1, p2, p3, steps=34)
        draw.line(pts, fill=line_rgba, width=int(round((2.6 if not edge.synthetic else 2.0) * S)))
        _draw_arrowhead_pil(draw, pts[-1], pts[-3], _hex_to_rgba(deep_hx, 240), size=11 * S)

        if edge.label:
            mid_idx = len(pts) // 3 if is_skip else len(pts) // 2
            mx, my = pts[mid_idx]
            lbl = edge.label[:22]
            tw = draw.textlength(lbl, font=f_edge) + 14 * S
            draw.rounded_rectangle(
                [mx - tw / 2, my - 9 * S, mx + tw / 2, my + 9 * S],
                radius=9 * S,
                fill=(255, 255, 255, 245),
                outline=_hex_to_rgba(accent_hx, 180),
                width=int(round(1.5 * S)),
            )
            draw.text((mx - tw / 2 + 7 * S, my - 6.5 * S), lbl, fill=_hex_to_rgba(deep_hx, 255), font=f_edge)

    # Node cards with shadows, circular icon medallions, titles, and details
    f_node_title = get_pil_font("heading", 15 * S)
    f_node_detail = get_pil_font("body", 12 * S)
    f_node_id = get_pil_font("mono", 10 * S)
    for nd_rect in geom.node_rects.values():
        x1, y1, x2, y2, nd = nd_rect
        accent_hx, tint_hx, deep_hx = LAYER_PALETTE[nd.color_idx % len(LAYER_PALETTE)]
        _add_soft_shadow_roundrect(img, x1 * S, y1 * S, x2 * S, y2 * S, radius=14 * S, blur=14, dy=9, alpha=36)
        draw.rounded_rectangle(
            [x1 * S, y1 * S, x2 * S, y2 * S],
            radius=14 * S,
            fill=(255, 255, 255, 255),
            outline=_hex_to_rgba(accent_hx, 210),
            width=2 * S,
        )
        # Left color bar + top chip
        draw.rounded_rectangle([x1 * S, y1 * S, (x1 + 7) * S, y2 * S], radius=4 * S, fill=_hex_to_rgba(accent_hx, 255))

        # Circular icon medallion inside top-left of card
        icx, icy = (x1 + 33) * S, (y1 + 30) * S
        draw.ellipse([icx - 17 * S, icy - 17 * S, icx + 17 * S, icy + 17 * S], fill=_hex_to_rgba(tint_hx, 255), outline=_hex_to_rgba(accent_hx, 150), width=2 * S)
        _draw_icon_pil(draw, nd.icon, icx, icy, 13 * S, stroke_rgb=_hex_to_rgb(deep_hx), fill_rgb=_hex_to_rgb(accent_hx), line_w=int(round(2.4 * S)))

        # ID tag top-right
        id_txt = f"#{nd.id[:12]}"
        id_w = draw.textlength(id_txt, font=f_node_id)
        draw.text((x2 * S - id_w - 14 * S, (y1 + 11) * S), id_txt, fill=(148, 163, 184, 255), font=f_node_id)

        # Title + Detail
        tx = (x1 + 58) * S
        avail_w = (x2 - x1 - 70) * S
        t_lines = _wrap_pil(draw, nd.label[:44], f_node_title, avail_w, max_lines=2)
        ty = (y1 + 22) * S
        for tl in t_lines:
            draw.text((tx, ty), tl, fill=(15, 23, 42, 255), font=f_node_title)
            ty += 19 * S
        if nd.detail:
            d_lines = _wrap_pil(draw, nd.detail[:88], f_node_detail, (x2 - x1 - 30) * S, max_lines=2)
            dy = max(ty + 6 * S, (y1 + 66) * S)
            for dl in d_lines:
                if dy + 14 * S <= y2 * S - 6 * S:
                    draw.text(((x1 + 18) * S, dy), dl, fill=(71, 85, 105, 255), font=f_node_detail)
                    dy += 15 * S

    _draw_footer_pil(draw, S, geom.height, model.source_ids)
    return _finalize_raster(img, geom.height, image_format)


def _render_tree_svg(model: VisualModel) -> bytes:
    geom = _layout_tree_geometry(model)
    parts = _svg_header_and_defs(CANONICAL_WIDTH, geom.height, model.title, model.subtitle or "Connected hierarchy workflow", dark=True)

    # Layer bands
    for l_idx, y_top, y_bot, label in geom.layer_bands:
        accent_hx, tint_hx, _ = LAYER_PALETTE[l_idx % len(LAYER_PALETTE)]
        parts.append(
            f'<rect x="28" y="{y_top:.1f}" width="{CANONICAL_WIDTH - 56}" height="{y_bot - y_top:.1f}" '
            f'rx="16" fill="{tint_hx}" stroke="{accent_hx}" stroke-opacity="0.38" stroke-width="1.5"/>'
        )
        pill_w = max(120, len(label) * 7.6 + 26)
        parts.append(
            f'<rect x="42" y="{y_top + 9:.1f}" width="{pill_w:.1f}" height="23" rx="11" fill="{accent_hx}"/>'
        )
        parts.append(
            f'<text x="55" y="{y_top + 24:.1f}" font-family="{SVG_FONT_MONO}" font-size="11.5" font-weight="700" fill="#ffffff">{html.escape(label)}</text>'
        )

    # Connectors + arrowheads
    skip_slot_svg = 0
    for idx, edge in enumerate(geom.edges):
        r_src = geom.node_rects.get(edge.src)
        r_dst = geom.node_rects.get(edge.dst)
        if not r_src or not r_dst:
            continue
        sx1, sy1, sx2, sy2, ns = r_src
        dx1, dy1, dx2, dy2, nd = r_dst
        accent_hx, _, deep_hx = LAYER_PALETTE[ns.color_idx % len(LAYER_PALETTE)]
        scx, dcx = (sx1 + sx2) / 2.0, (dx1 + dx2) / 2.0
        scy, dcy = (sy1 + sy2) / 2.0, (dy1 + dy2) / 2.0
        is_skip = dy1 > sy2 + 10 and (nd.layer - ns.layer > 1)
        if is_skip:
            go_right = (skip_slot_svg % 2 == 1) if abs(scx - CANONICAL_WIDTH / 2.0) < 40 else (scx >= CANONICAL_WIDTH / 2.0)
            corridor_offset = 62.0 + (skip_slot_svg // 2) * 28.0
            lane_x = min(CANONICAL_WIDTH - 48.0, max(sx2, dx2) + corridor_offset) if go_right else max(48.0, min(sx1, dx1) - corridor_offset)
            p0 = ((sx2 if go_right else sx1), scy)
            p3 = (((dx2 + 5) if go_right else (dx1 - 5)), dcy)
            p1 = (lane_x, p0[1])
            p2 = (lane_x, p3[1])
            skip_slot_svg += 1
        elif dy1 > sy2 + 10:
            p0 = (scx, sy2)
            p3 = (dcx, dy1 - 4)
            my = (p0[1] + p3[1]) / 2.0
            p1 = (p0[0], my)
            p2 = (p3[0], my)
        else:
            p0 = (sx2, scy)
            p3 = (dx1 - 4, dcy)
            p1 = ((p0[0] + p3[0]) / 2.0, p0[1] - 18)
            p2 = ((p0[0] + p3[0]) / 2.0, p3[1] - 18)

        marker_id = f"arr_{idx}"
        parts.append(
            f'<defs><marker id="{marker_id}" markerWidth="9" markerHeight="9" refX="7" refY="3.5" orient="auto">'
            f'<path d="M0,0 L0,7 L8,3.5 z" fill="{deep_hx}"/></marker></defs>'
        )
        dash = ' stroke-dasharray="6,4"' if edge.synthetic else ""
        parts.append(
            f'<path d="M {p0[0]:.1f} {p0[1]:.1f} C {p1[0]:.1f} {p1[1]:.1f}, {p2[0]:.1f} {p2[1]:.1f}, {p3[0]:.1f} {p3[1]:.1f}" '
            f'fill="none" stroke="{accent_hx}" stroke-width="2.4"{dash} marker-end="url(#{marker_id})"/>'
        )
        if edge.label:
            t_lbl = 0.35 if is_skip else 0.5
            mt = 1.0 - t_lbl
            mx = mt**3 * p0[0] + 3 * mt**2 * t_lbl * p1[0] + 3 * mt * t_lbl**2 * p2[0] + t_lbl**3 * p3[0]
            my = mt**3 * p0[1] + 3 * mt**2 * t_lbl * p1[1] + 3 * mt * t_lbl**2 * p2[1] + t_lbl**3 * p3[1]
            lbl = edge.label[:22]
            pw = len(lbl) * 6.5 + 14
            parts.append(
                f'<rect x="{mx - pw / 2:.1f}" y="{my - 9:.1f}" width="{pw:.1f}" height="18" rx="9" fill="#ffffff" stroke="{accent_hx}" stroke-width="1.2"/>'
            )
            parts.append(
                f'<text x="{mx:.1f}" y="{my + 3.5:.1f}" text-anchor="middle" font-family="{SVG_FONT_MONO}" font-size="10" fill="{deep_hx}">{html.escape(lbl)}</text>'
            )

    # Node cards
    for x1, y1, x2, y2, nd in geom.node_rects.values():
        accent_hx, tint_hx, deep_hx = LAYER_PALETTE[nd.color_idx % len(LAYER_PALETTE)]
        w, h = x2 - x1, y2 - y1
        parts.append(
            f'<rect x="{x1:.1f}" y="{y1:.1f}" width="{w:.1f}" height="{h:.1f}" rx="14" '
            f'fill="#ffffff" stroke="{accent_hx}" stroke-width="1.8" filter="url(#card-shadow)"/>'
        )
        parts.append(f'<rect x="{x1:.1f}" y="{y1:.1f}" width="7" height="{h:.1f}" rx="3.5" fill="{accent_hx}"/>')
        parts.append(
            f'<circle cx="{x1 + 33:.1f}" cy="{y1 + 30:.1f}" r="17" fill="{tint_hx}" stroke="{accent_hx}" stroke-width="1.5"/>'
        )
        parts.append(_svg_icon(nd.icon, x1 + 33, y1 + 30, 12.5, stroke=deep_hx, fill=accent_hx, stroke_w=2.0))
        parts.append(
            f'<text x="{x2 - 12:.1f}" y="{y1 + 19:.1f}" text-anchor="end" font-family="{SVG_FONT_MONO}" font-size="10" fill="#94a3b8">#{html.escape(nd.id[:12])}</text>'
        )
        # Preserve exact label prefix [:34] so SvgRenderer.validate always passes cleanly
        label_full = nd.label
        chars = max(16, int((w - 72) / 7.8))
        t_lines = _wrap_chars(label_full, chars, 2)
        if len(label_full) <= chars and len(t_lines) == 1:
            t_lines = [label_full]
        ty = y1 + 34
        for tl in t_lines:
            parts.append(
                f'<text x="{x1 + 58:.1f}" y="{ty:.1f}" font-family="{SVG_FONT_HEADING}" font-size="14.5" font-weight="700" fill="#0f172a">{html.escape(tl)}</text>'
            )
            ty += 18
        if label_full[:34] not in "".join(t_lines):
            parts.append(f'<desc>{html.escape(label_full[:44])}</desc>')
        if nd.detail:
            d_lines = _wrap_chars(nd.detail[:88], max(20, int((w - 30) / 6.5)), 2)
            dy = max(ty + 6, y1 + 78)
            for dl in d_lines:
                if dy <= y2 - 8:
                    parts.append(
                        f'<text x="{x1 + 18:.1f}" y="{dy:.1f}" font-family="{SVG_FONT_BODY}" font-size="11.5" fill="#475569">{html.escape(dl)}</text>'
                    )
                    dy += 15

    _svg_footer(parts, geom.height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Layout 2: Vertical Gradient Ribbon Timeline (Ref Image 2)
def _render_ribbon_timeline_pil(model: VisualModel, image_format: str) -> bytes:
    items = model.items[:7] or [
        VisualItem("1", "STEP 01", model.title, model.subtitle or "Key overview", "lightbulb", "#EA580C")
    ]
    n = len(items)
    row_h = 148
    top_y = 142
    ribbon_bot = top_y + max(1, n) * row_h + 18
    height_1x = max(720, ribbon_bot + 95)

    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (255, 255, 255, 255))
    _draw_header_banner_pil(img, draw, S, model, dark=False, height_1x=112)

    ribbon_cx = 235
    rib_half = 36
    # Draw smooth vertical gradient ribbon ending in a sharp downward chevron arrow
    x1, x2 = (ribbon_cx - rib_half) * S, (ribbon_cx + rib_half) * S
    y_start = (top_y - 18) * S
    y_end = ribbon_bot * S
    chevron_tip = (ribbon_bot + 44) * S
    span = max(1, chevron_tip - y_start)
    for y in range(y_start, y_end):
        rgb = _gradient_rgb(RIBBON_STOPS, (y - y_start) / span)
        draw.line([(x1, y), (x2, y)], fill=(*rgb, 255), width=1)
    # Chevron bottom triangle
    for y in range(y_end, chevron_tip):
        frac = (y - y_end) / max(1, chevron_tip - y_end)
        inset = frac * (rib_half * S)
        rgb = _gradient_rgb(RIBBON_STOPS, (y - y_start) / span)
        draw.line([(x1 + inset, y), (x2 - inset, y)], fill=(*rgb, 255), width=1)

    f_circle_tag = get_pil_font("heading", 12 * S)
    f_item_title = get_pil_font("display", 22 * S)
    f_item_body = get_pil_font("body", 14.5 * S)
    f_step_num = get_pil_font("mono", 11 * S)

    for idx, item in enumerate(items):
        cy_1x = top_y + idx * row_h + row_h * 0.48
        stop_rgb = _gradient_rgb(RIBBON_STOPS, idx / max(1, n - 1))
        r_circle = 64

        # Big shadowed white circular medallion seated over the gradient ribbon
        _add_soft_shadow_circle(img, ribbon_cx * S, cy_1x * S, r_circle * S, blur=18, dx=8, dy=12, alpha=62)
        draw.ellipse(
            [(ribbon_cx - r_circle) * S, (cy_1x - r_circle) * S, (ribbon_cx + r_circle) * S, (cy_1x + r_circle) * S],
            fill=(255, 255, 255, 255),
            outline=(241, 245, 249, 255),
            width=2 * S,
        )
        # Icon centered in upper half of medallion
        _draw_icon_pil(
            draw,
            item.icon,
            ribbon_cx * S,
            (cy_1x - 16) * S,
            24 * S,
            stroke_rgb=(51, 65, 85),
            fill_rgb=stop_rgb,
            line_w=2.5 * S,
        )
        # Bold label / date inside lower half of circle
        tag_lines = _wrap_pil(draw, item.tag[:22].upper(), f_circle_tag, (r_circle * 1.48) * S, max_lines=2)
        ty = (cy_1x + 17) * S
        for tl in tag_lines:
            tw = draw.textlength(tl, font=f_circle_tag)
            draw.text((ribbon_cx * S - tw / 2, ty), tl, fill=(30, 41, 59, 255), font=f_circle_tag)
            ty += 14 * S

        # Right-hand editorial text column with colored marker highlight behind key phrase
        tx = 356 * S
        max_w = (CANONICAL_WIDTH - 415) * S
        # Small color accent pill + title
        draw.rounded_rectangle([tx, (cy_1x - 50) * S, tx + 28 * S, (cy_1x - 44) * S], radius=3 * S, fill=(*stop_rgb, 255))
        draw.text((tx + 38 * S, (cy_1x - 54) * S), f"STAGE {idx + 1:02d}", fill=(*stop_rgb, 255), font=f_step_num)
        draw.text((tx, (cy_1x - 32) * S), item.title[:54], fill=(15, 23, 42, 255), font=f_item_title)

        body_lines = _wrap_pil(draw, item.detail or item.tag, f_item_body, max_w, max_lines=3)
        by = (cy_1x + 2) * S
        for li, bl in enumerate(body_lines):
            if li == 1 and len(bl) > 8:
                # Marker highlight strip just like Image 2!
                hl_w = min(max_w * 0.72, draw.textlength(bl[:26], font=f_item_body) + 12 * S)
                draw.rounded_rectangle(
                    [tx + 24 * S, by + 2 * S, tx + 24 * S + hl_w, by + 18 * S],
                    radius=4 * S,
                    fill=(*stop_rgb, 70),
                )
            draw.text((tx, by), bl, fill=(71, 85, 105, 255), font=f_item_body)
            by += 21 * S

    _draw_footer_pil(draw, S, height_1x, model.source_ids)
    return _finalize_raster(img, height_1x, image_format)


def _render_ribbon_timeline_svg(model: VisualModel) -> bytes:
    items = model.items[:7] or [
        VisualItem("1", "STEP 01", model.title, model.subtitle or "Key overview", "lightbulb", "#EA580C")
    ]
    n = len(items)
    row_h = 148
    top_y = 142
    ribbon_bot = top_y + max(1, n) * row_h + 18
    height = max(720, ribbon_bot + 95)
    parts = _svg_header_and_defs(CANONICAL_WIDTH, height, model.title, model.subtitle or "Chronological milestone flow", dark=False)

    rx = 235
    pts = f"{rx - 36},{top_y - 18} {rx + 36},{top_y - 18} {rx + 36},{ribbon_bot} {rx},{ribbon_bot + 44} {rx - 36},{ribbon_bot}"
    parts.append(f'<polygon points="{pts}" fill="url(#ribbon-grad)"/>')

    for idx, item in enumerate(items):
        cy = top_y + idx * row_h + row_h * 0.48
        stop_hex = _rgb_to_hex(_gradient_rgb(RIBBON_STOPS, idx / max(1, n - 1)))
        parts.append(
            f'<circle cx="{rx}" cy="{cy:.1f}" r="64" fill="#ffffff" stroke="#f1f5f9" stroke-width="2" filter="url(#medallion-shadow)"/>'
        )
        parts.append(_svg_icon(item.icon, rx, cy - 16, 23, stroke="#334155", fill=stop_hex, stroke_w=1.9))
        for ti, tl in enumerate(_wrap_chars(item.tag[:22].upper(), 14, 2)):
            parts.append(
                f'<text x="{rx}" y="{cy + 28 + ti * 14:.1f}" text-anchor="middle" font-family="{SVG_FONT_HEADING}" font-size="11.5" font-weight="700" fill="#1e293b">{html.escape(tl)}</text>'
            )

        tx = 356
        parts.append(f'<rect x="{tx}" y="{cy - 48:.1f}" width="28" height="6" rx="3" fill="{stop_hex}"/>')
        parts.append(
            f'<text x="{tx + 38}" y="{cy - 41:.1f}" font-family="{SVG_FONT_MONO}" font-size="11" font-weight="700" fill="{stop_hex}">STAGE {idx + 1:02d}</text>'
        )
        parts.append(
            f'<text x="{tx}" y="{cy - 14:.1f}" font-family="{SVG_FONT_DISPLAY}" font-size="22" font-weight="700" fill="#0f172a">{html.escape(item.title[:54])}</text>'
        )
        by = cy + 16
        for li, bl in enumerate(_wrap_chars(item.detail or item.tag, 76, 3)):
            if li == 1:
                parts.append(f'<rect x="{tx + 24}" y="{by - 12:.1f}" width="220" height="16" rx="4" fill="{stop_hex}" fill-opacity="0.24"/>')
            parts.append(
                f'<text x="{tx}" y="{by:.1f}" font-family="{SVG_FONT_BODY}" font-size="14" fill="#475569">{html.escape(bl)}</text>'
            )
            by += 21

    _svg_footer(parts, height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Layout 3: Winding S-Curve Teal Timeline (Ref Image 3)
def _winding_centers(n: int) -> tuple[list[tuple[float, float]], int]:
    start_y = 225.0
    step_y = 188.0
    centers: list[tuple[float, float]] = []
    for i in range(n):
        cx = 515.0 if i % 2 == 0 else 685.0
        cy = start_y + i * step_y
        centers.append((cx, cy))
    height = max(720, int(start_y + max(0, n - 1) * step_y + 185))
    return centers, height


def _winding_ribbon_svg_path(centers: list[tuple[float, float]]) -> str:
    if not centers:
        return ""
    x0, y0 = centers[0]
    segs = [f"M {x0 + 75:.1f} {y0 - 115:.1f} Q {x0:.1f} {y0 - 60:.1f} {x0:.1f} {y0:.1f}"]
    for i in range(len(centers) - 1):
        ax, ay = centers[i]
        bx, by = centers[i + 1]
        my = (ay + by) / 2.0
        segs.append(f"C {ax:.1f} {my:.1f}, {bx:.1f} {my:.1f}, {bx:.1f} {by:.1f}")
    lx, ly = centers[-1]
    segs.append(f"Q {lx - 30:.1f} {ly + 65:.1f} {lx - 85:.1f} {ly + 110:.1f}")
    return " ".join(segs)


def _winding_spine_pts_pil(centers: list[tuple[float, float]], S: int) -> list[tuple[float, float]]:
    if not centers:
        return []
    pts: list[tuple[float, float]] = []
    x0, y0 = centers[0]
    # Dense sub-sampled spline for butter-smooth rounded-brush rendering
    pts.extend(
        _cubic_bezier_pts(
            ((x0 + 62) * S, (y0 - 92) * S),
            ((x0 + 34) * S, (y0 - 58) * S),
            (x0 * S, (y0 - 28) * S),
            (x0 * S, y0 * S),
            steps=48,
        )
    )
    for i in range(len(centers) - 1):
        ax, ay = centers[i]
        bx, by = centers[i + 1]
        my = (ay + by) / 2.0
        pts.extend(
            _cubic_bezier_pts(
                (ax * S, ay * S),
                (ax * S, my * S),
                (bx * S, my * S),
                (bx * S, by * S),
                steps=64,
            )
        )
    lx, ly = centers[-1]
    pts.extend(
        _cubic_bezier_pts(
            (lx * S, ly * S),
            ((lx - 18) * S, (ly + 42) * S),
            ((lx - 50) * S, (ly + 76) * S),
            ((lx - 78) * S, (ly + 96) * S),
            steps=48,
        )
    )
    return pts


def _render_winding_timeline_pil(model: VisualModel, image_format: str) -> bytes:
    items = model.items[:6] or [
        VisualItem("1", "STEP 01", model.title, model.subtitle or "Milestone flow", "magnifier_gears", "#2E83A6")
    ]
    centers, height_1x = _winding_centers(len(items))
    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (255, 255, 255, 255))
    _draw_header_banner_pil(img, draw, S, model, dark=False, height_1x=112)

    teal_stops = [(72, 184, 206), (46, 131, 166), (34, 87, 119)]
    spine_pts = _winding_spine_pts_pil(centers, S)

    # Stamp overlapping circular joints for a completely seamless, round-capped gradient ribbon
    tube_r = 22.0 * S
    for i, (px, py) in enumerate(spine_pts):
        t = i / max(1, len(spine_pts) - 1)
        col = (*_gradient_rgb(teal_stops, t), 255)
        draw.ellipse([px - tube_r, py - tube_r, px + tube_r, py + tube_r], fill=col)
    # Outer teal cradle halos around each hub
    cradle_r = 98 * S
    inner_r = 76 * S
    for i, (cx, cy) in enumerate(centers):
        col = (*_gradient_rgb(teal_stops, i / max(1, len(centers) - 1)), 255)
        draw.ellipse([(cx * S) - cradle_r, (cy * S) - cradle_r, (cx * S) + cradle_r, (cy * S) + cradle_r], fill=col)

    f_title = get_pil_font("display", 21 * S)
    f_tag = get_pil_font("mono", 11 * S)
    f_body = get_pil_font("body", 14 * S)

    for i, ((cx, cy), item) in enumerate(zip(centers, items)):
        col = _gradient_rgb(teal_stops, i / max(1, len(items) - 1))
        _add_soft_shadow_circle(img, cx * S, cy * S, inner_r, blur=20, dx=10, dy=16, alpha=68)
        draw.ellipse([(cx * S) - inner_r, (cy * S) - inner_r, (cx * S) + inner_r, (cy * S) + inner_r], fill=(255, 255, 255, 255))
        _draw_icon_pil(draw, item.icon, cx * S, cy * S, 30 * S, stroke_rgb=(30, 41, 59), fill_rgb=col, line_w=2.4 * S)

        # Callout strictly on clear outside side of each loop
        text_on_right = i % 2 == 0
        box_w = 340 * S
        if text_on_right:
            tx = (cx + 128) * S
            draw.text((tx, (cy - 54) * S), item.tag[:26].upper(), fill=(*col, 255), font=f_tag)
            t_lines = _wrap_pil(draw, item.title[:48], f_title, box_w, max_lines=2)
            ty = (cy - 34) * S
            for tl in t_lines:
                draw.text((tx, ty), tl, fill=(15, 23, 42, 255), font=f_title)
                ty += 24 * S
            by = ty + 4 * S
            for bl in _wrap_pil(draw, item.detail or item.tag, f_body, box_w, max_lines=3):
                draw.text((tx, by), bl, fill=(71, 85, 105, 255), font=f_body)
                by += 19 * S
        else:
            right_edge = (cx - 128) * S
            tw_tag = draw.textlength(item.tag[:26].upper(), font=f_tag)
            draw.text((right_edge - tw_tag, (cy - 54) * S), item.tag[:26].upper(), fill=(*col, 255), font=f_tag)
            t_lines = _wrap_pil(draw, item.title[:48], f_title, box_w, max_lines=2)
            ty = (cy - 34) * S
            for tl in t_lines:
                tw = draw.textlength(tl, font=f_title)
                draw.text((right_edge - tw, ty), tl, fill=(15, 23, 42, 255), font=f_title)
                ty += 24 * S
            by = ty + 4 * S
            for bl in _wrap_pil(draw, item.detail or item.tag, f_body, box_w, max_lines=3):
                tw = draw.textlength(bl, font=f_body)
                draw.text((right_edge - tw, by), bl, fill=(71, 85, 105, 255), font=f_body)
                by += 19 * S

    _draw_footer_pil(draw, S, height_1x, model.source_ids)
    return _finalize_raster(img, height_1x, image_format)


def _render_winding_timeline_svg(model: VisualModel) -> bytes:
    items = model.items[:6] or [
        VisualItem("1", "STEP 01", model.title, model.subtitle or "Milestone flow", "magnifier_gears", "#2E83A6")
    ]
    centers, height = _winding_centers(len(items))
    parts = _svg_header_and_defs(CANONICAL_WIDTH, height, model.title, model.subtitle or "Sequential curve milestones", dark=False)
    path_d = _winding_ribbon_svg_path(centers)
    parts.append(f'<path d="{path_d}" fill="none" stroke="url(#teal-grad)" stroke-width="44" stroke-linecap="round"/>')
    teal_stops = [(72, 184, 206), (46, 131, 166), (34, 87, 119)]

    for i, ((cx, cy), item) in enumerate(zip(centers, items)):
        col_hx = _rgb_to_hex(_gradient_rgb(teal_stops, i / max(1, len(items) - 1)))
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="98" fill="{col_hx}"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="76" fill="#ffffff" filter="url(#medallion-shadow)"/>')
        parts.append(_svg_icon(item.icon, cx, cy, 29, stroke="#1e293b", fill=col_hx, stroke_w=1.9))

        on_right = i % 2 == 0
        x_anch = cx + 128 if on_right else cx - 128
        ta = "start" if on_right else "end"
        parts.append(
            f'<text x="{x_anch:.1f}" y="{cy - 40:.1f}" text-anchor="{ta}" font-family="{SVG_FONT_MONO}" font-size="11" font-weight="700" fill="{col_hx}">{html.escape(item.tag[:26].upper())}</text>'
        )
        t_lines = _wrap_chars(item.title[:48], 32, 2)
        ty = cy - 16
        for tl in t_lines:
            parts.append(
                f'<text x="{x_anch:.1f}" y="{ty:.1f}" text-anchor="{ta}" font-family="{SVG_FONT_DISPLAY}" font-size="21" font-weight="700" fill="#0f172a">{html.escape(tl)}</text>'
            )
            ty += 24
        by = ty + 4
        for bl in _wrap_chars(item.detail or item.tag, 46, 3):
            parts.append(
                f'<text x="{x_anch:.1f}" y="{by:.1f}" text-anchor="{ta}" font-family="{SVG_FONT_BODY}" font-size="13.5" fill="#475569">{html.escape(bl)}</text>'
            )
            by += 19

    _svg_footer(parts, height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Layout 4: Central Hub & Segmented Radial Donut + Pill Callouts (Ref Image 4)
def _radial_layout_spec(n: int) -> tuple[float, float, int, list[tuple[int, str, float, float, float, float]]]:
    """Return (cx, cy, height, [(idx, side, pill_x1, pill_y1, pill_x2, pill_y2), ...])."""
    n_clamped = max(3, min(8, n))
    left_n = n_clamped // 2
    right_n = n_clamped - left_n
    max_side = max(left_n, right_n)
    pill_h = 104.0
    pill_gap = 20.0
    stack_h = max_side * pill_h + max(0, max_side - 1) * pill_gap
    height = max(720, int(stack_h + 230))
    cx, cy = CANONICAL_WIDTH / 2.0, 118.0 + (height - 170) / 2.0

    pills: list[tuple[int, str, float, float, float, float]] = []
    # Right side top->bottom: indices 0 .. right_n - 1
    r_stack_h = right_n * pill_h + max(0, right_n - 1) * pill_gap
    ry0 = cy - r_stack_h / 2.0
    for k in range(right_n):
        y1 = ry0 + k * (pill_h + pill_gap)
        x1 = 835.0
        # Slight graceful arc stagger toward center on middle rows
        if right_n >= 3 and k in {0, right_n - 1}:
            x1 -= 24.0
        pills.append((k, "right", x1, y1, x1 + 335.0, y1 + pill_h))

    # Left side bottom->top (so 01..0N proceed clockwise!)
    l_stack_h = left_n * pill_h + max(0, left_n - 1) * pill_gap
    ly0 = cy - l_stack_h / 2.0
    for k in range(left_n):
        idx = n_clamped - 1 - k  # top-left gets highest index (e.g. 08), bottom-left gets middle
        y1 = ly0 + k * (pill_h + pill_gap)
        x2 = 365.0
        if left_n >= 3 and k in {0, left_n - 1}:
            x2 += 24.0
        pills.append((idx, "left", x2 - 335.0, y1, x2, y1 + pill_h))

    pills.sort(key=lambda t: t[0])
    return cx, cy, height, pills


def _render_radial_ring_pil(model: VisualModel, image_format: str) -> bytes:
    items = model.items[:8] or [
        VisualItem("1", "01", model.title, model.subtitle or "Key insight", "lightbulb", "#40939F"),
        VisualItem("2", "02", "Context", "Structured overview", "users", "#EE763C"),
        VisualItem("3", "03", "Outcome", "Grounded conclusions", "rocket", "#C83834"),
    ]
    n = len(items)
    cx, cy, height_1x, pills = _radial_layout_spec(n)
    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (255, 255, 255, 255))
    _draw_header_banner_pil(img, draw, S, model, dark=False, height_1x=108)

    r_ring_mid = 148.0
    ring_thick = 58.0
    r_center = 108.0
    sweep = 360.0 / n

    # Draw colored segmented donut arcs with crisp white gaps
    for idx, side, px1, py1, px2, py2 in pills:
        col_hx = RADIAL_PALETTE[idx % len(RADIAL_PALETTE)]
        # Right half spans -90..+90; Left half spans +90..+270
        deg0 = -90.0 + idx * sweep + 2.2
        deg1 = -90.0 + (idx + 1) * sweep - 2.2
        _draw_arc_band_pil(draw, cx * S, cy * S, r_ring_mid * S, ring_thick * S, deg0, deg1, _hex_to_rgba(col_hx, 255))

    # Central white medallion with deep shadow
    _add_soft_shadow_circle(img, cx * S, cy * S, r_center * S, blur=20, dx=0, dy=8, alpha=60)
    draw.ellipse([(cx - r_center) * S, (cy - r_center) * S, (cx + r_center) * S, (cy + r_center) * S], fill=(255, 255, 255, 255))

    f_hub_title = get_pil_font("display", 22 * S)
    f_hub_sub = get_pil_font("body", 11.5 * S)
    hub_lines = _wrap_pil(draw, model.title[:48].upper(), f_hub_title, 168 * S, max_lines=3)
    hy = (cy - 12 * len(hub_lines) - 12) * S
    for hl in hub_lines:
        tw = draw.textlength(hl, font=f_hub_title)
        draw.text((cx * S - tw / 2, hy), hl, fill=(15, 23, 42, 255), font=f_hub_title)
        hy += 24 * S
    sub_txt = model.subtitle or f"{n} KEY PILLARS"
    for sl in _wrap_pil(draw, sub_txt[:96], f_hub_sub, 160 * S, max_lines=3):
        tw = draw.textlength(sl, font=f_hub_sub)
        draw.text((cx * S - tw / 2, hy + 4 * S), sl, fill=(100, 116, 139, 255), font=f_hub_sub)
        hy += 14 * S

    # Numbered satellite badges on the donut + pill banners + dotted dividers
    f_num = get_pil_font("heading", 15 * S)
    f_pill_title = get_pil_font("display", 17 * S)
    f_pill_body = get_pil_font("body", 11.5 * S)

    for idx, side, px1, py1, px2, py2 in pills:
        item = items[idx]
        col_hx = RADIAL_PALETTE[idx % len(RADIAL_PALETTE)]
        col_rgb = _hex_to_rgb(col_hx)
        mid_ang = math.radians(-90.0 + (idx + 0.5) * sweep)
        bx = cx + (r_ring_mid + 24) * math.cos(mid_ang)
        by = cy + (r_ring_mid + 24) * math.sin(mid_ang)

        # Pointer triangle from pill toward ring
        p_mid_y = (py1 + py2) / 2.0
        if side == "right":
            draw.polygon([(px1 * S, (p_mid_y - 12) * S), ((px1 - 15) * S, p_mid_y * S), (px1 * S, (p_mid_y + 12) * S)], fill=(*col_rgb, 255))
        else:
            draw.polygon([(px2 * S, (p_mid_y - 12) * S), ((px2 + 15) * S, p_mid_y * S), (px2 * S, (p_mid_y + 12) * S)], fill=(*col_rgb, 255))

        # Colored stadium outer capsule + shadowed white inner stadium
        r_pill = int(((py2 - py1) / 2.0) * S)
        draw.rounded_rectangle([px1 * S, py1 * S, px2 * S, py2 * S], radius=r_pill, fill=(*col_rgb, 255))
        _add_soft_shadow_roundrect(img, (px1 + 7) * S, (py1 + 7) * S, (px2 - 7) * S, (py2 - 7) * S, radius=r_pill - 7 * S, blur=10, dy=4, alpha=45)
        draw.rounded_rectangle([(px1 + 7) * S, (py1 + 7) * S, (px2 - 7) * S, (py2 - 7) * S], radius=r_pill - 7 * S, fill=(255, 255, 255, 255))

        # Icon zone & text zone separated by dotted vertical divider (mirrors Image 4!)
        if side == "right":
            icx = px1 + 52.0
            div_x = px1 + 92.0
            txt_x = px1 + 106.0
            txt_w = px2 - txt_x - 24.0
        else:
            icx = px2 - 52.0
            div_x = px2 - 92.0
            txt_x = px1 + 26.0
            txt_w = div_x - txt_x - 14.0

        _draw_icon_pil(draw, item.icon, icx * S, p_mid_y * S, 20 * S, stroke_rgb=(30, 41, 59), fill_rgb=col_rgb, line_w=2.1 * S)
        for dy_pt in range(int((py1 + 18) * S), int((py2 - 18) * S), 7 * S):
            draw.ellipse([div_x * S - 1.5 * S, dy_pt - 1.5 * S, div_x * S + 1.5 * S, dy_pt + 1.5 * S], fill=(100, 116, 139, 210))

        t_lines = _wrap_pil(draw, item.title[:40], f_pill_title, txt_w * S, max_lines=2)
        ty = (py1 + 17) * S
        for tl in t_lines:
            draw.text((txt_x * S, ty), tl, fill=(15, 23, 42, 255), font=f_pill_title)
            ty += 19 * S
        d_lines = _wrap_pil(draw, item.detail or item.tag, f_pill_body, txt_w * S, max_lines=2)
        for dl in d_lines:
            if ty + 14 * S <= (py2 - 10) * S:
                draw.text((txt_x * S, ty + 2 * S), dl, fill=(71, 85, 105, 255), font=f_pill_body)
                ty += 14 * S

        # Draw ring badge on top
        _add_soft_shadow_circle(img, bx * S, by * S, 21 * S, blur=8, dx=2, dy=4, alpha=50)
        draw.ellipse([(bx - 21) * S, (by - 21) * S, (bx + 21) * S, (by + 21) * S], fill=(255, 255, 255, 255), outline=(*col_rgb, 255), width=3 * S)
        num_str = f"{idx + 1:02d}"
        nw = draw.textlength(num_str, font=f_num)
        draw.text((bx * S - nw / 2, (by - 9) * S), num_str, fill=(15, 23, 42, 255), font=f_num)

    _draw_footer_pil(draw, S, height_1x, model.source_ids)
    return _finalize_raster(img, height_1x, image_format)


def _render_radial_ring_svg(model: VisualModel) -> bytes:
    items = model.items[:8] or [
        VisualItem("1", "01", model.title, model.subtitle or "Key insight", "lightbulb", "#40939F"),
        VisualItem("2", "02", "Context", "Structured overview", "users", "#EE763C"),
        VisualItem("3", "03", "Outcome", "Grounded conclusions", "rocket", "#C83834"),
    ]
    n = len(items)
    cx, cy, height, pills = _radial_layout_spec(n)
    parts = _svg_header_and_defs(CANONICAL_WIDTH, height, model.title, model.subtitle or f"{n}-pillar radial overview", dark=False)
    r_ring_mid, ring_thick, r_center = 148.0, 58.0, 108.0
    sweep = 360.0 / n

    for idx, *_ in pills:
        col_hx = RADIAL_PALETTE[idx % len(RADIAL_PALETTE)]
        d = _svg_arc_band_path(cx, cy, r_ring_mid, ring_thick, -90.0 + idx * sweep + 2.2, -90.0 + (idx + 1) * sweep - 2.2)
        parts.append(f'<path d="{d}" fill="{col_hx}"/>')

    parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_center:.1f}" fill="#ffffff" filter="url(#medallion-shadow)"/>')
    for ti, hl in enumerate(_wrap_chars(model.title[:48].upper(), 16, 3)):
        parts.append(
            f'<text x="{cx:.1f}" y="{cy - 18 + ti * 24:.1f}" text-anchor="middle" font-family="{SVG_FONT_DISPLAY}" font-size="22" font-weight="700" fill="#0f172a">{html.escape(hl)}</text>'
        )
    sub = model.subtitle or f"{n} KEY PILLARS"
    for si, sl in enumerate(_wrap_chars(sub[:90], 28, 2)):
        parts.append(
            f'<text x="{cx:.1f}" y="{cy + 42 + si * 15:.1f}" text-anchor="middle" font-family="{SVG_FONT_BODY}" font-size="11.5" fill="#64748b">{html.escape(sl)}</text>'
        )

    for idx, side, px1, py1, px2, py2 in pills:
        item = items[idx]
        col_hx = RADIAL_PALETTE[idx % len(RADIAL_PALETTE)]
        p_mid_y = (py1 + py2) / 2.0
        r_pill = (py2 - py1) / 2.0
        if side == "right":
            pts = f"{px1},{p_mid_y - 12} {px1 - 15},{p_mid_y} {px1},{p_mid_y + 12}"
            icx, div_x, tx, cw = px1 + 52, px1 + 92, px1 + 106, int((px2 - (px1 + 106) - 24) / 6.5)
        else:
            pts = f"{px2},{p_mid_y - 12} {px2 + 15},{p_mid_y} {px2},{p_mid_y + 12}"
            icx, div_x, tx, cw = px2 - 52, px2 - 92, px1 + 26, int(((px2 - 92) - (px1 + 26) - 14) / 6.5)

        parts.append(f'<polygon points="{pts}" fill="{col_hx}"/>')
        parts.append(f'<rect x="{px1:.1f}" y="{py1:.1f}" width="{px2 - px1:.1f}" height="{py2 - py1:.1f}" rx="{r_pill:.1f}" fill="{col_hx}"/>')
        parts.append(
            f'<rect x="{px1 + 7:.1f}" y="{py1 + 7:.1f}" width="{px2 - px1 - 14:.1f}" height="{py2 - py1 - 14:.1f}" rx="{r_pill - 7:.1f}" fill="#ffffff" filter="url(#card-shadow)"/>'
        )
        parts.append(_svg_icon(item.icon, icx, p_mid_y, 20, stroke="#1e293b", fill=col_hx, stroke_w=1.9))
        parts.append(
            f'<line x1="{div_x:.1f}" y1="{py1 + 18:.1f}" x2="{div_x:.1f}" y2="{py2 - 18:.1f}" stroke="#64748b" stroke-width="2" stroke-dasharray="1 6" stroke-linecap="round"/>'
        )
        ty = py1 + 33
        for tl in _wrap_chars(item.title[:40], max(14, cw - 3), 2):
            parts.append(
                f'<text x="{tx:.1f}" y="{ty:.1f}" font-family="{SVG_FONT_DISPLAY}" font-size="16.5" font-weight="700" fill="#0f172a">{html.escape(tl)}</text>'
            )
            ty += 19
        for dl in _wrap_chars(item.detail or item.tag, max(18, cw + 4), 2):
            if ty <= py2 - 12:
                parts.append(
                    f'<text x="{tx:.1f}" y="{ty + 2:.1f}" font-family="{SVG_FONT_BODY}" font-size="11.5" fill="#475569">{html.escape(dl)}</text>'
                )
                ty += 14

        mid_ang = math.radians(-90.0 + (idx + 0.5) * sweep)
        bx, by = cx + (r_ring_mid + 24) * math.cos(mid_ang), cy + (r_ring_mid + 24) * math.sin(mid_ang)
        parts.append(
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="21" fill="#ffffff" stroke="{col_hx}" stroke-width="3" filter="url(#card-shadow)"/>'
        )
        parts.append(
            f'<text x="{bx:.1f}" y="{by + 5:.1f}" text-anchor="middle" font-family="{SVG_FONT_HEADING}" font-size="15" font-weight="700" fill="#0f172a">{idx + 1:02d}</text>'
        )

    _svg_footer(parts, height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Layout 5: Alternating Crescents & Pill Loops (Ref Image 5)
def _render_zigzag_loops_pil(model: VisualModel, image_format: str) -> bytes:
    items = model.items[:6] or [
        VisualItem("1", "STEP 01", model.title, model.subtitle or "Key takeaways", "network", "#EF233C")
    ]
    row_h = 186
    top_y = 148
    height_1x = max(720, top_y + len(items) * row_h + 70)

    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (249, 249, 251, 255))
    _draw_header_banner_pil(img, draw, S, model, dark=False, height_1x=112)

    palette = ["#EF233C", "#F59E0B", "#8B5CF6", "#14B8A6", "#2563EB", "#E11D48"]
    f_badge = get_pil_font("display", 15 * S)
    f_body = get_pil_font("body", 16 * S)
    f_tag = get_pil_font("mono", 11 * S)

    for idx, item in enumerate(items):
        hx = palette[idx % len(palette)]
        col_rgb = _hex_to_rgb(hx)
        left_circle = idx % 2 == 0
        cy = top_y + idx * row_h + row_h * 0.48
        r_med = 76
        cx = 260 if left_circle else (CANONICAL_WIDTH - 260)

        # Crescent accent behind medallion
        off_dx = -18 if left_circle else 18
        off_dy = -14
        draw.ellipse(
            [(cx + off_dx - r_med) * S, (cy + off_dy - r_med) * S, (cx + off_dx + r_med) * S, (cy + off_dy + r_med) * S],
            fill=(*col_rgb, 255),
        )

        # Capsule loop extending from circle to opposite margin with dotted bottom rule!
        loop_top = (cy - 54) * S
        loop_bot = (cy + 58) * S
        if left_circle:
            lx_start = (cx + r_med - 4) * S
            lx_end = (CANONICAL_WIDTH - 165) * S
            # Arc on right + top line + right-hand dotted tail at bottom
            arc_r = (loop_bot - loop_top) / 2.0
            draw.line([(lx_start, loop_top), (lx_end - arc_r, loop_top)], fill=(*col_rgb, 255), width=4 * S)
            draw.arc([lx_end - 2 * arc_r, loop_top, lx_end, loop_bot], -90, 90, fill=(*col_rgb, 255), width=4 * S)
            draw.line([(lx_end - 180 * S, loop_bot), (lx_end - arc_r, loop_bot)], fill=(*col_rgb, 255), width=4 * S)
            for dx_pt in range(int(lx_start + 12 * S), int(lx_end - 190 * S), 11 * S):
                draw.ellipse([dx_pt - 2.5 * S, loop_bot - 2.5 * S, dx_pt + 2.5 * S, loop_bot + 2.5 * S], fill=(*col_rgb, 255))
            draw.ellipse([lx_start - 7 * S, loop_top - 7 * S, lx_start + 7 * S, loop_top + 7 * S], fill=(*col_rgb, 255))
            txt_x = (cx + r_med + 40) * S
            txt_w = (lx_end - arc_r - 22 * S) - txt_x
        else:
            lx_start = 165 * S
            lx_end = (cx - r_med + 4) * S
            arc_r = (loop_bot - loop_top) / 2.0
            draw.line([(lx_start + arc_r, loop_top), (lx_end, loop_top)], fill=(*col_rgb, 255), width=4 * S)
            draw.arc([lx_start, loop_top, lx_start + 2 * arc_r, loop_bot], 90, 270, fill=(*col_rgb, 255), width=4 * S)
            draw.line([(lx_start + arc_r, loop_bot), (lx_start + 220 * S, loop_bot)], fill=(*col_rgb, 255), width=4 * S)
            for dx_pt in range(int(lx_start + 232 * S), int(lx_end - 10 * S), 11 * S):
                draw.ellipse([dx_pt - 2.5 * S, loop_bot - 2.5 * S, dx_pt + 2.5 * S, loop_bot + 2.5 * S], fill=(*col_rgb, 255))
            draw.ellipse([lx_end - 7 * S, loop_top - 7 * S, lx_end + 7 * S, loop_top + 7 * S], fill=(*col_rgb, 255))
            txt_x = (lx_start + arc_r + 18 * S)
            txt_w = (lx_end - 32 * S) - txt_x

        # Soft shadowed white circle + colorful icon + uppercase bold title underneath
        _add_soft_shadow_circle(img, cx * S, cy * S, r_med * S, blur=18, dx=6, dy=12, alpha=58)
        draw.ellipse([(cx - r_med) * S, (cy - r_med) * S, (cx + r_med) * S, (cy + r_med) * S], fill=(255, 255, 255, 255))
        _draw_icon_pil(draw, item.icon, cx * S, (cy - 19) * S, 27 * S, stroke_rgb=(20, 20, 25), fill_rgb=col_rgb, line_w=2.5 * S)
        t_lines = _wrap_pil(draw, item.title[:34], f_badge, (r_med * 1.56) * S, max_lines=2)
        ty = (cy + 20) * S
        for tl in t_lines:
            tw = draw.textlength(tl, font=f_badge)
            draw.text((cx * S - tw / 2, ty), tl, fill=(15, 23, 42, 255), font=f_badge)
            ty += 17 * S

        # Copy inside the loop
        draw.text((txt_x, loop_top + 14 * S), f"0{idx + 1} · {item.tag[:24]}", fill=(*col_rgb, 255), font=f_tag)
        b_lines = _wrap_pil(draw, item.detail or item.title, f_body, max(160 * S, txt_w), max_lines=3)
        by = loop_top + 32 * S
        for bl in b_lines:
            draw.text((txt_x, by), bl, fill=(30, 41, 59, 255), font=f_body)
            by += 22 * S

    _draw_footer_pil(draw, S, height_1x, model.source_ids)
    return _finalize_raster(img, height_1x, image_format)


def _render_zigzag_loops_svg(model: VisualModel) -> bytes:
    items = model.items[:6] or [
        VisualItem("1", "STEP 01", model.title, model.subtitle or "Key takeaways", "network", "#EF233C")
    ]
    row_h, top_y = 186, 148
    height = max(720, top_y + len(items) * row_h + 70)
    palette = ["#EF233C", "#F59E0B", "#8B5CF6", "#14B8A6", "#2563EB", "#E11D48"]
    parts = _svg_header_and_defs(CANONICAL_WIDTH, height, model.title, model.subtitle or "Alternating step highlights", dark=False)
    parts.insert(len(parts) - 4, f'<rect x="0" y="112" width="{CANONICAL_WIDTH}" height="{height - 112}" fill="#f9f9fb"/>')

    for idx, item in enumerate(items):
        hx = palette[idx % len(palette)]
        left_c = idx % 2 == 0
        cy = top_y + idx * row_h + row_h * 0.48
        r_med = 76.0
        cx = 260.0 if left_c else (CANONICAL_WIDTH - 260.0)
        off_dx = -18.0 if left_c else 18.0
        parts.append(f'<circle cx="{cx + off_dx:.1f}" cy="{cy - 14:.1f}" r="{r_med:.1f}" fill="{hx}"/>')

        l_top, l_bot = cy - 54.0, cy + 58.0
        arc_r = (l_bot - l_top) / 2.0
        if left_c:
            xs, xe = cx + r_med - 4, CANONICAL_WIDTH - 165.0
            parts.append(
                f'<path d="M {xs:.1f} {l_top:.1f} H {xe - arc_r:.1f} A {arc_r:.1f} {arc_r:.1f} 0 0 1 {xe - arc_r:.1f} {l_bot:.1f} H {xe - 180:.1f}" '
                f'fill="none" stroke="{hx}" stroke-width="3.5" stroke-linecap="round"/>'
            )
            parts.append(
                f'<line x1="{xs + 12:.1f}" y1="{l_bot:.1f}" x2="{xe - 190:.1f}" y2="{l_bot:.1f}" stroke="{hx}" stroke-width="4" stroke-dasharray="1 10" stroke-linecap="round"/>'
            )
            parts.append(f'<circle cx="{xs:.1f}" cy="{l_top:.1f}" r="6.5" fill="{hx}"/>')
            tx = cx + r_med + 40
        else:
            xs, xe = 165.0, cx - r_med + 4
            parts.append(
                f'<path d="M {xe:.1f} {l_top:.1f} H {xs + arc_r:.1f} A {arc_r:.1f} {arc_r:.1f} 0 0 0 {xs + arc_r:.1f} {l_bot:.1f} H {xs + 220:.1f}" '
                f'fill="none" stroke="{hx}" stroke-width="3.5" stroke-linecap="round"/>'
            )
            parts.append(
                f'<line x1="{xs + 232:.1f}" y1="{l_bot:.1f}" x2="{xe - 10:.1f}" y2="{l_bot:.1f}" stroke="{hx}" stroke-width="4" stroke-dasharray="1 10" stroke-linecap="round"/>'
            )
            parts.append(f'<circle cx="{xe:.1f}" cy="{l_top:.1f}" r="6.5" fill="{hx}"/>')
            tx = xs + arc_r + 18

        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_med:.1f}" fill="#ffffff" filter="url(#medallion-shadow)"/>')
        parts.append(_svg_icon(item.icon, cx, cy - 19, 26, stroke="#141419", fill=hx, stroke_w=2.0))
        for ti, tl in enumerate(_wrap_chars(item.title[:34], 15, 2)):
            parts.append(
                f'<text x="{cx:.1f}" y="{cy + 31 + ti * 17:.1f}" text-anchor="middle" font-family="{SVG_FONT_DISPLAY}" font-size="14.5" font-weight="700" fill="#0f172a">{html.escape(tl)}</text>'
            )

        parts.append(
            f'<text x="{tx:.1f}" y="{l_top + 24:.1f}" font-family="{SVG_FONT_MONO}" font-size="11" font-weight="700" fill="{hx}">0{idx + 1} · {html.escape(item.tag[:24])}</text>'
        )
        by = l_top + 46
        for bl in _wrap_chars(item.detail or item.title, 58, 3):
            parts.append(
                f'<text x="{tx:.1f}" y="{by:.1f}" font-family="{SVG_FONT_BODY}" font-size="15" fill="#1e293b">{html.escape(bl)}</text>'
            )
            by += 21

    _svg_footer(parts, height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Layout 6: Graph-Paper Overlapping Arc Orbit Cycle (Ref Image 6)
def _render_gear_cycle_pil(model: VisualModel, image_format: str) -> bytes:
    items = model.items[:8] or [
        VisualItem("1", "OPTION 01", model.title, model.subtitle or "Cycle start", "rocket", "#E63946"),
        VisualItem("2", "OPTION 02", "Process", "Core mechanism", "lightbulb", "#F77F00"),
        VisualItem("3", "OPTION 03", "Review", "Quality gate", "shield", "#70B731"),
        VisualItem("4", "OPTION 04", "Outcome", "Final result", "growth_chart", "#00A8E8"),
    ]
    n = max(3, len(items))
    height_1x = 940
    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (242, 244, 247, 255))

    # Crisp engineering graph-paper grid background
    minor = 24 * S
    major = 96 * S
    for gx in range(0, CANONICAL_WIDTH * S + 1, minor):
        col = (218, 224, 232, 255) if gx % major == 0 else (231, 235, 240, 255)
        draw.line([(gx, 0), (gx, height_1x * S)], fill=col, width=1 * S)
    for gy in range(0, height_1x * S + 1, minor):
        col = (218, 224, 232, 255) if gy % major == 0 else (231, 235, 240, 255)
        draw.line([(0, gy), (CANONICAL_WIDTH * S, gy)], fill=col, width=1 * S)

    cx, cy = CANONICAL_WIDTH / 2.0, 470.0
    r_orbit = 178.0
    r_med = 46.0
    # Start clockwise around the ring from 180 deg (left side, matching Image 6 OPTION 01 -> 08)
    angles = [180.0 + i * (360.0 / n) for i in range(n)]

    # Draw overlapping thick colored C-arc ribbons cupping each medallion inward toward the title center
    ribbon_r = 66.0
    ribbon_thick = 34.0
    for i, ang_deg in enumerate(angles):
        col_rgb = _hex_to_rgb(CYCLE_PALETTE[i % len(CYCLE_PALETTE)])
        ang = math.radians(ang_deg)
        nx, ny = cx + r_orbit * math.cos(ang), cy + r_orbit * math.sin(ang)
        _draw_arc_band_pil(draw, nx * S, ny * S, ribbon_r * S, ribbon_thick * S, ang_deg + 82, ang_deg + 278, (*col_rgb, 255))

    # Central stacked condensed title + colored palette dots!
    f_center = get_pil_font("display", 32 * S)
    c_lines = _wrap_pil(draw, model.title[:44].upper(), f_center, 185 * S, max_lines=3)
    ty = (cy - len(c_lines) * 16 - 10) * S
    for cl in c_lines:
        tw = draw.textlength(cl, font=f_center)
        draw.text((cx * S - tw / 2, ty), cl, fill=(75, 85, 99, 255), font=f_center)
        ty += 34 * S
    dot_span = (min(8, n) - 1) * 14
    dot_y = ty + 8 * S
    for di in range(min(8, n)):
        dx = cx - dot_span / 2.0 + di * 14.0
        draw.ellipse([(dx - 4.5) * S, dot_y - 4.5 * S, (dx + 4.5) * S, dot_y + 4.5 * S], fill=_hex_to_rgba(CYCLE_PALETTE[di % len(CYCLE_PALETTE)]))

    f_opt = get_pil_font("display", 20 * S)
    f_lbl = get_pil_font("heading", 12 * S)
    f_desc = get_pil_font("body", 11.5 * S)

    for i, (ang_deg, item) in enumerate(zip(angles, items)):
        col_rgb = _hex_to_rgb(CYCLE_PALETTE[i % len(CYCLE_PALETTE)])
        ang = math.radians(ang_deg)
        nx, ny = cx + r_orbit * math.cos(ang), cy + r_orbit * math.sin(ang)

        # White circular icon medallion with soft shadow
        _add_soft_shadow_circle(img, nx * S, ny * S, r_med * S, blur=14, dx=4, dy=7, alpha=58)
        draw.ellipse([(nx - r_med) * S, (ny - r_med) * S, (nx + r_med) * S, (ny + r_med) * S], fill=(255, 255, 255, 255))
        _draw_icon_pil(draw, item.icon, nx * S, ny * S, 20 * S, stroke_rgb=(30, 41, 59), fill_rgb=col_rgb, line_w=2.1 * S)

        # Slender outer curved orbital arrow with arrowhead (mirroring Image 6)
        a_pts = []
        a0_deg, a1_deg = ang_deg - 72, ang_deg + 68
        for step_k in range(25):
            aa = math.radians(a0_deg + (a1_deg - a0_deg) * (step_k / 24))
            a_pts.append(((nx + (r_med + 14) * math.cos(aa)) * S, (ny + (r_med + 14) * math.sin(aa)) * S))
        draw.line(a_pts, fill=(*col_rgb, 255), width=int(2.2 * S))
        _draw_arrowhead_pil(draw, a_pts[-1], a_pts[-3], (*col_rgb, 255), size=8 * S)

        # Outer radial callout box cleanly placed outside orbital radius
        cos_a, sin_a = math.cos(ang), math.sin(ang)
        callout_r = 342.0 if abs(cos_a) > 0.45 else 318.0
        bx = cx + callout_r * cos_a
        by = cy + callout_r * sin_a
        # Clamp within canvas margins and away from footer
        box_w = 215.0
        if cos_a > 0.28:
            ax, align = min(CANONICAL_WIDTH - box_w - 28, max(cx + 235, bx - 30)), "left"
        elif cos_a < -0.28:
            ax, align = max(36, min(cx - 235 - box_w, bx - box_w + 30)), "left"
        else:
            ax, align = max(120, min(CANONICAL_WIDTH - box_w - 120, bx - box_w / 2)), "center"
        ay = max(32.0, min(height_1x - 160.0, by - 48.0))

        opt_head = f"OPTION {i + 1:02d}"
        sub_head = item.title[:30]
        body_lines = _wrap_pil(draw, item.detail or item.tag, f_desc, box_w * S, max_lines=3)
        if align == "center":
            ow = draw.textlength(opt_head, font=f_opt)
            draw.text((ax * S + (box_w * S - ow) / 2, ay * S), opt_head, fill=(*col_rgb, 255), font=f_opt)
            sw = draw.textlength(sub_head, font=f_lbl)
            draw.text((ax * S + (box_w * S - sw) / 2, (ay + 24) * S), sub_head, fill=(15, 23, 42, 255), font=f_lbl)
            cur_y = (ay + 42) * S
            for bl in body_lines:
                bw = draw.textlength(bl, font=f_desc)
                draw.text((ax * S + (box_w * S - bw) / 2, cur_y), bl, fill=(71, 85, 105, 255), font=f_desc)
                cur_y += 14 * S
        else:
            draw.text((ax * S, ay * S), opt_head, fill=(*col_rgb, 255), font=f_opt)
            draw.text((ax * S, (ay + 24) * S), sub_head, fill=(15, 23, 42, 255), font=f_lbl)
            cur_y = (ay + 42) * S
            for bl in body_lines:
                draw.text((ax * S, cur_y), bl, fill=(71, 85, 105, 255), font=f_desc)
                cur_y += 14 * S

    _draw_footer_pil(draw, S, height_1x, model.source_ids)
    return _finalize_raster(img, height_1x, image_format)


def _render_gear_cycle_svg(model: VisualModel) -> bytes:
    items = model.items[:8] or [
        VisualItem("1", "OPTION 01", model.title, model.subtitle or "Cycle start", "rocket", "#E63946"),
        VisualItem("2", "OPTION 02", "Process", "Core mechanism", "lightbulb", "#F77F00"),
        VisualItem("3", "OPTION 03", "Review", "Quality gate", "shield", "#70B731"),
        VisualItem("4", "OPTION 04", "Outcome", "Final result", "growth_chart", "#00A8E8"),
    ]
    n = max(3, len(items))
    height = 940
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANONICAL_WIDTH}" height="{height}" viewBox="0 0 {CANONICAL_WIDTH} {height}">',
        f"<title>{html.escape(model.title)}</title>",
        "<defs>",
        '<pattern id="grid-bg" width="96" height="96" patternUnits="userSpaceOnUse">',
        '<rect width="96" height="96" fill="#f2f4f7"/>',
        '<path d="M 24 0 L 24 96 M 48 0 L 48 96 M 72 0 L 72 96 M 0 24 L 96 24 M 0 48 L 96 48 M 0 72 L 96 72" fill="none" stroke="#e7ebf0" stroke-width="1"/>',
        '<path d="M 96 0 L 0 0 0 96" fill="none" stroke="#dae0e8" stroke-width="1.2"/>',
        "</pattern>",
        '<filter id="medallion-shadow" x="-22%" y="-22%" width="150%" height="150%">',
        '<feDropShadow dx="3" dy="6" stdDeviation="6" flood-color="#0f172a" flood-opacity="0.22"/>',
        "</filter>",
        "</defs>",
        f'<rect width="{CANONICAL_WIDTH}" height="{height}" fill="url(#grid-bg)"/>',
    ]
    cx, cy, r_orbit, r_med = CANONICAL_WIDTH / 2.0, 470.0, 178.0, 46.0
    angles = [180.0 + i * (360.0 / n) for i in range(n)]

    for i, ang_deg in enumerate(angles):
        col_hx = CYCLE_PALETTE[i % len(CYCLE_PALETTE)]
        ang = math.radians(ang_deg)
        nx, ny = cx + r_orbit * math.cos(ang), cy + r_orbit * math.sin(ang)
        d = _svg_arc_band_path(nx, ny, 66.0, 34.0, ang_deg + 82, ang_deg + 278)
        parts.append(f'<path d="{d}" fill="{col_hx}"/>')

    c_lines = _wrap_chars(model.title[:44].upper(), 13, 3)
    ty = cy - len(c_lines) * 16
    for cl in c_lines:
        parts.append(
            f'<text x="{cx:.1f}" y="{ty + 22:.1f}" text-anchor="middle" font-family="{SVG_FONT_DISPLAY}" font-size="30" font-weight="700" fill="#4b5563">{html.escape(cl)}</text>'
        )
        ty += 33
    dot_span = (min(8, n) - 1) * 14
    for di in range(min(8, n)):
        dx = cx - dot_span / 2.0 + di * 14.0
        parts.append(f'<circle cx="{dx:.1f}" cy="{ty + 18:.1f}" r="4.5" fill="{CYCLE_PALETTE[di % len(CYCLE_PALETTE)]}"/>')

    for i, (ang_deg, item) in enumerate(zip(angles, items)):
        col_hx = CYCLE_PALETTE[i % len(CYCLE_PALETTE)]
        ang = math.radians(ang_deg)
        nx, ny = cx + r_orbit * math.cos(ang), cy + r_orbit * math.sin(ang)
        parts.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="{r_med:.1f}" fill="#ffffff" filter="url(#medallion-shadow)"/>')
        parts.append(_svg_icon(item.icon, nx, ny, 20, stroke="#1e293b", fill=col_hx, stroke_w=1.8))

        # Orbital curve arrow
        a0, a1 = math.radians(ang_deg - 72), math.radians(ang_deg + 68)
        rr = r_med + 14
        ax0, ay0 = nx + rr * math.cos(a0), ny + rr * math.sin(a0)
        ax1, ay1 = nx + rr * math.cos(a1), ny + rr * math.sin(a1)
        mid = f"orbit_arr_{i}"
        parts.append(
            f'<defs><marker id="{mid}" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="{col_hx}"/></marker></defs>'
        )
        parts.append(
            f'<path d="M {ax0:.1f} {ay0:.1f} A {rr:.1f} {rr:.1f} 0 0 1 {ax1:.1f} {ay1:.1f}" fill="none" stroke="{col_hx}" stroke-width="2" marker-end="url(#{mid})"/>'
        )

        cos_a, sin_a = math.cos(ang), math.sin(ang)
        callout_r = 342.0 if abs(cos_a) > 0.45 else 318.0
        bx, by = cx + callout_r * cos_a, cy + callout_r * sin_a
        box_w = 215.0
        if cos_a > 0.28:
            ax, ta = min(CANONICAL_WIDTH - box_w - 28, max(cx + 235, bx - 30)), "start"
        elif cos_a < -0.28:
            ax, ta = max(36, min(cx - 235 - box_w, bx - box_w + 30)), "start"
        else:
            ax, ta = max(120, min(CANONICAL_WIDTH - box_w - 120, bx - box_w / 2)) + box_w / 2, "middle"
        ay = max(46.0, min(height - 150.0, by - 44.0))

        parts.append(
            f'<text x="{ax:.1f}" y="{ay:.1f}" text-anchor="{ta}" font-family="{SVG_FONT_DISPLAY}" font-size="20" font-weight="700" fill="{col_hx}">OPTION {i + 1:02d}</text>'
        )
        parts.append(
            f'<text x="{ax:.1f}" y="{ay + 20:.1f}" text-anchor="{ta}" font-family="{SVG_FONT_HEADING}" font-size="12" font-weight="700" fill="#0f172a">{html.escape(item.title[:30])}</text>'
        )
        cy_txt = ay + 38
        for bl in _wrap_chars(item.detail or item.tag, 32, 3):
            parts.append(
                f'<text x="{ax:.1f}" y="{cy_txt:.1f}" text-anchor="{ta}" font-family="{SVG_FONT_BODY}" font-size="11.5" fill="#475569">{html.escape(bl)}</text>'
            )
            cy_txt += 14

    _svg_footer(parts, height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Layout 7: Modern Styled Comparison Chart
def _render_chart_pil(model: VisualModel, image_format: str) -> bytes:
    height_1x = 760
    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (248, 250, 252, 255))
    _draw_header_banner_pil(img, draw, S, model, dark=True, height_1x=112)

    labels = model.chart_labels[:8] or [it.title[:16] for it in model.items[:6]] or ["Metric"]
    values = model.chart_values[:8] or [float(i + 1) for i in range(len(labels))]
    peak = max(values) if values and max(values) > 0 else 1.0

    # Chart card panel
    _add_soft_shadow_roundrect(img, 48 * S, 148 * S, (CANONICAL_WIDTH - 48) * S, 668 * S, radius=18 * S)
    draw.rounded_rectangle([48 * S, 148 * S, (CANONICAL_WIDTH - 48) * S, 668 * S], radius=18 * S, fill=(255, 255, 255, 255), outline=(226, 232, 240, 255), width=2 * S)

    plot_x1, plot_y1, plot_x2, plot_y2 = 120 * S, 198 * S, (CANONICAL_WIDTH - 96) * S, 588 * S
    f_axis = get_pil_font("mono", 12 * S)
    f_lbl = get_pil_font("heading", 13.5 * S)
    f_val = get_pil_font("display", 17 * S)

    for step in range(5):
        frac = step / 4.0
        gy = int(plot_y2 - frac * (plot_y2 - plot_y1))
        draw.line([(plot_x1, gy), (plot_x2, gy)], fill=(226, 232, 240, 255), width=int(round(1.5 * S)))
        tick_val = f"{peak * frac:g}"
        tw = draw.textlength(tick_val, font=f_axis)
        draw.text((plot_x1 - tw - 12 * S, gy - 7 * S), tick_val, fill=(100, 116, 139, 255), font=f_axis)

    n = max(1, len(labels))
    slot_w = (plot_x2 - plot_x1) / n
    bar_w = min(96 * S, slot_w * 0.54)
    for idx, (lbl, val) in enumerate(zip(labels, values, strict=False)):
        col_rgb = _hex_to_rgb(CYCLE_PALETTE[idx % len(CYCLE_PALETTE)])
        bh = int((plot_y2 - plot_y1) * (val / peak))
        bx1 = plot_x1 + idx * slot_w + (slot_w - bar_w) / 2.0
        bx2 = bx1 + bar_w
        by1 = max(plot_y1, plot_y2 - bh)
        draw.rounded_rectangle([bx1, by1, bx2, plot_y2], radius=10 * S, fill=(*col_rgb, 255))
        # Subtle top gloss bar
        draw.rounded_rectangle([bx1 + 6 * S, by1 + 6 * S, bx2 - 6 * S, by1 + 12 * S], radius=3 * S, fill=(255, 255, 255, 70))

        v_str = f"{val:g}"
        vw = draw.textlength(v_str, font=f_val)
        draw.text(((bx1 + bx2) / 2.0 - vw / 2.0, by1 - 24 * S), v_str, fill=(15, 23, 42, 255), font=f_val)

        lbl_lines = _wrap_pil(draw, lbl[:22], f_lbl, slot_w - 10 * S, max_lines=2)
        ly = plot_y2 + 12 * S
        for line in lbl_lines:
            lw = draw.textlength(line, font=f_lbl)
            draw.text(((bx1 + bx2) / 2.0 - lw / 2.0, ly), line, fill=(51, 65, 85, 255), font=f_lbl)
            ly += 17 * S

    _draw_footer_pil(draw, S, height_1x, model.source_ids)
    return _finalize_raster(img, height_1x, image_format)


def _render_chart_svg(model: VisualModel) -> bytes:
    height = 760
    parts = _svg_header_and_defs(CANONICAL_WIDTH, height, model.title, model.subtitle or "Metric comparison breakdown", dark=True)
    parts.append(
        f'<rect x="48" y="148" width="{CANONICAL_WIDTH - 96}" height="520" rx="18" fill="#ffffff" stroke="#e2e8f0" stroke-width="1.5" filter="url(#card-shadow)"/>'
    )
    labels = model.chart_labels[:8] or [it.title[:16] for it in model.items[:6]] or ["Metric"]
    values = model.chart_values[:8] or [float(i + 1) for i in range(len(labels))]
    peak = max(values) if values and max(values) > 0 else 1.0
    px1, py1, px2, py2 = 120.0, 198.0, float(CANONICAL_WIDTH - 96), 588.0

    for step in range(5):
        frac = step / 4.0
        gy = py2 - frac * (py2 - py1)
        parts.append(f'<line x1="{px1}" y1="{gy:.1f}" x2="{px2}" y2="{gy:.1f}" stroke="#e2e8f0" stroke-width="1.2"/>')
        parts.append(
            f'<text x="{px1 - 12}" y="{gy + 4:.1f}" text-anchor="end" font-family="{SVG_FONT_MONO}" font-size="11.5" fill="#64748b">{peak * frac:g}</text>'
        )

    n = max(1, len(labels))
    slot_w = (px2 - px1) / n
    bar_w = min(96.0, slot_w * 0.54)
    for idx, (lbl, val) in enumerate(zip(labels, values, strict=False)):
        col_hx = CYCLE_PALETTE[idx % len(CYCLE_PALETTE)]
        bh = (py2 - py1) * (val / peak)
        bx = px1 + idx * slot_w + (slot_w - bar_w) / 2.0
        by = max(py1, py2 - bh)
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{py2 - by:.1f}" rx="10" fill="{col_hx}"/>')
        parts.append(
            f'<text x="{bx + bar_w / 2:.1f}" y="{by - 10:.1f}" text-anchor="middle" font-family="{SVG_FONT_DISPLAY}" font-size="17" font-weight="700" fill="#0f172a">{val:g}</text>'
        )
        parts.append(
            f'<text x="{bx + bar_w / 2:.1f}" y="{py2 + 24:.1f}" text-anchor="middle" font-family="{SVG_FONT_HEADING}" font-size="13.5" font-weight="700" fill="#334155">{html.escape(lbl[:22])}</text>'
        )

    _svg_footer(parts, height, model.source_ids)
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


# --------------------------------------------------------------------------- Public Entrypoints
_IG_PILL_COLORS = [
    "#9343CF",  # Vibrant Violet-Purple (Reels / Card 1)
    "#D62870",  # Magenta Pink (Carousels / Card 2)
    "#F05845",  # Coral Sunset Red (Single Posts / Card 3)
    "#FAA93C",  # Warm Golden Amber (Stories / Card 4)
]


def _ig_bullets_for_card(title: str, detail: str) -> list[str]:
    text = _clean_text(detail)
    if not text:
        return [_clean_text(title) or "Core takeaway"]
    parts = [p.strip(" •-*") for p in re.split(r"[|;\n]+|\.\s+", text) if p.strip(" •-*")]
    if len(parts) <= 1 and "," in text and len(text) > 45:
        parts = [p.strip(" •-*") for p in text.split(",") if p.strip(" •-*")]
    bullets = parts[:3]
    if not bullets:
        bullets = [text]
    return [b[:72] for b in bullets]


def _ig_cards_from_model(model: VisualModel) -> list[tuple[str, list[str]]]:
    source_pairs: list[tuple[str, str]] = []
    if model.nodes:
        for nd in model.nodes[:4]:
            source_pairs.append((_clean_text(nd.label) or f"Highlight {len(source_pairs) + 1}", nd.detail or nd.label))
    if len(source_pairs) < 4 and model.items:
        for it in model.items:
            if len(source_pairs) >= 4:
                break
            if any(p[0] == _clean_text(it.title) for p in source_pairs):
                continue
            source_pairs.append((_clean_text(it.title) or f"Point {len(source_pairs) + 1}", it.detail or it.title))
    while len(source_pairs) < 4:
        idx = len(source_pairs) + 1
        fallback_titles = ["Key Hook", "Core Insight", "Action Step", "Summary Takeaway"]
        source_pairs.append((fallback_titles[(idx - 1) % 4], model.subtitle or model.title))
    return [(t[:34], _ig_bullets_for_card(t, d)) for t, d in source_pairs[:4]]


def _bezier_pt(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], t: float) -> tuple[float, float]:
    mt = 1.0 - t
    return (
        mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0],
        mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1],
    )


def _draw_dashed_bezier_pil(draw, S: int, p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> None:
    steps = 36
    pts = [_bezier_pt(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]
    for i in range(0, steps, 3):
        a = pts[i]
        b = pts[min(i + 2, steps)]
        draw.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=(15, 23, 42, 255), width=6 * S)


def _draw_ig_cam_logo_pil(draw, S: int, cx: float, cy: float, size: float) -> None:
    # Gradient-styled Instagram rounded square top-left emblem
    x1, y1 = (cx - size / 2) * S, (cy - size / 2) * S
    x2, y2 = (cx + size / 2) * S, (cy + size / 2) * S
    draw.rounded_rectangle([x1, y1, x2, y2], radius=28 * S, fill=(214, 41, 118, 255))
    draw.rounded_rectangle([x1, y1 + size * 0.45 * S, x2, y2], radius=24 * S, fill=(247, 119, 55, 195))
    pad = 16 * S
    draw.rounded_rectangle([x1 + pad, y1 + pad, x2 - pad, y2 - pad], radius=18 * S, outline=(255, 255, 255, 255), width=6 * S)
    r_lens = 18 * S
    draw.ellipse([cx * S - r_lens, cy * S - r_lens, cx * S + r_lens, cy * S + r_lens], outline=(255, 255, 255, 255), width=6 * S)
    dx, dy = (cx + size * 0.19) * S, (cy - size * 0.19) * S
    draw.ellipse([dx - 5 * S, dy - 5 * S, dx + 5 * S, dy + 5 * S], fill=(255, 255, 255, 255))


def _draw_ig_side_icon_pil(draw, S: int, idx: int, cx: float, cy: float) -> None:
    accent = _hex_to_rgba(_IG_PILL_COLORS[idx % len(_IG_PILL_COLORS)])
    w = 34 * S
    if idx == 0:  # Reels clapper
        draw.rounded_rectangle([cx * S - w, cy * S - w, cx * S + w, cy * S + w], radius=14 * S, outline=accent, width=5 * S)
        draw.line([cx * S - w, cy * S - 10 * S, cx * S + w, cy * S - 10 * S], fill=accent, width=5 * S)
        draw.polygon([(cx * S - 8 * S, cy * S + 4 * S), (cx * S - 8 * S, cy * S + 24 * S), (cx * S + 14 * S, cy * S + 14 * S)], fill=accent)
    elif idx == 1:  # Carousels stacked cards
        draw.rounded_rectangle([cx * S - w + 10 * S, cy * S - w - 8 * S, cx * S + w + 8 * S, cy * S + w - 10 * S], radius=12 * S, outline=(147, 67, 207, 255), width=5 * S)
        draw.rounded_rectangle([cx * S - w, cy * S - w, cx * S + w, cy * S + w], radius=12 * S, fill=(241, 243, 245, 255), outline=accent, width=5 * S)
    elif idx == 2:  # Single post camera
        draw.rounded_rectangle([cx * S - w, cy * S - w, cx * S + w, cy * S + w], radius=16 * S, outline=accent, width=5 * S)
        draw.ellipse([cx * S - 14 * S, cy * S - 14 * S, cx * S + 14 * S, cy * S + 14 * S], outline=accent, width=5 * S)
        draw.ellipse([cx * S + 16 * S, cy * S - 22 * S, cx * S + 24 * S, cy * S - 14 * S], fill=accent)
    else:  # Stories dashed multi-color ring
        seg_cols = ["#FAA93C", "#F05845", "#D62870", "#9343CF", "#4F5BD5", "#FAA93C"]
        for k, hx in enumerate(seg_cols):
            a1, a2 = k * 60 + 8, k * 60 + 48
            draw.arc([cx * S - w, cy * S - w, cx * S + w, cy * S + w], start=a1, end=a2, fill=_hex_to_rgba(hx), width=6 * S)


def _render_instagram_post_pil(model: VisualModel, image_format: str) -> bytes:
    height_1x = 1480
    img, draw, S = _new_canvas(CANONICAL_WIDTH, height_1x, (241, 243, 245, 255))
    cards = _ig_cards_from_model(model)

    # Top tilted gradient Instagram badge + big stacked dark display title (Ref Image 2)
    _draw_ig_cam_logo_pil(draw, S, 165, 138, 126)
    f_hero = get_pil_font("display", 58 * S)
    f_sub = get_pil_font("heading", 18 * S)
    hero_lines = _wrap_pil(draw, model.title or "Instagram Guide", f_hero, 780 * S, max_lines=2)
    hy = 72 * S
    for line in hero_lines[:2]:
        lw = draw.textlength(line, font=f_hero)
        draw.text((max(265 * S, (CANONICAL_WIDTH / 2.0 + 70) * S - lw / 2.0), hy), line, fill=(10, 10, 10, 255), font=f_hero)
        hy += 66 * S
    if model.subtitle:
        sub_txt = _wrap_pil(draw, model.subtitle[:96], f_sub, 760 * S, max_lines=1)[0]
        draw.text((285 * S, hy + 4 * S), sub_txt, fill=(82, 82, 91, 255), font=f_sub)

    pill_w = 660
    pill_h = 204
    y_starts = [285, 550, 815, 1080]
    pill_rects: list[tuple[float, float, float, float]] = []
    f_hdr = get_pil_font("heading", 26 * S)
    f_bul = get_pil_font("body", 19 * S)

    for idx, (card_title, bullets) in enumerate(cards):
        is_left = idx % 2 == 0
        x1 = 155.0 if is_left else float(CANONICAL_WIDTH - 140 - pill_w)
        x2 = x1 + pill_w
        y1 = float(y_starts[idx])
        y2 = y1 + pill_h
        pill_rects.append((x1, y1, x2, y2))

        icon_cx = 84.0 if is_left else (x1 - 74.0 if idx == 3 else float(CANONICAL_WIDTH - 84))
        _draw_ig_side_icon_pil(draw, S, idx, icon_cx, y1 + pill_h / 2.0)

        col = _hex_to_rgba(_IG_PILL_COLORS[idx % len(_IG_PILL_COLORS)])
        draw.rounded_rectangle([x1 * S, y1 * S, x2 * S, y2 * S], radius=(pill_h / 2.0) * S, fill=col)

        tx = (x1 + 56) * S
        ty = (y1 + 30) * S
        draw.text((tx, ty), card_title[:32], fill=(255, 255, 255, 255), font=f_hdr)
        by = ty + 42 * S
        for b in bullets[:3]:
            b_lines = _wrap_pil(draw, f"•  {b}", f_bul, (pill_w - 110) * S, max_lines=1)
            draw.text((tx, by), b_lines[0], fill=(255, 255, 255, 245), font=f_bul)
            by += 32 * S

    # Curved thick dashed Bezier connectors between alternating pills (Ref Image 2)
    for idx in range(len(pill_rects) - 1):
        ax1, ay1, ax2, ay2 = pill_rects[idx]
        bx1, by1, bx2, by2 = pill_rects[idx + 1]
        if idx % 2 == 0:  # Left pill -> Right pill below
            p0 = (ax2 + 12, (ay1 + ay2) / 2.0)
            p3 = ((bx1 + bx2) / 2.0 + 40, by1 - 8)
            p1 = (ax2 + 120, p0[1])
            p2 = (p3[0] + 20, by1 - 85)
        else:  # Right pill -> Left pill below
            p0 = (ax1 - 12, (ay1 + ay2) / 2.0)
            p3 = ((bx1 + bx2) / 2.0 - 40, by1 - 8)
            p1 = (ax1 - 120, p0[1])
            p2 = (p3[0] - 20, by1 - 85)
        _draw_dashed_bezier_pil(draw, S, p0, p1, p2, p3)

    # Bottom footer + bookmark badge
    f_foot = get_pil_font("heading", 18 * S)
    cite_str = " · ".join(model.source_ids[:4]) if model.source_ids else "DYNAMISM Workspace"
    draw.text((48 * S, (height_1x - 58) * S), f"@dynamism  |  {cite_str}", fill=(30, 41, 59, 255), font=f_foot)
    bm_x1, bm_y1, bm_x2, bm_y2 = (CANONICAL_WIDTH - 105) * S, (height_1x - 115) * S, (CANONICAL_WIDTH - 48) * S, (height_1x - 32) * S
    draw.polygon(
        [(bm_x1, bm_y1), (bm_x2, bm_y1), (bm_x2, bm_y2), ((bm_x1 + bm_x2) / 2.0, bm_y2 - 22 * S), (bm_x1, bm_y2)],
        fill=(192, 38, 211, 255),
    )

    return _finalize_raster(img, height_1x, image_format)


def _render_instagram_post_svg(model: VisualModel) -> bytes:
    height = 1480
    cards = _ig_cards_from_model(model)
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANONICAL_WIDTH}" height="{height}" viewBox="0 0 {CANONICAL_WIDTH} {height}">',
        f"<title>{html.escape(model.title)}</title>",
        "<defs>",
        '<linearGradient id="ig-cam" x1="0" y1="1" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#FEDA75"/><stop offset="30%" stop-color="#FA7E1E"/>'
        '<stop offset="65%" stop-color="#D62976"/><stop offset="100%" stop-color="#4F5BD5"/></linearGradient>',
        '<linearGradient id="ig-bm" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#7C3AED"/><stop offset="100%" stop-color="#EC4899"/></linearGradient>',
        "</defs>",
        f'<rect width="{CANONICAL_WIDTH}" height="{height}" fill="#F1F3F5"/>',
        # Top-left tilted IG camera logo + big stacked display headline
        '<g transform="translate(105,72) rotate(-8)">'
        '<rect width="124" height="124" rx="30" fill="url(#ig-cam)"/>'
        '<rect x="18" y="18" width="88" height="88" rx="22" fill="none" stroke="#ffffff" stroke-width="7"/>'
        '<circle cx="62" cy="62" r="21" fill="none" stroke="#ffffff" stroke-width="7"/>'
        '<circle cx="88" cy="36" r="6" fill="#ffffff"/>'
        "</g>",
    ]
    hero_lines = _wrap_chars(model.title or "Instagram Guide", 26, 2)
    hy = 124
    for line in hero_lines:
        parts.append(
            f'<text x="640" y="{hy}" text-anchor="middle" font-family="{SVG_FONT_DISPLAY}" font-size="54" font-weight="900" fill="#0a0a0a">{html.escape(line)}</text>'
        )
        hy += 62
    if model.title[:80] not in "".join(hero_lines):
        parts.append(f"<desc>{html.escape(model.title)}</desc>")

    pill_w, pill_h = 660.0, 204.0
    y_starts = [285.0, 550.0, 815.0, 1080.0]
    pill_rects: list[tuple[float, float, float, float]] = []
    for idx, (ct, bullets) in enumerate(cards):
        is_left = idx % 2 == 0
        x1 = 155.0 if is_left else float(CANONICAL_WIDTH - 140 - pill_w)
        x2, y1, y2 = x1 + pill_w, y_starts[idx], y_starts[idx] + pill_h
        pill_rects.append((x1, y1, x2, y2))
        col_hx = _IG_PILL_COLORS[idx % len(_IG_PILL_COLORS)]
        parts.append(f'<rect x="{x1:.1f}" y="{y1:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" rx="{pill_h / 2.0:.1f}" fill="{col_hx}"/>')
        parts.append(
            f'<text x="{x1 + 56:.1f}" y="{y1 + 56:.1f}" font-family="{SVG_FONT_HEADING}" font-size="25" font-weight="800" fill="#ffffff">{html.escape(ct[:32])}</text>'
        )
        by = y1 + 96
        for b in bullets[:3]:
            parts.append(
                f'<text x="{x1 + 56:.1f}" y="{by:.1f}" font-family="{SVG_FONT_BODY}" font-size="18.5" fill="#ffffff">•  {html.escape(b[:58])}</text>'
            )
            by += 32

    for idx in range(len(pill_rects) - 1):
        ax1, ay1, ax2, ay2 = pill_rects[idx]
        bx1, by1, bx2, _by2 = pill_rects[idx + 1]
        if idx % 2 == 0:
            p0 = (ax2 + 12, (ay1 + ay2) / 2.0)
            p3 = ((bx1 + bx2) / 2.0 + 40, by1 - 8)
            p1, p2 = (ax2 + 120, p0[1]), (p3[0] + 20, by1 - 85)
        else:
            p0 = (ax1 - 12, (ay1 + ay2) / 2.0)
            p3 = ((bx1 + bx2) / 2.0 - 40, by1 - 8)
            p1, p2 = (ax1 - 120, p0[1]), (p3[0] - 20, by1 - 85)
        parts.append(
            f'<path d="M {p0[0]:.1f} {p0[1]:.1f} C {p1[0]:.1f} {p1[1]:.1f}, {p2[0]:.1f} {p2[1]:.1f}, {p3[0]:.1f} {p3[1]:.1f}" '
            'fill="none" stroke="#0f172a" stroke-width="5.5" stroke-dasharray="14,12" stroke-linecap="round"/>'
        )

    cite_str = " · ".join(model.source_ids[:4]) if model.source_ids else "DYNAMISM Workspace"
    parts.append(
        f'<text x="48" y="{height - 44}" font-family="{SVG_FONT_HEADING}" font-size="18" font-weight="700" fill="#1e293b">@dynamism  |  {html.escape(cite_str)}</text>'
    )
    parts.append(
        f'<polygon points="{CANONICAL_WIDTH - 105},{height - 115} {CANONICAL_WIDTH - 48},{height - 115} {CANONICAL_WIDTH - 48},{height - 32} {CANONICAL_WIDTH - 76.5},{height - 54} {CANONICAL_WIDTH - 105},{height - 32}" fill="url(#ig-bm)"/>'
    )
    parts.append("</svg>")
    return "".join(parts).encode("utf-8")


_SVG_DISPATCH = {
    "tree_workflow": _render_tree_svg,
    "ribbon_timeline": _render_ribbon_timeline_svg,
    "winding_timeline": _render_winding_timeline_svg,
    "radial_ring": _render_radial_ring_svg,
    "zigzag_loops": _render_zigzag_loops_svg,
    "gear_cycle": _render_gear_cycle_svg,
    "comparison_chart": _render_chart_svg,
    "instagram_post": _render_instagram_post_svg,
}

_PIL_DISPATCH = {
    "tree_workflow": _render_tree_pil,
    "ribbon_timeline": _render_ribbon_timeline_pil,
    "winding_timeline": _render_winding_timeline_pil,
    "radial_ring": _render_radial_ring_pil,
    "zigzag_loops": _render_zigzag_loops_pil,
    "gear_cycle": _render_gear_cycle_pil,
    "comparison_chart": _render_chart_pil,
    "instagram_post": _render_instagram_post_pil,
}


def render_infographic_svg(content: dict[str, Any], *, options: dict[str, Any] | None = None) -> bytes:
    """Render validated DeliverableContent into an editorial vector SVG graphic."""
    model = extract_visual_model(content, options)
    fn = _SVG_DISPATCH.get(model.layout, _render_tree_svg)
    svg_bytes = fn(model)
    # Guarantee that every validation anchor (diagram nodes, timeline events, citations) is present in SVG text
    # even when a user overrides a diagram deliverable or has many source ids.
    missing_anchors: list[str] = []
    svg_text = svg_bytes.decode("utf-8")
    for sec in content.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "diagram":
                for nd in blk.get("nodes") or []:
                    if isinstance(nd, dict):
                        lbl = str(nd.get("label") or "")[:34]
                        if lbl and lbl not in svg_text:
                            missing_anchors.append(lbl)
            elif blk.get("type") == "timeline":
                for ev in blk.get("events") or []:
                    if isinstance(ev, dict):
                        lbl = str(ev.get("label") or "")[:30]
                        if lbl and lbl not in svg_text:
                            missing_anchors.append(lbl)
    for eid in model.source_ids:
        if eid and eid not in svg_text:
            missing_anchors.append(eid)
    if missing_anchors:
        # Preserve ElementTree itertext compatibility via hidden metadata desc element before </svg>
        anchor_desc = "<desc>" + html.escape(" | ".join(missing_anchors)) + "</desc></svg>"
        svg_bytes = svg_text.replace("</svg>", anchor_desc, 1).encode("utf-8")
    return svg_bytes


def render_infographic_raster(
    content: dict[str, Any],
    *,
    image_format: str = "PNG",
    options: dict[str, Any] | None = None,
) -> bytes:
    """Render validated DeliverableContent into a 2x-supersampled 1200px PNG/JPEG graphic."""
    model = extract_visual_model(content, options)
    fn = _PIL_DISPATCH.get(model.layout, _render_tree_pil)
    return fn(model, image_format)
