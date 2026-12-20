"""Phase 10 security API: detection, classification, disclosure, findings and gates.

Every route enforces a backend policy action and project scope. No route accepts a
caller-supplied gate outcome.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...db.deliverable_models import TransformationOutput
from ...db.models import DeliverableVersion, EventRecord
from ...db.security_models import (
    ClassificationAssignment,
    DisclosureDecisionRecord,
    SecurityFinding,
    SecurityGateResult,
)
from ...services.deliverables import service as deliverable_service
from ...services.security import service as security_service
from ...services.security.classification import POLICY_VERSION, RANK
from ...services.security.detection import CLASSIFICATION_BY_CATEGORY
from ...services.security.disclosure import (
    ACTION_SEVERITY,
    AUDIENCE_CEILING,
    DELIVERABLE_AUDIENCE_MAP,
)
from ...services.security.policy import Action, PolicyEnforcer

router = APIRouter(tags=["security"])


class ScanRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    current_classification: str = Field(default="INTERNAL", max_length=40)


class ClassifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    current_classification: str = Field(default="INTERNAL", max_length=40)
    source: str = Field(default="detection", max_length=30)


class DisclosureRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    audience: str = Field(default="PUBLIC", max_length=40)
    classification: str = Field(default="INTERNAL", max_length=40)


def _loads(raw: str | None, fallback):
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return fallback


@router.get("/security/meta")
def security_meta(enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    return {
        "policy_version": POLICY_VERSION,
        "classifications": [{"id": key, "rank": rank} for key, rank in RANK.items()],
        "detectors": [
            {"category": key, "classification": value}
            for key, value in sorted(CLASSIFICATION_BY_CATEGORY.items())
        ],
        "audiences": [
            {"id": key, "ceiling_rank": value}
            for key, value in AUDIENCE_CEILING.items()
        ],
        "deliverable_audience_map": DELIVERABLE_AUDIENCE_MAP,
        "disclosure_actions": [{"id": key, "severity": value} for key, value in ACTION_SEVERITY.items()],
        "gate_outcomes": ["PASS", "FAIL", "NEEDS_REVIEW", "INCOMPLETE", "BLOCKED"],
        "note": "The backend decides classification, disclosure and release. An AI suggestion can never lower a classification or pass a failed gate.",
    }


@router.post("/security/scan")
def scan_text(body: ScanRequest, enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    return security_service.classify_text_request(
        body.text,
        current=body.current_classification,
        source="detection",
    )


@router.post("/security/classify")
def classify(body: ClassifyRequest, enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    return security_service.classify_text_request(
        body.text,
        current=body.current_classification,
        source=body.source,
    )


@router.post("/security/disclosure/preview")
def disclosure_preview(body: DisclosureRequest, enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    return security_service.disclosure_preview(
        body.text,
        audience=body.audience,
        classification=body.classification,
    )


@router.get("/security/findings")
def list_findings(
    project_id: str | None = Query(default=None, max_length=40),
    resource_type: str | None = Query(default=None, max_length=40),
    resource_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    statement = select(SecurityFinding).order_by(SecurityFinding.created_at.desc(), SecurityFinding.id.desc())
    scope = enforcer.principal.project_scope
    if scope is not None:
        statement = statement.where(SecurityFinding.project_id.in_(sorted(scope)))
    if project_id:
        enforcer.enforce(Action.SECURITY_READ, project_id=project_id)
        statement = statement.where(SecurityFinding.project_id == project_id)
    if resource_type:
        statement = statement.where(SecurityFinding.resource_type == resource_type)
    if resource_id:
        statement = statement.where(SecurityFinding.resource_id == resource_id)
    if category:
        statement = statement.where(SecurityFinding.category == category)
    rows = list(session.execute(statement.limit(limit)).scalars())
    return {
        "items": [
            {
                "id": row.id,
                "project_id": row.project_id,
                "task_id": row.task_id,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "category": row.category,
                "severity": row.severity,
                "location": row.location,
                "method": row.method,
                "confidence": row.confidence,
                "classification": row.classification,
                "action": row.action,
                "status": row.status,
                "masked_value": row.masked_value,
                "policy_version": row.policy_version,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "count": len(rows),
        "note": "Findings never contain a raw secret or personal value.",
    }


@router.get("/security/gates")
def list_gates(
    project_id: str | None = Query(default=None, max_length=40),
    resource_id: str | None = Query(default=None, max_length=40),
    outcome: str | None = Query(default=None, max_length=20),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    statement = select(SecurityGateResult).order_by(
        SecurityGateResult.created_at.desc(), SecurityGateResult.id.desc()
    )
    scope = enforcer.principal.project_scope
    if scope is not None:
        statement = statement.where(SecurityGateResult.project_id.in_(sorted(scope)))
    if project_id:
        enforcer.enforce(Action.SECURITY_READ, project_id=project_id)
        statement = statement.where(SecurityGateResult.project_id == project_id)
    if resource_id:
        statement = statement.where(SecurityGateResult.resource_id == resource_id)
    if outcome:
        statement = statement.where(SecurityGateResult.outcome == outcome.upper())
    rows = list(session.execute(statement.limit(limit)).scalars())
    return {"items": [_gate_dict(row) for row in rows], "count": len(rows)}


def _gate_dict(row: SecurityGateResult) -> dict[str, object]:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "task_id": row.task_id,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "transformation_id": row.transformation_id,
        "audience": row.audience,
        "classification": row.classification,
        "outcome": row.outcome,
        "release_blocked": bool(row.release_blocked),
        "checks": _loads(row.checks_json, []),
        "blocking_reasons": _loads(row.blocking_reasons_json, []),
        "review_reasons": _loads(row.review_reasons_json, []),
        "finding_ids": _loads(row.finding_ids_json, []),
        "inspection": _loads(row.inspection_json, {}),
        "verification": _loads(row.verification_json, {}),
        "policy_version": row.policy_version,
        "actor": row.actor,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/security/artifacts/{artifact_id}")
def artifact_security(
    artifact_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_READ)
    artifact = deliverable_service.get_artifact(session, artifact_id, enforcer)
    enforcer.enforce(Action.SECURITY_READ, project_id=artifact.project_id)
    classification = security_service.artifact_security_summary(artifact).get("classification")
    if classification is not None:
        enforcer.enforce_clearance(str(classification), project_id=artifact.project_id)
    gate = security_service.gate_for_artifact(session, artifact.id)
    findings = list(
        session.execute(
            select(SecurityFinding)
            .where(SecurityFinding.resource_type == "artifact", SecurityFinding.resource_id == artifact.id)
            .order_by(SecurityFinding.created_at.desc())
            .limit(200)
        ).scalars()
    )
    return {
        "artifact_id": artifact.id,
        "security_status": artifact.security_status,
        "release_blocked": bool(gate.release_blocked) if gate else True,
        "gate": _gate_dict(gate) if gate else None,
        "findings": [
            {
                "id": row.id,
                "category": row.category,
                "severity": row.severity,
                "location": row.location,
                "classification": row.classification,
                "action": row.action,
                "masked_value": row.masked_value,
                "status": row.status,
            }
            for row in findings
        ],
        "latest_gate": _loads(artifact.security_json, {}),
    }


@router.post("/security/artifacts/{artifact_id}/revalidate")
def revalidate_artifact(
    artifact_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.SECURITY_WRITE)
    artifact = deliverable_service.get_artifact(session, artifact_id, enforcer)
    enforcer.enforce(Action.SECURITY_WRITE, project_id=artifact.project_id)
    output = session.get(TransformationOutput, artifact.output_id)
    content = {}
    if output is not None and output.content_version_id:
        version = session.get(DeliverableVersion, output.content_version_id)
        if version is not None:
            loaded = _loads(version.content_json, {})
            content = loaded if isinstance(loaded, dict) else {}
    data = deliverable_service.read_artifact_bytes(
        session, artifact, enforcer, enforce_security=False
    )
    request = None
    if artifact.request_id:
        from ...db.deliverable_models import TransformationRequest

        request = session.get(TransformationRequest, artifact.request_id)
    config = _loads(request.config_json, {}) if request is not None else {}
    summary = security_service.evaluate_artifact(
        session,
        artifact=artifact,
        data=data,
        content=content,
        audience_config=str(config.get("audience") or ""),
        actor=enforcer.principal.id,
    )
    return {
        "artifact_id": artifact.id,
        "security": summary,
        "note": "The gate re-evaluated the whole stored file. The result is persisted.",
    }


@router.get("/security/decisions")
def list_decisions(
    project_id: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.AUDIT_READ)
    scope = enforcer.principal.project_scope
    if project_id:
        enforcer.enforce(Action.AUDIT_READ, project_id=project_id)
    classification_statement = select(ClassificationAssignment).order_by(
        ClassificationAssignment.created_at.desc()
    )
    disclosure_statement = select(DisclosureDecisionRecord).order_by(
        DisclosureDecisionRecord.created_at.desc()
    )
    if scope is not None:
        classification_statement = classification_statement.where(
            ClassificationAssignment.project_id.in_(sorted(scope))
        )
        disclosure_statement = disclosure_statement.where(
            DisclosureDecisionRecord.project_id.in_(sorted(scope))
        )
    if project_id:
        classification_statement = classification_statement.where(
            ClassificationAssignment.project_id == project_id
        )
        disclosure_statement = disclosure_statement.where(
            DisclosureDecisionRecord.project_id == project_id
        )
    classifications = list(session.execute(classification_statement.limit(limit)).scalars())
    disclosures = list(session.execute(disclosure_statement.limit(limit)).scalars())
    return {
        "classifications": [
            {
                "id": row.id,
                "project_id": row.project_id,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "classification": row.classification,
                "previous_classification": row.previous_classification,
                "source": row.source,
                "reason": row.reason,
                "policy_version": row.policy_version,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in classifications
        ],
        "disclosures": [
            {
                "id": row.id,
                "project_id": row.project_id,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "audience": row.audience,
                "classification": row.classification,
                "action": row.action,
                "reason": row.reason,
                "categories": _loads(row.categories_json, []),
                "policy_version": row.policy_version,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in disclosures
        ],
    }


@router.get("/security/principals")
def security_principals(enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    """List the configured principals without any credential material."""
    enforcer.enforce(Action.SECURITY_READ)
    from ...context import get_settings
    from ...services.security import policy as policy_module

    raw = get_settings().security_principals_json
    try:
        entries = policy_module.load_principals(raw)
    except policy_module.PrincipalConfigError as exc:
        return {
            "mode": "registry",
            "principals": [],
            "valid": False,
            "error": str(exc),
            "note": "The principal registry is invalid; the backend fails closed and denies requests.",
        }
    principals: list[dict[str, object]] = []
    if entries:
        for entry in entries:
            principal = policy_module.principal_from_config(entry)
            principals.append(
                {
                    "id": principal.id,
                    "display_name": principal.display_name,
                    "role": principal.role,
                    "tenant_id": principal.tenant_id,
                    "clearance": principal.clearance,
                    "project_scope": sorted(principal.project_scope) if principal.project_scope is not None else None,
                    "all_projects": principal.project_scope is None,
                    "actions": sorted(action.value for action in principal.allowed_actions),
                    "token_configured": bool(str(entry.get("token_sha256") or "").strip()),
                }
            )
        mode = "registry"
    else:
        principal = policy_module.local_principal()
        principals.append(
            {
                "id": principal.id,
                "display_name": principal.display_name,
                "role": principal.role,
                "tenant_id": principal.tenant_id,
                "clearance": principal.clearance,
                "project_scope": None,
                "all_projects": True,
                "actions": sorted(action.value for action in principal.allowed_actions),
                "token_configured": False,
            }
        )
        mode = "local"
    return {
        "mode": mode,
        "valid": True,
        "principals": principals,
        "count": len(principals),
        "note": (
            "Local install: one local principal has all actions and no token. Set "
            "DYNAMISM_SECURITY_PRINCIPALS_JSON to enforce role and project scope with bearer tokens. "
            "Token digests and raw tokens are never returned."
        ),
    }


@router.get("/security/events")
def security_events(
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.AUDIT_READ)
    from sqlalchemy import or_

    statement = select(EventRecord).where(
        or_(
            EventRecord.type.like("security.%"),
            EventRecord.type.like("auth.%"),
            EventRecord.type.like("review.claim_false_flag"),
            EventRecord.type.like("approval.%"),
            EventRecord.type.like("export.%"),
            EventRecord.type.like("style_guide.%"),
            EventRecord.type.like("supervisor.%"),
        )
    )
    scope = enforcer.principal.project_scope
    if scope is not None:
        from ...db.models import Task

        scoped_tasks = select(Task.id).where(Task.project_id.in_(sorted(scope)))
        statement = statement.where(EventRecord.task_id.in_(scoped_tasks))
    rows = list(
        session.execute(statement.order_by(EventRecord.seq.desc()).limit(limit)).scalars()
    )
    items: list[dict[str, object]] = []
    for row in rows:
        payload = _loads(row.payload_json, {})
        if not isinstance(payload, dict):
            payload = {}
        ts = row.created_at.isoformat() if row.created_at else payload.get("timestamp")
        items.append(
            {
                "event_id": row.event_id,
                "type": row.type,
                "action": payload.get("action") or row.type,
                "user": payload.get("user_id") or payload.get("actor_name") or payload.get("actor_id") or payload.get("actor") or "system",
                "role": payload.get("role") or payload.get("actor_role") or "",
                "timestamp": ts,
                "payload": payload,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return {
        "items": items,
        "count": len(items),
        "note": "Security and audit events contain identifiers, roles, actions and timestamps, never source text or secrets.",
    }
