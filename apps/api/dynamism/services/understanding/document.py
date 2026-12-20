"""Deterministic document structure and extractive analysis.

This adapter does not call a language model. It preserves headings, pages, slides and
tables, extracts explicit entities and numbers, and produces extractive summaries.
Classification is a heuristic candidate, never a verified fact.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ..security.untrusted import scan_instruction_signals
from . import charts, figures, pdf_pages
from .types import AdapterResult, Observation, SourceBundle

ADAPTER_ID = "document.structure"
VERSION = "1.0"

_STOPWORDS = set(
    """a an the and or but if then than that this these those of in on at to for from by with as is are was were be been being
    it its their our your his her they we you i he she them us not no can could should would may might will just also into over
    under about more most other some such only own same so too very s t don now""".split()
)

_CLASSES: dict[str, tuple[str, ...]] = {
    "research paper": ("abstract", "methodology", "related work", "results", "references", "hypothesis", "experiment"),
    "technical report": ("system", "architecture", "implementation", "configuration", "api", "technical", "test"),
    "business report": ("revenue", "market", "customer", "strategy", "quarter", "financial", "growth"),
    "policy document": ("policy", "scope", "compliance", "requirement", "control", "procedure", "governance"),
    "legal document": ("agreement", "party", "liability", "clause", "jurisdiction", "term", "obligation"),
    "financial document": ("balance sheet", "income", "cash flow", "assets", "liabilities", "invoice", "audit"),
    "security report": ("vulnerability", "threat", "risk", "incident", "security", "mitigation", "exposure"),
    "educational material": ("lesson", "exercise", "chapter", "learning", "student", "objective", "example"),
    "presentation": ("slide", "agenda", "speaker notes", "q&a", "roadmap"),
    "operational procedure": ("step", "procedure", "runbook", "checklist", "operator", "rollback", "escalation"),
}

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL = re.compile(r"https?://[^\s<>\"')]+", re.I)
_DATE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b"
)
_MONEY = re.compile(r"(?:[$€£₹]\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|EUR|GBP|INR)\b)")
_NUMBER = re.compile(
    r"(?<![\w.])(?:[$€£₹]\s?)?-?\d[\d,]*(?:\.\d+)?\s?(?:%|percent|million|billion|thousand|kg|km|MB|GB|ms|hours?|days?|years?)?"
)


def _locator(seg: Any) -> dict[str, Any]:
    locator: dict[str, Any] = {"segment_ordinal": seg.ordinal}
    for field in (
        "location_type",
        "page_number",
        "slide_number",
        "sheet_name",
        "row_number",
        "cell_reference",
        "section_path",
        "timestamp_start_ms",
        "timestamp_end_ms",
    ):
        value = getattr(seg, field, None)
        if value not in (None, ""):
            locator[field] = value
    return locator


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
    return [part.strip() for part in parts if 40 <= len(part.strip()) <= 500]


def _summarize(texts: list[str], limit: int = 6) -> str:
    sentences: list[str] = []
    for text in texts:
        sentences.extend(_sentences(text))
    if not sentences:
        joined = " ".join(text.strip() for text in texts if text.strip())
        return joined[:1200]
    words = [w for s in sentences for w in re.findall(r"[A-Za-z]{4,}", s.lower()) if w not in _STOPWORDS]
    freq = Counter(words)
    scored = []
    for index, sentence in enumerate(sentences):
        terms = [w for w in re.findall(r"[A-Za-z]{4,}", sentence.lower()) if w not in _STOPWORDS]
        score = sum(freq[w] for w in terms) / (len(terms) ** 0.5 + 1)
        scored.append((score, index, sentence))
    picked = sorted(scored, key=lambda item: item[0], reverse=True)[:limit]
    picked.sort(key=lambda item: item[1])
    return " ".join(item[2] for item in picked)[:3000]


def _key_terms(text: str, limit: int = 12) -> list[str]:
    words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", text) if w.lower() not in _STOPWORDS]
    return [word for word, _ in Counter(words).most_common(limit)]


def _sections(segments: list[Any]) -> list[dict[str, Any]]:
    usable = [seg for seg in segments if (seg.text or "").strip()]
    if not usable:
        return []
    groups: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    by_heading = any(seg.location_type == "heading" for seg in usable)
    page_mode = not by_heading and any(seg.page_number for seg in usable)
    slide_mode = not by_heading and any(seg.slide_number for seg in usable)

    def start(title: str, seg: Any) -> dict[str, Any]:
        return {"title": title, "segments": [], "locator": _locator(seg)}

    for seg in usable:
        if by_heading and seg.location_type == "heading":
            if current:
                groups.append(current)
            current = start(seg.text.strip()[:180] or "Untitled section", seg)
            continue
        if page_mode and (current is None or current.get("page") != seg.page_number):
            if current:
                groups.append(current)
            current = start(f"Page {seg.page_number}", seg)
            current["page"] = seg.page_number
        elif slide_mode and (current is None or current.get("slide") != seg.slide_number):
            if current:
                groups.append(current)
            current = start(f"Slide {seg.slide_number}", seg)
            current["slide"] = seg.slide_number
        elif current is None:
            current = start("Document", seg)
        current["segments"].append(seg)
    if current:
        groups.append(current)
    return groups[:60]


def _classification(text: str, headings: list[str]) -> list[dict[str, object]]:
    haystack = (text[:200_000] + "\n" + "\n".join(headings)).lower()
    scores = []
    for label, terms in _CLASSES.items():
        hits = [term for term in terms if term in haystack]
        if hits:
            scores.append({"label": label, "score": len(hits), "matched_terms": hits[:6]})
    scores.sort(key=lambda item: int(item["score"]), reverse=True)
    return scores[:3]


def analyze(bundle: SourceBundle, settings: Any) -> AdapterResult:
    segments = bundle.segments
    text = bundle.text
    observations: list[Observation] = []
    warnings: list[str] = []

    headings = [seg.text.strip() for seg in segments if seg.location_type == "heading" and seg.text.strip()]
    pages = {seg.page_number for seg in segments if seg.page_number}
    slides = {seg.slide_number for seg in segments if seg.slide_number}
    tables = [seg for seg in segments if seg.location_type == "table" and (seg.text or "").strip()]

    low_text_pages = [
        int(seg.page_number)
        for seg in segments
        if seg.location_type == "page"
        and seg.page_number
        and len((seg.text or "").strip()) < 20
    ]
    page_ocr: list[Observation] = []
    page_ocr_meta: dict[str, Any] = {}
    if bundle.fmt == "pdf" and low_text_pages:
        try:
            page_ocr, ocr_warnings, page_ocr_meta = pdf_pages.ocr_scanned_pages(
                bundle, settings, page_numbers=low_text_pages
            )
            warnings.extend(ocr_warnings)
        except Exception as exc:  # noqa: BLE001 - page OCR failure must not lose the text layer
            warnings.append(f"Scanned page OCR failed safely ({type(exc).__name__}).")
    ocr_text = "\n".join(
        obs.text for obs in page_ocr if obs.observation_type in {"page_ocr_text", "ocr_text"} and obs.text
    )

    figure_observations, figure_warnings, figure_meta = figures.extract(bundle, settings)
    warnings.extend(figure_warnings)

    structure = {
        "format": bundle.fmt,
        "page_count": len(pages),
        "pages_without_text": len(low_text_pages),
        "pages_read_by_ocr": int(page_ocr_meta.get("pages_read", 0)),
        "page_ocr_used": bool(page_ocr),
        "slide_count": len(slides),
        "section_count": len(_sections(segments)),
        "heading_count": len(headings),
        "table_count": len(tables),
        "figure_count": int(figure_meta.get("figure_count", 0)),
        "caption_count": int(figure_meta.get("caption_count", 0)),
        "captions_paired_with_figures": int(figure_meta.get("paired", 0)),
        "segment_count": len(segments),
        "char_count": len(text),
        "headings": headings[:50],
        "note": "Structure comes from parser locations; it is not a reconstructed visual layout.",
    }
    observations.append(
        Observation(
            modality="document",
            observation_type="document_structure",
            label=f"{bundle.source.source_name or 'Document'} structure",
            structured=structure,
            locator={"scope": "document"},
            evidence_class="deterministic",
            extraction_method="segment structure from Phase 03 parser",
            adapter_id=ADAPTER_ID,
            adapter_version=VERSION,
        )
    )

    candidates = _classification(text, headings)
    if candidates:
        observations.append(
            Observation(
                modality="document",
                observation_type="document_classification",
                label="Document category candidates",
                structured={"candidates": candidates, "basis": "keyword frequency"},
                locator={"scope": "document"},
                evidence_class="heuristic",
                extraction_method="keyword vote",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                validation_status="candidate",
                uncertainty="Category suggestions are heuristic and are not verified.",
            )
        )

    summary_text = _summarize([seg.text for seg in segments if seg.text], limit=8)
    if not summary_text and ocr_text:
        summary_text = _summarize([ocr_text], limit=8)
    summary_source = "extractive text" if not ocr_text or bundle.text.strip() else "OCR of scanned pages"
    if summary_text:
        numbers = sorted(set(match.group(0).strip() for match in _NUMBER.finditer(text)))[:30]
        observations.append(
            Observation(
                modality="document",
                observation_type="document_summary",
                label="Extractive document summary",
                text=summary_text,
                structured={
                    "summary_kind": "extractive",
                    "summary_source": summary_source,
                    "key_terms": _key_terms(text or ocr_text),
                    "important_numbers": numbers,
                    "section_titles": [group["title"] for group in _sections(segments)][:60],
                },
                locator={"scope": "document"},
                evidence_class="heuristic",
                extraction_method="term-frequency extractive summary",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                uncertainty="Extractive summary; it is not an abstractive model interpretation.",
            )
        )

    for group in _sections(segments)[:60]:
        group_text = "\n".join(seg.text for seg in group["segments"] if seg.text)
        section_summary = _summarize([group_text], limit=4)
        if not section_summary:
            continue
        observations.append(
            Observation(
                modality="document",
                observation_type="section_summary",
                label=group["title"][:300],
                text=section_summary,
                structured={"char_count": len(group_text), "segment_count": len(group["segments"])},
                locator=group["locator"],
                evidence_class="heuristic",
                extraction_method="term-frequency extractive summary",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
                uncertainty="Extractive summary of one section.",
            )
        )

    seen_entities: set[tuple[str, str]] = set()
    for seg in segments:
        seg_text = seg.text or ""
        for kind, pattern in (("email", _EMAIL), ("url", _URL), ("date", _DATE), ("money", _MONEY)):
            for match in pattern.finditer(seg_text):
                value = match.group(0).rstrip(".,);")
                key = (kind, value.lower())
                if key in seen_entities or len(seen_entities) >= 40:
                    continue
                seen_entities.add(key)
                observations.append(
                    Observation(
                        modality="document",
                        observation_type="entity",
                        label=f"{kind}: {value}"[:300],
                        text=value,
                        structured={"kind": kind, "value": value, "normalized": value.lower()},
                        locator=_locator(seg),
                        evidence_class="extracted",
                        extraction_method="regular expression",
                        adapter_id=ADAPTER_ID,
                        adapter_version=VERSION,
                    )
                )

    seen_numbers: set[tuple[str, str]] = set()
    for seg in segments:
        seg_text = seg.text or ""
        for match in _NUMBER.finditer(seg_text):
            raw = match.group(0).strip()
            if len(raw) < 2:
                continue
            prefix = seg_text[max(0, match.start() - 45):match.start()]
            words = re.findall(r"[A-Za-z][A-Za-z-]{2,}", prefix)
            term = " ".join(words[-3:]).lower() or "value"
            key = (raw.lower(), term)
            if key in seen_numbers or len(seen_numbers) >= 50:
                continue
            seen_numbers.add(key)
            observations.append(
                Observation(
                    modality="document",
                    observation_type="numeric_fact",
                    label=f"{term}: {raw}"[:300],
                    text=raw,
                    structured={"raw": raw, "term": term, "context": seg_text[max(0, match.start() - 80):match.end() + 40][:240]},
                    locator=_locator(seg),
                    evidence_class="extracted",
                    extraction_method="regular expression",
                    adapter_id=ADAPTER_ID,
                    adapter_version=VERSION,
                )
            )

    for seg in tables[:20]:
        observations.append(
            Observation(
                modality="document",
                observation_type="table_structure",
                label=f"Table on {seg.page_number and f'page {seg.page_number}' or f'slide {seg.slide_number}' or 'document'}",
                text=seg.text[:5000],
                structured={"rows_as_text": True, "note": "Parser-provided table text; alignment is not re-validated here."},
                locator=_locator(seg),
                evidence_class="extracted",
                extraction_method="Phase 03 table extraction",
                adapter_id=ADAPTER_ID,
                adapter_version=VERSION,
            )
        )

    chart_observations, chart_warnings = charts.analyze(bundle, settings)
    warnings.extend(chart_warnings)
    observations.extend(chart_observations)
    if chart_observations:
        structure["chart_count"] = len(chart_observations)

    for observation in page_ocr:
        observations.append(observation)

    observations.extend(figure_observations)

    for observation in observations:
        if observation.evidence_class != "unavailable" and observation.text:
            observation.structured.setdefault("untrusted_content", True)
            signals = scan_instruction_signals(observation.text)
            if signals:
                observation.structured["instruction_signals"] = signals

    if not summary_text and not tables and not ocr_text:
        warnings.append("No usable document text was available for understanding.")
    limit = int(getattr(settings, "max_understanding_observations", 300))
    if len(observations) > limit:
        observations = observations[:limit]
        warnings.append(f"Observation limit {limit} reached; later results were not stored.")
    return AdapterResult(observations=observations, method="deterministic document analysis", warnings=warnings)
