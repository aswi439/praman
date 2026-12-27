"""Response serialisers. One shape per resource, no ORM objects leave the API layer."""

from __future__ import annotations

import json
from datetime import datetime

from ...db.models import (
    Conversation,
    ExtractedContent,
    ExtractedSegment,
    IngestionSource,
    Job,
    Message,
    MultimodalObservation,
    Project,
    Task,
    TaskInput,
)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat().replace("+00:00", "Z")


def project_to_dict(project: Project) -> dict[str, object]:
    return {
        "id": project.id,
        "tenant_id": project.tenant_id,
        "name": project.name,
        "description": project.description,
        "status": project.status,
        "created_at": iso(project.created_at),
        "updated_at": iso(project.updated_at),
    }


def input_to_dict(item: TaskInput, *, compact: bool = False) -> dict[str, object]:
    text = item.text_content
    if compact and isinstance(text, str) and len(text) > 240:
        text = text[:239].rstrip() + "…"
    return {
        "id": item.id,
        "kind": item.kind,
        "ordinal": item.ordinal,
        "label": item.label,
        "text": text,
        "text_role": item.text_role,
        "url": item.url,
        "filename": item.filename,
        "mime_type": item.mime_type,
        "size_bytes": item.size_bytes,
        "sha256": item.sha256,
        "status": item.status,
    }


def job_to_dict(job: Job) -> dict[str, object]:
    return {
        "id": job.id,
        "type": job.type,
        "status": job.status,
        "progress": job.progress,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "error_code": job.error_code,
        "error_detail": job.error_detail,
        "created_at": iso(job.created_at),
        "started_at": iso(job.started_at),
        "finished_at": iso(job.finished_at),
    }


def task_to_dict(task: Task, *, job: Job | None = None, compact: bool = False) -> dict[str, object]:
    plan = [] if compact else json.loads(task.plan_json or "[]")
    return {
        "id": task.id,
        "project_id": task.project_id,
        "title": task.title,
        "objective": (task.objective[:239].rstrip() + "…") if compact and len(task.objective or "") > 240 else task.objective,
        "status": task.status,
        "audience": task.audience,
        "tone": task.tone,
        "language": task.language,
        "detail_level": task.detail_level,
        "style": task.style,
        "output_format": task.output_format,
        "plan": plan,
        "version": task.version,
        "inputs": [input_to_dict(item, compact=compact) for item in task.inputs],
        "latest_job": job_to_dict(job) if job else None,
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
        "started_at": iso(task.started_at),
        "completed_at": iso(task.completed_at),
    }


def _safe_json(raw: str | None, fallback: object) -> object:
    try:
        return json.loads(raw or "")
    except ValueError:
        return fallback


def source_to_dict(
    source: IngestionSource,
    *,
    job: Job | None = None,
    content: ExtractedContent | None = None,
) -> dict[str, object]:
    metadata = _safe_json(source.metadata_json, {})
    warnings = _safe_json(content.warnings_json, []) if content else []
    return {
        "id": source.id,
        "project_id": source.project_id,
        "task_id": source.task_id,
        "task_input_id": source.task_input_id,
        "parent_source_id": source.parent_source_id,
        "source_type": source.source_type,
        "source_name": source.source_name,
        "text_role": source.text_role,
        "original_filename": source.original_filename,
        "normalized_filename": source.normalized_filename,
        "submitted_url": source.submitted_url,
        "resolved_url": source.resolved_url,
        "canonical_url": source.canonical_url,
        "media_type": source.media_type,
        "detected_format": source.detected_format,
        "content_hash": source.content_hash,
        "file_size": source.file_size,
        "storage_reference": source.storage_reference,
        "submitted_at": iso(source.submitted_at),
        "retrieved_at": iso(source.retrieved_at),
        "ingestion_status": source.ingestion_status,
        "extraction_status": source.extraction_status,
        "security_status": source.security_status,
        "error_code": source.error_code,
        "error_detail": source.error_detail,
        "http_status": source.http_status,
        "redirects": _safe_json(source.redirect_chain_json, []),
        "schema_version": source.schema_version,
        "metadata": metadata,
        "extraction": (
            {
                "content_id": content.id,
                "content_type": content.content_type,
                "char_count": content.char_count,
                "word_count": content.word_count,
                "extraction_method": content.extraction_method,
                "extraction_version": content.extraction_version,
                "content_hash": content.content_hash,
                "warnings": warnings,
            }
            if content
            else None
        ),
        "latest_job": job_to_dict(job) if job else None,
    }


def observation_to_dict(observation: MultimodalObservation) -> dict[str, object]:
    return {
        "id": observation.id,
        "schema_version": observation.schema_version,
        "project_id": observation.project_id,
        "task_id": observation.task_id,
        "source_id": observation.source_id,
        "job_id": observation.job_id,
        "modality": observation.modality,
        "observation_type": observation.observation_type,
        "label": observation.label,
        "text": observation.text,
        "structured": _safe_json(observation.structured_json, {}),
        "locator": _safe_json(observation.locator_json, {}),
        "related_sources": _safe_json(observation.related_sources_json, []),
        "confidence": observation.confidence,
        "confidence_basis": observation.confidence_basis,
        "uncertainty": observation.uncertainty,
        "evidence_class": observation.evidence_class,
        "extraction_method": observation.extraction_method,
        "adapter_id": observation.adapter_id,
        "adapter_version": observation.adapter_version,
        "model_id": observation.model_id,
        "model_version": observation.model_version,
        "validation_status": observation.validation_status,
        "warnings": _safe_json(observation.warnings_json, []),
        "created_at": iso(observation.created_at),
    }


def segment_to_dict(segment: ExtractedSegment) -> dict[str, object]:
    return {
        "id": segment.id,
        "ordinal": segment.ordinal,
        "location_type": segment.location_type,
        "page_number": segment.page_number,
        "slide_number": segment.slide_number,
        "sheet_name": segment.sheet_name,
        "row_number": segment.row_number,
        "cell_reference": segment.cell_reference,
        "section_path": segment.section_path,
        "timestamp_start_ms": segment.timestamp_start_ms,
        "timestamp_end_ms": segment.timestamp_end_ms,
        "text": segment.text,
        "meta": _safe_json(segment.meta_json, {}),
    }


def content_to_dict(content: ExtractedContent, *, include_text: bool = True) -> dict[str, object]:
    return {
        "id": content.id,
        "source_id": content.source_id,
        "content_type": content.content_type,
        "text": content.text_content if include_text else None,
        "char_count": content.char_count,
        "word_count": content.word_count,
        "content_hash": content.content_hash,
        "extraction_method": content.extraction_method,
        "extraction_version": content.extraction_version,
        "structural": _safe_json(content.structural_json, {}),
        "warnings": _safe_json(content.warnings_json, []),
        "created_at": iso(content.created_at),
        "segments": [segment_to_dict(segment) for segment in content.segments] if include_text else [],
    }


def conversation_to_dict(conversation: Conversation) -> dict[str, object]:
    return {
        "id": conversation.id,
        "title": conversation.title,
        "status": conversation.status,
        "message_count": len(conversation.messages),
        "created_at": iso(conversation.created_at),
        "updated_at": iso(conversation.updated_at),
    }


def message_to_dict(message: Message) -> dict[str, object]:
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "seq": message.seq,
        "role": message.role,
        "content": message.content,
        "provider": message.provider,
        "is_mock": message.is_mock,
        "created_at": iso(message.created_at),
    }
