"""Phase 11 human review, approval, version and export API.

All workflow rules are enforced in the service and policy layer. These routes only
validate request shape and translate service errors to RFC 9457 responses.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...db.models import EventRecord, Task
from ...errors import DynamismError, ErrorCode
from ...services.review import service
from ...services.security.policy import Action, PolicyEnforcer

router = APIRouter(tags=["review"])

ACTIVITY_TYPES = (
    "review.%",
    "approval.%",
    "export.%",
    "security.%",
    "transformation.%",
)


class EditRequest(BaseModel):
    content: dict[str, Any]
    change_summary: str = Field(default="", max_length=500)


class CommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    section_id: str = Field(default="", max_length=120)


class ApproveRequest(BaseModel):
    note: str = Field(default="", max_length=1000)
    acknowledge_security_alerts: bool = False


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class RegenerateRequest(BaseModel):
    mode: str = Field(default="full", max_length=20)
    section_id: str = Field(default="", max_length=120)
    comment: str = Field(default="", max_length=2000)


class ExportCreate(BaseModel):
    version_ids: list[str] = Field(min_length=1, max_length=20)
    formats: list[str] | None = Field(default=None, max_length=16)
    acknowledge_security_alerts: bool = False


class ClaimFalseFlagRequest(BaseModel):
    claim_key: str = Field(min_length=1, max_length=128)
    original_status: str = Field(min_length=1, max_length=30)
    resolution: str = Field(pattern=r"^(false_flag|confirmed_issue)$")
    note: str = Field(min_length=3, max_length=2000)


# --------------------------------------------------------------------------- review reads
@router.get("/reviews/queue")
def review_queue(
    project_id: str | None = Query(default=None, max_length=40),
    status: str | None = Query(default=None, max_length=30),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.review_queue(
        session, enforcer, project_id=project_id, status=status, search=search, limit=limit
    )


@router.get("/reviews/compare")
def compare_versions(
    left: str = Query(min_length=3, max_length=40),
    right: str = Query(min_length=3, max_length=40),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.compare_versions(session, left, right, enforcer)


@router.get("/reviews/activity")
def review_activity(
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    statement = (
        select(EventRecord)
        .where(or_(*[EventRecord.type.like(pattern) for pattern in ACTIVITY_TYPES]))
        .order_by(EventRecord.seq.desc())
        .limit(limit * 3)
    )
    scope = enforcer.principal.project_scope
    if scope is not None:
        scoped_tasks = select(Task.id).where(Task.project_id.in_(sorted(scope)))
        statement = statement.where(EventRecord.task_id.in_(scoped_tasks))
    rows = list(session.execute(statement).scalars())
    items: list[dict[str, object]] = []
    for row in rows:
        try:
            import json

            payload = json.loads(row.payload_json or "{}")
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        if scope is not None:
            project = payload.get("project_id")
            if project is not None and project not in scope:
                continue
        items.append(
            {
                "event_id": row.event_id,
                "type": row.type,
                "task_id": row.task_id,
                "payload": payload,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )
        if len(items) >= limit:
            break
    return {"items": items, "count": len(items), "note": "Activity entries are real stored events."}


@router.get("/reviews/{version_id}")
def read_review(
    version_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.review_workspace(session, version_id, enforcer)


@router.get("/reviews/{version_id}/export-formats")
def version_export_formats(
    version_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.export_formats_for_version(session, version_id, enforcer)


# --------------------------------------------------------------------------- review actions
@router.post("/reviews/{version_id}/revalidate")
def revalidate_version(
    version_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.revalidate_version(session, version_id, enforcer)


@router.post("/reviews/{version_id}/edit")
def edit_version(
    version_id: str,
    body: EditRequest,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.edit_version(
        session, version_id, content=body.content, change_summary=body.change_summary, enforcer=enforcer
    )


@router.post("/reviews/{version_id}/comments", status_code=201)
def add_comment(
    version_id: str,
    body: CommentRequest,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.add_comment(
        session, version_id, body=body.body, section_id=body.section_id, enforcer=enforcer
    )


@router.post("/reviews/comments/{comment_id}/resolve")
def resolve_comment(
    comment_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.resolve_comment(session, comment_id, enforcer)


@router.post("/reviews/{version_id}/claims/false-flag")
def mark_claim_false_flag(
    version_id: str,
    body: ClaimFalseFlagRequest,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.mark_claim_false_flag(
        session,
        version_id,
        claim_key=body.claim_key,
        original_status=body.original_status,
        resolution=body.resolution,
        note=body.note,
        enforcer=enforcer,
    )


@router.post("/reviews/{version_id}/approve")
def approve_version(
    version_id: str,
    body: ApproveRequest | None = None,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.approve_version(
        session,
        version_id,
        note=(body.note if body else ""),
        acknowledge_security_alerts=bool(body.acknowledge_security_alerts) if body else False,
        enforcer=enforcer,
    )


@router.post("/reviews/{version_id}/reject")
def reject_version(
    version_id: str,
    body: RejectRequest,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.reject_version(session, version_id, reason=body.reason, enforcer=enforcer)


@router.post("/reviews/{version_id}/regenerate")
def regenerate_version(
    version_id: str,
    body: RegenerateRequest,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.request_regeneration(
        session,
        version_id,
        mode=body.mode,
        section_id=body.section_id,
        comment=body.comment,
        enforcer=enforcer,
    )


# --------------------------------------------------------------------------- exports
@router.post("/exports", status_code=201)
def create_export(
    body: ExportCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.create_export(
        session,
        version_ids=body.version_ids,
        formats=body.formats,
        acknowledge_security_alerts=body.acknowledge_security_alerts,
        enforcer=enforcer,
    )


@router.get("/exports")
def list_exports(
    project_id: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.list_exports(session, enforcer, project_id=project_id, limit=limit)


@router.get("/exports/{export_id}")
def read_export(
    export_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return service.get_export(session, export_id, enforcer)


def _attachment_headers(filename: str, content_type: str, size: int) -> dict[str, str]:
    safe = filename.replace('"', "").replace("\r", "").replace("\n", "")
    return {
        "Content-Disposition": f'attachment; filename="{safe}"',
        "Content-Length": str(size),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    }


@router.get("/exports/{export_id}/files/{artifact_id}")
def download_export_file(
    export_id: str,
    artifact_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> Response:
    result = service.download_export_file(session, export_id, artifact_id, enforcer)
    headers = _attachment_headers(result["filename"], result["mime_type"], result["size_bytes"])
    headers["X-Content-SHA256"] = result["sha256"]
    return Response(content=result["data"], media_type=result["mime_type"], headers=headers)


@router.get("/exports/{export_id}/download")
def download_export_zip(
    export_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> Response:
    result = service.download_export_zip(session, export_id, enforcer)
    headers = _attachment_headers(result["filename"], result["mime_type"], len(result["data"]))
    return Response(content=result["data"], media_type=result["mime_type"], headers=headers)


# Keep FastAPI's unused import signal local to this module's error helpers.
_ = (DynamismError, ErrorCode)
