"""Designed Executive Summary rendering engine for PDF & HTML deliverables.

Produces five distinct executive summary visual layouts inspired by structured
briefing and slide designs, supporting English (`en`), Hindi (`hi`), and Telugu (`te`)
output labels and Indic OpenType shaping via Chromium headless PDF print:

- ``kpi_pillars``: Circular left share gauge + 4 bold colored KPI/header blocks (#1/#2/#3)
  + gray middle chevron band + 4-segment teal footer bar.
- ``executive_grid``: Dark slate metadata header table paired with a bold 2-column
  category-to-content milestone/status/requests/issues/notes matrix.
- ``editorial_cards``: Centered navy title with gold divider, cream section header pills
  (Overview / Findings), and dual bottom columns (Strategy Bullets + Highlights).
- ``modern_accent``: Left periwinkle gradient stripe, bold cobalt display header, geometric
  circular rings, cool-gray two-column split band, and crisp bottom context bar.
- ``datasheet_spread``: Emblem + pale sky-blue title banner, 2x2 bright-blue panel grid,
  full-width comparison table, connected timeline circles, and structured metrics row.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SUMMARY_DELIVERABLE_IDS = frozenset(
    {
        "writ.executive_brief",
        "writ.research_summary",
        "writ.executive_summary_series",
        "writ.executive_summary",
    }
)

SUMMARY_LANGUAGES: dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "te": "Telugu",
}

SUMMARY_LAYOUTS = (
    "kpi_pillars",
    "executive_grid",
    "editorial_cards",
    "modern_accent",
    "datasheet_spread",
    "email_letter",
)

EMAIL_DELIVERABLE_IDS = frozenset({"writ.management_memo"})


def is_email_letter(definition_id: str | None = None, options: dict[str, Any] | None = None) -> bool:
    opts = options or {}
    did = str(definition_id or opts.get("definition_id") or "").strip().lower()
    if did and did not in EMAIL_DELIVERABLE_IDS:
        return False
    email_flag = str(opts.get("communication_template") or opts.get("email_layout") or "").strip().lower()
    if email_flag in {"email_letter", "plain_letter"}:
        return True
    return did in EMAIL_DELIVERABLE_IDS

_LOCALIZED_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "executive_summary": "Executive Summary",
        "project_executive_summary": "Project Executive Summary",
        "overview": "Summary Overview",
        "introduction": "Core Insights",
        "brief_history": "Context & Next Steps",
        "key_points": "Key Points",
        "recommendations": "Recommendations",
        "milestones": "Key Milestones",
        "issues_gaps": "Gaps & Limitations",
        "evidence_refs": "Evidence References",
        "competitive_table": "Key Data & Evidence Table",
        "prepared_by": "Prepared By",
        "date_created": "Date Created",
        "audience": "Audience",
        "language": "Language",
        "tone": "Tone",
        "deliverable": "Deliverable",
        "share": "COVERAGE",
        "sections_count": "Sections",
        "points_count": "Key Points",
        "citations_count": "Citations",
        "status_label": "Status",
        "generated": "Generated · Local AI",
    },
    "hi": {
        "executive_summary": "कार्यकारी सारांश",
        "project_executive_summary": "प्रोजेक्ट कार्यकारी सारांश",
        "overview": "सारांश अवलोकन",
        "introduction": "मुख्य अंतर्दृष्टि",
        "brief_history": "संदर्भ और अगले चरण",
        "key_points": "मुख्य बिंदु",
        "recommendations": "अनुशंसाएँ",
        "milestones": "प्रमुख मील के पत्थर",
        "issues_gaps": "कमियाँ और सीमाएँ",
        "evidence_refs": "साक्ष्य संदर्भ",
        "competitive_table": "मुख्य डेटा और साक्ष्य तालिका",
        "prepared_by": "प्रस्तुतकर्ता",
        "date_created": "निर्माण संदर्भ",
        "audience": "दर्शक वर्ग",
        "language": "भाषा",
        "tone": "लहज़ा",
        "deliverable": "डिलीवरेबल",
        "share": "आधार",
        "sections_count": "अनुभाग",
        "points_count": "मुख्य बिंदु",
        "citations_count": "साक्ष्य",
        "status_label": "स्थिति",
        "generated": "स्थानीय AI द्वारा निर्मित",
    },
    "te": {
        "executive_summary": "కార్యనిర్వాహక సారాంశం",
        "project_executive_summary": "ప్రాజెక్ట్ కార్యనిర్వాహక సారాంశం",
        "overview": "సారాంశ అవలోకనం",
        "introduction": "ప్రధాన అంశాలు",
        "brief_history": "నేపథ్యం మరియు తదుపరి చర్యలు",
        "key_points": "ముఖ్య అంశాలు",
        "recommendations": "సిఫార్సులు",
        "milestones": "ప్రధాన మైలురాళ్ళు",
        "issues_gaps": "లోపాలు మరియు పరిమితులు",
        "evidence_refs": "ఆధార సూచనలు",
        "competitive_table": "ప్రధాన డేటా మరియు ఆధార పట్టిక",
        "prepared_by": "రూపొందించినవారు",
        "date_created": "నిర్మాణ సూచన",
        "audience": "ప్రేక్షకులు",
        "language": "భాష",
        "tone": "స్వరం",
        "deliverable": "డెలివరబుల్",
        "share": "ఆధారం",
        "sections_count": "విభాగాలు",
        "points_count": "ముఖ్య అంశాలు",
        "citations_count": "ఆధారాలు",
        "status_label": "స్థితి",
        "generated": "లోకల్ AI ద్వారా రూపొందించబడింది",
    },
}


def is_summary_deliverable(definition_id: str | None = None, options: dict[str, Any] | None = None) -> bool:
    opts = options or {}
    did = str(definition_id or opts.get("definition_id") or "").strip().lower()
    if did in SUMMARY_DELIVERABLE_IDS:
        return True
    if did:
        return False
    layout = str(opts.get("summary_layout") or "").strip().lower()
    return layout in SUMMARY_LAYOUTS


def content_has_non_latin(content: dict[str, Any]) -> bool:
    """Return True if title, subtitle, or section text includes non-Latin script characters (e.g. Hindi/Telugu)."""
    texts = [str(content.get("title") or ""), str(content.get("subtitle") or "")]
    for sec in content.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        texts.append(str(sec.get("title") or ""))
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            texts.append(str(blk.get("text") or ""))
            for item in blk.get("items") or []:
                texts.append(str(item.get("text") or item.get("value") or item) if isinstance(item, dict) else str(item))
    joined = " ".join(texts)
    return any(
        (0x0900 <= ord(ch) <= 0x0DFF)
        or (0x0370 <= ord(ch) <= 0x1CFF)
        or (ord(ch) >= 0x2E80)
        for ch in joined
    )


@dataclass
class SummarySectionData:
    id: str
    title: str
    paragraphs: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    metrics: list[tuple[str, str]] = field(default_factory=list)
    tables: list[tuple[list[str], list[list[str]]]] = field(default_factory=list)


@dataclass
class SummaryModel:
    layout: str
    language: str
    title: str
    subtitle: str
    audience: str
    tone: str
    definition_id: str
    request_id: str
    sections: list[SummarySectionData] = field(default_factory=list)
    all_points: list[str] = field(default_factory=list)
    all_metrics: list[tuple[str, str]] = field(default_factory=list)
    first_table: tuple[list[str], list[list[str]]] | None = None
    citations: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


def resolve_summary_layout(content: dict[str, Any], options: dict[str, Any] | None = None) -> str:
    opts = options or {}
    metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
    resolved_id = str(
        opts.get("definition_id") or content.get("definition_id") or metadata.get("deliverable_id") or ""
    ).strip().lower()
    if is_email_letter(resolved_id, opts) or (
        (not resolved_id or resolved_id in EMAIL_DELIVERABLE_IDS)
        and str(metadata.get("communication_template") or metadata.get("email_layout") or "").strip().lower()
        in {"email_letter", "plain_letter"}
    ):
        return "email_letter"
    explicit = str(opts.get("summary_layout") or metadata.get("summary_layout") or "").strip().lower()
    if explicit in SUMMARY_LAYOUTS and explicit != "email_letter":
        return explicit

    hint_text = " ".join(
        [
            str(opts.get("request_text") or ""),
            str(content.get("title") or ""),
            str(content.get("subtitle") or ""),
        ]
    ).casefold()
    if any(k in hint_text for k in ("pillar", "kpi", "share", "slide", "chevron")):
        return "kpi_pillars"
    if any(k in hint_text for k in ("milestone", "issues summary", "requests", "matrix", "grid")):
        return "executive_grid"
    if any(k in hint_text for k in ("problem statement", "strategy", "investment", "editorial")):
        return "editorial_cards"
    if any(k in hint_text for k in ("brief history", "modern", "accent", "introduction")):
        return "modern_accent"
    if any(k in hint_text for k in ("competitive", "projection", "datasheet", "spread", "series", "packet")):
        return "datasheet_spread"

    def_id = str(content.get("definition_id") or opts.get("definition_id") or metadata.get("deliverable_id") or "").lower()
    if def_id == "writ.executive_summary_series":
        return "datasheet_spread"
    if def_id == "writ.research_summary":
        return "modern_accent"
    return "kpi_pillars"


def extract_summary_model(content: dict[str, Any], options: dict[str, Any] | None = None) -> SummaryModel:
    opts = options or {}
    metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
    raw_lang = str(opts.get("summary_language") or metadata.get("language") or "en").strip().lower()
    language = raw_lang if raw_lang in SUMMARY_LANGUAGES else "en"
    layout = resolve_summary_layout(content, options)
    labels = _LOCALIZED_LABELS[language]

    title = str(content.get("title") or labels["executive_summary"]).strip()
    subtitle = str(content.get("subtitle") or "").strip()
    audience = str(metadata.get("audience") or "MANAGEMENT").replace("_", " ").title()
    tone = str(metadata.get("tone") or "professional").title()
    definition_id = str(content.get("definition_id") or opts.get("definition_id") or metadata.get("deliverable_id") or "")
    request_id = str(metadata.get("transformation_request_id") or "")

    sections_data: list[SummarySectionData] = []
    all_points: list[str] = []
    all_metrics: list[tuple[str, str]] = []
    first_table: tuple[list[str], list[list[str]]] | None = None

    for sec in content.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        sec_id = str(sec.get("id") or "section").strip()
        sec_title = str(sec.get("title") or sec_id or "Section").strip()
        item = SummarySectionData(id=sec_id, title=sec_title)
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            kind = str(blk.get("type") or "")
            if kind in {"paragraph", "quote", "code"}:
                txt = str(blk.get("text") or "").strip()
                if txt:
                    item.paragraphs.append(txt)
                    all_points.append(txt)
            elif kind in {"list", "checklist", "steps"}:
                for entry in blk.get("items") or []:
                    txt = str(entry.get("text") or entry.get("value") or "").strip() if isinstance(entry, dict) else str(entry).strip()
                    if txt:
                        item.bullets.append(txt)
                        all_points.append(txt)
            elif kind in {"key_values", "metrics"}:
                for entry in blk.get("items") or []:
                    if not isinstance(entry, dict):
                        continue
                    k = str(entry.get("key") or entry.get("label") or "").strip()
                    v = str(entry.get("value") or "").strip()
                    u = str(entry.get("unit") or "").strip()
                    val_str = f"{v} {u}".strip() if v else u
                    if k or val_str:
                        item.metrics.append((k or labels["overview"], val_str))
                        all_metrics.append((k or labels["overview"], val_str))
            elif kind == "table":
                cols = [str(c) for c in (blk.get("columns") or [])]
                rows = [[str(cell) for cell in row] for row in (blk.get("rows") or []) if isinstance(row, list)]
                if cols:
                    item.tables.append((cols, rows))
                    if first_table is None:
                        first_table = (cols, rows)
            elif kind == "timeline":
                for ev in blk.get("events") or []:
                    if isinstance(ev, dict):
                        line = f"{ev.get('when', '')}: {ev.get('label', '')}".strip(": ")
                        if ev.get("detail"):
                            line = f"{line} — {ev['detail']}"
                        if line:
                            item.bullets.append(line)
                            all_points.append(line)
            elif kind == "chart":
                for lbl, val in zip(blk.get("labels") or [], blk.get("values") or [], strict=False):
                    all_metrics.append((str(lbl), str(val)))
        sections_data.append(item)

    citations: list[str] = []
    for c in content.get("citations") or []:
        if isinstance(c, dict):
            eid = str(c.get("evidence_id") or c.get("id") or "").strip()
            if eid and eid not in citations:
                citations.append(eid)

    gaps: list[str] = []
    for g in content.get("gaps") or []:
        if isinstance(g, dict):
            reason = str(g.get("reason") or "").strip()
            sec_name = str(g.get("section") or "").strip()
            if reason:
                gaps.append(f"{sec_name}: {reason}".strip(": "))

    return SummaryModel(
        layout=layout,
        language=language,
        title=title,
        subtitle=subtitle,
        audience=audience,
        tone=tone,
        definition_id=definition_id,
        request_id=request_id,
        sections=sections_data,
        all_points=all_points,
        all_metrics=all_metrics,
        first_table=first_table,
        citations=citations,
        gaps=gaps,
    )


def _esc(val: str) -> str:
    return html.escape(str(val or ""))


def _clip_text(val: str, limit: int = 240) -> str:
    clean = re.sub(r"\s+", " ", str(val or "")).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def _section_text_items(sec: SummarySectionData, max_bullets: int = 6) -> str:
    parts: list[str] = []
    for p in sec.paragraphs[:3]:
        parts.append(f'<p class="body-p">{_esc(p)}</p>')
    if sec.bullets:
        parts.append('<ul class="bullet-list">')
        for b in sec.bullets[:max_bullets]:
            parts.append(f"<li>{_esc(b)}</li>")
        parts.append("</ul>")
    if sec.metrics:
        parts.append('<div class="kv-grid">')
        for k, v in sec.metrics[:6]:
            parts.append(f'<div class="kv-item"><span class="kv-k">{_esc(k)}</span><span class="kv-v">{_esc(v)}</span></div>')
        parts.append("</div>")
    for cols, rows in sec.tables[:1]:
        parts.append('<table class="data-tbl"><thead><tr>')
        for c in cols:
            parts.append(f"<th>{_esc(c)}</th>")
        parts.append("</tr></thead><tbody>")
        for r in rows[:8]:
            parts.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r[: len(cols)]) + "</tr>")
        parts.append("</tbody></table>")
    return "".join(parts) or '<p class="body-p muted">—</p>'


def _render_kpi_pillars(m: SummaryModel, lbl: dict[str, str]) -> str:
    # 4 vibrant flat color headers matching Ref Image 1
    pillar_colors = ["#7DA440", "#DE5332", "#EBAE43", "#2D759B"]
    pillar_icons = ["⚑", "»", "★", "◈"]
    # Build 4 hero pillar columns from sections & points
    sec_cards: list[tuple[str, str, str]] = []
    for idx in range(4):
        if idx < len(m.sections):
            s = m.sections[idx]
            metric = (
                m.all_metrics[idx][1]
                if idx < len(m.all_metrics) and m.all_metrics[idx][1]
                else f"0{idx + 1}"
            )
            body = _clip_text(" ".join(s.paragraphs[:1] or s.bullets[:2]), 185) or s.title
            sec_cards.append((metric[:16], s.title[:28], body))
        else:
            pt = m.all_points[idx] if idx < len(m.all_points) else m.title
            sec_cards.append((f"0{idx + 1}", lbl["key_points"], _clip_text(pt, 185)))

    ring_value = f"{len(m.sections)}" if len(m.sections) else "1"
    ring_caption = (
        _clip_text(m.all_points[0], 170)
        if m.all_points
        else _clip_text(m.subtitle or m.title, 170)
    )

    chevrons: list[tuple[str, str]] = []
    chevron_sources = m.all_points[1:4] if len(m.all_points) > 1 else m.all_points[:3]
    for i in range(3):
        heading = m.sections[i].title[:30] if i < len(m.sections) else f"{lbl['key_points']} #{i + 1}"
        body = _clip_text(chevron_sources[i], 235) if i < len(chevron_sources) else _clip_text(m.subtitle or m.title, 180)
        chevrons.append((heading, body))

    footer_cells: list[str] = []
    for i in range(4):
        if i < len(m.citations):
            footer_cells.append(m.citations[i])
        elif i < len(m.sections):
            footer_cells.append(m.sections[i].title[:24])
        else:
            footer_cells.append(lbl["generated"])

    css = """
    .top-wrap{padding:26px 28px 20px;background:#ffffff;}
    .hero-title{font-size:24px;font-weight:800;color:#111827;margin:0 0 18px;letter-spacing:-0.02em;}
    .hero-sub{font-size:11.5px;color:#4b5563;margin:-12px 0 16px;}
    .pillars-row{display:grid;grid-template-columns:152px repeat(4, minmax(0,1fr));gap:12px;align-items:start;}
    .ring-col{text-align:center;}
    .ring{width:118px;height:118px;border-radius:50%;border:10px solid #5EB299;display:flex;flex-direction:column;align-items:center;justify-content:center;margin:0 auto 10px;background:#fff;}
    .ring-val{font-size:24px;font-weight:800;color:#111827;line-height:1.1;}
    .ring-lbl{font-size:9px;font-weight:700;letter-spacing:.08em;color:#374151;margin-top:2px;}
    .ring-desc{font-size:9.5px;line-height:1.45;color:#374151;margin:0;}
    .pillar-box{text-align:center;position:relative;padding-top:8px;}
    .pillar-head{position:relative;color:#fff;padding:18px 8px 14px;border-radius:3px;min-height:74px;display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 3px 10px rgba(0,0,0,0.08);}
    .pillar-badge{position:absolute;top:-10px;left:10px;width:30px;height:30px;border-radius:50%;background:#fff;border:2px solid #d1d5db;color:#1f2937;font-size:13px;font-weight:800;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,0.12);}
    .p-num{font-size:16px;font-weight:800;line-height:1.15;}
    .p-hdr{font-size:10px;font-weight:700;letter-spacing:.04em;opacity:.96;margin-top:3px;}
    .p-tag{font-size:15px;font-weight:800;color:#111827;margin:8px 0 4px;}
    .p-txt{font-size:9.5px;line-height:1.45;color:#374151;margin:0;}
    .band-gray{background:#F2F3F5;padding:18px 28px 20px;}
    .chev-grid{display:grid;grid-template-columns:repeat(3, minmax(0,1fr));gap:16px;}
    .chev-banner{background:#224B7F;color:#fff;font-size:12px;font-weight:700;text-align:center;padding:10px 18px;clip-path:polygon(0 0, 93% 0, 100% 50%, 93% 100%, 0 100%, 5% 50%);}
    .chev-body{font-size:10px;line-height:1.5;color:#1f2937;margin:10px 6px 0;}
    .teal-strip{display:grid;grid-template-columns:repeat(4,1fr);background:#5FB399;color:#fff;font-size:10.5px;font-weight:700;text-align:center;}
    .teal-cell{padding:11px 8px;border-right:1px solid rgba(255,255,255,0.45);}
    .teal-cell:last-child{border-right:0;}
    .full-details{padding:16px 28px 20px;background:#fff;border-top:1px solid #e5e7eb;}
    .sec-card{margin-bottom:12px;break-inside:avoid;}
    .sec-card h3{font-size:12px;font-weight:800;color:#224B7F;margin:0 0 4px;border-bottom:1px solid #e5e7eb;padding-bottom:3px;}
    """

    pillars_html = "".join(
        f"""<div class="pillar-box">
          <div class="pillar-head" style="background:{pillar_colors[i]};">
            <span class="pillar-badge" style="border-color:{pillar_colors[i]};color:{pillar_colors[i]};">{pillar_icons[i]}</span>
            <div class="p-num">{_esc(num)}</div>
            <div class="p-hdr">{_esc(hdr)}</div>
          </div>
          <div class="p-tag">{'#' + str(i) if i > 0 else _esc(lbl['status_label'])}</div>
          <p class="p-txt">{_esc(desc)}</p>
        </div>"""
        for i, (num, hdr, desc) in enumerate(sec_cards)
    )

    chev_html = "".join(
        f"""<div>
          <div class="chev-banner">{_esc(h)}</div>
          <p class="chev-body">{_esc(b)}</p>
        </div>"""
        for h, b in chevrons
    )

    full_sections = "".join(
        f'<div class="sec-card"><h3>{_esc(s.title)}</h3>{_section_text_items(s)}</div>'
        for s in m.sections
    )

    teal_html = "".join(f'<div class="teal-cell">{_esc(c)}</div>' for c in footer_cells)

    return css, f"""
    <div class="top-wrap">
      <h1 class="hero-title">{_esc(m.title)}</h1>
      {f'<p class="hero-sub">{_esc(m.subtitle)}</p>' if m.subtitle else ''}
      <div class="pillars-row">
        <div class="ring-col">
          <div class="ring">
            <div class="ring-val">{_esc(ring_value)}</div>
            <div class="ring-lbl">{_esc(lbl['share'])}</div>
          </div>
          <p class="ring-desc">{_esc(ring_caption)}</p>
        </div>
        {pillars_html}
      </div>
    </div>
    <div class="band-gray">
      <div class="chev-grid">{chev_html}</div>
    </div>
    <div class="teal-strip">{teal_html}</div>
    <div class="full-details">{full_sections}</div>
    """


def _render_executive_grid(m: SummaryModel, lbl: dict[str, str]) -> str:
    css = """
    .eg-wrap{padding:24px 26px;background:#ffffff;}
    .eg-title{font-size:21px;font-weight:800;letter-spacing:.04em;color:#52525b;margin:0 0 12px;}
    .eg-meta{width:100%;border-collapse:collapse;margin-bottom:14px;font-size:10px;}
    .eg-meta th{width:185px;background:#2A3441;color:#ffffff;text-align:left;padding:6px 10px;font-weight:700;border:1px solid #d1d5db;letter-spacing:.05em;}
    .eg-meta td{background:#ffffff;color:#111827;padding:6px 10px;border:1px solid #cbd5e1;}
    .eg-matrix{width:100%;border-collapse:collapse;font-size:10.5px;}
    .eg-matrix tr{break-inside:avoid;}
    .eg-matrix th{width:185px;background:#2E3B4E;color:#ffffff;text-align:left;vertical-align:middle;padding:18px 12px;font-weight:700;font-size:10.5px;letter-spacing:.04em;border:1px solid #9ca3af;}
    .eg-matrix td{background:#ffffff;color:#1f2937;padding:14px 16px;vertical-align:top;border:1px solid #9ca3af;}
    .eg-matrix tr:last-child td{background:#F3F4F6;}
    """
    meta_rows = [
        (lbl["deliverable"], m.title),
        (lbl["audience"], m.audience),
        (lbl["language"], SUMMARY_LANGUAGES.get(m.language, m.language)),
        (lbl["prepared_by"], lbl["generated"]),
        (lbl["evidence_refs"], ", ".join(m.citations[:6]) or "—"),
    ]
    meta_html = "".join(f"<tr><th>{_esc(k)}</th><td>{_esc(v)}</td></tr>" for k, v in meta_rows)

    rows_html = "".join(
        f"<tr><th>{_esc(sec.title)}</th><td>{_section_text_items(sec)}</td></tr>"
        for sec in m.sections
    )
    if m.gaps:
        rows_html += f'<tr><th>{_esc(lbl["issues_gaps"])}</th><td><ul class="bullet-list">' + "".join(
            f"<li>{_esc(g)}</li>" for g in m.gaps[:6]
        ) + "</ul></td></tr>"

    return css, f"""
    <div class="eg-wrap">
      <h1 class="eg-title">{_esc(lbl['project_executive_summary'])}</h1>
      <table class="eg-meta">{meta_html}</table>
      <table class="eg-matrix">{rows_html}</table>
    </div>
    """


def _render_editorial_cards(m: SummaryModel, lbl: dict[str, str]) -> str:
    css = """
    .ed-wrap{padding:26px 32px;background:#ffffff;}
    .ed-title{text-align:center;font-size:24px;font-weight:800;letter-spacing:.06em;color:#355C8A;margin:0 0 10px;}
    .ed-rule{height:2px;background:#EAE2D6;border:0;margin:0 0 20px;}
    .ed-block{border:1px solid #e5e7eb;border-top:0;padding:12px 16px 14px;margin-bottom:16px;break-inside:avoid;}
    .ed-pill{display:inline-block;background:#F4EFE8;color:#355C8A;font-size:12px;font-weight:800;letter-spacing:.08em;padding:6px 14px;margin-bottom:8px;}
    .ed-cols{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:6px;}
    .ed-col-card{border:1px solid #e5e7eb;padding:12px 14px;break-inside:avoid;}
    .ed-subtitle{text-align:center;font-size:11px;color:#4b5563;margin:-10px 0 14px;}
    """
    top_sections = m.sections[:2]
    bottom_left = m.sections[2] if len(m.sections) > 2 else None
    bottom_right = m.sections[3] if len(m.sections) > 3 else None

    top_html = "".join(
        f"""<div class="ed-pill">{_esc(sec.title)}</div>
        <div class="ed-block">{_section_text_items(sec)}</div>"""
        for sec in top_sections
    )

    cols_html = ""
    if bottom_left or bottom_right or len(m.sections) > 4:
        left_content = _section_text_items(bottom_left) if bottom_left else (
            '<ul class="bullet-list">' + "".join(f"<li>{_esc(b)}</li>" for b in m.all_points[:5]) + "</ul>"
        )
        left_title = bottom_left.title if bottom_left else lbl["key_points"]
        right_parts = [_section_text_items(bottom_right)] if bottom_right else []
        for extra_sec in m.sections[4:]:
            right_parts.append(f'<div class="ed-pill" style="margin-top:10px;">{_esc(extra_sec.title)}</div>{_section_text_items(extra_sec)}')
        right_title = bottom_right.title if bottom_right else lbl["evidence_refs"]
        if not right_parts:
            right_parts.append(f'<p class="body-p">{_esc(", ".join(m.citations) or "—")}</p>')
        cols_html = f"""
        <div class="ed-cols">
          <div>
            <div class="ed-pill">{_esc(left_title)}</div>
            <div class="ed-col-card">{left_content}</div>
          </div>
          <div>
            <div class="ed-pill">{_esc(right_title)}</div>
            <div class="ed-col-card">{"".join(right_parts)}</div>
          </div>
        </div>
        """

    return css, f"""
    <div class="ed-wrap">
      <h1 class="ed-title">{_esc(m.title)}</h1>
      {f'<p class="ed-subtitle">{_esc(m.subtitle)}</p>' if m.subtitle else ''}
      <hr class="ed-rule" />
      {top_html}
      {cols_html}
    </div>
    """


def _render_modern_accent(m: SummaryModel, lbl: dict[str, str]) -> str:
    css = """
    .ma-shell{position:relative;overflow:hidden;background:#ffffff;padding:28px 34px 22px 54px;}
    .ma-bar{position:absolute;left:18px;top:0;width:22px;height:210px;border-radius:0 0 14px 14px;background:linear-gradient(180deg,#7B8CE0 0%,#90B8F0 100%);}
    .ma-ring-tr{position:absolute;right:-38px;top:-22px;width:130px;height:130px;border-radius:50%;border:18px solid #5972BD;}
    .ma-ring-bl{position:absolute;left:-44px;top:360px;width:110px;height:110px;border-radius:50%;border:14px solid #A4C5EE;}
    .ma-brand{font-size:10.5px;font-weight:800;letter-spacing:.1em;color:#111827;margin:0 0 8px;}
    .ma-hero{font-size:32px;font-weight:900;line-height:1.08;color:#4B6EB3;margin:0 0 14px;max-width:520px;}
    .ma-sub{font-size:11.5px;color:#374151;margin:-6px 0 18px;}
    .ma-band{background:#F3F5F8;margin:0 -34px 20px -54px;padding:22px 34px 22px 54px;display:grid;grid-template-columns:1fr 1fr;gap:26px;}
    .ma-col-right{border-left:1.5px solid #4B6EB3;padding-left:24px;}
    .ma-h2{font-size:13px;font-weight:800;color:#2E78B4;letter-spacing:.04em;margin:0 0 8px;}
    .ma-lower{margin-top:8px;}
    .ma-foot{margin-top:20px;background:#F3F5F8;margin-left:-54px;margin-right:-34px;padding:12px 34px 12px 54px;display:flex;justify-content:space-between;font-size:9.5px;color:#374151;border-top:1px solid #e5e7eb;}
    """
    sec0 = m.sections[0] if len(m.sections) > 0 else None
    sec1 = m.sections[1] if len(m.sections) > 1 else None
    rest = m.sections[2:]

    lower_html = "".join(
        f'<div style="margin-bottom:14px;break-inside:avoid;"><h3 class="ma-h2">{_esc(s.title)}</h3>{_section_text_items(s)}</div>'
        for s in rest
    )
    return css, f"""
    <div class="ma-shell">
      <div class="ma-bar"></div>
      <div class="ma-ring-tr"></div>
      <div class="ma-ring-bl"></div>
      <div class="ma-brand">DYNAMISM · {_esc(m.audience)}</div>
      <h1 class="ma-hero">{_esc(m.title)}</h1>
      {f'<p class="ma-sub">{_esc(m.subtitle)}</p>' if m.subtitle else ''}
      <div class="ma-band">
        <div>
          <h2 class="ma-h2">{_esc(sec0.title if sec0 else lbl['executive_summary'])}</h2>
          {_section_text_items(sec0) if sec0 else '<p class="body-p">—</p>'}
        </div>
        <div class="ma-col-right">
          <h2 class="ma-h2">{_esc(sec1.title if sec1 else lbl['introduction'])}</h2>
          {_section_text_items(sec1) if sec1 else '<p class="body-p">—</p>'}
        </div>
      </div>
      <div class="ma-lower">{lower_html}</div>
      <div class="ma-foot">
        <span>{_esc(lbl['language'])}: {_esc(SUMMARY_LANGUAGES.get(m.language, m.language))} · {_esc(lbl['tone'])}: {_esc(m.tone)}</span>
        <span>{_esc(lbl['evidence_refs'])}: {_esc(', '.join(m.citations[:6]) or '—')}</span>
      </div>
    </div>
    """


def _render_datasheet_spread(m: SummaryModel, lbl: dict[str, str]) -> str:
    css = """
    .ds-wrap{background:#ffffff;padding:20px 26px;}
    .ds-top{display:flex;align-items:center;gap:12px;margin-bottom:12px;}
    .ds-logo{width:32px;height:32px;border-radius:50%;background:#1A82C4;color:#fff;font-weight:900;font-size:15px;display:flex;align-items:center;justify-content:center;}
    .ds-banner{background:#DDF0FA;padding:12px 18px;margin:0 -26px 12px;font-size:20px;font-weight:900;letter-spacing:.02em;color:#0f172a;}
    .ds-meta-strip{display:flex;justify-content:space-between;font-size:9.5px;color:#374151;border-bottom:1px solid #d1d5db;padding-bottom:8px;margin-bottom:14px;}
    .ds-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:16px;}
    .ds-card{border:1px solid #dbeafe;border-radius:2px;overflow:hidden;break-inside:avoid;}
    .ds-card-hd{background:#1A82C4;color:#ffffff;font-size:10.5px;font-weight:800;letter-spacing:.04em;padding:6px 10px;}
    .ds-card-bd{padding:10px 12px;background:#ffffff;}
    .ds-mile-hd{background:#1A82C4;color:#fff;font-size:10.5px;font-weight:800;letter-spacing:.04em;padding:6px 12px;margin-bottom:10px;}
    .ds-miles{display:grid;grid-template-columns:repeat(4, minmax(0,1fr));gap:10px;margin-bottom:16px;text-align:center;}
    .ds-circle{width:46px;height:46px;border-radius:50%;background:#DDF0FA;color:#0f172a;font-size:12px;font-weight:800;display:flex;align-items:center;justify-content:center;margin:0 auto 6px;border:2px solid #93c5fd;}
    .ds-foot{background:#DDF0FA;margin:14px -26px -20px;padding:10px 26px;font-size:9.5px;color:#1e3a8a;display:flex;justify-content:space-between;}
    """
    cards_html = "".join(
        f"""<div class="ds-card">
          <div class="ds-card-hd">{_esc(sec.title)}</div>
          <div class="ds-card-bd">{_section_text_items(sec)}</div>
        </div>"""
        for sec in m.sections
    )
    circles_html = ""
    if m.all_points:
        milestones = m.all_points[:4]
        circles_html = f'<div class="ds-mile-hd">{_esc(lbl["milestones"])}</div><div class="ds-miles">' + "".join(
            f'<div><div class="ds-circle">0{idx + 1}</div><p class="body-p" style="font-size:9.5px;">{_esc(_clip_text(pt, 105))}</p></div>'
            for idx, pt in enumerate(milestones)
        ) + "</div>"

    return css, f"""
    <div class="ds-wrap">
      <div class="ds-top">
        <div class="ds-logo">D</div>
        <div>
          <div style="font-size:11px;font-weight:800;color:#0f172a;">DYNAMISM</div>
          <div style="font-size:9.5px;color:#64748b;">{_esc(m.subtitle or m.definition_id)}</div>
        </div>
      </div>
      <h1 class="ds-banner" style="margin-top:0;">{_esc(m.title)}</h1>
      <div class="ds-meta-strip">
        <span><strong>{_esc(lbl['audience'])}:</strong> {_esc(m.audience)}</span>
        <span><strong>{_esc(lbl['language'])}:</strong> {_esc(SUMMARY_LANGUAGES.get(m.language, m.language))}</span>
        <span><strong>{_esc(lbl['prepared_by'])}:</strong> {_esc(lbl['generated'])}</span>
      </div>
      <div class="ds-grid">{cards_html}</div>
      {circles_html}
      <div class="ds-foot">
        <span>{_esc(lbl['evidence_refs'])}: {_esc(', '.join(m.citations[:8]) or '—')}</span>
        <span>{_esc(m.request_id or 'DYNAMISM')}</span>
      </div>
    </div>
    """


def _render_email_letter(m: SummaryModel, lbl: dict[str, str]) -> str:
    """Plain-paper orange-bordered formal business letter & email template (Ref Image 1)."""
    from datetime import UTC, datetime

    date_str = datetime.now(UTC).strftime("%B %d, %Y")
    css = """
    @page { size: A4; margin: 12mm; }
    .em-frame{border:3.5px solid #EA7D24;background:#ffffff;padding:34px 40px 38px;min-height:930px;}
    .em-kicker{color:#0694A2;font-size:12px;font-weight:700;margin:0 0 12px;letter-spacing:.01em;}
    .em-sender{font-size:11.5px;line-height:1.55;color:#111827;margin-bottom:18px;}
    .em-date{font-size:11.5px;color:#111827;margin-bottom:18px;}
    .em-recipient{font-size:11.5px;line-height:1.55;color:#111827;margin-bottom:20px;}
    .em-subject{font-size:14.5px;font-weight:800;color:#111827;margin:0 0 14px;}
    .em-salutation{font-size:11.5px;color:#111827;margin:0 0 14px;}
    .em-sec{margin-bottom:12px;break-inside:avoid;}
    .em-sec-title{font-size:11.5px;font-weight:700;color:#1e293b;margin:0 0 4px;}
    .em-signoff{margin-top:24px;font-size:11.5px;line-height:1.65;color:#111827;}
    """
    sections_html = "".join(
        f'<div class="em-sec"><h2 class="em-sec-title">{_esc(sec.title)}</h2>{_section_text_items(sec)}</div>'
        for sec in m.sections
    )
    return css, f"""
    <div class="em-frame">
      <p class="em-kicker">Formal Business Email &amp; Plain-Paper Letter</p>
      <div class="em-sender">
        <div><strong>DYNAMISM Local Workspace</strong></div>
        <div>AI Transformation &amp; Communication Desk</div>
        <div>English Edition · Evidence-Grounded Draft</div>
      </div>
      <div class="em-date">{_esc(date_str)}</div>
      <div class="em-recipient">
        <div>To,</div>
        <div><strong>{_esc(m.audience)} Stakeholder</strong></div>
        <div>Project Communications &amp; Review Desk</div>
      </div>
      <h1 class="em-subject">Subject: {_esc(m.title)}</h1>
      <p class="em-salutation">Dear {_esc(m.audience)} Team,</p>
      {sections_html}
      <div class="em-signoff">
        <div>Yours sincerely,</div>
        <div style="margin-top:16px;font-weight:700;">DYNAMISM Communication Author</div>
        <div style="font-size:10px;color:#6b7280;">Prepared locally · Tone: {_esc(m.tone)}</div>
      </div>
    </div>
    """


_RENDERERS = {
    "kpi_pillars": _render_kpi_pillars,
    "executive_grid": _render_executive_grid,
    "editorial_cards": _render_editorial_cards,
    "modern_accent": _render_modern_accent,
    "datasheet_spread": _render_datasheet_spread,
    "email_letter": _render_email_letter,
}


def render_summary_html(content: dict[str, Any], *, options: dict[str, Any] | None = None) -> str:
    """Render structured deliverable content into a standalone print-ready HTML document."""
    model = extract_summary_model(content, options)
    lbl = _LOCALIZED_LABELS[model.language]
    builder = _RENDERERS.get(model.layout, _render_kpi_pillars)
    layout_css, body_html = builder(model, lbl)

    citations_block = ""
    if model.citations:
        citations_block = (
            f'<div class="cite-foot"><strong>{_esc(lbl["evidence_refs"])}:</strong> '
            + _esc(", ".join(model.citations))
            + "</div>"
        )

    base_css = f"""
    @page {{ size: A4; margin: 10mm; }}
    * {{ box-sizing: border-box; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    html, body {{ margin: 0; padding: 0; background: #ffffff; color: #111827; font-family: "Nirmala UI", "Noto Sans Devanagari", "Noto Sans Telugu", "Segoe UI", Arial, sans-serif; line-height: 1.5; }}
    .body-p {{ font-size: 10.5px; line-height: 1.55; margin: 0 0 6px; color: #1f2937; }}
    .muted {{ color: #6b7280; }}
    .bullet-list {{ margin: 4px 0 6px; padding-left: 16px; font-size: 10px; line-height: 1.5; color: #1f2937; }}
    .bullet-list li {{ margin-bottom: 4px; }}
    .kv-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 6px; margin: 6px 0; }}
    .kv-item {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 4px; padding: 5px 8px; font-size: 9.5px; }}
    .kv-k {{ display: block; color: #64748b; font-weight: 700; font-size: 8.5px; text-transform: uppercase; }}
    .kv-v {{ display: block; color: #0f172a; font-weight: 700; margin-top: 2px; }}
    .data-tbl {{ width: 100%; border-collapse: collapse; margin: 6px 0; font-size: 9.5px; }}
    .data-tbl th {{ background: #f1f5f9; color: #0f172a; text-align: left; padding: 5px 7px; border: 1px solid #cbd5e1; font-weight: 700; }}
    .data-tbl td {{ padding: 5px 7px; border: 1px solid #cbd5e1; color: #1f2937; }}
    .cite-foot {{ margin: 12px 26px 16px; padding-top: 8px; border-top: 1px solid #e5e7eb; font-size: 9px; color: #64748b; }}
    {layout_css}
    """

    return (
        f'<!DOCTYPE html><html lang="{_esc(model.language)}">'
        f"<head><meta charset=\"utf-8\"><title>{_esc(model.title)}</title><style>{base_css}</style></head>"
        f"<body>{body_html}{citations_block}</body></html>"
    )


def _find_chromium_binary() -> str | None:
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        shutil.which("chromium"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def render_html_to_pdf_bytes(html_text: str) -> bytes | None:
    """Render an HTML document to A4 vector PDF using local Edge/Chrome headless if installed."""
    browser = _find_chromium_binary()
    if not browser:
        return None
    tmp_dir = Path(tempfile.gettempdir()) / f"dyn_pdf_{uuid.uuid4().hex[:10]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    html_path = tmp_dir / "summary.html"
    pdf_path = tmp_dir / "summary.pdf"
    user_data_dir = tmp_dir / "profile"
    try:
        html_path.write_text(html_text, encoding="utf-8")
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-extensions",
            "--no-pdf-header-footer",
            f"--user-data-dir={user_data_dir}",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if pdf_path.is_file() and pdf_path.stat().st_size > 200:
            return pdf_path.read_bytes()
    except Exception:
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return None
