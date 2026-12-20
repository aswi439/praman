"""Phase 05 Canonical Evidence State endpoints.

Every route enforces policy on the owning project. Reads return the classification of
each record; the local principal holds the highest clearance, so nothing is filtered
out silently for the local owner.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...db.models import CesContradiction, CesEntity, Claim, ClaimEvidence
from ...errors import DynamismError, ErrorCode
from ...services.ces import service as ces
from ...services.security.policy import Action, PolicyEnforcer
from ...services.tasks.service import get_task
from .ces_serializers import (
    attribute_to_dict,
    ces_event_to_dict,
    claim_to_dict,
    contradiction_to_dict,
    entity_to_dict,
    evidence_to_dict,
    link_to_dict,
    quantity_to_dict,
    relationship_to_dict,
    revision_to_dict,
    temporal_to_dict,
)

router = APIRouter(tags=["evidence"])


class ClaimCreateIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    claim_kind: str = Field(default="FACT", max_length=20)
    evidence_id: str | None = Field(default=None, max_length=40)
    uncertainty: str | None = Field(default=None, max_length=2000)
    time_period: str | None = Field(default=None, max_length=120)


class ClaimUpdateIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    reason: str = Field(min_length=3, max_length=2000)
    claim_kind: str | None = Field(default=None, max_length=20)


class LinkIn(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=40)
    role: Literal["PRIMARY", "CORROBORATING", "CONTEXT", "CONTRADICTING"] = "PRIMARY"
    relationship_type: Literal["direct", "inferred"] = "direct"
    rationale: str = Field(min_length=3, max_length=2000)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class VerifyIn(BaseModel):
    status: Literal[
        "supported",
        "partially_supported",
        "contradicted",
        "insufficient_evidence",
        "rejected",
        "awaiting_review",
        "false_flag",
    ]
    reason: str = Field(min_length=3, max_length=2000)


class CorrectionIn(BaseModel):
    corrected_text: str = Field(min_length=1, max_length=20000)
    reason: str = Field(min_length=3, max_length=2000)
    relink: bool = False


class ResolveIn(BaseModel):
    status: Literal["confirmed", "resolved", "unresolved", "insufficient_evidence"]
    resolution: Literal[
        "unresolved",
        "preferred_left",
        "preferred_right",
        "both_valid_scope_differs",
        "insufficient_evidence",
    ]
    rationale: str = Field(min_length=3, max_length=4000)


class RelationshipIn(BaseModel):
    subject_type: Literal["entity", "claim", "evidence"]
    subject_id: str = Field(min_length=1, max_length=40)
    predicate: str = Field(min_length=1, max_length=80)
    object_type: Literal["entity", "claim", "evidence"]
    object_id: str = Field(min_length=1, max_length=40)
    evidence_id: str | None = Field(default=None, max_length=40)
    relationship_type: Literal["direct", "inferred"] = "direct"
    rationale: str = Field(min_length=3, max_length=2000)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class EventIn(BaseModel):
    description: str = Field(min_length=1, max_length=4000)
    event_type: str = Field(default="other", max_length=60)
    start_at: datetime | None = None
    end_at: datetime | None = None
    timezone: str | None = Field(default=None, max_length=60)
    certainty: Literal["stated", "inferred", "uncertain"] = "uncertain"
    evidence_id: str | None = Field(default=None, max_length=40)
    entity_ids: list[str] = Field(default_factory=list, max_length=50)


@router.post("/tasks/{task_id}/ces/build", status_code=status.HTTP_202_ACCEPTED)
def build(
    task_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=task.project_id)
    return ces.build_task_ces(session, task)


@router.get("/tasks/{task_id}/ces")
def summary(
    task_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    return ces.task_summary(session, task)


@router.get("/tasks/{task_id}/claims")
def list_claims(
    task_id: str,
    status_filter: str | None = Query(default=None, alias="status", max_length=30),
    origin: str | None = Query(default=None, max_length=20),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=40),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    rows, next_cursor = ces.claims_for_task(
        session, task.id, status=status_filter, origin=origin, limit=limit, cursor=cursor
    )
    visible = [row for row in rows if enforcer.allows_classification(row.classification)]
    if len(visible) != len(rows):
        next_cursor = None
    return {"items": [claim_to_dict(row) for row in visible], "next_cursor": next_cursor}


@router.post("/tasks/{task_id}/claims", status_code=status.HTTP_201_CREATED)
def create_claim(
    task_id: str,
    body: ClaimCreateIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=task.project_id)
    claim = ces.create_user_claim(
        session,
        task,
        text=body.text,
        claim_kind=body.claim_kind,
        evidence_id=body.evidence_id,
        uncertainty=body.uncertainty,
        time_period=body.time_period,
    )
    return claim_to_dict(claim)


@router.get("/claims/{claim_id}")
def read_claim(
    claim_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    claim = ces.get_claim(session, claim_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=claim.project_id)
    enforcer.enforce_clearance(claim.classification, project_id=claim.project_id)
    detail = ces.claim_detail(session, claim)
    return {
        "claim": claim_to_dict(claim),
        "links": [
            {
                **link_to_dict(link),
                "evidence": evidence_to_dict(detail["evidence"][link.evidence_id])
                if link.evidence_id in detail["evidence"]
                else None,
            }
            for link in detail["links"]
        ],
        "quantities": [quantity_to_dict(row) for row in detail["quantities"]],
        "temporals": [temporal_to_dict(row) for row in detail["temporals"]],
        "contradiction_ids": detail["contradiction_ids"],
        "history": [revision_to_dict(row) for row in detail["history"]],
        "supersedes": claim_to_dict(detail["supersedes"]) if detail["supersedes"] else None,
        "superseded_by": detail["superseded_by"],
    }


@router.patch("/claims/{claim_id}")
def update_claim(
    claim_id: str,
    body: ClaimUpdateIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    claim = ces.get_claim(session, claim_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=claim.project_id)
    successor = ces.update_claim(
        session, claim, text=body.text, reason=body.reason, claim_kind=body.claim_kind
    )
    return {"superseded_claim_id": claim.id, "claim": claim_to_dict(successor)}


@router.post("/claims/{claim_id}/links", status_code=status.HTTP_201_CREATED)
def link(
    claim_id: str,
    body: LinkIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    claim = ces.get_claim(session, claim_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=claim.project_id)
    evidence = ces.get_evidence(session, body.evidence_id)
    row = ces.link_evidence(
        session,
        claim=claim,
        evidence=evidence,
        role=body.role,
        relationship_type=body.relationship_type,
        rationale=body.rationale,
        actor="prf_local",
        confidence=body.confidence,
    )
    return {"link": link_to_dict(row), "claim": claim_to_dict(claim)}


@router.delete("/claims/{claim_id}/links/{link_id}")
def unlink(
    claim_id: str,
    link_id: str,
    reason: str = Query(min_length=3, max_length=2000),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    claim = ces.get_claim(session, claim_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=claim.project_id)
    row = session.get(ClaimEvidence, link_id)
    if row is None or row.claim_id != claim.id:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Link not found", "This evidence link does not exist.")
    ces.unlink_evidence(session, row, reason=reason)
    return {"link": link_to_dict(row), "claim": claim_to_dict(claim)}


@router.post("/claims/{claim_id}/verify")
def verify(
    claim_id: str,
    body: VerifyIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    claim = ces.get_claim(session, claim_id)
    enforcer.enforce(Action.CLAIM_REVIEW, project_id=claim.project_id)
    updated = ces.set_verification(
        session,
        claim,
        status=body.status,
        reason=body.reason,
        actor=enforcer.principal.id,
        actor_role=enforcer.principal.role,
    )
    return {"claim": claim_to_dict(updated), "history": [
        revision_to_dict(row) for row in ces.history_for(session, "claim", claim.id)
    ]}


@router.get("/claims/{claim_id}/history")
def claim_history(
    claim_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    claim = ces.get_claim(session, claim_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=claim.project_id)
    enforcer.enforce_clearance(claim.classification, project_id=claim.project_id)
    return {"items": [revision_to_dict(row) for row in ces.history_for(session, "claim", claim.id)]}


@router.get("/tasks/{task_id}/evidence")
def list_evidence(
    task_id: str,
    modality: str | None = Query(default=None, max_length=20),
    source_id: str | None = Query(default=None, max_length=40),
    lifecycle_status: str | None = Query(default="active", max_length=20),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=40),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    rows, next_cursor = ces.evidence_for_task(
        session,
        task.id,
        modality=modality,
        source_id=source_id,
        lifecycle_status=lifecycle_status or None,
        limit=limit,
        cursor=cursor,
    )
    visible = [row for row in rows if enforcer.allows_classification(row.classification)]
    if len(visible) != len(rows):
        # A filtered page cannot promise a complete cursor window.
        next_cursor = None
    return {"items": [evidence_to_dict(row) for row in visible], "next_cursor": next_cursor}


@router.get("/evidence/{evidence_id}")
def read_evidence(
    evidence_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    evidence = ces.get_evidence(session, evidence_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=evidence.project_id)
    enforcer.enforce_clearance(evidence.classification, project_id=evidence.project_id)
    claims = ces.claims_for_evidence(session, evidence.id)
    return {
        "evidence": evidence_to_dict(evidence),
        "claims": [claim_to_dict(claim) for claim in claims],
        "history": [revision_to_dict(row) for row in ces.history_for(session, "evidence", evidence.id)],
    }


@router.get("/evidence/{evidence_id}/source-context")
def read_source_context(
    evidence_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    evidence = ces.get_evidence(session, evidence_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=evidence.project_id)
    enforcer.enforce_clearance(evidence.classification, project_id=evidence.project_id)
    return ces.source_context(session, evidence)


@router.post("/evidence/{evidence_id}/correction", status_code=status.HTTP_201_CREATED)
def correct(
    evidence_id: str,
    body: CorrectionIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    evidence = ces.get_evidence(session, evidence_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=evidence.project_id)
    corrected = ces.correct_evidence(
        session, evidence, corrected_text=body.corrected_text, reason=body.reason, relink=body.relink
    )
    session.refresh(evidence)
    return {
        "corrected": evidence_to_dict(corrected),
        "original": evidence_to_dict(evidence),
        "history": [
            revision_to_dict(row)
            for row in ces.history_for(session, "evidence", corrected.id)
        ],
    }


@router.get("/tasks/{task_id}/contradictions")
def list_contradictions(
    task_id: str,
    status_filter: str | None = Query(default=None, alias="status", max_length=30),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    rows = ces.contradictions_for_task(session, task.id, status=status_filter, limit=limit)
    claim_ids = {row.left_claim_id for row in rows} | {row.right_claim_id for row in rows}
    claims = {
        claim.id: claim
        for claim in session.query(Claim).filter(Claim.id.in_(claim_ids)).all()
    } if claim_ids else {}
    return {
        "items": [
            {
                **contradiction_to_dict(row),
                "left_claim": claim_to_dict(claims[row.left_claim_id]) if row.left_claim_id in claims else None,
                "right_claim": claim_to_dict(claims[row.right_claim_id]) if row.right_claim_id in claims else None,
            }
            for row in rows
        ]
    }


@router.post("/contradictions/{contradiction_id}/resolve")
def resolve(
    contradiction_id: str,
    body: ResolveIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    contradiction: CesContradiction = ces.get_contradiction(session, contradiction_id)
    enforcer.enforce(Action.CLAIM_REVIEW, project_id=contradiction.project_id)
    updated = ces.resolve_contradiction(
        session,
        contradiction,
        status=body.status,
        resolution=body.resolution,
        rationale=body.rationale,
    )
    return {"contradiction": contradiction_to_dict(updated)}


@router.get("/tasks/{task_id}/entities")
def list_entities(
    task_id: str,
    limit: int = Query(default=200, ge=1, le=500),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    rows = ces.entities_for_task(session, task.id, limit=limit)
    return {"items": [entity_to_dict(row) for row in rows]}


@router.get("/entities/{entity_id}")
def read_entity(
    entity_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    entity = session.get(CesEntity, entity_id)
    if entity is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Entity not found", "This entity does not exist.")
    enforcer.enforce(Action.EVIDENCE_READ, project_id=entity.project_id)
    relationships = [
        row
        for row in ces.relationships_for_task(session, entity.task_id)
        if (row.subject_type == "entity" and row.subject_id == entity.id)
        or (row.object_type == "entity" and row.object_id == entity.id)
    ]
    attributes = ces.attributes_for_entity(session, entity.id)
    return {
        "entity": entity_to_dict(entity, attribute_count=len(attributes)),
        "attributes": [attribute_to_dict(row) for row in attributes],
        "relationships": [relationship_to_dict(row) for row in relationships],
    }


@router.get("/tasks/{task_id}/relationships")
def list_relationships(
    task_id: str,
    limit: int = Query(default=200, ge=1, le=500),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    rows = ces.relationships_for_task(session, task.id, limit=limit)
    return {"items": [relationship_to_dict(row) for row in rows]}


@router.post("/tasks/{task_id}/relationships", status_code=status.HTTP_201_CREATED)
def create_relationship(
    task_id: str,
    body: RelationshipIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=task.project_id)
    row = ces.create_relationship(
        session,
        task,
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        predicate=body.predicate,
        object_type=body.object_type,
        object_id=body.object_id,
        evidence_id=body.evidence_id,
        relationship_type=body.relationship_type,
        rationale=body.rationale,
        confidence=body.confidence,
    )
    return {"relationship": relationship_to_dict(row)}


@router.get("/tasks/{task_id}/timeline")
def list_timeline(
    task_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=task.project_id)
    rows = ces.events_for_task(session, task.id, limit=limit)
    return {"items": [ces_event_to_dict(row) for row in rows]}


@router.post("/tasks/{task_id}/timeline", status_code=status.HTTP_201_CREATED)
def create_timeline_event(
    task_id: str,
    body: EventIn,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    task = get_task(session, task_id)
    enforcer.enforce(Action.EVIDENCE_WRITE, project_id=task.project_id)
    event = ces.create_event(
        session,
        task,
        description=body.description,
        event_type=body.event_type,
        start_at=body.start_at,
        end_at=body.end_at,
        timezone=body.timezone,
        certainty=body.certainty,
        evidence_id=body.evidence_id,
        entity_ids=body.entity_ids,
    )
    return {"event": ces_event_to_dict(event)}


@router.get("/evidence/{evidence_id}/history")
def evidence_history(
    evidence_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    evidence = ces.get_evidence(session, evidence_id)
    enforcer.enforce(Action.EVIDENCE_READ, project_id=evidence.project_id)
    return {"items": [revision_to_dict(row) for row in ces.history_for(session, "evidence", evidence.id)]}

