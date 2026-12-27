"""Phase 09 deliverable catalogue, transformation and artefact API.

Every route enforces policy and project scope. The transformation service uses the
Phase 08 orchestrator and Phase 07 agent runtime; this module is only the API surface.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...context import get_deliverable_registry
from ...db.models import Deliverable, DeliverableVersion, EventRecord
from ...errors import DynamismError, ErrorCode
from ...services.deliverables import service
from ...services.deliverables.registry import (
    AUDIENCES,
    DETAIL_LEVELS,
    OBJECTIVES,
    STYLES,
    SUMMARY_LANGUAGES,
    SUPPORTED_LANGUAGES,
    TONES,
)
from ...services.deliverables.renderers import RENDERERS
from ...services.security.policy import Action, PolicyEnforcer

router = APIRouter(tags=["deliverables"])


class TransformationCreate(BaseModel):
    project_id: str = Field(min_length=3, max_length=40)
    task_id: str = Field(min_length=3, max_length=40)
    request_text: str = Field(default="", max_length=4000)
    deliverable_ids: list[str] | None = Field(default=None, max_length=50)
    formats: list[str] | None = Field(default=None, max_length=12)
    deliverable_formats: dict[str, list[str]] | None = None
    audience: str = Field(default="MANAGEMENT", max_length=40)
    tone: str = Field(default="professional", max_length=40)
    language: str = Field(default="en", max_length=20)
    detail_level: str = Field(default="standard", max_length=40)
    objective: str = Field(default="inform", max_length=40)
    style: str = Field(default="neutral", max_length=40)
    audio_style: str = Field(default="summary", max_length=20)
    audio_length: str = Field(default="short", max_length=20)
    audio_voice: str = Field(default="female", max_length=20)
    audio_language: str = Field(default="en", max_length=10)
    video_style: str = Field(default="editorial", max_length=20)
    video_animation: str = Field(default="calm", max_length=20)
    video_length: str = Field(default="short", max_length=20)
    video_format: str = Field(default="explainer", max_length=20)
    video_focus: str = Field(default="auto", max_length=20)
    video_focus_note: str = Field(default="", max_length=400)
    video_voice: str = Field(default="female", max_length=20)
    video_language: str = Field(default="en", max_length=10)
    instructions: str = Field(default="", max_length=4000)
    exclusions: str = Field(default="", max_length=1000)
    style_guide_id: str | None = Field(default=None, max_length=40)
    output_constraints: dict[str, Any] | None = None


def _registry():
    return get_deliverable_registry()


@router.get("/deliverables")
def list_deliverables(
    family: str | None = Query(default=None, max_length=60),
    status: str | None = Query(default=None, max_length=30),
    capability_state: str | None = Query(default=None, max_length=40),
    search: str | None = Query(default=None, max_length=120),
    selectable: bool | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=200),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    registry = _registry()
    items = registry.filter(
        family=family,
        status=status,
        capability_state=capability_state,
        search=search,
        selectable_only=bool(selectable),
    )
    return {
        "items": [item.to_dict() for item in items[:limit]],
        "count": len(items),
        "total": registry.counts()["total"],
        "counts": registry.counts(),
        "families": [{"id": key, "label": label} for key, label in registry_family_labels()],
        "load_errors": registry.load_errors,
        "note": "Capability states are computed from real renderers and the committed test scope. Blocked and draft deliverables cannot be selected.",
    }


def _speech_availability() -> dict[str, str]:
    from ...services.speech import service as speech_service

    try:
        return speech_service.availability()
    except Exception:  # noqa: BLE001 - a probe failure must not break the catalogue page
        return {"en": "availability unknown", "hi": "availability unknown", "ta": "availability unknown"}


def _video_availability() -> dict[str, str]:
    import shutil

    result = {key: "availability unknown" for key in ("en", "hi", "ta")}
    try:
        result.update(_speech_availability())
    except Exception:  # noqa: BLE001 - a probe failure must not break the catalogue page
        pass
    result["ffmpeg"] = (
        "ok"
        if shutil.which("ffmpeg")
        else "FFmpeg is not installed; MP4 video cannot be written."
    )
    return result


def registry_family_labels() -> list[tuple[str, str]]:
    from ...services.deliverables.registry import FAMILIES, FAMILY_LABELS

    return [(key, FAMILY_LABELS[key]) for key in FAMILIES]


@router.get("/deliverables/meta")
def deliverable_meta(
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    from ...services.style_guides import service as sg_service

    enforcer.enforce(Action.DELIVERABLE_READ)
    registry = _registry()
    return {
        "options": {
            "audiences": list(AUDIENCES),
            "tones": list(TONES),
            "languages": [{"code": code, "label": label} for code, label in SUPPORTED_LANGUAGES.items()],
            "summary_languages": [{"code": code, "label": label} for code, label in SUMMARY_LANGUAGES.items()],
            "detail_levels": list(DETAIL_LEVELS),
            "objectives": list(OBJECTIVES),
            "styles": list(STYLES),
            "formats": sorted(RENDERERS.for_format_map().keys()),
            "audio_styles": [
                {"value": "summary", "label": "Summary (short spoken summary)"},
                {"value": "story", "label": "Story (full narration of the source)"},
            ],
            "audio_lengths": [
                {"value": "short", "label": "Short (up to 1 min)"},
                {"value": "middle", "label": "Middle (2 to 3 min)"},
                {"value": "indepth", "label": "In-depth (3 to 4 min)"},
            ],
            "audio_voices": [
                {"value": "female", "label": "Female (calm)"},
                {"value": "male", "label": "Male"},
            ],
            "audio_languages": [
                {"value": "en", "label": "English"},
                {"value": "hi", "label": "Hindi (हिन्दी)"},
                {"value": "ta", "label": "Tamil (தமிழ்)"},
            ],
            "audio_availability": _speech_availability(),
            "video_formats": [
                {"value": "explainer", "label": "Explainer", "description": "A structured, clear overview that connects the key ideas."},
                {"value": "cinematic", "label": "Cinematic", "description": "A rich, slow-paced story with immersive visuals and narration."},
                {"value": "short", "label": "Short", "description": "A short, punchy highlight of the main points."},
                {"value": "auto", "label": "Auto-select", "description": "Picks the best format from your source and length."},
            ],
            "video_styles": [
                {"value": "auto", "label": "Auto-select"},
                {"value": "classic", "label": "Classic"},
                {"value": "whiteboard", "label": "Whiteboard"},
                {"value": "kawaii", "label": "Kawaii"},
                {"value": "anime", "label": "Anime"},
                {"value": "watercolour", "label": "Watercolour"},
                {"value": "retro", "label": "Retro print"},
                {"value": "heritage", "label": "Heritage"},
                {"value": "papercraft", "label": "Paper-craft"},
                {"value": "editorial", "label": "Editorial"},
                {"value": "midnight", "label": "Midnight"},
                {"value": "paper", "label": "Paper"},
            ],
            "video_animations": [
                {"value": "calm", "label": "Calm"},
                {"value": "kinetic", "label": "Kinetic"},
                {"value": "cinematic", "label": "Cinematic"},
                {"value": "playful", "label": "Playful"},
                {"value": "buildup", "label": "Buildup"},
            ],
            "video_lengths": [
                {"value": "short", "label": "Short (up to 1 min)"},
                {"value": "middle", "label": "Middle (2 to 3 min)"},
                {"value": "indepth", "label": "In-depth (3 to 4 min)"},
            ],
            "video_focus_options": [
                {"value": "auto", "label": "Auto"},
                {"value": "business", "label": "Business Impact"},
                {"value": "technical", "label": "Technical Overview"},
                {"value": "future", "label": "Future Outlook"},
                {"value": "custom", "label": "Customised topic"},
            ],
            "video_voices": [
                {"value": "female", "label": "Female (calm)"},
                {"value": "male", "label": "Male"},
            ],
            "video_languages": [
                {"value": "en", "label": "English"},
                {"value": "hi", "label": "Hindi (हिन्दी)"},
                {"value": "ta", "label": "Tamil (தமிழ்)"},
            ],
            "video_availability": _video_availability(),
        },
        "templates": [template.to_dict() for template in registry.templates()],
        "style_guides": sg_service.list_style_guides(session),
        "renderers": RENDERERS.list(),
        "counts": registry.counts(),
    }


def _version_to_dict(version: DeliverableVersion, deliverable: Deliverable) -> dict[str, object]:
    content = service._loads(version.content_json, {})
    if not isinstance(content, dict):
        content = {}
    return {
        "id": version.id,
        "version_id": version.id,
        "version_number": version.version_number,
        "deliverable_record_id": deliverable.id,
        "deliverable_id": deliverable.deliverable_type,
        "title": content.get("title") or deliverable.title,
        "project_id": deliverable.project_id,
        "task_id": deliverable.task_id,
        "definition_id": content.get("definition_id") or deliverable.deliverable_type,
        "deliverable_version": (content.get("metadata") or {}).get("deliverable_version"),
        "content": content,
        "metadata": content.get("metadata") or {},
        "citations": content.get("citations") or [],
        "gaps": content.get("gaps") or [],
        "sha256": version.content_hash,
        "content_hash": version.content_hash,
        "status": version.status,
        "created_by": version.created_by,
        "created_at": service._iso(version.created_at),
        "note": "Stored validated content. Generation is not human approval.",
    }


@router.get("/deliverables/versions/{version_id}")
def read_deliverable_version(
    version_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    version = session.get(DeliverableVersion, version_id)
    if version is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Version not found", "No such deliverable content version.")
    deliverable = session.get(Deliverable, version.deliverable_id)
    if deliverable is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Deliverable not found", "The deliverable record is missing.")
    enforcer.enforce(Action.DELIVERABLE_READ, project_id=deliverable.project_id)
    classification = service.version_classification(session, version.id)
    if classification is not None:
        enforcer.enforce_clearance(classification, project_id=deliverable.project_id)
    return _version_to_dict(version, deliverable)


@router.get("/deliverables/{deliverable_id}/versions")
def list_deliverable_versions(
    deliverable_id: str,
    project_id: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    statement = (
        select(DeliverableVersion, Deliverable)
        .join(Deliverable, Deliverable.id == DeliverableVersion.deliverable_id)
        .where(Deliverable.deliverable_type == deliverable_id)
        .order_by(DeliverableVersion.created_at.desc(), DeliverableVersion.id.desc())
    )
    scope = enforcer.principal.project_scope
    if scope is not None:
        statement = statement.where(Deliverable.project_id.in_(sorted(scope)))
    if project_id:
        enforcer.enforce(Action.DELIVERABLE_READ, project_id=project_id)
        statement = statement.where(Deliverable.project_id == project_id)
    rows = session.execute(statement.limit(max(1, min(limit, 100)))).all()
    visible = [
        (version, deliverable)
        for version, deliverable in rows
        if enforcer.allows_classification(service.version_classification(session, version.id))
    ]
    return {
        "items": [_version_to_dict(version, deliverable) for version, deliverable in visible],
        "count": len(visible),
        "deliverable_id": deliverable_id,
    }


@router.get("/deliverables/{deliverable_id}")
def read_deliverable(
    deliverable_id: str,
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    resolved = _registry().get(deliverable_id)
    if resolved is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Deliverable not found", "No such deliverable in the catalogue.")
    payload = resolved.to_dict()
    payload["content_schema_document"] = _registry().content_schema_document(deliverable_id)
    return payload


@router.get("/renderers")
def list_renderers(enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    items = RENDERERS.list()
    return {
        "items": items,
        "count": len(items),
        "operational": sum(1 for item in items if item["status"] == "OPERATIONAL"),
        "deferred": sum(1 for item in items if item["status"] != "OPERATIONAL"),
        "note": "Only OPERATIONAL renderers can produce artefacts. Deferred formats return BLOCKED definitions.",
    }


@router.post("/transformations", status_code=201)
def create_transformation(
    body: TransformationCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=80),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    request, created = service.create_transformation(
        session,
        project_id=body.project_id,
        task_id=body.task_id,
        request_text=body.request_text,
        deliverable_ids=body.deliverable_ids,
        formats=body.formats,
        deliverable_formats=body.deliverable_formats,
        config_values={
            "audience": body.audience,
            "tone": body.tone,
            "language": body.language,
            "detail_level": body.detail_level,
            "objective": body.objective,
            "style": body.style,
            "audio_style": body.audio_style,
            "audio_length": body.audio_length,
            "audio_voice": body.audio_voice,
            "audio_language": body.audio_language,
            "video_style": body.video_style,
            "video_animation": body.video_animation,
            "video_length": body.video_length,
            "video_format": body.video_format,
            "video_focus": body.video_focus,
            "video_focus_note": body.video_focus_note,
            "video_voice": body.video_voice,
            "video_language": body.video_language,
        },
        instructions=body.instructions,
        exclusions=body.exclusions,
        output_constraints={
            **(body.output_constraints or {}),
            **({"style_guide_id": body.style_guide_id} if body.style_guide_id else {}),
        },
        conversation_id=None,
        idempotency_key=idempotency_key,
        enforcer=enforcer,
    )
    request_id = request.id
    session.expire_all()
    refreshed = session.get(type(request), request_id)
    response.status_code = 201 if created else 200
    return service.request_to_dict(session, refreshed or request)


@router.get("/transformations")
def list_transformations(
    project_id: str | None = Query(default=None, max_length=40),
    task_id: str | None = Query(default=None, max_length=40),
    status: str | None = Query(default=None, max_length=30),
    conversation_id: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=200),
    compact: bool = Query(default=False),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    items = service.list_requests(
        session,
        enforcer,
        project_id=project_id,
        task_id=task_id,
        status=status,
        conversation_id=conversation_id,
        limit=limit,
    )
    return {
        "items": service.requests_to_dicts(session, items, include_outputs=False, compact=compact),
        "count": len(items),
        "note": "Generated artefacts are local outputs. Generation is not human approval or export.",
    }


@router.get("/transformations/{transformation_id}")
def read_transformation(
    transformation_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    request = service.require_request(session, transformation_id, enforcer)
    return service.request_to_dict(session, request)


@router.post("/transformations/{transformation_id}/approve")
def approve_transformation(
    transformation_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    request = service.approve_transformation(session, transformation_id, enforcer)
    session.expire_all()
    refreshed = session.get(type(request), transformation_id)
    return service.request_to_dict(session, refreshed or request)


@router.post("/transformations/{transformation_id}/cancel")
def cancel_transformation(
    transformation_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    request = service.cancel_transformation(session, transformation_id, enforcer)
    session.expire_all()
    refreshed = session.get(type(request), transformation_id)
    return service.request_to_dict(session, refreshed or request)


@router.get("/transformations/{transformation_id}/artifacts")
def transformation_artifacts(
    transformation_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    from ...db.deliverable_models import Artifact
    from ...services.auth import service as auth_service
    from ...services.security.policy import Role

    request = service.require_request(session, transformation_id, enforcer)
    artifacts = service.list_artifacts(session, enforcer, request_id=request.id, limit=limit)
    if enforcer.principal.role in {Role.SUPERVISOR.value, Role.ADMINISTRATOR.value} or enforcer.principal.is_local:
        # Include security-flagged/higher-classification artifacts for the owning transformation
        # as masked metadata entries so Supervisors can see the security lock reason and send to
        # Admin for review, while read_artifact_bytes continues to block download/preview until approved.
        all_rows = list(
            session.execute(
                select(Artifact)
                .where(Artifact.request_id == request.id)
                .order_by(Artifact.created_at.desc(), Artifact.id.desc())
                .limit(limit)
            ).scalars().all()
        )
        seen_ids = {item.id for item in artifacts}
        for candidate in all_rows:
            if candidate.id not in seen_ids:
                artifacts.append(candidate)
                seen_ids.add(candidate.id)
    enriched: list[dict[str, object]] = []
    for item in artifacts:
        entry = service.artifact_to_dict(item)
        entry["supervisor_assessment"] = auth_service.supervisor_security_assessment(session, item)
        enriched.append(entry)
    return {
        "items": enriched,
        "count": len(enriched),
        "note": "Generated files are stored locally. They are not approved or exported.",
    }


@router.get("/transformations/{transformation_id}/events")
def transformation_events(
    transformation_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    request = service.require_request(session, transformation_id, enforcer)
    rows = list(
        session.execute(
            select(EventRecord)
            .where(EventRecord.task_id == request.task_id)
            .where(EventRecord.type.like("transformation.%"))
            .order_by(EventRecord.seq.desc())
            .limit(limit * 4)
        ).scalars()
    )
    items: list[dict[str, object]] = []
    for row in rows:
        payload = service._loads(row.payload_json, {})
        if isinstance(payload, dict) and payload.get("transformation_id") == request.id:
            items.append(
                {
                    "event_id": row.event_id,
                    "type": row.type,
                    "payload": payload,
                    "created_at": service._iso(row.created_at),
                }
            )
        if len(items) >= limit:
            break
    items.reverse()
    return {"items": items, "count": len(items)}


@router.get("/artifacts")
def list_artifacts(
    project_id: str | None = Query(default=None, max_length=40),
    task_id: str | None = Query(default=None, max_length=40),
    transformation_id: str | None = Query(default=None, max_length=40),
    deliverable_id: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    artifacts = service.list_artifacts(
        session,
        enforcer,
        project_id=project_id,
        task_id=task_id,
        request_id=transformation_id,
        deliverable_id=deliverable_id,
        limit=limit,
    )
    return {
        "items": [service.artifact_to_dict(item) for item in artifacts],
        "count": len(artifacts),
        "note": "Generated files are stored locally. They are not approved or exported.",
    }


@router.get("/artifacts/{artifact_id}")
def read_artifact(
    artifact_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    artifact = service.get_artifact(session, artifact_id, enforcer)
    from ...services.auth import service as auth_service
    from ...services.security.policy import Role
    from ...services.security.service import artifact_security_summary

    classification = artifact_security_summary(artifact).get("classification")
    admin_approved = enforcer.principal.role == Role.SUPERVISOR.value and auth_service.is_admin_approved_for_artifact(
        session, artifact
    )
    if classification is not None and not admin_approved:
        enforcer.enforce_clearance(str(classification), project_id=artifact.project_id)
    payload = service.artifact_to_dict(artifact)
    try:
        data = service.read_artifact_bytes(session, artifact, enforcer)
        payload["preview"] = service.artifact_preview(artifact, data)
    except DynamismError as exc:
        payload["preview"] = {
            "artifact_id": artifact.id,
            "format": artifact.format,
            "preview_available": False,
            "preview_text": "",
            "error": exc.detail,
        }
    return payload


@router.get("/artifacts/{artifact_id}/preview")
def preview_artifact(
    artifact_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    artifact = service.get_artifact(session, artifact_id, enforcer)
    try:
        data = service.read_artifact_bytes(session, artifact, enforcer)
        return service.artifact_preview(artifact, data)
    except DynamismError as exc:
        if artifact.format in {"md", "txt", "html", "json", "yaml", "csv", "xml", "svg"}:
            raise
        return {
            "artifact_id": artifact.id,
            "format": artifact.format,
            "preview_available": False,
            "preview_text": "",
            "error": exc.detail if isinstance(exc, DynamismError) else "Preview unavailable.",
        }


@router.get("/artifacts/{artifact_id}/download")
def download_artifact(
    artifact_id: str,
    confirm_security: bool = Query(default=False),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> Response:
    artifact = service.get_artifact(session, artifact_id, enforcer)
    data = service.read_artifact_bytes(session, artifact, enforcer, confirm_security=confirm_security)
    return Response(
        content=data,
        media_type=artifact.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{artifact.filename}"',
            "Content-Length": str(len(data)),
        },
    )
