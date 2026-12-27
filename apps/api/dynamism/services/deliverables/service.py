"""Phase 09 universal content transformation service.

Lifecycle stages (see docs/PHASE_09_IMPLEMENTATION_REPORT.md):

1. Request validation and configuration checks.
2. Source resolution through Phase 03 ingestion rows and Phase 04 observations.
3. Deliverable resolution and format validation against the deliverable registry.
4. Transformation planning: one backend-owned workflow task per deliverable, planned
   and validated through the Phase 08 orchestrator and executed by the Phase 07 runtime
   with the Phase 06 Model Router.
5. Content validation (deterministic checks over the agent's structured content).
6. Rendering (pure content -> bytes via the renderer registry).
7. Artifact validation (reopen and check each rendered file).
8. Persistence (content version in deliverable_version, file in the local blob store,
   artefact metadata in the artifact table).
9. Result presentation (status, warnings, previews, downloadable artefacts).

Generation is not approval. Human review and export remain a Phase 11 step.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...context import get_agent_registry, get_deliverable_registry, get_settings, get_store
from ...db.ces_models import EvidenceRecord
from ...db.deliverable_models import Artifact, TransformationOutput, TransformationRequest
from ...db.models import (
    AgentExecution,
    Conversation,
    Deliverable,
    DeliverableVersion,
    IngestionSource,
    MultimodalObservation,
    Task,
    Workflow,
)
from ...db.session import session_scope, transaction
from ...errors import DynamismError, ErrorCode
from ...ids import new_id
from ..events.service import EventType, emit
from ..orchestration import executor as orchestration_executor
from ..orchestration import service as orchestration_service
from ..orchestration.contracts import WORKFLOW_TERMINAL
from ..security import audit
from ..security import service as security_service
from ..security.policy import Action, PolicyEnforcer
from ..storage.service import sanitize_filename
from .content import GAP_TEXT, _iter_block_texts, inject_content_metadata, validate_content
from .registry import (
    AUDIENCES,
    BLOCK_TYPES,
    DETAIL_LEVELS,
    OBJECTIVES,
    STYLES,
    SUMMARY_DELIVERABLE_IDS,
    SUMMARY_LANGUAGES,
    SUPPORTED_LANGUAGES,
    TONES,
    DeliverableDefinition,
    DeliverableRegistry,
    ResolvedDefinition,
)
from .renderers import RENDERERS

# Request lifecycle states. Kept separate from workflow states; the workflow engine owns
# task execution and this service owns the deliverable pipeline around it.
CREATED = "CREATED"
VALIDATING = "VALIDATING"
SOURCE_RESOLUTION = "SOURCE_RESOLUTION"
PLANNING = "PLANNING"
AWAITING_APPROVAL = "AWAITING_APPROVAL"
GENERATING = "GENERATING"
CONTENT_VALIDATION = "CONTENT_VALIDATION"
RENDERING = "RENDERING"
ARTIFACT_VALIDATION = "ARTIFACT_VALIDATION"
GENERATED = "GENERATED"
GENERATED_WITH_WARNINGS = "GENERATED_WITH_WARNINGS"
PARTIALLY_GENERATED = "PARTIALLY_GENERATED"
FAILED = "FAILED"
CANCELLED = "CANCELLED"
BLOCKED = "BLOCKED"
TERMINAL_REQUEST_STATES = {
    GENERATED,
    GENERATED_WITH_WARNINGS,
    PARTIALLY_GENERATED,
    FAILED,
    CANCELLED,
    BLOCKED,
}

MIME_TYPES = {
    "md": "text/markdown",
    "txt": "text/plain",
    "html": "text/html",
    "json": "application/json",
    "yaml": "application/yaml",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xml": "application/xml",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "svg": "image/svg+xml",
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "mp4": "video/mp4",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}

# Presentation wording per template. These settings change the generation instruction,
# so the controls genuinely affect the pipeline.
AUDIENCE_PHRASES = {
    "GENERAL_PUBLIC": "Write for a general public reader with no specialist background; explain terms plainly.",
    "STUDENTS": "Write for students; explain concepts and define technical terms.",
    "TECHNICAL": "Write for technical professionals; use precise technical language and identifiers.",
    "MANAGEMENT": "Write for managers; lead with decisions, risks, costs and outcomes.",
    "EXECUTIVES": "Write for senior executives; be brief, outcome-focused and decision-oriented.",
    "RESEARCHERS": "Write for researchers; be precise, qualify uncertainty and preserve evidence references.",
    "DOMAIN_EXPERTS": "Write for domain specialists; use accurate domain terminology without over-explaining.",
}
TONE_PHRASES = {
    "professional": "Use a professional tone.",
    "formal": "Use a formal, precise tone.",
    "conversational": "Use a clear conversational tone without slang.",
    "technical": "Use a technical tone with precise terms.",
    "educational": "Use an educational tone that explains clearly.",
    "persuasive": "Use a persuasive tone grounded in evidence.",
    "neutral": "Use a neutral, factual tone.",
}
DETAIL_PHRASES = {
    "concise": "Be concise: keep every key fact and evidence reference, but remove repetition and optional detail.",
    "standard": "Use a standard level of detail.",
    "detailed": "Use a detailed treatment with supporting evidence for each point.",
    "comprehensive": "Use a comprehensive treatment covering all relevant evidence and limitations.",
}
AUDIO_STYLE_VALUES = ("story", "summary")
AUDIO_LENGTH_VALUES = ("short", "middle", "indepth")
AUDIO_VOICE_VALUES = ("female", "male")
AUDIO_LANGUAGE_VALUES = ("en", "hi", "ta")
VIDEO_STYLE_VALUES = (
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
VIDEO_ANIMATION_VALUES = ("calm", "buildup", "kinetic", "cinematic", "playful")
VIDEO_LENGTH_VALUES = ("short", "middle", "indepth")
VIDEO_FORMAT_VALUES = ("auto", "explainer", "cinematic", "short")
VIDEO_FOCUS_VALUES = ("auto", "business", "technical", "future", "custom")
VIDEO_VOICE_VALUES = ("female", "male")
VIDEO_LANGUAGE_VALUES = ("en", "hi", "ta")
OBJECTIVE_PHRASES = {
    "inform": "Objective: inform the reader.",
    "explain": "Objective: explain the subject clearly.",
    "analyse": "Objective: analyse the evidence and its implications.",
    "recommend": "Objective: recommend evidence-based actions.",
    "educate": "Objective: educate the reader.",
    "communicate": "Objective: communicate the key message.",
    "present": "Objective: present the material effectively.",
    "compare": "Objective: compare options or findings.",
}
STYLE_PHRASES = {
    "neutral": "Use a neutral style.",
    "professional": "Use a professional style.",
    "formal": "Use a formal style.",
    "conversational": "Use a conversational style.",
    "technical": "Use a technical style.",
    "educational": "Use an educational style.",
    "persuasive": "Use a persuasive style.",
    "narrative": "Use a narrative style with a clear sequence.",
}

TEMPLATE_CONFIG = {
    "template.visual": {"objectives": {"inform", "compare", "analyse", "present", "communicate"}, "styles": {"neutral", "professional", "technical", "educational"}},
    "template.tabular": {"objectives": {"inform", "compare", "analyse", "recommend", "communicate"}, "styles": {"neutral", "professional", "technical", "formal"}},
    "template.slides": {"objectives": OBJECTIVES, "styles": STYLES},
}

_MONITOR_LOCK = threading.Lock()
_MONITORS: set[str] = set()


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value else None


def _aware(value: datetime | None) -> datetime:
    if value is None:
        return _now()
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _loads(raw: str | None, fallback: Any) -> Any:
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return fallback


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _clip(value: str | None, limit: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _slug(value: str, limit: int = 48) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value or "").strip("-").lower()
    return (slug or "deliverable")[:limit].strip("-") or "deliverable"


def _registry() -> DeliverableRegistry:
    return get_deliverable_registry()


def _add_timeline(request: TransformationRequest, status: str, detail: str = "") -> None:
    timeline = _loads(request.timeline_json, [])
    if not isinstance(timeline, list):
        timeline = []
    entry: dict[str, Any] = {"status": status, "at": _iso(_now())}
    if detail:
        entry["detail"] = detail[:300]
    timeline.append(entry)
    request.timeline_json = _dumps(timeline[-60:])
    request.updated_at = _now()


def _set_status(
    session: Session,
    request: TransformationRequest,
    status: str,
    *,
    detail: str = "",
    emit_event: bool = True,
) -> None:
    previous = request.status
    request.status = status
    _add_timeline(request, status, detail)
    if emit_event and previous != status:
        emit(
            session,
            EventType.TRANSFORMATION_STATUS,
            task_id=request.task_id,
            conversation_id=request.conversation_id,
            payload={
                "transformation_id": request.id,
                "workflow_id": request.workflow_id,
                "status": status,
                "previous_status": previous,
            },
        )


# --------------------------------------------------------------------------- config
def normalize_config(
    values: dict[str, Any] | None,
    *,
    allowed_languages: dict[str, str] | None = None,
) -> dict[str, Any]:
    source = values or {}
    langs = allowed_languages or SUPPORTED_LANGUAGES
    audience = str(source.get("audience") or "MANAGEMENT").strip().upper()
    tone = str(source.get("tone") or "professional").strip().lower()
    language = str(source.get("language") or "en").strip().lower()
    detail_level = str(source.get("detail_level") or "standard").strip().lower()
    objective = str(source.get("objective") or "inform").strip().lower()
    style = str(source.get("style") or "neutral").strip().lower()
    errors: list[dict[str, str]] = []
    if audience not in AUDIENCES:
        errors.append({"field": "audience", "reason": f"Audience must be one of: {', '.join(AUDIENCES)}."})
    if tone not in TONES:
        errors.append({"field": "tone", "reason": f"Tone must be one of: {', '.join(TONES)}."})
    if language not in langs:
        errors.append(
            {
                "field": "language",
                "reason": "This language is not supported by tested local validation for this deliverable yet. "
                "Hindi & Telugu are supported only for Summary deliverables; standard deliverables support: "
                + ", ".join(f"{code} ({name})" for code, name in langs.items())
                + ".",
            }
        )
    if detail_level not in DETAIL_LEVELS:
        errors.append({"field": "detail_level", "reason": f"Detail level must be one of: {', '.join(DETAIL_LEVELS)}."})
    if objective not in OBJECTIVES:
        errors.append({"field": "objective", "reason": f"Objective must be one of: {', '.join(OBJECTIVES)}."})
    if style not in STYLES:
        errors.append({"field": "style", "reason": f"Style must be one of: {', '.join(STYLES)}."})
    audio_style = str(source.get("audio_style") or "summary").strip().lower()
    audio_length = str(source.get("audio_length") or "short").strip().lower()
    audio_voice = str(source.get("audio_voice") or "female").strip().lower()
    audio_language = str(source.get("audio_language") or "en").strip().lower()
    if audio_style not in AUDIO_STYLE_VALUES:
        errors.append({"field": "audio_style", "reason": f"Audio style must be one of: {', '.join(AUDIO_STYLE_VALUES)}."})
    if audio_length not in AUDIO_LENGTH_VALUES:
        errors.append({"field": "audio_length", "reason": f"Audio length must be one of: {', '.join(AUDIO_LENGTH_VALUES)}."})
    if audio_voice not in AUDIO_VOICE_VALUES:
        errors.append({"field": "audio_voice", "reason": f"Audio voice must be one of: {', '.join(AUDIO_VOICE_VALUES)}."})
    if audio_language not in AUDIO_LANGUAGE_VALUES:
        errors.append({"field": "audio_language", "reason": f"Audio language must be one of: {', '.join(AUDIO_LANGUAGE_VALUES)}."})
    video_style = str(source.get("video_style") or "editorial").strip().lower()
    video_animation = str(source.get("video_animation") or "calm").strip().lower()
    video_length = str(source.get("video_length") or "short").strip().lower()
    video_voice = str(source.get("video_voice") or "female").strip().lower()
    video_language = str(source.get("video_language") or "en").strip().lower()
    video_format = str(source.get("video_format") or "explainer").strip().lower()
    video_focus = str(source.get("video_focus") or "auto").strip().lower()
    video_focus_note = str(source.get("video_focus_note") or "").strip()[:400]
    if video_style not in VIDEO_STYLE_VALUES:
        errors.append({"field": "video_style", "reason": f"Video style must be one of: {', '.join(VIDEO_STYLE_VALUES)}."})
    if video_animation not in VIDEO_ANIMATION_VALUES:
        errors.append({"field": "video_animation", "reason": f"Video animation must be one of: {', '.join(VIDEO_ANIMATION_VALUES)}."})
    if video_length not in VIDEO_LENGTH_VALUES:
        errors.append({"field": "video_length", "reason": f"Video length must be one of: {', '.join(VIDEO_LENGTH_VALUES)}."})
    if video_format not in VIDEO_FORMAT_VALUES:
        errors.append({"field": "video_format", "reason": f"Video format must be one of: {', '.join(VIDEO_FORMAT_VALUES)}."})
    if video_focus not in VIDEO_FOCUS_VALUES:
        errors.append({"field": "video_focus", "reason": f"Video focus must be one of: {', '.join(VIDEO_FOCUS_VALUES)}."})
    if video_voice not in VIDEO_VOICE_VALUES:
        errors.append({"field": "video_voice", "reason": f"Video voice must be one of: {', '.join(VIDEO_VOICE_VALUES)}."})
    if video_language not in VIDEO_LANGUAGE_VALUES:
        errors.append({"field": "video_language", "reason": f"Video language must be one of: {', '.join(VIDEO_LANGUAGE_VALUES)}."})
    if errors:
        first = errors[0]
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Invalid transformation configuration",
            first["reason"],
            fields=errors,
        )
    return {
        "audience": audience,
        "tone": tone,
        "language": language,
        "detail_level": detail_level,
        "objective": objective,
        "style": style,
        "audio_style": audio_style,
        "audio_length": audio_length,
        "audio_voice": audio_voice,
        "audio_language": audio_language,
        "video_style": video_style,
        "video_animation": video_animation,
        "video_length": video_length,
        "video_format": video_format,
        "video_focus": video_focus,
        "video_focus_note": video_focus_note,
        "video_voice": video_voice,
        "video_language": video_language,
    }


def _validate_template_config(definition: DeliverableDefinition, config: dict[str, Any]) -> None:
    template_id = definition.workflow.template
    rules = TEMPLATE_CONFIG.get(template_id)
    if not rules:
        return
    if config["objective"] not in rules["objectives"]:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Objective not compatible with deliverable",
            f"Objective {config['objective']!r} is not supported for {definition.name} "
            f"({definition.workflow.template}). Use one of: {', '.join(sorted(rules['objectives']))}.",
        )
    if config["style"] not in rules["styles"]:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Style not compatible with deliverable",
            f"Style {config['style']!r} is not supported for {definition.name} "
            f"({definition.workflow.template}). Use one of: {', '.join(sorted(rules['styles']))}.",
        )


def _validate_audience(definition: DeliverableDefinition, config: dict[str, Any]) -> None:
    if config["audience"] not in definition.audiences:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Audience not supported by deliverable",
            f"Audience {config['audience']!r} is not supported for {definition.name}. "
            f"Allowed: {', '.join(definition.audiences)}.",
        )


# --------------------------------------------------------------------------- resolution
def resolve_sources(session: Session, project_id: str, task_id: str) -> dict[str, Any]:
    sources = list(
        session.execute(
            select(IngestionSource.id, IngestionSource.source_type, IngestionSource.source_name).where(
                IngestionSource.task_id == task_id,
                IngestionSource.deleted_at.is_(None),
            )
        ).all()
    )
    observation_count = int(
        session.execute(
            select(func.count()).select_from(MultimodalObservation).where(MultimodalObservation.task_id == task_id)
        ).scalar_one()
    )
    evidence_count = int(
        session.execute(
            select(func.count())
            .select_from(EvidenceRecord)
            .where(EvidenceRecord.task_id == task_id, EvidenceRecord.lifecycle_status == "active")
        ).scalar_one()
    )
    if not sources and evidence_count == 0:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Source material required",
            "The task has no ingested source material. Add a file, URL or typed text source first.",
        )
    return {
        "source_ids": [row.id for row in sources],
        "sources": [{"id": row.id, "type": row.source_type, "name": row.source_name} for row in sources],
        "source_count": len(sources),
        "observation_count": observation_count,
        "evidence_count": evidence_count,
    }


SUCCESSFUL_INGESTION = {"COMPLETED", "COMPLETED_WITH_WARNINGS"}


def prepare_task_evidence(session: Session, task: Task) -> list[str]:
    """Build the Canonical Evidence State automatically before generation.

    A user who uploads sources and starts a transformation must not have to run
    understanding manually. If the task has no evidence, run the deterministic
    understanding adapters for every ready source without observations, then build
    the CES records. Failures are isolated per source and reported as warnings.
    """
    warnings: list[str] = []
    existing = session.execute(
        select(func.count()).select_from(EvidenceRecord).where(EvidenceRecord.task_id == task.id)
    ).scalar_one()
    if existing:
        return warnings
    observations = session.execute(
        select(func.count()).select_from(MultimodalObservation).where(MultimodalObservation.task_id == task.id)
    ).scalar_one()
    if not observations:
        from ..understanding import service as understanding

        source_ids = list(
            session.execute(
                select(IngestionSource.id)
                .where(IngestionSource.task_id == task.id, IngestionSource.deleted_at.is_(None))
                .order_by(IngestionSource.created_at)
            ).scalars()
        )
        for source_id in source_ids:
            source = session.get(IngestionSource, source_id)
            if source is None or source.text_role == "instruction":
                continue
            if source.ingestion_status not in SUCCESSFUL_INGESTION:
                continue
            has_observation = session.execute(
                select(func.count())
                .select_from(MultimodalObservation)
                .where(MultimodalObservation.source_id == source.id)
            ).scalar_one()
            if has_observation:
                continue
            try:
                understanding.understand_source(session, source)
            except Exception:  # noqa: BLE001 - one unreadable source must not stop the rest
                session.rollback()
                warnings.append(f"EVIDENCE_PREPARATION_FAILED:{source_id}")
                task = session.get(Task, task.id)
                if task is None:
                    return warnings
    from ..ces import service as ces_service

    ces_service.build_task_ces(session, task)
    session.flush()
    return warnings


STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
    "of", "in", "on", "at", "to", "for", "from", "by", "with", "as", "is", "are", "was", "were",
    "be", "been", "being", "it", "its", "their", "our", "your", "his", "her", "they", "we", "you",
    "i", "he", "she", "them", "us", "not", "no", "can", "could", "should", "would", "may", "might",
    "will", "just", "also", "into", "over", "under", "about", "more", "most", "other", "some", "such",
    "only", "own", "same", "so", "too", "very", "all", "above", "any", "each", "has", "have", "had",
    "do", "does", "did", "there", "here", "when", "where", "which", "who", "whom", "what", "how",
}
_NUMBER_TOKEN = re.compile(r"(?<![A-Za-z0-9])\d+(?:[.,]\d+)*%?(?![A-Za-z0-9])")


def _content_tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{2,}", (text or "").casefold())
        if token not in STOPWORDS and not token.isdigit()
    }


def _number_in_text(token: str, text: str) -> bool:
    variants = {token, token.replace(",", ""), token.replace("%", ""), token.rstrip("%").replace(",", "")}
    folded = (text or "").casefold()
    if any(variant and variant.casefold() in folded for variant in variants):
        return True
    # Dates and grouped numbers can change separators between evidence and output
    # (2026-01-10 becomes 20260110, 1,200 becomes 1200). Compare whole numeric tokens.
    digits = re.sub(r"\D", "", token)
    if digits:
        for match in re.finditer(r"(?<![A-Za-z])\d+(?:[-/.,]\d+)*(?![A-Za-z])", text or ""):
            if re.sub(r"\D", "", match.group()) == digits:
                return True
    return False



def _gap_paragraph() -> dict[str, Any]:
    return {"type": "paragraph", "kind": "ai_inference", "evidence_ids": [], "text": GAP_TEXT}


def _block_text_items(block: dict[str, Any]) -> list[dict[str, str]]:
    """Collect readable text items from a malformed structured block."""
    items: list[dict[str, str]] = []

    def add(text: Any) -> None:
        value = str(text or "").strip()
        if value:
            items.append({"text": value})

    rows = block.get("rows")
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, list):
                add(" | ".join(str(cell).strip() for cell in row if str(cell).strip()))
            elif isinstance(row, dict):
                add("; ".join(f"{key}: {value}" for key, value in row.items()))
            else:
                add(row)
    for key in (
        "values",
        "items",
        "nodes",
        "events",
        "cards",
        "panels",
        "metrics",
        "stats",
        "highlights",
        "facts",
        "points",
        "series",
        "data",
        "steps",
        "sections",
    ):
        entries = block.get(key)
        if not isinstance(entries, list):
            continue
        raw_labels = block.get("labels") or block.get("categories") or block.get("x") or block.get("names")
        labels = raw_labels if isinstance(raw_labels, list) else []
        for index, entry in enumerate(entries):
            if isinstance(entry, dict):
                parts: list[str] = []
                preferred = (
                    "when",
                    "date",
                    "year",
                    "stage",
                    "phase",
                    "milestone",
                    "key",
                    "label",
                    "name",
                    "title",
                    "heading",
                    "category",
                    "x",
                    "metric",
                    "event",
                    "step",
                    "text",
                    "summary",
                    "finding",
                    "value",
                    "y",
                    "detail",
                    "description",
                    "caption",
                    "unit",
                )
                skip = {"id", "type", "kind", "evidence_ids", "source_id", "from", "to", "checked"}
                seen_fields: set[str] = set()
                for field in [*preferred, *[k for k in entry.keys() if k not in preferred and k not in skip]]:
                    if field in seen_fields or field in skip:
                        continue
                    seen_fields.add(field)
                    value = entry.get(field)
                    if value is None or isinstance(value, (list, dict)) or str(value).strip() == "":
                        continue
                    if field == "unit":
                        if parts:
                            parts[-1] = f"{parts[-1]} {value}"
                    else:
                        parts.append(str(value).strip())
                if not parts:
                    parts = [
                        str(value).strip()
                        for k, value in entry.items()
                        if k not in skip and not isinstance(value, (list, dict)) and str(value).strip()
                    ]
                add(": ".join(parts[:3]) if len(parts) >= 2 else (parts[0] if parts else ""))
            else:
                label = labels[index] if index < len(labels) else ""
                add(f"{label}: {entry}" if str(label).strip() else entry)
    if not items:
        for key in ("text", "title", "subtitle", "summary", "caption", "description"):
            add(block.get(key))
    return items


def _normalise_block(block: dict[str, Any]) -> tuple[dict[str, Any] | None, bool]:
    """Make a model block match the declared block shape without inventing facts."""
    kind = str(block.get("type") or "")
    block_kind = str(block.get("kind") or "").strip()
    ids = block.get("evidence_ids") if isinstance(block.get("evidence_ids"), list) else []

    def as_paragraph(text: str, factual: bool = False) -> dict[str, Any]:
        return {
            "type": "paragraph",
            "kind": block_kind or ("source_derived_claim" if factual else "ai_inference"),
            "evidence_ids": ids,
            "text": text,
        }

    def as_list(items: list[dict[str, str]]) -> dict[str, Any]:
        return {
            "type": "list",
            "kind": block_kind or "source_derived_claim",
            "evidence_ids": ids,
            "items": items,
        }

    if kind not in BLOCK_TYPES:
        items = _block_text_items(block)
        if not items:
            return None, True
        if len(items) == 1:
            return as_paragraph(items[0]["text"]), True
        return as_list(items), True

    if kind in {"paragraph", "quote", "code"}:
        if str(block.get("text") or "").strip():
            return block, False
        items = _block_text_items({key: value for key, value in block.items() if key != "text"})
        if items:
            return as_paragraph(items[0]["text"]), True
        return _gap_paragraph(), True

    if kind in {"list", "checklist", "steps"}:
        raw_items = block.get("items")
        if isinstance(raw_items, list) and raw_items:
            cleaned: list[Any] = []
            changed = False
            for item in raw_items:
                if isinstance(item, dict):
                    item = dict(item)
                    if not str(item.get("text") or "").strip():
                        fallback = item.get("value") or item.get("label") or item.get("title")
                        if str(fallback or "").strip():
                            item["text"] = str(fallback).strip()
                            changed = True
                    if not str(item.get("text") or "").strip():
                        changed = True
                        continue
                    cleaned.append(item)
                elif str(item).strip():
                    if not isinstance(item, str):
                        changed = True
                    cleaned.append({"text": str(item).strip()} if not isinstance(item, str) else item)
                else:
                    changed = True
            if cleaned:
                if changed:
                    block["items"] = cleaned
                return block, changed
        items = _block_text_items({key: value for key, value in block.items() if key != "items"})
        if items:
            return as_paragraph(items[0]["text"], factual=kind != "steps"), True
        return _gap_paragraph(), True

    if kind == "table":
        columns = block.get("columns")
        rows = block.get("rows")
        if isinstance(columns, list) and columns and isinstance(rows, list):
            width = len(columns)
            fixed: list[list[Any]] = []
            changed = False
            for row in rows:
                if not isinstance(row, list):
                    fixed.append([str(row)] + [""] * (width - 1))
                    changed = True
                    continue
                if len(row) == width:
                    fixed.append(row)
                    continue
                changed = True
                cells = list(row[:width]) + [""] * max(0, width - len(row))
                fixed.append(cells)
            if changed:
                block["rows"] = fixed
            return block, changed
        items = _block_text_items(block)
        if len(items) > 1:
            return as_list(items), True
        if items:
            return as_paragraph(items[0]["text"]), True
        return _gap_paragraph(), True

    if kind in {"key_values", "metrics"}:
        raw_items = block.get("items")
        if isinstance(raw_items, list) and raw_items:
            return block, False
        items = _block_text_items({key: value for key, value in block.items() if key != "items"})
        if not items:
            return _gap_paragraph(), True
        key_field = "key" if kind == "key_values" else "label"
        rebuilt = []
        for item in items:
            text = item["text"]
            if ": " in text:
                head, tail = text.split(": ", 1)
                rebuilt.append({key_field: head, "value": tail})
            else:
                rebuilt.append({key_field: text, "value": ""})
        return {**block, "items": rebuilt}, True

    if kind == "diagram":
        nodes = block.get("nodes")
        if isinstance(nodes, list) and nodes:
            labels = [
                str(node.get("label") or node.get("id") or "").strip() if isinstance(node, dict) else str(node).strip()
                for node in nodes
            ]
            if all(labels):
                return block, False
        items = _block_text_items(block)
        if len(items) > 1:
            return as_list(items), True
        if items:
            return as_paragraph(items[0]["text"]), True
        return _gap_paragraph(), True

    if kind == "timeline":
        events = block.get("events")
        if isinstance(events, list) and events:
            if all(isinstance(event, dict) and str(event.get("label") or "").strip() for event in events):
                return block, False
        items = _block_text_items(block)
        if len(items) > 1:
            return as_list(items), True
        if items:
            return as_paragraph(items[0]["text"]), True
        return _gap_paragraph(), True

    if kind == "chart":
        labels = block.get("labels")
        values = block.get("values")
        if (
            isinstance(labels, list)
            and isinstance(values, list)
            and labels
            and len(labels) == len(values)
            and all(isinstance(label, str) and label.strip() for label in labels)
            and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values)
        ):
            return block, False
        items = _block_text_items(block)
        if len(items) > 1:
            return as_list(items), True
        if items:
            return as_paragraph(items[0]["text"]), True
        return _gap_paragraph(), True

    return block, False


def repair_content_grounding(
    content: dict[str, Any],
    definition: DeliverableDefinition,
    allowed_ids: set[str],
    evidence_texts: dict[str, str],
) -> list[str]:
    """Deterministically ground model blocks in permitted evidence.

    Local models paraphrase evidence and sometimes cite a sibling evidence id.
    This repair does not invent facts: it only attaches permitted evidence whose
    text actually supports the block. A number that no permitted evidence contains
    is left in place so deterministic validation reports it.
    """
    repairs: list[str] = []
    if not isinstance(content, dict):
        return repairs
    declared = str(content.get("definition_id") or "").strip()
    if declared in {"", definition.id, f"{definition.id}@{definition.version}"}:
        if declared != definition.id:
            content["definition_id"] = definition.id
            repairs.append("definition_id_normalised")
    sections = content.get("sections")
    if not isinstance(sections, list):
        return repairs
    usable = {eid: str(text or "") for eid, text in evidence_texts.items() if eid in allowed_ids and text}
    evidence_tokens = {eid: _content_tokens(text) for eid, text in usable.items()}
    factual_kinds = {"direct_observation", "source_derived_claim"}
    declared_section_ids = set(definition.section_ids())
    required_section_ids = set(definition.required_section_ids())
    kept_sections: list[Any] = []
    seen_texts: set[str] = set()
    gap_key = GAP_TEXT.casefold()
    for section in sections:
        if not isinstance(section, dict):
            kept_sections.append(section)
            continue
        section_id = str(section.get("id") or "").strip()
        raw_blocks = section.get("blocks")
        working: list[Any] = []
        shape_changed = False
        if not isinstance(raw_blocks, list):
            shape_changed = True
        else:
            for block in raw_blocks:
                if not isinstance(block, dict):
                    shape_changed = True
                    continue
                normalised, changed = _normalise_block(block)
                if changed:
                    shape_changed = True
                if normalised is not None:
                    working.append(normalised)
        # Remove repeated blocks (for example the same evidence sentence copied into
        # two sections). The first occurrence stays; later exact repeats are dropped.
        deduped: list[Any] = []
        dedupe_changed = False
        for block in working:
            if isinstance(block, dict):
                block_type = block.get("type")
                if block_type in {"paragraph", "quote"}:
                    text = str(block.get("text") or "").strip()
                    key = re.sub(r"\s+", " ", text).casefold()
                    if len(text) > 40 and key != gap_key:
                        if key in seen_texts:
                            dedupe_changed = True
                            repairs.append(f"duplicate_removed:{section_id}")
                            continue
                        seen_texts.add(key)
                elif block_type in {"list", "checklist", "steps"} and isinstance(block.get("items"), list):
                    kept_items: list[Any] = []
                    removed_item = False
                    for item in block["items"]:
                        if isinstance(item, dict):
                            text = str(item.get("text") or item.get("value") or "").strip()
                        else:
                            text = str(item).strip()
                        key = re.sub(r"\s+", " ", text).casefold()
                        if len(text) > 40 and key != gap_key:
                            if key in seen_texts:
                                removed_item = True
                                continue
                            seen_texts.add(key)
                        kept_items.append(item)
                    if removed_item:
                        dedupe_changed = True
                        repairs.append(f"duplicate_removed:{section_id}")
                        block["items"] = kept_items
                        if not kept_items:
                            continue
            deduped.append(block)
        working = deduped
        if shape_changed or dedupe_changed:
            section["blocks"] = working
        if shape_changed:
            repairs.append(f"block_shape:{section_id}")
        if not working:
            if section_id in required_section_ids:
                working = [_gap_paragraph()]
                section["blocks"] = working
                repairs.append(f"section_filled:{section_id}")
                gaps = content.get("gaps")
                if not isinstance(gaps, list):
                    gaps = []
                    content["gaps"] = gaps
                if not any(isinstance(gap, dict) and gap.get("section") == section_id for gap in gaps):
                    gaps.append({"section": section_id, "reason": GAP_TEXT})
            else:
                # Empty optional or extra section: omit it so validation does not fail.
                continue
        for block in working:
            if not isinstance(block, dict):
                continue
            kind = str(block.get("kind") or "")
            raw_ids = block.get("evidence_ids")
            current_ids = [str(item) for item in raw_ids] if isinstance(raw_ids, list) else []
            valid_ids = [eid for eid in current_ids if eid in usable]
            text = " ".join(_iter_block_texts(block))
            tokens = _content_tokens(text)
            numbers = [token for token in _NUMBER_TOKEN.findall(text) if any(ch.isdigit() for ch in token)]
            factual = kind in factual_kinds
            if not text.strip():
                continue
            cited_text = " ".join(usable[eid] for eid in valid_ids)
            cited_overlap = (
                len(tokens & _content_tokens(cited_text)) / len(tokens) if tokens and cited_text else 0.0
            )
            missing_numbers = [token for token in numbers if not _number_in_text(token, cited_text)]
            added: list[str] = []
            remaining_missing: list[str] = []
            for token in missing_numbers:
                supporters = [eid for eid, body in usable.items() if _number_in_text(token, body)]
                if not supporters:
                    remaining_missing.append(token)
                    continue
                supporters.sort(
                    key=lambda eid: (
                        len(tokens & evidence_tokens[eid]) / max(1, len(tokens)),
                        len(usable[eid]),
                    ),
                    reverse=True,
                )
                chosen = supporters[0]
                if chosen not in valid_ids and chosen not in added:
                    added.append(chosen)
                    valid_ids.append(chosen)
            if (factual or numbers) and tokens:
                best_id = ""
                best_score = cited_overlap
                for eid, body_tokens in evidence_tokens.items():
                    score = len(tokens & body_tokens) / max(1, len(tokens))
                    if score > best_score:
                        best_score = score
                        best_id = eid
                if best_id and best_score >= 0.35 and best_id not in valid_ids:
                    added.append(best_id)
                    valid_ids.append(best_id)
            if factual and not valid_ids and tokens:
                # A factual block with no usable citation: attach the closest permitted
                # evidence only when it clearly supports the wording.
                closest = max(
                    evidence_tokens.items(),
                    key=lambda item: len(tokens & item[1]) / max(1, len(tokens)),
                    default=("", set()),
                )
                if closest[0] and (len(tokens & closest[1]) / max(1, len(tokens))) >= 0.35:
                    added.append(closest[0])
                    valid_ids.append(closest[0])
            if added:
                block["evidence_ids"] = list(dict.fromkeys([*valid_ids]))
                repairs.append(f"evidence_grounded:{section.get('id', '')}")
            elif valid_ids != current_ids and isinstance(raw_ids, list):
                block["evidence_ids"] = valid_ids
        kept_sections.append(section)
    present_section_ids = {
        str(item.get("id") or "").strip() for item in kept_sections if isinstance(item, dict)
    }
    gaps = content.get("gaps")
    for declared_section in definition.sections:
        if not declared_section.required or declared_section.id in present_section_ids:
            continue
        kept_sections.append(
            {"id": declared_section.id, "title": declared_section.title, "blocks": [_gap_paragraph()]}
        )
        present_section_ids.add(declared_section.id)
        repairs.append(f"section_filled:{declared_section.id}")
        if not isinstance(gaps, list):
            gaps = []
            content["gaps"] = gaps
        if not any(isinstance(gap, dict) and gap.get("section") == declared_section.id for gap in gaps):
            gaps.append({"section": declared_section.id, "reason": GAP_TEXT})
    content["sections"] = kept_sections
    return list(dict.fromkeys(repairs))


def _resolve_deliverables(
    session: Session,
    registry: DeliverableRegistry,
    *,
    deliverable_ids: list[str] | None,
    request_text: str,
) -> tuple[list[ResolvedDefinition], list[str]]:
    warnings: list[str] = []
    selected: list[ResolvedDefinition] = []
    if deliverable_ids:
        seen: set[str] = set()
        for raw_id in deliverable_ids:
            deliverable_id = str(raw_id or "").strip()
            if not deliverable_id or deliverable_id in seen:
                continue
            seen.add(deliverable_id)
            resolved = registry.get(deliverable_id)
            if resolved is None:
                raise DynamismError(
                    ErrorCode.NOT_FOUND,
                    404,
                    "Deliverable not found",
                    f"Deliverable {deliverable_id!r} is not in the approved catalogue.",
                )
            if not resolved.selectable:
                raise DynamismError(
                    ErrorCode.VALIDATION_FAILED,
                    422,
                    "Deliverable unavailable",
                    f"{resolved.definition.name} ({deliverable_id}) is {resolved.capability_state.lower()}: "
                    f"{resolved.blocked_reason or 'it is not selectable.'}",
                )
            selected.append(resolved)
    else:
        matches = registry.resolve_from_text(request_text)
        if not matches:
            raise DynamismError(
                ErrorCode.VALIDATION_FAILED,
                422,
                "Deliverable not resolved",
                "Select one or more deliverables explicitly or name an approved deliverable in the request.",
            )
        unavailable = [item for item in matches if not item.selectable]
        for item in matches:
            if item.selectable:
                selected.append(item)
            else:
                warnings.append(
                    f"DELIVERABLE_UNAVAILABLE:{item.definition.id}:{item.capability_state}:{item.blocked_reason}"
                )
        if not selected:
            reasons = "; ".join(
                f"{item.definition.name} ({item.definition.id}) is {item.capability_state.lower()}: {item.blocked_reason}"
                for item in unavailable
            )
            raise DynamismError(
                ErrorCode.VALIDATION_FAILED,
                422,
                "Deliverable unavailable",
                f"No requested deliverable can be generated yet. {reasons}",
            )
    if not selected:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Deliverable required", "Select at least one deliverable.")
    max_tasks = int(get_settings().orchestrator_max_tasks)
    if len(selected) > max_tasks:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Too many deliverables",
            f"A single transformation request is limited to {max_tasks} deliverables.",
        )
    return selected, warnings


def _resolve_formats(
    resolved_list: list[ResolvedDefinition],
    *,
    formats: list[str] | None,
    deliverable_formats: dict[str, list[str]] | None,
) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for item in resolved_list:
        definition = item.definition
        if deliverable_formats and definition.id in deliverable_formats:
            requested = [str(fmt).lower() for fmt in (deliverable_formats.get(definition.id) or [])]
        elif formats:
            requested = [str(fmt).lower() for fmt in formats]
        else:
            requested = [definition.outputs.default]
        if not requested:
            requested = [definition.outputs.default]
        cleaned: list[str] = []
        for fmt in requested:
            if fmt in cleaned:
                continue
            if fmt not in definition.outputs.formats:
                raise DynamismError(
                    ErrorCode.VALIDATION_FAILED,
                    422,
                    "Output format not supported",
                    f"Format {fmt!r} is not declared for {definition.name}. Supported: {', '.join(definition.outputs.formats)}.",
                )
            renderer = RENDERERS.for_format(fmt)
            if renderer is None:
                raise DynamismError(
                    ErrorCode.VALIDATION_FAILED,
                    422,
                    "Renderer unavailable",
                    f"No operational renderer exists for format {fmt!r}.",
                )
            cleaned.append(fmt)
        result[definition.id] = cleaned
    return result


# --------------------------------------------------------------------------- instruction
def build_generation_instruction(
    definition: DeliverableDefinition,
    config: dict[str, Any],
    formats: list[str],
    *,
    request_text: str,
    instructions: str,
    exclusions: str,
    output_constraints: dict[str, Any] | None,
) -> str:
    lines = [
        f"Deliverable definition: {definition.id} ({definition.name}) version {definition.version}.",
        f"Purpose: {definition.purpose}",
        "Required section contract (use these ids and titles, in this order):",
    ]
    for section in definition.sections:
        marker = "required" if section.required else "optional"
        visual = " visual block" if section.visual else ""
        tabular = " table block" if section.tabular else ""
        lines.append(f"- id={section.id}; title={section.title}; {marker}{visual}{tabular}")
    if definition.id not in {"vis.mind_map", "vis.flashcards"} and any(section.visual for section in definition.sections):
        requested_layout = str((output_constraints or {}).get("infographic_layout") or "").strip().lower()
        layout_hint = (
            f"Requested visual layout style: '{requested_layout}'. "
            if requested_layout and requested_layout != "auto"
            else ""
        )
        lines.append(
            "Visual section blocks: " + layout_hint + "emit structured visual blocks using ONLY valid types: "
            "diagram (nodes:[{id,label,group,detail}] with short labels <=6 words, short group layer names like 'Layer 1', and concise detail <=14 words; "
            "plus edges:[{from,to,label}] linking parent -> child nodes), "
            "timeline (events:[{when,label,detail}] ordered chronologically), "
            "chart (labels:[...], values:[numbers]), metrics (items:[{label,value,unit}]), or list/steps. "
            "Emit 4 to 8 concise connected nodes/events/steps grounded strictly in the evidence; never repeat phrases."
        )
    if definition.id == "vis.mind_map":
        lines.append(
            "Mind Map structure (strict): Emit the single required section id=map containing ONE diagram block. "
            "The block fields are: type='diagram', kind='source_derived_claim', title, evidence_ids, nodes, edges. "
            "Build a concept tree ONLY from the source evidence: exactly one root node (group 'root', id 'n1'); "
            "4 or 5 main branches (group 'branch') connected root -> branch; each branch MUST have 2 or 3 child leaf nodes "
            "(group 'leaf') connected branch -> leaf. Node ids are unique short ids (n1, n2, ...). "
            "The root label is the main subject of the source material in 2 to 5 title-case words. "
            "Branch labels are key themes found in the source evidence. Leaf labels are concrete sub-points from the source evidence. "
            "Use the source content for every label and detail. NEVER output placeholder labels such as 'Central Topic', 'Key Branch', 'Topic Mind Map', or 'Short fact from source'. "
            "Node labels are short title-case phrases of 1 to 5 words (never sentences, no markdown, no bullets, no citations). "
            "Node detail is one short factual fact from the source (max 12 words); use an empty string when not needed. "
            "Every node has exactly one parent edge from the root down (a tree, no cycles, no cross-links); edges use from -> to node ids. "
            "Do NOT put evidence_ids, kind, type or any extra field inside nodes or edges; only id, label, group, detail belong on a node and from, to belong on an edge. "
            "The diagram block itself MUST have an evidence_ids array containing ONLY short evidence ids copied exactly from the EVIDENCE section (for example [\"E1\",\"E2\"]). Never use node ids, brackets, commas inside a string, made-up ids or long evd_ ids in evidence_ids. "
            "If the user or Additional instructions asks for a focus, depth or specific branch names, follow it while keeping the tree shape and source grounding."
        )
    if definition.id == "vis.flashcards":
        count = str((output_constraints or {}).get("flashcard_count") or "10").strip()
        difficulty = str((output_constraints or {}).get("flashcard_difficulty") or "medium").strip().lower()
        lines.append(
            "Flashcards structure (strict): Emit the single required section id=cards containing ONE diagram block. "
            "The block fields are: type='diagram', kind='source_derived_claim', title, evidence_ids, nodes. "
            "Each node is one flashcard: id (c1, c2, ...), label = the question (6 to 18 words, ends with a question mark), "
            "detail = the answer (1 to 3 sentences, max about 35 words), group = a short topic tag (1 to 3 words), "
            "explanation = one short source-grounded sentence about why the answer matters (max 25 words, no new numbers). "
            f"Emit exactly {count} cards. Difficulty is {difficulty}: easy means direct recall questions, medium means "
            "understanding questions, hard means application or analysis questions. "
            "Use only facts, numbers, names and dates from the source evidence. "
            "NEVER output placeholder text such as 'Question 1', 'Answer here', 'Short fact from source' or 'Central Topic'. "
            "Node ids are unique short ids. The diagram block itself MUST have an evidence_ids array containing ONLY short "
            "evidence ids copied exactly from the EVIDENCE section. "
            "Do NOT put evidence_ids, kind, type or any extra field inside nodes; only id, label, group, detail and explanation "
            "belong on a node. If the user or Additional instructions asks for a topic or focus, follow it while keeping the shape."
        )
    if definition.id in SUMMARY_DELIVERABLE_IDS:
        requested_sum_layout = str((output_constraints or {}).get("summary_layout") or "").strip().lower()
        sum_hint = (
            f"Requested executive summary design layout: '{requested_sum_layout}'. "
            if requested_sum_layout and requested_sum_layout != "auto"
            else ""
        )
        lines.append(
            "Executive Summary structure: " + sum_hint + "organise concise executive overview paragraphs, sharp key bullet "
            "highlights (4 to 8 actionable points), concrete next recommendations, and key_values/metrics when supported "
            "strictly by cited evidence."
        )
    elif definition.id == "writ.management_memo":
        lines.append(
            "Formal Business Email / Plain-Paper Letter format (English ONLY): Compose clear, concise business-letter "
            "prose in English across Purpose (why you are writing), Background & Findings (concise supporting facts from evidence), "
            "and Recommendations (specific request and formal thank-you). Never translate outside English."
        )
    elif definition.id == "vis.social_card":
        lines.append(
            "Instagram Post Pill Guide format (English ONLY): Emit a diagram block with exactly 4 themed pill cards as nodes "
            "(short 1-3 word labels like topic headings, and 2-3 crisp bullets separated by ' | ' inside detail), connected "
            "sequentially 1 -> 2 -> 3 -> 4, grounded in cited evidence in English only."
        )
    sg_name = str((output_constraints or {}).get("style_guide_name") or config.get("style_guide_name") or "").strip()
    sg_instructions = str((output_constraints or {}).get("style_guide_instructions") or "").strip()
    sg_citation = str((output_constraints or {}).get("citation_style") or config.get("citation_style") or "").strip()
    if sg_name:
        lines.append(
            f"Organization Style Guide: {sg_name}."
            + (f" Citation style: {sg_citation}." if sg_citation else "")
            + (f" Guidance: {sg_instructions}" if sg_instructions else "")
        )
    all_langs = {**SUPPORTED_LANGUAGES, **SUMMARY_LANGUAGES}
    lang_code = str(config.get("language") or "en").strip().lower()
    lang_name = all_langs.get(lang_code, lang_code)
    lang_instruction = f"Language: {lang_code} ({lang_name}). Write all content in this language."
    if lang_code == "hi" and definition.id in SUMMARY_DELIVERABLE_IDS:
        lang_instruction = (
            "Language: hi (Hindi / हिन्दी). Write ALL content — title, subtitle, section titles, narrative paragraphs, "
            "bullet takeaways, recommendations, and table cells — in clear natural Hindi using Devanagari script (हिन्दी). "
            "Keep numbers in ASCII digits (0-9) matching cited evidence verbatim, and keep evidence IDs (evd_...) unchanged."
        )
    elif lang_code == "te" and definition.id in SUMMARY_DELIVERABLE_IDS:
        lang_instruction = (
            "Language: te (Telugu / తెలుగు). Write ALL content — title, subtitle, section titles, narrative paragraphs, "
            "bullet takeaways, recommendations, and table cells — in clear natural Telugu using Telugu script (తెలుగు). "
            "Keep numbers in ASCII digits (0-9) matching cited evidence verbatim, and keep evidence IDs (evd_...) unchanged."
        )
    lines.extend(
        [
            f"Audience: {config['audience']}. {AUDIENCE_PHRASES.get(config['audience'], '')}",
            f"Tone: {config['tone']}. {TONE_PHRASES.get(config['tone'], '')}",
            lang_instruction,
            f"Detail level: {config['detail_level']}. {DETAIL_PHRASES.get(config['detail_level'], '')}",
            f"Objective: {config['objective']}. {OBJECTIVE_PHRASES.get(config['objective'], '')}",
            f"Style: {config['style']}. {STYLE_PHRASES.get(config['style'], '')}",
            f"Output formats rendered afterwards: {', '.join(formats)}. Return structured content only; never render files.",
            "Evidence rules: cite permitted evidence ids for every factual statement; never invent facts, numbers, dates or identifiers; put unanswered points in gaps.",
            "Number rules: every number in a factual block must appear verbatim in the evidence cited by that same block. Never calculate, add, subtract, average or round. Do not add derived columns such as Delta, Total or Difference unless that value is written in the evidence.",
            "References section: list only source names and evidence ids from the evidence context. Do not add statistics, counts or tables of new figures there.",
        ]
    )
    if exclusions.strip():
        lines.append(f"Exclusions (do not include): {_clip(exclusions, 800)}")
    if output_constraints:
        lines.append("Output constraints: " + _clip(json.dumps(output_constraints, ensure_ascii=False), 600))
    if request_text.strip():
        lines.append("User request: " + _clip(request_text, 1200))
    if instructions.strip():
        lines.append("Additional instructions: " + _clip(instructions, 1200))
    return _clip("\n".join(lines), 7900)


# --------------------------------------------------------------------------- serialisation
def artifact_to_dict(artifact: Artifact, *, include_preview_url: bool = True) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": artifact.id,
        "artifact_id": artifact.id,
        "project_id": artifact.project_id,
        "task_id": artifact.task_id,
        "transformation_id": artifact.request_id,
        "output_id": artifact.output_id,
        "workflow_id": artifact.workflow_id,
        "deliverable_id": artifact.deliverable_id,
        "deliverable_version": artifact.deliverable_version,
        "format": artifact.format,
        "filename": artifact.filename,
        "mime_type": artifact.mime_type,
        "content_sha256": artifact.content_sha256,
        "size_bytes": artifact.size_bytes,
        "renderer_id": artifact.renderer_id,
        "renderer_version": artifact.renderer_version,
        "template_id": artifact.template_id,
        "version": artifact.version,
        "parent_artifact_id": artifact.parent_artifact_id,
        "content_version_id": artifact.content_version_id,
        "status": artifact.status,
        "is_mock": bool(artifact.is_mock),
        "security_status": artifact.security_status,
        "security": _loads(artifact.security_json, {}),
        "validation": _loads(artifact.validation_json, {}),
        "created_at": _iso(artifact.created_at),
    }
    if include_preview_url:
        payload["download_url"] = f"/api/v1/artifacts/{artifact.id}/download"
        payload["preview_url"] = f"/api/v1/artifacts/{artifact.id}/preview"
    return payload


def output_to_dict(output: TransformationOutput) -> dict[str, Any]:
    artifacts = sorted(output.artifacts, key=lambda item: (item.created_at, item.id))
    return {
        "id": output.id,
        "transformation_id": output.request_id,
        "project_id": output.project_id,
        "task_id": output.task_id,
        "ordinal": output.ordinal,
        "deliverable_id": output.deliverable_id,
        "deliverable_name": output.deliverable_name,
        "deliverable_version": output.deliverable_version,
        "workflow_task_key": output.workflow_task_key,
        "requested_formats": _loads(output.requested_formats_json, []),
        "status": output.status,
        "execution_id": output.execution_id,
        "content_version_id": output.content_version_id,
        "content_sha256": output.content_sha256,
        "validation": _loads(output.validation_json, {}),
        "warnings": _loads(output.warnings_json, []),
        "error_code": output.error_code,
        "error_detail": output.error_detail,
        "artifacts": [artifact_to_dict(item) for item in artifacts],
        "created_at": _iso(output.created_at),
        "finished_at": _iso(output.finished_at),
    }


def _build_request_dict(
    request: TransformationRequest,
    *,
    workflow: Workflow | None,
    latest_sup_review_dict: dict[str, Any] | None,
    include_outputs: bool = True,
    compact: bool = False,
) -> dict[str, Any]:
    outputs = sorted(request.outputs, key=lambda item: item.ordinal)
    artifacts_total = sum(len(output.artifacts) for output in outputs)
    review_scope = _loads(request.review_scope_json, {})
    created_by = review_scope.get("_created_by") if isinstance(review_scope, dict) else None
    payload: dict[str, Any] = {
        "id": request.id,
        "transformation_id": request.id,
        "project_id": request.project_id,
        "task_id": request.task_id,
        "conversation_id": request.conversation_id,
        "workflow_id": request.workflow_id,
        "workflow_status": workflow.status if workflow else None,
        "request_text": request.request_text,
        "config": _loads(request.config_json, {}),
        "deliverable_ids": _loads(request.deliverable_ids_json, []),
        "formats": _loads(request.formats_json, {}),
        "status": request.status,
        "timeline": [] if compact else _loads(request.timeline_json, []),
        "timings": {} if compact else _loads(request.timings_json, {}),
        "warnings": _loads(request.warnings_json, []),
        "source_refs": {} if compact else _loads(request.source_refs_json, {}),
        "review_source_version_id": request.review_source_version_id,
        "review_scope": {} if compact else (review_scope if isinstance(review_scope, dict) else {}),
        "created_by": created_by,
        "supervisor_review": latest_sup_review_dict,
        "error_code": request.error_code,
        "error_detail": request.error_detail,
        "output_count": len(outputs),
        "artifact_count": artifacts_total,
        "created_at": _iso(request.created_at),
        "started_at": _iso(request.started_at),
        "finished_at": _iso(request.finished_at),
        "note": "Generated artefacts are local outputs. Generation is not human approval or export.",
    }
    if include_outputs:
        payload["outputs"] = [output_to_dict(output) for output in outputs]
    return payload


def requests_to_dicts(
    session: Session,
    requests: list[TransformationRequest],
    *,
    include_outputs: bool = False,
    compact: bool = False,
) -> list[dict[str, Any]]:
    if not requests:
        return []
    from ...db.auth_models import SupervisorReviewRequest
    from ..auth import service as auth_service

    workflow_ids = sorted({req.workflow_id for req in requests if req.workflow_id})
    workflows_by_id: dict[str, Workflow] = {}
    if workflow_ids:
        for wf in session.execute(select(Workflow).where(Workflow.id.in_(workflow_ids))).scalars():
            workflows_by_id[wf.id] = wf

    req_ids = [req.id for req in requests]
    sup_by_req: dict[str, dict[str, Any]] = {}
    for sr in session.execute(
        select(SupervisorReviewRequest)
        .where(SupervisorReviewRequest.transformation_id.in_(req_ids))
        .order_by(SupervisorReviewRequest.created_at.desc())
    ).scalars():
        if sr.transformation_id not in sup_by_req:
            sup_by_req[sr.transformation_id] = auth_service.review_request_to_dict(session, sr)

    return [
        _build_request_dict(
            req,
            workflow=workflows_by_id.get(req.workflow_id or ""),
            latest_sup_review_dict=sup_by_req.get(req.id),
            include_outputs=include_outputs,
            compact=compact,
        )
        for req in requests
    ]


def request_to_dict(session: Session, request: TransformationRequest, *, include_outputs: bool = True) -> dict[str, Any]:
    from ...db.auth_models import SupervisorReviewRequest
    from ..auth import service as auth_service

    workflow = session.get(Workflow, request.workflow_id) if request.workflow_id else None
    latest_sup_review = session.execute(
        select(SupervisorReviewRequest)
        .where(SupervisorReviewRequest.transformation_id == request.id)
        .order_by(SupervisorReviewRequest.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return _build_request_dict(
        request,
        workflow=workflow,
        latest_sup_review_dict=auth_service.review_request_to_dict(session, latest_sup_review) if latest_sup_review else None,
        include_outputs=include_outputs,
    )


# --------------------------------------------------------------------------- create
def create_transformation(
    session: Session,
    *,
    project_id: str,
    task_id: str,
    request_text: str = "",
    deliverable_ids: list[str] | None = None,
    formats: list[str] | None = None,
    deliverable_formats: dict[str, list[str]] | None = None,
    config_values: dict[str, Any] | None = None,
    instructions: str = "",
    exclusions: str = "",
    output_constraints: dict[str, Any] | None = None,
    conversation_id: str | None = None,
    idempotency_key: str | None = None,
    review_source_version_id: str | None = None,
    review_scope: dict[str, Any] | None = None,
    enforcer: PolicyEnforcer,
) -> tuple[TransformationRequest, bool]:
    settings = get_settings()
    enforcer.enforce(Action.DELIVERABLE_WRITE, project_id=project_id)
    enforcer.enforce(Action.WORKFLOW_WRITE, project_id=project_id)
    enforcer.enforce(Action.AGENT_RUN, project_id=project_id)
    enforcer.enforce(Action.TASK_READ, project_id=project_id)

    text = (request_text or "").strip()
    extra = (instructions or "").strip()
    exclusion_text = (exclusions or "").strip()
    if len(text) > 4000:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Request too long", "The request text is limited to 4000 characters.")
    if len(extra) > 4000:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Instructions too long", "Additional instructions are limited to 4000 characters.")
    if len(exclusion_text) > 1000:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Exclusions too long", "Exclusions are limited to 1000 characters.")
    if output_constraints is not None and not isinstance(output_constraints, dict):
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid output constraints", "output_constraints must be an object.")

    if idempotency_key:
        existing = session.execute(
            select(TransformationRequest).where(TransformationRequest.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing is not None:
            if existing.project_id != project_id or existing.task_id != task_id or existing.request_text != text:
                raise DynamismError(
                    ErrorCode.CONFLICT,
                    409,
                    "Idempotency key reused",
                    "This Idempotency-Key belongs to a different transformation request.",
                )
            enforcer.enforce(Action.DELIVERABLE_READ, project_id=existing.project_id)
            return existing, False

    task = session.get(Task, task_id)
    if task is None or task.project_id != project_id:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Task not found", "No such task in this project.")
    if conversation_id:
        conversation = session.get(Conversation, conversation_id)
        if conversation is None or conversation.status != "active":
            raise DynamismError(ErrorCode.NOT_FOUND, 404, "Conversation not found", "No such conversation.")

    # Evidence integration: a transformation must work without a manual extra step.
    # If the task has no CES evidence yet, run understanding for ready sources and
    # build the evidence records now. Without usable sources the request continues and
    # reports NO_EVIDENCE_AVAILABLE honestly.
    evidence_prep_warnings = prepare_task_evidence(session, task)

    registry = _registry()
    resolved_list, resolution_warnings = _resolve_deliverables(
        session, registry, deliverable_ids=deliverable_ids, request_text=text
    )
    all_summary = bool(resolved_list) and all(item.definition.id in SUMMARY_DELIVERABLE_IDS for item in resolved_list)
    config_source = dict(config_values or {})
    for audio_key in (
        "audio_style",
        "audio_length",
        "audio_voice",
        "audio_language",
        "video_style",
        "video_animation",
        "video_length",
        "video_format",
        "video_focus",
        "video_focus_note",
        "video_voice",
        "video_language",
    ):
        constraint_value = str((output_constraints or {}).get(audio_key) or "").strip()
        if constraint_value and not str(config_source.get(audio_key) or "").strip():
            config_source[audio_key] = constraint_value
    config = normalize_config(
        config_source,
        allowed_languages=SUMMARY_LANGUAGES if all_summary else SUPPORTED_LANGUAGES,
    )
    summary_lang = str((output_constraints or {}).get("summary_language") or "").strip().lower()
    if summary_lang and summary_lang not in SUMMARY_LANGUAGES:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Invalid summary language",
            f"Summary language {summary_lang!r} is not supported. Supported: en, hi, te.",
        )
    # Apply selected organization style guide metadata/defaults if provided.
    constraints_payload = dict(output_constraints or {})
    requested_sg_id = str(constraints_payload.get("style_guide_id") or "").strip()
    if requested_sg_id:
        from ..style_guides import service as sg_service

        sg_row = sg_service.get_style_guide(session, requested_sg_id)
        if sg_row is None:
            raise DynamismError(
                ErrorCode.VALIDATION_FAILED,
                422,
                "Invalid style guide",
                f"Organization style guide {requested_sg_id!r} was not found.",
            )
        config["style_guide_id"] = sg_row.id
        config["style_guide_name"] = sg_row.name
        config["citation_style"] = sg_row.citation_style
        constraints_payload["style_guide_id"] = sg_row.id
        constraints_payload["style_guide_name"] = sg_row.name
        constraints_payload["citation_style"] = sg_row.citation_style
        constraints_payload["style_guide_instructions"] = sg_row.instructions
        if not constraints_payload.get("summary_layout"):
            constraints_payload["summary_layout"] = sg_row.summary_layout
    output_constraints = constraints_payload or output_constraints
    for item in resolved_list:
        _validate_audience(item.definition, config)
        _validate_template_config(item.definition, config)
    format_map = _resolve_formats(resolved_list, formats=formats, deliverable_formats=deliverable_formats)

    scope_payload = dict(review_scope or {})
    scope_payload["_created_by"] = {
        "id": enforcer.principal.id,
        "name": enforcer.principal.display_name,
        "role": enforcer.principal.role,
        "emp_id": getattr(enforcer.principal, "emp_id", None),
        "user_id": getattr(enforcer.principal, "user_id", None),
    }
    request = TransformationRequest(
        id=new_id("trq"),
        project_id=project_id,
        task_id=task_id,
        conversation_id=conversation_id,
        request_text=text,
        config_json=_dumps(config),
        deliverable_ids_json=_dumps([item.definition.id for item in resolved_list]),
        formats_json=_dumps(format_map),
        status=CREATED,
        timeline_json="[]",
        timings_json="{}",
        warnings_json=_dumps(list(dict.fromkeys([*evidence_prep_warnings, *resolution_warnings]))),
        source_refs_json="{}",
        review_source_version_id=review_source_version_id,
        review_scope_json=_dumps(scope_payload),
        idempotency_key=idempotency_key,
    )
    session.add(request)
    session.flush()
    _add_timeline(request, CREATED)
    session.flush()

    # Stage 2/3: source resolution (counts and identifiers only; no source text).
    _set_status(session, request, SOURCE_RESOLUTION)
    started = time.perf_counter()
    source_refs = resolve_sources(session, project_id, task_id)
    request.source_refs_json = _dumps(source_refs)
    source_ms = round((time.perf_counter() - started) * 1000, 2)
    session.flush()

    # Deliverable outputs and one backend-owned task per deliverable.
    deliverable_tasks: list[dict[str, Any]] = []
    summary_lang_override = str((output_constraints or {}).get("summary_language") or "").strip().lower()
    for index, item in enumerate(resolved_list, start=1):
        definition = item.definition
        key = f"t{index}"
        effective_config = dict(config)
        if definition.id in SUMMARY_DELIVERABLE_IDS and summary_lang_override in SUMMARY_LANGUAGES:
            effective_config["language"] = summary_lang_override
        output = TransformationOutput(
            id=new_id("out"),
            request_id=request.id,
            project_id=project_id,
            task_id=task_id,
            ordinal=index,
            deliverable_id=definition.id,
            deliverable_name=definition.name,
            deliverable_version=definition.version,
            workflow_task_key=key,
            requested_formats_json=_dumps(format_map[definition.id]),
            status="PENDING",
            validation_json="{}",
            warnings_json="[]",
        )
        session.add(output)
        instruction = build_generation_instruction(
            definition,
            effective_config,
            format_map[definition.id],
            request_text=text,
            instructions=extra,
            exclusions=exclusion_text,
            output_constraints=output_constraints,
        )
        deliverable_tasks.append(
            {
                "key": key,
                "deliverable_id": definition.id,
                "name": definition.name,
                "instruction": instruction,
                "focus": f"{definition.name} ({definition.id}@{definition.version})",
            }
        )
    session.flush()

    _set_status(session, request, PLANNING)
    objective = _clip(
        (text or f"Generate {len(resolved_list)} deliverable(s): " + ", ".join(item.definition.name for item in resolved_list)),
        7900,
    )
    workflow, _created = orchestration_service.create_workflow(
        session,
        project_id=project_id,
        task_id=task_id,
        objective=objective,
        focus=_clip(text, 500) or None,
        conversation_id=conversation_id,
        require_approval=False,
        # Local inference on a single-GPU host is serialized by the Model Gateway
        # scheduler (max_concurrent=1). Running deliverables sequentially avoids
        # queued tasks burning their wall-clock timeout waiting for the active GPU task.
        max_parallelism=1,
        idempotency_key=f"{request.id}:workflow",
        extra_constraints={
            "transformation_request_id": request.id,
            "deliverable_tasks": deliverable_tasks,
            "output_constraints": output_constraints or {},
        },
        enforcer=enforcer,
    )
    request.workflow_id = workflow.id
    request.started_at = _now()
    session.flush()
    emit(
        session,
        EventType.TRANSFORMATION_CREATED,
        task_id=task_id,
        conversation_id=conversation_id,
        payload={
            "transformation_id": request.id,
            "workflow_id": workflow.id,
            "project_id": project_id,
            "deliverables": [item.definition.id for item in resolved_list],
            "formats": format_map,
            "status": request.status,
        },
    )
    audit.record(
        session,
        action="transformation.created",
        resource_type="transformation_request",
        resource_id=request.id,
        payload={
            "transformation_id": request.id,
            "project_id": project_id,
            "task_id": task_id,
            "workflow_id": workflow.id,
            "deliverables": [item.definition.id for item in resolved_list],
            "source_count": source_refs["source_count"],
            "evidence_count": source_refs["evidence_count"],
        },
    )
    timings = _loads(request.timings_json, {})
    timings["source_resolution_ms"] = source_ms
    request.timings_json = _dumps(timings)
    session.commit()

    # Plan through the Phase 08 orchestrator, then start execution when ready.
    _plan_and_maybe_start(request.id, workflow.id, enforcer)
    refreshed = session.get(TransformationRequest, request.id)
    session.expire_all()
    refreshed = session.get(TransformationRequest, request.id)
    return refreshed or request, True


def _plan_and_maybe_start(request_id: str, workflow_id: str, enforcer: PolicyEnforcer) -> None:
    started = time.perf_counter()
    planning_error: tuple[str, str] | None = None
    try:
        orchestration_service.plan_workflow_run(workflow_id)
    except DynamismError as exc:
        planning_error = (exc.code.value, exc.detail)
    except Exception as exc:  # noqa: BLE001 - planning failures are reported honestly
        planning_error = ("INTERNAL_ERROR", f"Transformation planning failed ({type(exc).__name__}).")
    plan_ms = round((time.perf_counter() - started) * 1000, 2)

    with transaction() as session:
        request = session.get(TransformationRequest, request_id)
        workflow = session.get(Workflow, workflow_id)
        if request is None or workflow is None:
            return
        timings = _loads(request.timings_json, {})
        timings["planning_ms"] = plan_ms
        request.timings_json = _dumps(timings)
        if planning_error is not None:
            request.error_code = planning_error[0]
            request.error_detail = _clip(planning_error[1], 500)
            _set_status(session, request, FAILED, detail=planning_error[0])
            request.finished_at = _now()
            for output in request.outputs:
                output.status = "FAILED"
                output.error_code = planning_error[0]
                output.error_detail = _clip(planning_error[1], 500)
                output.finished_at = _now()
            return
        if workflow.status == "READY":
            pass  # executed below after this transaction
        elif workflow.status == "AWAITING_APPROVAL":
            _set_status(session, request, AWAITING_APPROVAL, detail=workflow.approval_reason or "")
            return
        elif workflow.status in {"FAILED", "BLOCKED"}:
            request.error_code = workflow.error_code or "PLAN_VALIDATION_FAILED"
            request.error_detail = _clip(workflow.error_detail, 500)
            mapped = BLOCKED if workflow.status == "BLOCKED" else FAILED
            _set_status(session, request, mapped, detail=request.error_code)
            request.finished_at = _now()
            for output in request.outputs:
                output.status = "BLOCKED" if mapped == BLOCKED else "FAILED"
                output.error_code = request.error_code
                output.error_detail = request.error_detail
                output.finished_at = _now()
            return
        else:
            _set_status(session, request, GENERATING, detail=workflow.status)

    if workflow_status_is_ready(workflow_id):
        _start_workflow_and_monitor(request_id, workflow_id, enforcer)


def workflow_status_is_ready(workflow_id: str) -> bool:
    with session_scope() as session:
        workflow = session.get(Workflow, workflow_id)
        return workflow is not None and workflow.status == "READY"


def _start_workflow_and_monitor(request_id: str, workflow_id: str, enforcer: PolicyEnforcer) -> None:
    with transaction() as session:
        request = session.get(TransformationRequest, request_id)
        workflow = session.get(Workflow, workflow_id)
        if request is None or workflow is None:
            return
        if workflow.status != "READY":
            return
        orchestration_service.prepare_execute(session, workflow_id, enforcer)
        _set_status(session, request, GENERATING)
    orchestration_executor.start_workflow_execution(workflow_id)
    _start_monitor(request_id)


def approve_transformation(session: Session, request_id: str, enforcer: PolicyEnforcer) -> TransformationRequest:
    request = require_request(session, request_id, enforcer)
    enforcer.enforce(Action.DELIVERABLE_WRITE, project_id=request.project_id)
    enforcer.enforce(Action.WORKFLOW_APPROVE, project_id=request.project_id)
    if request.status != AWAITING_APPROVAL:
        raise DynamismError(
            ErrorCode.CONFLICT,
            409,
            "Transformation is not awaiting approval",
            f"The transformation is {request.status}.",
        )
    if not request.workflow_id:
        raise DynamismError(ErrorCode.WORKFLOW_NOT_READY, 409, "Workflow not ready", "The transformation has no workflow.")
    workflow = session.get(Workflow, request.workflow_id)
    if workflow is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Workflow not found", "No such workflow.")
    orchestration_service.approve_workflow(session, workflow.id, enforcer, actor=enforcer.principal.id)
    workflow_id = workflow.id
    approval_reason = workflow.approval_reason or ""
    session.commit()
    # Load fresh in a new transaction for execution.
    with transaction() as tx:
        request = tx.get(TransformationRequest, request_id)
        if request is None:
            return session.get(TransformationRequest, request_id)  # pragma: no cover
        orchestration_service.prepare_execute(tx, workflow_id, enforcer)
        _set_status(tx, request, GENERATING, detail=f"approved:{approval_reason}"[:300])
    orchestration_executor.start_workflow_execution(workflow_id)
    _start_monitor(request_id)
    session.expire_all()
    return session.get(TransformationRequest, request_id)


def cancel_transformation(session: Session, request_id: str, enforcer: PolicyEnforcer) -> TransformationRequest:
    request = require_request(session, request_id, enforcer)
    enforcer.enforce(Action.WORKFLOW_CANCEL, project_id=request.project_id)
    if request.status in TERMINAL_REQUEST_STATES:
        return request
    workflow_id = request.workflow_id
    if workflow_id:
        workflow = session.get(Workflow, workflow_id)
        if workflow is not None and workflow.status not in WORKFLOW_TERMINAL:
            orchestration_service.cancel_workflow(session, workflow.id, enforcer)
            session.commit()
            if not orchestration_executor.is_running(workflow_id):
                orchestration_executor.cancel_without_runner(workflow_id)
        elif workflow is not None and workflow.status == "CANCELLED":
            pass
    session.expire_all()
    request = session.get(TransformationRequest, request_id)
    workflow = session.get(Workflow, workflow_id) if workflow_id else None
    if workflow is not None and workflow.status == "CANCELLED":
        _mark_request_cancelled(session, request)
        session.flush()
    return request


def _mark_request_cancelled(session: Session, request: TransformationRequest) -> None:
    if request.status in TERMINAL_REQUEST_STATES:
        return
    _set_status(session, request, CANCELLED, detail="cancelled by user")
    request.finished_at = _now()
    for output in request.outputs:
        if output.status not in {"GENERATED", "GENERATED_WITH_WARNINGS", "PARTIALLY_GENERATED"}:
            output.status = "CANCELLED"
            output.error_code = "CANCELLED"
            output.error_detail = "Cancelled by the user."
            output.finished_at = _now()


# --------------------------------------------------------------------------- monitor / finalize
def _start_monitor(request_id: str) -> None:
    with _MONITOR_LOCK:
        if request_id in _MONITORS:
            return
        _MONITORS.add(request_id)

    def run() -> None:
        try:
            _monitor_loop(request_id)
        except Exception:  # noqa: BLE001 - monitor failures are persisted by finalize
            try:
                with transaction() as session:
                    request = session.get(TransformationRequest, request_id)
                    if request is not None and request.status not in TERMINAL_REQUEST_STATES:
                        request.error_code = "INTERNAL_ERROR"
                        request.error_detail = "The transformation monitor failed."
                        _set_status(session, request, FAILED)
                        request.finished_at = _now()
            except Exception:  # noqa: BLE001
                pass
        finally:
            with _MONITOR_LOCK:
                _MONITORS.discard(request_id)

    thread = threading.Thread(target=run, name=f"transformation-{request_id[-6:]}", daemon=True)
    thread.start()


def _monitor_loop(request_id: str) -> None:
    settings = get_settings()
    timeout = max(120.0, float(settings.orchestrator_task_timeout_seconds) * 4 + 60)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with session_scope() as session:
            request = session.get(TransformationRequest, request_id)
            if request is None:
                return
            if request.status in TERMINAL_REQUEST_STATES:
                return
            workflow = session.get(Workflow, request.workflow_id) if request.workflow_id else None
            workflow_status = workflow.status if workflow else None
        if workflow_status in WORKFLOW_TERMINAL:
            finalize_request(request_id)
            return
        if workflow_status is None:
            with transaction() as session:
                request = session.get(TransformationRequest, request_id)
                if request is not None and request.status not in TERMINAL_REQUEST_STATES:
                    request.error_code = "WORKFLOW_NOT_FOUND"
                    request.error_detail = "The transformation workflow is missing."
                    _set_status(session, request, FAILED)
                    request.finished_at = _now()
            return
        time.sleep(0.04)
    with transaction() as session:
        request = session.get(TransformationRequest, request_id)
        if request is not None and request.status not in TERMINAL_REQUEST_STATES:
            request.error_code = "TRANSFORMATION_TIMEOUT"
            request.error_detail = "The transformation did not finish within the allowed time."
            _set_status(session, request, FAILED)
            request.finished_at = _now()
            for output in request.outputs:
                if output.status == "PENDING":
                    output.status = "FAILED"
                    output.error_code = "TRANSFORMATION_TIMEOUT"
                    output.finished_at = _now()


def _next_artifact_version(session: Session, output_id: str, fmt: str) -> int:
    highest = session.execute(
        select(func.max(Artifact.version)).where(Artifact.output_id == output_id, Artifact.format == fmt)
    ).scalar_one()
    return int(highest or 0) + 1


def _allowed_evidence(session: Session, project_id: str, task_id: str, allowed_classes: list[str]) -> tuple[set[str], dict[str, str]]:
    rows = session.execute(
        select(EvidenceRecord.id, EvidenceRecord.text).where(
            EvidenceRecord.project_id == project_id,
            EvidenceRecord.task_id == task_id,
            EvidenceRecord.lifecycle_status == "active",
            EvidenceRecord.classification.in_(allowed_classes),
        )
    ).all()
    return {row.id for row in rows}, {row.id: row.text or "" for row in rows}


def finalize_request(request_id: str) -> None:
    """Validate content, render files, validate artefacts and persist results.

    Each requested deliverable is independent: a failure in one output never removes
    successfully generated outputs from the others.
    """
    with transaction() as session:
        request = session.get(TransformationRequest, request_id)
        if request is None or request.status in TERMINAL_REQUEST_STATES:
            return
        workflow = session.get(Workflow, request.workflow_id) if request.workflow_id else None
        if workflow is None:
            request.error_code = "WORKFLOW_NOT_FOUND"
            request.error_detail = "The transformation workflow is missing."
            _set_status(session, request, FAILED)
            request.finished_at = _now()
            return
        registry = _registry()
        config = _loads(request.config_json, {})
        agent_manifest = None
        agent_registry = get_agent_registry()
        loaded_agent = agent_registry.get("content.deliverable_generation")
        if loaded_agent is not None:
            agent_manifest = loaded_agent.manifest
        allowed_classes = list(agent_manifest.context_permissions.allowed_classifications) if agent_manifest else ["PUBLIC", "INTERNAL", "CONFIDENTIAL"]
        allowed_ids, evidence_texts = _allowed_evidence(session, request.project_id, request.task_id, allowed_classes)
        store = get_store()

        workflow_constraints = _loads(workflow.constraints_json, {})
        wf_output_constraints = (
            workflow_constraints.get("output_constraints")
            if isinstance(workflow_constraints.get("output_constraints"), dict)
            else {}
        )
        tasks_by_key = {task.task_key: task for task in workflow.tasks}
        render_total_ms = 0.0
        validation_total_ms = 0.0
        artifact_validation_total_ms = 0.0
        persist_total_ms = 0.0

        _set_status(session, request, CONTENT_VALIDATION)
        artifacts_created = 0
        for output in sorted(request.outputs, key=lambda item: item.ordinal):
            resolved = registry.get(output.deliverable_id)
            if resolved is None:
                output.status = "FAILED"
                output.error_code = "DELIVERABLE_NOT_FOUND"
                output.error_detail = "The deliverable definition is no longer in the registry."
                output.finished_at = _now()
                continue
            definition = resolved.definition
            task = tasks_by_key.get(output.workflow_task_key)
            if task is None:
                output.status = "FAILED"
                output.error_code = "WORKFLOW_TASK_MISSING"
                output.error_detail = "The workflow has no task for this deliverable."
                output.finished_at = _now()
                continue
            if task.status not in {"SUCCEEDED", "SUCCEEDED_WITH_WARNINGS"} or not task.execution_id:
                output.status = "BLOCKED" if task.status == "BLOCKED" else ("CANCELLED" if task.status == "CANCELLED" else "FAILED")
                output.error_code = task.error_code or "WORKFLOW_TASK_FAILED"
                output.error_detail = _clip(task.error_detail or f"Workflow task ended {task.status}.", 500)
                output.warnings_json = _dumps(_loads(task.warnings_json, []))
                output.finished_at = _now()
                continue

            output.execution_id = task.execution_id
            execution = session.get(AgentExecution, task.execution_id)
            if execution is None or execution.status not in {"SUCCEEDED", "PARTIAL"}:
                output.status = "FAILED"
                output.error_code = (execution.error_code if execution else None) or "AGENT_EXECUTION_FAILED"
                output.error_detail = _clip(execution.error_detail if execution else "The agent execution record is missing.", 500)
                output.finished_at = _now()
                continue

            content = _loads(execution.output_json, None)
            if not isinstance(content, dict):
                output.status = "FAILED"
                output.error_code = "CONTENT_INVALID"
                output.error_detail = "The agent produced no structured content."
                output.finished_at = _now()
                continue
            execution_validation = _loads(execution.validation_json, {})
            authoritative_citations = execution_validation.get("citations") or []
            if isinstance(authoritative_citations, list) and authoritative_citations:
                content["citations"] = authoritative_citations
            elif not isinstance(content.get("citations"), list):
                content["citations"] = []

            # Phase 11 regeneration handling. A regeneration request must create the next
            # version of the reviewed deliverable. Section regeneration merges only the
            # target section, so every other section keeps the exact reviewed content.
            source_version: DeliverableVersion | None = None
            source_deliverable: Deliverable | None = None
            regeneration_scope: dict[str, Any] = {}
            regeneration_mode = ""
            regeneration_section_id = ""
            if request.review_source_version_id:
                source_version = session.get(DeliverableVersion, request.review_source_version_id)
                if source_version is None:
                    output.status = "FAILED"
                    output.error_code = "REGENERATION_SOURCE_MISSING"
                    output.error_detail = "The reviewed source version no longer exists."
                    output.finished_at = _now()
                    continue
                source_deliverable = session.get(Deliverable, source_version.deliverable_id)
                if (
                    source_deliverable is None
                    or source_deliverable.project_id != request.project_id
                    or source_deliverable.task_id != request.task_id
                    or source_deliverable.deliverable_type != definition.id
                ):
                    output.status = "FAILED"
                    output.error_code = "REGENERATION_SOURCE_MISMATCH"
                    output.error_detail = "The regeneration source does not match this deliverable."
                    output.finished_at = _now()
                    continue
                latest_source = session.execute(
                    select(DeliverableVersion)
                    .where(DeliverableVersion.deliverable_id == source_version.deliverable_id)
                    .order_by(DeliverableVersion.version_number.desc())
                    .limit(1)
                ).scalar_one_or_none()
                if latest_source is None or latest_source.id != source_version.id:
                    output.status = "FAILED"
                    output.error_code = "REGENERATION_SOURCE_SUPERSEDED"
                    output.error_detail = "A newer version exists; the regeneration result was not attached."
                    output.finished_at = _now()
                    continue
                loaded_scope = _loads(request.review_scope_json, {})
                regeneration_scope = loaded_scope if isinstance(loaded_scope, dict) else {}
                regeneration_mode = str(regeneration_scope.get("mode") or "full").strip().lower()
                regeneration_section_id = str(regeneration_scope.get("section_id") or "")
                if regeneration_mode not in {"full", "section"}:
                    output.status = "FAILED"
                    output.error_code = "REGENERATION_SCOPE_INVALID"
                    output.error_detail = "The regeneration scope is not valid."
                    output.finished_at = _now()
                    continue
                if regeneration_mode == "section":
                    base_content = _loads(source_version.content_json, {})
                    generated_sections = content.get("sections") if isinstance(content.get("sections"), list) else []
                    generated_section = next(
                        (
                            section
                            for section in generated_sections
                            if isinstance(section, dict) and str(section.get("id")) == regeneration_section_id
                        ),
                        None,
                    )
                    if (
                        not isinstance(base_content, dict)
                        or not isinstance(base_content.get("sections"), list)
                        or generated_section is None
                        or not regeneration_section_id
                    ):
                        output.status = "FAILED"
                        output.error_code = "REGENERATION_SECTION_MISSING"
                        output.error_detail = "The generated content did not include the requested section."
                        output.finished_at = _now()
                        continue
                    merged = copy.deepcopy(base_content)
                    next_sections: list[Any] = []
                    replaced = False
                    for section in base_content.get("sections") or []:
                        if (
                            isinstance(section, dict)
                            and str(section.get("id")) == regeneration_section_id
                            and not replaced
                        ):
                            next_sections.append(copy.deepcopy(generated_section))
                            replaced = True
                        else:
                            next_sections.append(copy.deepcopy(section))
                    if not replaced:
                        output.status = "FAILED"
                        output.error_code = "REGENERATION_SECTION_MISSING"
                        output.error_detail = "The requested section is not in the reviewed source version."
                        output.finished_at = _now()
                        continue
                    merged["sections"] = next_sections
                    content = merged

            # Deterministic grounding repair before validation: attach the permitted
            # evidence that actually supports each block and remove numbers that no
            # permitted evidence contains.
            repairs = repair_content_grounding(content, definition, allowed_ids, evidence_texts)
            if not isinstance(content.get("citations"), list):
                content["citations"] = []
            effective_config = dict(config)
            summary_lang_override = str(wf_output_constraints.get("summary_language") or "").strip().lower()
            if definition.id in SUMMARY_DELIVERABLE_IDS and summary_lang_override in SUMMARY_LANGUAGES:
                effective_config["language"] = summary_lang_override

            # Content validation (deterministic; never trusts fluent model text).
            validation_started = time.perf_counter()
            validation = validate_content(
                content,
                definition,
                config=effective_config,
                allowed_evidence_ids=allowed_ids,
                evidence_text_by_id=evidence_texts,
            )
            validation_total_ms += (time.perf_counter() - validation_started) * 1000
            warnings: list[str] = list(validation.warnings)
            task_warnings = _loads(task.warnings_json, [])
            # The runtime removes unknown evidence ids and repairs partial model output
            # before this step. Final validation below still enforces citations, so
            # these intermediate process warnings do not degrade a validated deliverable.
            remediated = {"UNKNOWN_EVIDENCE_REFERENCE_REMOVED", "EXECUTION_PARTIAL", "AGENT_PARTIAL"}
            for warning in task_warnings if isinstance(task_warnings, list) else []:
                code = str(warning)
                if code in remediated:
                    continue
                if code not in warnings:
                    warnings.append(code)

            if not validation.valid:
                first_error = validation.errors[0] if validation.errors else {"message": "Content validation failed."}
                output.status = "FAILED"
                output.error_code = "CONTENT_VALIDATION_FAILED"
                output.error_detail = _clip(str(first_error.get("message") or "Content validation failed."), 500)
                output.validation_json = _dumps(validation.as_dict())
                output.warnings_json = _dumps(warnings)
                output.finished_at = _now()
                continue

            citations = [item for item in content.get("citations", []) if isinstance(item, dict)]
            cited_now = {str(item.get("evidence_id") or item.get("id")) for item in citations}
            for evidence_id in validation.cited_evidence_ids:
                if evidence_id and evidence_id not in cited_now:
                    citations.append({"evidence_id": evidence_id})
                    cited_now.add(evidence_id)
            content["citations"] = citations

            # Trusted metadata injection and content version persistence.
            content = inject_content_metadata(
                content,
                definition,
                effective_config,
                request_id=request.id,
                evidence_ids=validation.cited_evidence_ids,
                output_constraints=wf_output_constraints,
            )
            canonical = json.dumps(content, ensure_ascii=False, sort_keys=True)
            content_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            persist_started = time.perf_counter()
            if source_version is not None and source_deliverable is not None:
                deliverable = source_deliverable
                highest_version = session.execute(
                    select(func.max(DeliverableVersion.version_number)).where(
                        DeliverableVersion.deliverable_id == deliverable.id
                    )
                ).scalar_one()
                next_number = int(highest_version or source_version.version_number) + 1
                change_summary = (
                    f"Regenerated section {regeneration_section_id}"
                    if regeneration_mode == "section"
                    else "Full regeneration"
                )
                version_row = DeliverableVersion(
                    id=new_id("dvr"),
                    deliverable_id=deliverable.id,
                    version_number=next_number,
                    content_json=canonical,
                    content_hash=content_hash,
                    status="AWAITING_HUMAN_REVIEW",
                    created_by=_clip(str(regeneration_scope.get("actor") or "prf_local"), 40),
                    parent_version_id=source_version.id,
                    change_summary=change_summary,
                )
                session.add(version_row)
                session.flush()
                source_version.superseded_by = version_row.id
                deliverable.status = "AWAITING_HUMAN_REVIEW"
                deliverable.title = _clip(str(content.get("title") or deliverable.title), 200)
                emit(
                    session,
                    EventType.REVIEW_VERSION_CREATED,
                    task_id=request.task_id,
                    payload={
                        "version_id": version_row.id,
                        "previous_version_id": source_version.id,
                        "version_number": next_number,
                        "deliverable_id": definition.id,
                        "content_hash": content_hash,
                        "status": version_row.status,
                        "mode": regeneration_mode,
                        "section_id": regeneration_section_id if regeneration_mode == "section" else "",
                    },
                )
                audit.record(
                    session,
                    action="review.version.regenerated",
                    resource_type="deliverable_version",
                    resource_id=version_row.id,
                    payload={
                        "version_id": version_row.id,
                        "parent_version_id": source_version.id,
                        "deliverable_id": definition.id,
                        "content_hash": content_hash,
                        "mode": regeneration_mode,
                        "section_id": regeneration_section_id if regeneration_mode == "section" else "",
                        "transformation_id": request.id,
                    },
                )
            else:
                deliverable = Deliverable(
                    id=new_id("dlv"),
                    task_id=request.task_id,
                    project_id=request.project_id,
                    title=_clip(str(content.get("title") or definition.name), 200),
                    deliverable_type=definition.id,
                    status="AWAITING_HUMAN_REVIEW",
                )
                session.add(deliverable)
                session.flush()
                version_row = DeliverableVersion(
                    id=new_id("dvr"),
                    deliverable_id=deliverable.id,
                    version_number=1,
                    content_json=canonical,
                    content_hash=content_hash,
                    status="AWAITING_HUMAN_REVIEW",
                    created_by="prf_local",
                    change_summary="Initial generation",
                )
                session.add(version_row)
                session.flush()
            output.content_version_id = version_row.id
            output.content_sha256 = content_hash
            persist_total_ms += (time.perf_counter() - persist_started) * 1000

            requested_formats = _loads(output.requested_formats_json, [definition.outputs.default])
            template = registry.template(definition.workflow.template)
            format_results: list[dict[str, Any]] = []
            succeeded_formats: list[str] = []
            failed_formats: list[dict[str, str]] = []
            is_mock = False
            for call in _loads(execution.model_calls_json, []):
                if isinstance(call, dict) and call.get("is_mock"):
                    is_mock = True
                    break
            if bool(workflow.planner_is_mock):
                is_mock = True

            _set_status(session, request, RENDERING, emit_event=False)
            for fmt in requested_formats:
                renderer = RENDERERS.for_format(fmt)
                is_summary_def = definition.id in SUMMARY_DELIVERABLE_IDS
                is_audio_def = fmt in {"wav", "mp3"}
                is_video_def = fmt == "mp4"
                is_email_def = definition.id == "writ.management_memo"
                is_post_def = definition.id == "vis.social_card"
                is_infographic_def = definition.id.startswith("vis.") and not is_post_def and definition.id not in {"vis.mind_map", "vis.flashcards"}
                options = {
                    "format": fmt,
                    "include_notes": bool(template.include_notes) if template else False,
                    "include_citations": True,
                    "definition_id": definition.id,
                    "request_text": request.request_text or "",
                    "infographic_layout": str(
                        wf_output_constraints.get("infographic_layout")
                        or (content.get("metadata") or {}).get("infographic_layout")
                        or ""
                    )
                    if is_infographic_def
                    else "",
                    "summary_layout": str(
                        wf_output_constraints.get("summary_layout")
                        or (content.get("metadata") or {}).get("summary_layout")
                        or ""
                    )
                    if is_summary_def
                    else "",
                    "summary_language": str(effective_config.get("language") or "en") if is_summary_def else "en",
                    "communication_template": str(
                        wf_output_constraints.get("communication_template")
                        or (content.get("metadata") or {}).get("communication_template")
                        or ""
                    )
                    if is_email_def
                    else "",
                    "post_layout": str(
                        wf_output_constraints.get("post_layout")
                        or (content.get("metadata") or {}).get("post_layout")
                        or ""
                    )
                    if is_post_def
                    else "",
                    "audio_style": str(effective_config.get("audio_style") or "summary") if is_audio_def else "",
                    "audio_length": str(effective_config.get("audio_length") or "short") if is_audio_def else "",
                    "audio_voice": str(effective_config.get("audio_voice") or "female") if is_audio_def else "",
                    "audio_language": str(effective_config.get("audio_language") or "en") if is_audio_def else "",
                    "video_style": str(effective_config.get("video_style") or "editorial") if is_video_def else "",
                    "video_animation": str(effective_config.get("video_animation") or "calm") if is_video_def else "",
                    "video_length": str(effective_config.get("video_length") or "short") if is_video_def else "",
                    "video_format": str(effective_config.get("video_format") or "explainer") if is_video_def else "",
                    "video_focus": str(effective_config.get("video_focus") or "auto") if is_video_def else "",
                    "video_focus_note": str(effective_config.get("video_focus_note") or "") if is_video_def else "",
                    "video_voice": str(effective_config.get("video_voice") or "female") if is_video_def else "",
                    "video_language": str(effective_config.get("video_language") or "en") if is_video_def else "",
                }
                render_started = time.perf_counter()
                try:
                    if renderer is None:
                        raise RuntimeError("no operational renderer")
                    data = renderer.render(content, options=options)
                except Exception as exc:  # noqa: BLE001 - one render failure is isolated
                    render_total_ms += (time.perf_counter() - render_started) * 1000
                    failure = {"format": fmt, "code": "RENDER_FAILED", "detail": f"Renderer failed ({type(exc).__name__})."}
                    failed_formats.append(failure)
                    format_results.append({**failure, "status": "failed"})
                    warnings.append(f"RENDER_FAILED:{fmt}")
                    continue
                render_total_ms += (time.perf_counter() - render_started) * 1000

                validate_started = time.perf_counter()
                validation_content = dict(content)
                if fmt in {"png", "jpg", "jpeg", "wav", "mp3"}:
                    validation_content["_render_format"] = fmt
                if fmt in {"wav", "mp3"}:
                    validation_content["_audio_style"] = str(options.get("audio_style") or "summary")
                    validation_content["_audio_length"] = str(options.get("audio_length") or "short")
                if fmt == "mp4":
                    validation_content["_video_length"] = str(options.get("video_length") or "short")
                try:
                    artifact_validation = renderer.validate(data, validation_content)
                except Exception as exc:  # noqa: BLE001
                    artifact_validation = None
                    failure = {"format": fmt, "code": "ARTIFACT_VALIDATION_FAILED", "detail": f"Artifact check failed ({type(exc).__name__})."}
                    failed_formats.append(failure)
                    format_results.append({**failure, "status": "failed"})
                    warnings.append(f"ARTIFACT_VALIDATION_FAILED:{fmt}")
                    continue
                artifact_validation_total_ms += (time.perf_counter() - validate_started) * 1000
                if artifact_validation is None or not artifact_validation.valid:
                    missing = getattr(artifact_validation, "details", {}).get("missing", []) if artifact_validation else []
                    failure = {
                        "format": fmt,
                        "code": "ARTIFACT_VALIDATION_FAILED",
                        "detail": f"Rendered file did not pass validation: {missing[:3]}",
                    }
                    failed_formats.append(failure)
                    format_results.append({**failure, "status": "failed"})
                    warnings.append(f"ARTIFACT_VALIDATION_FAILED:{fmt}")
                    continue

                _set_status(session, request, ARTIFACT_VALIDATION, emit_event=False)
                persist_started = time.perf_counter()
                sha, relative = store.store_artifact(data, suffix=f".{fmt}")
                version = _next_artifact_version(session, output.id, fmt)
                parent_artifact_id = None
                if source_version is not None:
                    previous_artifact = session.execute(
                        select(Artifact)
                        .where(
                            Artifact.content_version_id == source_version.id,
                            Artifact.format == fmt,
                        )
                        .order_by(Artifact.created_at.desc(), Artifact.id.desc())
                        .limit(1)
                    ).scalar_one_or_none()
                    parent_artifact_id = previous_artifact.id if previous_artifact is not None else None
                filename = sanitize_filename(f"{definition.id}_{_slug(str(content.get('title') or definition.name))}.{fmt}")
                artifact_id = new_id("art")
                artifact = Artifact(
                    id=artifact_id,
                    project_id=request.project_id,
                    task_id=request.task_id,
                    request_id=request.id,
                    output_id=output.id,
                    workflow_id=workflow.id,
                    deliverable_id=definition.id,
                    deliverable_version=definition.version,
                    format=fmt,
                    filename=filename,
                    mime_type=MIME_TYPES.get(fmt, "application/octet-stream"),
                    content_sha256=sha,
                    storage_reference=relative,
                    size_bytes=len(data),
                    renderer_id=getattr(renderer, "id", f"renderer.{fmt}"),
                    renderer_version=getattr(renderer, "version", "0.0.0"),
                    template_id=definition.workflow.template,
                    version=version,
                    content_version_id=version_row.id,
                    parent_artifact_id=parent_artifact_id,
                    validation_json=_dumps(artifact_validation.as_dict()),
                    status="GENERATED",
                    is_mock=is_mock,
                )
                session.add(artifact)
                session.flush()
                # Phase 10: inspect the complete file, verify claims and decide release.
                # A failure here fails closed on the artifact; it never becomes a pass.
                security_summary: dict[str, Any] = {}
                try:
                    security_summary = security_service.evaluate_artifact(
                        session,
                        artifact=artifact,
                        data=data,
                        content=content,
                        audience_config=str(config.get("audience") or ""),
                        block_on_incomplete=get_settings().security_block_on_incomplete,
                        evidence_ids=list(validation.cited_evidence_ids),
                    )
                except Exception as exc:  # noqa: BLE001 - security checks fail closed
                    artifact.security_status = "BLOCKED"
                    artifact.security_json = _dumps(
                        {
                            "outcome": "BLOCKED",
                            "release_blocked": True,
                            "blocking_reasons": ["The security evaluation failed."],
                            "error": type(exc).__name__,
                        }
                    )
                    security_summary = {
                        "outcome": "BLOCKED",
                        "release_blocked": True,
                        "error": type(exc).__name__,
                    }
                    warnings.append("SECURITY_EVALUATION_FAILED")
                if artifact.security_status in {"FAIL", "BLOCKED"}:
                    warnings.append(f"SECURITY_GATE_{artifact.security_status}:{fmt}")
                elif artifact.security_status == "INCOMPLETE" and get_settings().security_block_on_incomplete:
                    # With block_on_incomplete=false the release is allowed and the
                    # INCOMPLETE state stays on the artifact security record only.
                    warnings.append(f"SECURITY_GATE_INCOMPLETE:{fmt}")
                # NEEDS_REVIEW is the normal human-review state for a generated file;
                # it stays on the artifact security record and does not mark generation
                # as degraded. FAIL, BLOCKED and INCOMPLETE still add a warning.
                artifacts_created += 1
                persist_total_ms += (time.perf_counter() - persist_started) * 1000
                succeeded_formats.append(fmt)
                format_results.append(
                    {
                        "format": fmt,
                        "status": "generated",
                        "artifact_id": artifact.id,
                        "filename": filename,
                        "size_bytes": len(data),
                        "sha256": sha,
                        "renderer_id": artifact.renderer_id,
                        "validation": artifact_validation.as_dict(),
                        "security": security_summary,
                    }
                )
                emit(
                    session,
                    EventType.TRANSFORMATION_ARTIFACT_CREATED,
                    task_id=request.task_id,
                    conversation_id=request.conversation_id,
                    payload={
                        "transformation_id": request.id,
                        "output_id": output.id,
                        "artifact_id": artifact.id,
                        "deliverable_id": definition.id,
                        "format": fmt,
                        "size_bytes": len(data),
                    },
                )

            if source_version is not None:
                generated_rows = list(
                    session.execute(
                        select(Artifact).where(Artifact.content_version_id == version_row.id)
                    ).scalars()
                )
                if any(row.security_status in {"FAIL", "BLOCKED"} for row in generated_rows):
                    version_row.status = "SECURITY_QUARANTINED"
                    deliverable.status = "SECURITY_QUARANTINED"
            validation_payload = validation.as_dict()
            if repairs:
                validation_payload["repairs"] = repairs
            validation_payload["formats"] = format_results
            validation_payload["renderer_failures"] = failed_formats
            output.validation_json = _dumps(validation_payload)
            output.warnings_json = _dumps(list(dict.fromkeys(warnings)))
            output.finished_at = _now()
            if succeeded_formats and not failed_formats:
                output.status = "GENERATED_WITH_WARNINGS" if warnings else "GENERATED"
            elif succeeded_formats and failed_formats:
                output.status = "PARTIALLY_GENERATED"
                output.error_code = failed_formats[0]["code"]
                output.error_detail = failed_formats[0]["detail"]
            elif failed_formats:
                output.status = "FAILED"
                output.error_code = failed_formats[0]["code"]
                output.error_detail = failed_formats[0]["detail"]
            else:
                output.status = "FAILED"
                output.error_code = "NO_OUTPUT"
                output.error_detail = "No format was rendered."
            emit(
                session,
                EventType.TRANSFORMATION_OUTPUT_COMPLETED,
                task_id=request.task_id,
                conversation_id=request.conversation_id,
                payload={
                    "transformation_id": request.id,
                    "output_id": output.id,
                    "deliverable_id": definition.id,
                    "status": output.status,
                    "formats": succeeded_formats,
                    "failed_formats": [item["format"] for item in failed_formats],
                },
            )

        # Final request status.
        outputs = list(request.outputs)
        good = [o for o in outputs if o.status in {"GENERATED", "GENERATED_WITH_WARNINGS", "PARTIALLY_GENERATED"}]
        all_warnings: list[str] = _loads(request.warnings_json, [])
        for output in outputs:
            for warning in _loads(output.warnings_json, []):
                if warning not in all_warnings:
                    all_warnings.append(str(warning))
        request.warnings_json = _dumps(all_warnings[:80])
        if workflow.status == "CANCELLED":
            _set_status(session, request, CANCELLED)
            for output in outputs:
                if output.status == "PENDING":
                    output.status = "CANCELLED"
                    output.finished_at = _now()
        elif len(good) == len(outputs) and outputs:
            any_warning = bool(all_warnings) or any(o.status in {"GENERATED_WITH_WARNINGS", "PARTIALLY_GENERATED"} for o in outputs)
            _set_status(session, request, GENERATED_WITH_WARNINGS if any_warning else GENERATED)
        elif good:
            _set_status(session, request, PARTIALLY_GENERATED)
        else:
            blocked_count = sum(1 for o in outputs if o.status == "BLOCKED")
            if outputs and blocked_count == len(outputs):
                _set_status(session, request, BLOCKED)
            else:
                _set_status(session, request, FAILED)
        if request.status in {FAILED, BLOCKED} and not request.error_code:
            first_failed = next((o for o in outputs if o.error_code), None)
            request.error_code = first_failed.error_code if first_failed else "TRANSFORMATION_FAILED"
            request.error_detail = _clip(first_failed.error_detail if first_failed else "No output was generated.", 500)
        request.finished_at = _now()

        timings = _loads(request.timings_json, {})
        generation_ms = None
        if workflow.started_at and workflow.finished_at:
            left = workflow.finished_at if workflow.finished_at.tzinfo else workflow.finished_at.replace(tzinfo=UTC)
            right = workflow.started_at if workflow.started_at.tzinfo else workflow.started_at.replace(tzinfo=UTC)
            generation_ms = round(max(0.0, (left - right).total_seconds() * 1000), 2)
        timings.update(
            {
                "workflow_generation_ms": generation_ms,
                "content_validation_ms": round(validation_total_ms, 2),
                "rendering_ms": round(render_total_ms, 2),
                "artifact_validation_ms": round(artifact_validation_total_ms, 2),
                "persistence_ms": round(persist_total_ms, 2),
                "total_ms": round(max(0.0, (_aware(request.finished_at) - _aware(request.started_at)).total_seconds() * 1000), 2)
                if request.started_at and request.finished_at
                else None,
            }
        )
        request.timings_json = _dumps(timings)
        emit(
            session,
            EventType.TRANSFORMATION_COMPLETED,
            task_id=request.task_id,
            conversation_id=request.conversation_id,
            payload={
                "transformation_id": request.id,
                "workflow_id": request.workflow_id,
                "status": request.status,
                "output_count": len(outputs),
                "artifact_count": artifacts_created,
            },
        )
        audit.record(
            session,
            action="transformation.completed",
            resource_type="transformation_request",
            resource_id=request.id,
            payload={
                "transformation_id": request.id,
                "project_id": request.project_id,
                "task_id": request.task_id,
                "workflow_id": request.workflow_id,
                "status": request.status,
                "output_statuses": {o.deliverable_id: o.status for o in outputs},
                "artifact_count": artifacts_created,
            },
        )


def recover_pending_transformations() -> list[str]:
    """Resume monitoring for transformations left in flight by a previous process."""
    resumed: list[str] = []
    with session_scope() as session:
        requests = list(
            session.execute(
                select(TransformationRequest).where(
                    TransformationRequest.status.in_([CREATED, VALIDATING, SOURCE_RESOLUTION, PLANNING, GENERATING, CONTENT_VALIDATION, RENDERING, ARTIFACT_VALIDATION])
                )
            ).scalars()
        )
        for request in requests:
            if request.status == CREATED or not request.workflow_id:
                continue
            workflow = session.get(Workflow, request.workflow_id)
            if workflow is None:
                continue
            if workflow.status in WORKFLOW_TERMINAL:
                resumed.append(request.id)
                # Finalize outside this read session.
                threading.Thread(target=finalize_request, args=(request.id,), daemon=True).start()
            elif workflow.status in {"RUNNING", "READY"}:
                resumed.append(request.id)
                _start_monitor(request.id)
    return resumed


# --------------------------------------------------------------------------- reads
def require_request(session: Session, request_id: str, enforcer: PolicyEnforcer) -> TransformationRequest:
    request = session.get(TransformationRequest, request_id)
    if request is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Transformation not found", "No such transformation request.")
    enforcer.enforce(Action.DELIVERABLE_READ, project_id=request.project_id)
    return request


def list_requests(
    session: Session,
    enforcer: PolicyEnforcer,
    *,
    project_id: str | None = None,
    task_id: str | None = None,
    status: str | None = None,
    conversation_id: str | None = None,
    limit: int = 50,
) -> list[TransformationRequest]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    statement = select(TransformationRequest).order_by(
        TransformationRequest.created_at.desc(), TransformationRequest.id.desc()
    )
    scope = enforcer.principal.project_scope
    if scope is not None:
        statement = statement.where(TransformationRequest.project_id.in_(sorted(scope)))
    if project_id:
        enforcer.enforce(Action.DELIVERABLE_READ, project_id=project_id)
        statement = statement.where(TransformationRequest.project_id == project_id)
    if task_id:
        statement = statement.where(TransformationRequest.task_id == task_id)
    if conversation_id:
        statement = statement.where(TransformationRequest.conversation_id == conversation_id)
    if status:
        normalized = status.upper()
        if normalized not in {
            CREATED, VALIDATING, SOURCE_RESOLUTION, PLANNING, AWAITING_APPROVAL, GENERATING,
            CONTENT_VALIDATION, RENDERING, ARTIFACT_VALIDATION, GENERATED, GENERATED_WITH_WARNINGS,
            PARTIALLY_GENERATED, FAILED, CANCELLED, BLOCKED,
        }:
            raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid status", "Unknown transformation status filter.")
        statement = statement.where(TransformationRequest.status == normalized)
    return list(session.execute(statement.limit(max(1, min(limit, 200)))).scalars().all())


def get_artifact(session: Session, artifact_id: str, enforcer: PolicyEnforcer) -> Artifact:
    artifact = session.get(Artifact, artifact_id)
    if artifact is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Artifact not found", "No such generated artefact.")
    enforcer.enforce(Action.DELIVERABLE_READ, project_id=artifact.project_id)
    enforcer.enforce(Action.FILE_READ, project_id=artifact.project_id)
    return artifact


def read_artifact_bytes(
    session: Session,
    artifact: Artifact,
    enforcer: PolicyEnforcer,
    *,
    enforce_security: bool = True,
    confirm_security: bool = False,
) -> bytes:
    enforcer.enforce(Action.FILE_READ, project_id=artifact.project_id)
    store = get_store()
    try:
        path = store.derived_path(artifact.storage_reference)
    except DynamismError as exc:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Artifact not found", "The stored artefact path is invalid.") from exc
    if not path.is_file():
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Artifact file missing", "The stored artefact file is missing.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != artifact.content_sha256:
        raise DynamismError(
            ErrorCode.INVALID_FILE_SIGNATURE, 409, "Artifact integrity check failed", "The stored artefact does not match its recorded hash."
        )
    if not enforce_security:
        return data
    expected_audience = None
    request_id = getattr(artifact, "request_id", None)
    if request_id:
        from ..security.disclosure import audience_for_deliverable

        request = session.get(TransformationRequest, request_id)
        if request is not None:
            request_config = _loads(request.config_json, {})
            if isinstance(request_config, dict) and request_config.get("audience"):
                expected_audience = audience_for_deliverable(str(request_config["audience"]))
    from ..security.policy import Role

    if enforcer.principal.role == Role.SUPERVISOR.value:
        from ..auth import service as auth_service

        assessment = auth_service.supervisor_security_assessment(
            session, artifact, expected_audience=expected_audience
        )
        if assessment["needs_admin_review"] and not assessment["admin_approved"]:
            raise DynamismError(
                ErrorCode.FORBIDDEN,
                403,
                "Admin approval required",
                "A security reason was detected on this output. Send it to an Admin for approval before generating/downloading.",
            )
        if not assessment["admin_approved"]:
            classification = security_service.artifact_security_summary(artifact).get("classification")
            if classification is not None:
                enforcer.enforce_clearance(str(classification), project_id=artifact.project_id)
        return data

    reason = security_service.release_block_reason(
        artifact,
        strict_incomplete=get_settings().security_block_on_incomplete,
        expected_audience=expected_audience,
    )
    if not confirm_security:
        if reason == "blocked":
            raise DynamismError(
                ErrorCode.SECURITY_GATE_BLOCKED,
                409,
                "Artifact blocked by the security gate",
                "This artefact failed a mandatory security check and cannot be released.",
            )
        if reason == "stale":
            raise DynamismError(
                ErrorCode.SECURITY_GATE_INCOMPLETE,
                409,
                "Artifact security decision is stale",
                "This artefact changed after its security inspection. Revalidate it before release.",
            )
        if reason == "pending":
            raise DynamismError(
                ErrorCode.SECURITY_GATE_INCOMPLETE,
                409,
                "Artifact security state is unknown",
                "This artefact has not passed output inspection. Release is blocked until it is inspected.",
            )
        if reason == "incomplete":
            raise DynamismError(
                ErrorCode.SECURITY_GATE_INCOMPLETE,
                409,
                "Artifact inspection is incomplete",
                "The security policy blocks release until the whole file can be inspected.",
            )
    else:
        # Even when user confirms a security alert, enforce authorization & secret-block checks.
        summary = security_service.artifact_security_summary(artifact)
        if summary.get("checks"):
            auth_failed = any(
                c.get("name") in {"authorization", "project_isolation"} and c.get("status") == "failed"
                for c in summary.get("checks") or []
                if isinstance(c, dict)
            )
            if auth_failed:
                raise DynamismError(
                    ErrorCode.SECURITY_GATE_BLOCKED,
                    409,
                    "Artifact blocked by authorization policy",
                    "This artefact cannot be released for this principal or project scope.",
                )
    classification = security_service.artifact_security_summary(artifact).get("classification")
    if classification is not None:
        enforcer.enforce_clearance(str(classification), project_id=artifact.project_id)
    return data


def version_classification(session: Session, version_id: str) -> str | None:
    """Return the security classification attached to a stored content version."""
    output = session.execute(
        select(TransformationOutput).where(TransformationOutput.content_version_id == version_id)
    ).scalar_one_or_none()
    if output is None:
        return None
    artifact = session.execute(
        select(Artifact).where(Artifact.output_id == output.id).order_by(Artifact.created_at.asc()).limit(1)
    ).scalar_one_or_none()
    if artifact is None:
        return None
    value = security_service.artifact_security_summary(artifact).get("classification")
    return str(value) if value else None


def artifact_preview(artifact: Artifact, data: bytes) -> dict[str, Any]:
    text_formats = {"md", "txt", "html", "json", "yaml", "csv", "xml", "svg"}
    preview_available = artifact.format in text_formats
    preview_text = ""
    if preview_available:
        preview_text = data.decode("utf-8", errors="replace")[:4000]
    return {
        "artifact_id": artifact.id,
        "format": artifact.format,
        "preview_available": preview_available,
        "preview_text": preview_text,
        "note": "Preview only. Generated output is not approved or exported.",
    }


def list_artifacts(
    session: Session,
    enforcer: PolicyEnforcer,
    *,
    project_id: str | None = None,
    task_id: str | None = None,
    request_id: str | None = None,
    deliverable_id: str | None = None,
    limit: int = 100,
) -> list[Artifact]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    statement = select(Artifact).order_by(Artifact.created_at.desc(), Artifact.id.desc())
    scope = enforcer.principal.project_scope
    if scope is not None:
        statement = statement.where(Artifact.project_id.in_(sorted(scope)))
    if project_id:
        enforcer.enforce(Action.DELIVERABLE_READ, project_id=project_id)
        statement = statement.where(Artifact.project_id == project_id)
    if task_id:
        statement = statement.where(Artifact.task_id == task_id)
    if request_id:
        statement = statement.where(Artifact.request_id == request_id)
    if deliverable_id:
        statement = statement.where(Artifact.deliverable_id == deliverable_id)
    rows = list(session.execute(statement.limit(max(1, min(limit, 200)))).scalars().all())
    # A principal never sees an artifact classified above its clearance.
    return [
        row
        for row in rows
        if enforcer.allows_classification(
            str(security_service.artifact_security_summary(row).get("classification") or "INTERNAL")
        )
    ]
