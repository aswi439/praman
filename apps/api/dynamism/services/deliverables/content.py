"""Deliverable content validation.

The model produces structured content against a strict schema. Deterministic checks then
verify the deliverable-specific contract: required sections, block shape, evidence
references, preservation of numbers from cited evidence, duplicate content, requested
configuration and language. The validator never calls a model; it reports errors and
warnings that the transformation service records on the output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .registry import BLOCK_TYPES, DeliverableDefinition

NUMERIC_TOKEN = re.compile(r"(?<![A-Za-z0-9])\d+(?:[.,]\d+)*%?(?![A-Za-z0-9])")
WORD = re.compile(r"[A-Za-z]{2,}")
FACTUAL_KINDS = {"direct_observation", "source_derived_claim"}
GAP_TEXT = "No supported content was found in the source for this section."


@dataclass
class ContentValidationResult:
    valid: bool
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: dict[str, str] = field(default_factory=dict)
    cited_evidence_ids: list[str] = field(default_factory=list)
    numeric_claims_checked: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors[:50],
            "warnings": self.warnings[:50],
            "checks": self.checks,
            "cited_evidence_ids": self.cited_evidence_ids,
            "numeric_claims_checked": self.numeric_claims_checked,
        }


def _blocks(section: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = section.get("blocks")
    return [block for block in blocks if isinstance(block, dict)] if isinstance(blocks, list) else []


def _iter_block_texts(block: dict[str, Any]) -> list[str]:
    kind = block.get("type")
    texts: list[str] = []
    if kind in {"paragraph", "quote", "code"}:
        texts.append(str(block.get("text") or ""))
    elif kind in {"list", "checklist", "steps"}:
        for item in block.get("items") or []:
            if isinstance(item, dict):
                texts.append(str(item.get("text") or item.get("value") or ""))
            else:
                texts.append(str(item))
    elif kind == "table":
        for row in block.get("rows") or []:
            if isinstance(row, list):
                texts.extend(str(cell) for cell in row)
    elif kind in {"key_values", "metrics"}:
        for item in block.get("items") or []:
            if isinstance(item, dict):
                texts.extend(str(value) for value in item.values())
    elif kind == "diagram":
        for node in block.get("nodes") or []:
            if isinstance(node, dict):
                texts.extend([str(node.get("label") or ""), str(node.get("detail") or "")])
    elif kind == "timeline":
        for event in block.get("events") or []:
            if isinstance(event, dict):
                texts.extend([str(event.get("when") or ""), str(event.get("label") or ""), str(event.get("detail") or "")])
    elif kind == "chart":
        texts.extend(str(label) for label in (block.get("labels") or []))
        texts.extend(str(value) for value in (block.get("values") or []))
    return [text for text in texts if text.strip()]


def _numbers_in(text: str) -> list[str]:
    return [token for token in NUMERIC_TOKEN.findall(text or "") if any(ch.isdigit() for ch in token)]


def _number_supported(token: str, evidence_text: str) -> bool:
    variants = {token, token.replace(",", ""), token.replace("%", ""), token.rstrip("%").replace(",", "")}
    folded = evidence_text.casefold()
    return any(variant and variant.casefold() in folded for variant in variants)


def _validate_block_shape(block: dict[str, Any], section_id: str, errors: list[dict[str, str]]) -> None:
    kind = block.get("type")
    if kind not in BLOCK_TYPES:
        errors.append({"code": "INVALID_BLOCK_TYPE", "section": section_id, "message": f"Unsupported block type {kind!r}."})
        return
    if kind == "paragraph" and not str(block.get("text") or "").strip():
        errors.append({"code": "EMPTY_PARAGRAPH", "section": section_id, "message": "Paragraph text is empty."})
    if kind == "table":
        columns = block.get("columns")
        rows = block.get("rows")
        if not isinstance(columns, list) or not columns:
            errors.append({"code": "INVALID_TABLE", "section": section_id, "message": "Table needs a non-empty column list."})
        if not isinstance(rows, list):
            errors.append({"code": "INVALID_TABLE", "section": section_id, "message": "Table rows must be a list."})
        elif isinstance(columns, list):
            for index, row in enumerate(rows):
                if not isinstance(row, list) or len(row) != len(columns):
                    errors.append(
                        {
                            "code": "INVALID_TABLE_ROW",
                            "section": section_id,
                            "message": f"Table row {index + 1} does not match the column count.",
                        }
                    )
                    break
    if kind == "diagram":
        if not isinstance(block.get("nodes"), list) or not block.get("nodes"):
            errors.append({"code": "INVALID_DIAGRAM", "section": section_id, "message": "Diagram needs at least one node."})
    if kind == "timeline":
        if not isinstance(block.get("events"), list) or not block.get("events"):
            errors.append({"code": "INVALID_TIMELINE", "section": section_id, "message": "Timeline needs at least one event."})
    if kind == "chart":
        labels = block.get("labels")
        values = block.get("values")
        if not isinstance(labels, list) or not isinstance(values, list) or len(labels) != len(values) or not labels:
            errors.append({"code": "INVALID_CHART", "section": section_id, "message": "Chart labels and values must be non-empty and equal length."})
        elif any(not isinstance(value, (int, float)) or isinstance(value, bool) for value in values):
            errors.append({"code": "INVALID_CHART", "section": section_id, "message": "Chart values must be numbers."})


def validate_content(
    content: Any,
    definition: DeliverableDefinition,
    *,
    config: dict[str, Any] | None = None,
    allowed_evidence_ids: set[str] | None = None,
    evidence_text_by_id: dict[str, str] | None = None,
) -> ContentValidationResult:
    errors: list[dict[str, str]] = []
    warnings: list[str] = []
    cited: list[str] = []
    numeric_checked = 0
    config = config or {}

    if not isinstance(content, dict):
        return ContentValidationResult(
            valid=False,
            errors=[{"code": "SCHEMA_INVALID", "section": "", "message": "Deliverable content must be a JSON object."}],
            checks={"schema": "failed"},
        )

    declared_definition = str(content.get("definition_id") or "").strip()
    # Local models sometimes echo the instruction's "id@version" form. Accept that
    # exact versioned id for this definition, but reject any other definition.
    accepted_definitions = {definition.id, f"{definition.id}@{definition.version}"}
    if declared_definition and declared_definition not in accepted_definitions:
        errors.append(
            {
                "code": "DEFINITION_MISMATCH",
                "section": "",
                "message": f"Content is for {content.get('definition_id')!r}, expected {definition.id!r}.",
            }
        )
    title = str(content.get("title") or "").strip()
    if not title:
        errors.append({"code": "TITLE_REQUIRED", "section": "", "message": "The deliverable needs a title."})
    elif len(title) > 300:
        errors.append({"code": "TITLE_TOO_LONG", "section": "", "message": "The title exceeds 300 characters."})

    sections = content.get("sections")
    if not isinstance(sections, list) or not sections:
        errors.append({"code": "SECTIONS_REQUIRED", "section": "", "message": "The deliverable needs at least one section."})
        sections = []

    seen_sections: dict[str, int] = {}
    declared_ids = set(definition.section_ids())
    all_texts: list[str] = []
    evidence_available = bool(allowed_evidence_ids)
    blocks_with_evidence = 0

    for index, section in enumerate(sections):
        if not isinstance(section, dict):
            errors.append({"code": "INVALID_SECTION", "section": f"#{index + 1}", "message": "Each section must be an object."})
            continue
        section_id = str(section.get("id") or "").strip()
        if not section_id:
            errors.append({"code": "SECTION_ID_REQUIRED", "section": f"#{index + 1}", "message": "Each section needs an id."})
            continue
        if section_id in seen_sections:
            errors.append({"code": "DUPLICATE_SECTION", "section": section_id, "message": "Section id appears more than once."})
            continue
        seen_sections[section_id] = index
        if section_id not in declared_ids:
            warnings.append(f"EXTRA_SECTION:{section_id}")
        if not str(section.get("title") or "").strip():
            errors.append({"code": "SECTION_TITLE_REQUIRED", "section": section_id, "message": "Each section needs a title."})
        blocks = _blocks(section)
        if not blocks:
            errors.append({"code": "EMPTY_SECTION", "section": section_id, "message": "Section has no content blocks."})
        for block in blocks:
            _validate_block_shape(block, section_id, errors)
            evidence_ids = block.get("evidence_ids")
            if evidence_ids is None:
                evidence_ids = []
            if not isinstance(evidence_ids, list):
                errors.append(
                    {"code": "INVALID_EVIDENCE_IDS", "section": section_id, "message": "evidence_ids must be a list."}
                )
                evidence_ids = []
            valid_ids: list[str] = []
            for raw_id in evidence_ids:
                identifier = str(raw_id)
                if allowed_evidence_ids is not None and identifier not in allowed_evidence_ids:
                    errors.append(
                        {
                            "code": "UNKNOWN_EVIDENCE",
                            "section": section_id,
                            "message": f"Evidence reference {identifier!r} is not in the permitted evidence set.",
                        }
                    )
                    continue
                valid_ids.append(identifier)
                if identifier and identifier not in cited:
                    cited.append(identifier)
            if valid_ids:
                blocks_with_evidence += 1
            kind = str(block.get("kind") or "")
            if kind in FACTUAL_KINDS and not valid_ids and evidence_available:
                errors.append(
                    {
                        "code": "EVIDENCE_LINK_REQUIRED",
                        "section": section_id,
                        "message": "A factual block must cite at least one evidence id.",
                    }
                )
            texts = _iter_block_texts(block)
            all_texts.extend(texts)
            if kind in FACTUAL_KINDS and valid_ids and evidence_text_by_id is not None:
                source_text = " ".join(evidence_text_by_id.get(identifier, "") for identifier in valid_ids)
                for text in texts:
                    for token in _numbers_in(text):
                        numeric_checked += 1
                        if not _number_supported(token, source_text):
                            errors.append(
                                {
                                    "code": "NUMBER_NOT_IN_SOURCE",
                                    "section": section_id,
                                    "message": f"Number {token!r} does not appear in the cited evidence text.",
                                }
                            )

    for required_id in definition.required_section_ids():
        if required_id not in seen_sections:
            errors.append(
                {
                    "code": "REQUIRED_SECTION_MISSING",
                    "section": required_id,
                    "message": f"Required section {required_id!r} is missing.",
                }
            )
        elif not _blocks(sections[seen_sections[required_id]]):
            # Already reported as EMPTY_SECTION; keep one clear required-section error.
            if not any(
                item["code"] == "EMPTY_SECTION" and item["section"] == required_id for item in errors
            ):
                errors.append(
                    {"code": "REQUIRED_SECTION_EMPTY", "section": required_id, "message": "Required section is empty."}
                )

    # Repeated content check (normalised paragraph-level text).
    normalized = [
        re.sub(r"\s+", " ", text).strip().casefold()
        for text in all_texts
        if len(text.strip()) > 40 and text.strip() != GAP_TEXT
    ]
    duplicates = {text for text in normalized if normalized.count(text) > 1}
    if duplicates:
        warnings.append("DUPLICATE_CONTENT")

    citations = content.get("citations")
    if citations is not None and not isinstance(citations, list):
        errors.append({"code": "INVALID_CITATIONS", "section": "", "message": "citations must be a list."})
    if definition.required_evidence.facts_must_cite:
        if blocks_with_evidence == 0 and evidence_available:
            warnings.append("NO_EVIDENCE_REFERENCES")
        elif blocks_with_evidence == 0 and not evidence_available:
            warnings.append("NO_EVIDENCE_AVAILABLE")

    gaps = content.get("gaps")
    if gaps is not None and not isinstance(gaps, list):
        errors.append({"code": "INVALID_GAPS", "section": "", "message": "gaps must be a list."})

    # Configuration checks: the content metadata must agree with the requested settings.
    metadata = content.get("metadata") if isinstance(content.get("metadata"), dict) else {}
    requested_language = str(config.get("language") or "").strip().lower()
    if requested_language:
        content_language = str(metadata.get("language") or requested_language).strip().lower()
        if content_language != requested_language:
            errors.append(
                {
                    "code": "LANGUAGE_MISMATCH",
                    "section": "",
                    "message": f"Content is marked {content_language!r} but {requested_language!r} was requested.",
                }
            )
    requested_audience = str(config.get("audience") or "").strip().upper()
    if requested_audience and metadata.get("audience"):
        if str(metadata.get("audience")).upper() != requested_audience:
            warnings.append("AUDIENCE_MISMATCH")

    checks = {
        "schema": "passed" if not any(e["code"] in {"SCHEMA_INVALID", "DEFINITION_MISMATCH", "INVALID_SECTION", "INVALID_BLOCK_TYPE"} for e in errors) else "failed",
        "required_sections": "passed" if not any(e["code"].startswith("REQUIRED_SECTION") for e in errors) else "failed",
        "evidence_linkage": "passed" if not any(e["code"] in {"UNKNOWN_EVIDENCE", "EVIDENCE_LINK_REQUIRED"} for e in errors) else "failed",
        "numbers_preserved": "passed" if not any(e["code"] == "NUMBER_NOT_IN_SOURCE" for e in errors) else "failed",
        "language": "passed" if not any(e["code"] == "LANGUAGE_MISMATCH" for e in errors) else "failed",
        "duplicates": "warning" if "DUPLICATE_CONTENT" in warnings else "passed",
    }
    fail_closed = set(definition.verification.fail_closed)
    # The schema, required sections, evidence linkage and language checks are enforced;
    # the definition's declared fail-closed checks are always part of this set.
    blocking_codes = {
        "SCHEMA_INVALID",
        "DEFINITION_MISMATCH",
        "INVALID_SECTION",
        "INVALID_BLOCK_TYPE",
        "TITLE_REQUIRED",
        "SECTIONS_REQUIRED",
        "DUPLICATE_SECTION",
        "EMPTY_SECTION",
        "REQUIRED_SECTION_MISSING",
        "REQUIRED_SECTION_EMPTY",
        "UNKNOWN_EVIDENCE",
        "EVIDENCE_LINK_REQUIRED",
        "NUMBER_NOT_IN_SOURCE",
        "LANGUAGE_MISMATCH",
        "INVALID_TABLE",
        "INVALID_TABLE_ROW",
        "INVALID_DIAGRAM",
        "INVALID_TIMELINE",
        "INVALID_CHART",
    }
    for check in fail_closed:
        if check == "schema":
            blocking_codes.update({"SCHEMA_INVALID", "INVALID_SECTION"})
        if check == "required_sections":
            blocking_codes.update({"REQUIRED_SECTION_MISSING", "REQUIRED_SECTION_EMPTY", "EMPTY_SECTION"})
    valid = not any(error["code"] in blocking_codes for error in errors)
    return ContentValidationResult(
        valid=valid,
        errors=errors,
        warnings=list(dict.fromkeys(warnings)),
        checks=checks,
        cited_evidence_ids=cited,
        numeric_claims_checked=numeric_checked,
    )


def inject_content_metadata(
    content: dict[str, Any],
    definition: DeliverableDefinition,
    config: dict[str, Any],
    *,
    request_id: str,
    evidence_ids: list[str],
    output_constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Attach trusted generation metadata without trusting model-supplied values."""
    payload = dict(content)
    payload["definition_id"] = definition.id
    metadata = dict(payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {})
    metadata.update(
        {
            "deliverable_id": definition.id,
            "deliverable_version": definition.version,
            "audience": config.get("audience", ""),
            "tone": config.get("tone", ""),
            "language": config.get("language", "en"),
            "detail_level": config.get("detail_level", "standard"),
            "objective": config.get("objective", ""),
            "style": config.get("style", ""),
            "transformation_request_id": request_id,
            "evidence_ids": list(evidence_ids),
        }
    )
    def_id = definition.id.strip().lower()
    is_summary_def = def_id in {"writ.executive_brief", "writ.research_summary", "writ.executive_summary_series"}
    is_email_def = def_id == "writ.management_memo"
    is_post_def = def_id == "vis.social_card"
    is_infographic_def = def_id.startswith("vis.") and not is_post_def and def_id not in {"vis.mind_map", "vis.flashcards"}

    layout = str((output_constraints or {}).get("infographic_layout") or "").strip().lower()
    if is_infographic_def and layout and layout != "auto":
        metadata["infographic_layout"] = layout
    summary_layout = str((output_constraints or {}).get("summary_layout") or "").strip().lower()
    if is_summary_def and summary_layout and summary_layout != "auto":
        metadata["summary_layout"] = summary_layout
    email_layout = str(
        (output_constraints or {}).get("communication_template")
        or (output_constraints or {}).get("email_layout")
        or ""
    ).strip().lower()
    if is_email_def and email_layout:
        metadata["communication_template"] = email_layout
    post_layout = str((output_constraints or {}).get("post_layout") or "").strip().lower()
    if is_post_def and post_layout:
        metadata["post_layout"] = post_layout
    if def_id in {"aud.tts_narration", "aud.short_clip", "aud.audiobook_chapter"}:
        metadata["audio_style"] = str(config.get("audio_style") or "summary")
        metadata["audio_length"] = str(config.get("audio_length") or "short")
        metadata["audio_voice"] = str(config.get("audio_voice") or "female")
        metadata["audio_language"] = str(config.get("audio_language") or "en")
    if def_id == "vis.flashcards":
        metadata["flashcard_count"] = str((output_constraints or {}).get("flashcard_count") or config.get("flashcard_count") or "10")
        metadata["flashcard_difficulty"] = str((output_constraints or {}).get("flashcard_difficulty") or config.get("flashcard_difficulty") or "medium")
    if def_id in {"vid.explainer_video", "vid.animated_diagram", "vid.social_vertical_clip"}:
        metadata["video_style"] = str(config.get("video_style") or "editorial")
        metadata["video_animation"] = str(config.get("video_animation") or "calm")
        metadata["video_length"] = str(config.get("video_length") or "short")
        metadata["video_format"] = str(config.get("video_format") or "explainer")
        metadata["video_focus"] = str(config.get("video_focus") or "auto")
        metadata["video_focus_note"] = str(config.get("video_focus_note") or "")
        metadata["video_voice"] = str(config.get("video_voice") or "female")
        metadata["video_language"] = str(config.get("video_language") or "en")
    sg_id = str((output_constraints or {}).get("style_guide_id") or config.get("style_guide_id") or "").strip()
    sg_name = str((output_constraints or {}).get("style_guide_name") or config.get("style_guide_name") or "").strip()
    sg_cit = str((output_constraints or {}).get("citation_style") or config.get("citation_style") or "").strip()
    if sg_id:
        metadata["style_guide_id"] = sg_id
    if sg_name:
        metadata["style_guide_name"] = sg_name
    if sg_cit:
        metadata["citation_style"] = sg_cit
    payload["metadata"] = metadata
    return payload
