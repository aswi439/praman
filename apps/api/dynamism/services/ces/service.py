"""Canonical Evidence State: build, link, verify, correct and report.

Every function takes an explicit session and never commits. The caller's transaction
covers the CES change, its revision row, its audit row and its event, so a failure
leaves no half-written evidence graph.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db.models import (
    CesContradiction,
    CesEntity,
    CesEntityAttribute,
    CesEvent,
    CesQuantity,
    CesRelationship,
    CesRevision,
    CesSnapshot,
    CesTemporal,
    Claim,
    ClaimEvidence,
    EvidenceRecord,
    ExtractedContent,
    ExtractedSegment,
    IngestionSource,
    MultimodalObservation,
    Task,
)
from ...errors import DynamismError, ErrorCode
from ...ids import new_id
from ..events.service import EventType, emit
from ..security import audit
from .types import (
    CLAIM_KINDS,
    CLAIM_OBSERVATION_TYPES,
    CLAIM_ORIGINS,
    CLASSIFICATIONS,
    CONTRADICTION_RESOLUTIONS,
    CONTRADICTION_STATUSES,
    ENTITY_TYPE_BY_KIND,
    EVIDENCE_KIND_BY_OBSERVATION,
    EVIDENCE_KINDS,
    EVIDENCE_ROLES,
    FACTUAL_KINDS,
    HUMAN_REVIEW_STATUSES,
    RELATIONSHIP_TYPES,
    SUPPORTING_ROLES,
    CesRuleError,
    can_transition,
    check_classification,
    claim_status_for_origin,
    classification_from_metadata,
    max_classification,
    normalise_text,
    origin_for_evidence_class,
)
from .units import quantities_in_text, temporals_in_text

MAX_BUILD_OBSERVATIONS = 5000
MAX_CONTRADICTIONS_PER_TASK = 200


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)


def _hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _snapshot(obj: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in fields:
        value = getattr(obj, field, None)
        out[field] = value.isoformat() if isinstance(value, datetime) else value
    return out


def record_revision(
    session: Session,
    *,
    project_id: str,
    task_id: str | None,
    record_type: str,
    record_id: str,
    version: int,
    change_type: str,
    actor: str,
    reason: str = "",
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> CesRevision:
    row = CesRevision(
        id=new_id("rev"),
        project_id=project_id,
        task_id=task_id,
        record_type=record_type,
        record_id=record_id,
        version=version,
        change_type=change_type,
        actor=actor,
        reason=reason,
        before_json=_json(before or {}),
        after_json=_json(after or {}),
    )
    session.add(row)
    session.flush()
    return row


def _audit(session: Session, action: str, resource_type: str, resource_id: str, payload: dict[str, Any], actor: str) -> None:
    # Payloads hold identifiers and statuses only. Source text is never copied here.
    audit.record(
        session,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        payload=payload,
        actor=actor,
    )


# --- lookups -----------------------------------------------------------------------


def get_task_checked(session: Session, task_id: str) -> Task:
    from ..tasks.service import get_task

    return get_task(session, task_id)


def get_claim(session: Session, claim_id: str) -> Claim:
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Claim not found", "This claim does not exist.")
    return claim


def get_evidence(session: Session, evidence_id: str) -> EvidenceRecord:
    row = session.get(EvidenceRecord, evidence_id)
    if row is None:
        raise DynamismError(
            ErrorCode.NOT_FOUND, 404, "Evidence not found", "This evidence record does not exist."
        )
    return row


def get_contradiction(session: Session, contradiction_id: str) -> CesContradiction:
    row = session.get(CesContradiction, contradiction_id)
    if row is None:
        raise DynamismError(
            ErrorCode.NOT_FOUND, 404, "Contradiction not found", "This contradiction does not exist."
        )
    return row


def active_links(session: Session, claim_id: str) -> list[ClaimEvidence]:
    return list(
        session.execute(
            select(ClaimEvidence)
            .where(ClaimEvidence.claim_id == claim_id, ClaimEvidence.status == "active")
            .order_by(ClaimEvidence.created_at, ClaimEvidence.id)
        ).scalars()
    )


# --- location and provenance mapping ----------------------------------------------


def _locator(observation: MultimodalObservation) -> dict[str, Any]:
    try:
        value = json.loads(observation.locator_json or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    return value if isinstance(value, int) else None


def _str(value: Any, limit: int) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()[:limit]
    return None


def _evidence_text(observation: MultimodalObservation) -> str:
    """The span a reviewer can check. For numbers, the source excerpt wins."""
    try:
        structured = json.loads(observation.structured_json or "{}")
    except ValueError:
        structured = {}
    if observation.observation_type == "numeric_fact" and isinstance(structured.get("context"), str):
        context = structured["context"].strip()
        if context:
            return context
    text = (observation.text or "").strip()
    if text:
        return text
    if structured:
        # A profile or metadata observation has no source sentence. Keep its values
        # as a structured metadata record, not as a quote.
        return json.dumps(structured, ensure_ascii=False, sort_keys=True, default=str)[:4000]
    return (observation.label or "").strip()


def _evidence_kind(observation: MultimodalObservation) -> str:
    kind = EVIDENCE_KIND_BY_OBSERVATION.get(observation.observation_type)
    if kind:
        return kind
    if not (observation.text or "").strip():
        return "METADATA"
    return "QUOTE"


def _claim_text(observation: MultimodalObservation) -> str:
    label = (observation.label or "").strip()
    text = (observation.text or "").strip()
    if observation.observation_type == "numeric_fact":
        # A number that is part of a date is not a measurement. Check the source
        # excerpt for the same literal as a real quantity before making a claim.
        try:
            context = json.loads(observation.structured_json or "{}").get("context")
        except ValueError:
            context = None
        if (
            isinstance(context, str)
            and context.strip()
            and text
            and not any(item.original_value == text.strip() for item in quantities_in_text(context))
        ):
            return ""
        candidate = label or text
    else:
        candidate = text or label
    # A bare date is not an assertion. Dates inside a sentence stay.
    parsed = temporals_in_text(candidate)
    if len(parsed) == 1 and normalise_text(parsed[0].raw_text) == normalise_text(candidate):
        return ""
    return candidate


def _entity_type(observation: MultimodalObservation) -> str:
    try:
        structured = json.loads(observation.structured_json or "{}")
    except ValueError:
        structured = {}
    kind = structured.get("kind") if isinstance(structured, dict) else None
    return ENTITY_TYPE_BY_KIND.get(str(kind or "").lower(), "OTHER")


def _deterministic_status(claim: Claim, links: list[ClaimEvidence], evidence: dict[str, EvidenceRecord]) -> tuple[str, str]:
    """Return (status, basis) from explicit rules only.

    An AI-derived claim stops at ``awaiting_review``. No rule promotes machine
    inference to a supported fact. A source-derived claim is supported only when the
    located span contains what the claim says.
    """
    if any(link.role == "CONTRADICTING" for link in links):
        return "contradicted", "evidence_role"
    if claim.origin != "source_derived":
        return "awaiting_review", "pending_human_review"
    texts = [normalise_text(evidence[link.evidence_id].text) for link in links if link.evidence_id in evidence]
    texts = [text for text in texts if text]
    if not texts or not normalise_text(claim.text):
        return "insufficient_evidence", "no_evidence"
    claim_text = normalise_text(claim.text)
    for text in texts:
        if claim_text in text:
            return "supported", "deterministic_span_match"
    tokens = {token for token in claim_text.split() if len(token) >= 2}
    if tokens:
        best = max(sum(1 for token in tokens if token in text) / len(tokens) for text in texts)
        if best >= 0.6:
            return "partially_supported", "deterministic_span_match"
    return "insufficient_evidence", "deterministic_span_match"


def _recompute_claim(session: Session, claim: Claim) -> None:
    links = active_links(session, claim.id)
    evidence = {
        row.id: row
        for row in session.execute(
            select(EvidenceRecord).where(EvidenceRecord.id.in_([link.evidence_id for link in links]))
        ).scalars()
    } if links else {}
    status, basis = _deterministic_status(claim, links, evidence)
    claim.verification_status = status
    claim.verification_basis = basis
    if claim.human_review_status == "confirmed" and status == "contradicted":
        claim.human_review_status = "reverification_required"
    claim.classification = max_classification(
        claim.classification,
        *[row.classification for row in evidence.values()],
    )
    claim.relationship_confidence = (
        min(link.confidence for link in links if link.confidence is not None) if any(
            link.confidence is not None for link in links
        ) else None
    )


# --- build -------------------------------------------------------------------------


def _source_map(session: Session, task: Task) -> dict[str, IngestionSource]:
    return {
        row.id: row
        for row in session.execute(
            select(IngestionSource).where(
                IngestionSource.task_id == task.id, IngestionSource.deleted_at.is_(None)
            )
        ).scalars()
    }


def _create_evidence(
    session: Session, task: Task, observation: MultimodalObservation, source: IngestionSource
) -> EvidenceRecord:
    locator = _locator(observation)
    classification, classification_source = classification_from_metadata(source.metadata_json)
    text = _evidence_text(observation)
    evidence = EvidenceRecord(
        id=new_id("evd"),
        project_id=task.project_id,
        task_id=task.id,
        source_id=source.id,
        observation_id=observation.id,
        source_version=source.schema_version,
        source_content_hash=source.content_hash,
        modality=observation.modality,
        evidence_kind=_evidence_kind(observation),
        text=text[:20_000],
        text_hash=_hash(text[:20_000]),
        location_type=_str(locator.get("location_type"), 30) or _str(locator.get("scope"), 30) or "span",
        page_number=_int(locator.get("page_number")),
        slide_number=_int(locator.get("slide_number")),
        sheet_name=_str(locator.get("sheet_name"), 120),
        row_number=_int(locator.get("row_number")),
        cell_reference=_str(locator.get("cell_reference"), 80),
        section_path=_str(locator.get("section_path"), 500),
        timestamp_start_ms=_int(locator.get("start_ms")) or _int(locator.get("timestamp_ms")),
        timestamp_end_ms=_int(locator.get("end_ms")),
        bbox_json=_json(locator.get("bbox") or []),
        extractor_id=f"{observation.adapter_id}@{observation.adapter_version}"[:80],
        adapter_version=observation.adapter_version,
        model_id=observation.model_id,
        model_version=observation.model_version,
        extraction_confidence=observation.confidence,
        confidence_basis=observation.confidence_basis,
        evidence_class=observation.evidence_class,
        uncertainty=observation.uncertainty,
        classification=classification,
        classification_source=classification_source,
        lifecycle_status="active",
        version=1,
    )
    session.add(evidence)
    session.flush()
    record_revision(
        session,
        project_id=task.project_id,
        task_id=task.id,
        record_type="evidence",
        record_id=evidence.id,
        version=1,
        change_type="create",
        actor="evidence_builder",
        reason=f"from observation {observation.observation_type}",
        after={"source_id": source.id, "text_hash": evidence.text_hash, "modality": evidence.modality},
    )
    emit(
        session,
        EventType.EVIDENCE_CREATED,
        task_id=task.id,
        payload={
            "evidence_id": evidence.id,
            "source_id": source.id,
            "modality": evidence.modality,
            "evidence_class": evidence.evidence_class,
            "classification": evidence.classification,
        },
    )
    return evidence


def _create_claim(
    session: Session,
    task: Task,
    *,
    text: str,
    origin: str,
    evidence: EvidenceRecord | None = None,
    observation: MultimodalObservation | None = None,
    actor: str = "evidence_builder",
    uncertainty: str | None = None,
) -> Claim:
    classification = evidence.classification if evidence else "INTERNAL"
    claim = Claim(
        id=new_id("clm"),
        project_id=task.project_id,
        task_id=task.id,
        text=text[:8000],
        normalised_text=normalise_text(text)[:8000],
        claim_kind="FACT",
        origin=origin,
        verification_status=claim_status_for_origin(origin),
        human_review_status="not_reviewed",
        verification_basis="none",
        extraction_confidence=observation.confidence if observation else None,
        uncertainty=uncertainty,
        classification=classification,
        classification_source="evidence" if evidence else "policy",
        source_id=evidence.source_id if evidence else None,
        observation_id=observation.id if observation else None,
        version=1,
    )
    session.add(claim)
    session.flush()
    record_revision(
        session,
        project_id=task.project_id,
        task_id=task.id,
        record_type="claim",
        record_id=claim.id,
        version=1,
        change_type="create",
        actor=actor,
        reason=origin,
        after={"text_hash": _hash(claim.text), "origin": origin, "status": claim.verification_status},
    )
    emit(
        session,
        EventType.CLAIM_CREATED,
        task_id=task.id,
        payload={
            "claim_id": claim.id,
            "origin": origin,
            "claim_kind": claim.claim_kind,
            "verification_status": claim.verification_status,
        },
    )
    return claim


def link_evidence(
    session: Session,
    *,
    claim: Claim,
    evidence: EvidenceRecord,
    role: str = "PRIMARY",
    relationship_type: str = "direct",
    rationale: str,
    actor: str,
    confidence: float | None = None,
    emit_event: bool = True,
) -> ClaimEvidence:
    if role not in EVIDENCE_ROLES:
        raise CesRuleError("INVALID_ROLE", f"Unknown evidence role {role!r}.")
    if relationship_type not in RELATIONSHIP_TYPES:
        raise CesRuleError("INVALID_RELATIONSHIP_TYPE", f"Unknown relationship type {relationship_type!r}.")
    if evidence.project_id != claim.project_id or evidence.task_id != claim.task_id:
        raise DynamismError(
            ErrorCode.PROJECT_SCOPE_DENIED,
            403,
            "Evidence scope denied",
            "The evidence record belongs to a different project or task.",
        )
    if evidence.lifecycle_status != "active":
        raise CesRuleError("EVIDENCE_NOT_ACTIVE", "Only active evidence can be linked to a claim.")
    existing = session.execute(
        select(ClaimEvidence).where(
            ClaimEvidence.claim_id == claim.id,
            ClaimEvidence.evidence_id == evidence.id,
            ClaimEvidence.role == role,
            ClaimEvidence.status == "active",
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    link = ClaimEvidence(
        id=new_id("cev"),
        project_id=claim.project_id,
        claim_id=claim.id,
        evidence_id=evidence.id,
        role=role,
        relationship_type=relationship_type,
        rationale=rationale[:2000],
        established_by=actor,
        confidence=confidence,
        status="active",
        version=1,
        created_by=actor,
    )
    session.add(link)
    session.flush()
    record_revision(
        session,
        project_id=claim.project_id,
        task_id=claim.task_id,
        record_type="claim_evidence",
        record_id=link.id,
        version=1,
        change_type="link",
        actor=actor,
        reason=rationale[:500],
        after={"claim_id": claim.id, "evidence_id": evidence.id, "role": role},
    )
    record_revision(
        session,
        project_id=claim.project_id,
        task_id=claim.task_id,
        record_type="claim",
        record_id=claim.id,
        version=claim.version,
        change_type="link",
        actor=actor,
        reason=rationale[:500],
        after={"evidence_id": evidence.id, "role": role, "relationship_type": relationship_type},
    )
    if emit_event:
        emit(
            session,
            EventType.EVIDENCE_LINKED,
            task_id=claim.task_id,
            payload={
                "claim_id": claim.id,
                "evidence_id": evidence.id,
                "role": role,
                "relationship_type": relationship_type,
            },
        )
    _recompute_claim(session, claim)
    return link


def build_task_ces(session: Session, task: Task, *, actor: str = "prf_local") -> dict[str, Any]:
    """Create missing CES records for a task from Phase 03/04 outputs.

    Idempotent: an observation that already has an evidence record is skipped, so a
    second build adds only new observations. Human links and corrections are never
    removed by a rebuild.
    """
    sources = _source_map(session, task)
    observations = list(
        session.execute(
            select(MultimodalObservation)
            .where(MultimodalObservation.task_id == task.id)
            .order_by(MultimodalObservation.created_at, MultimodalObservation.id)
            .limit(MAX_BUILD_OBSERVATIONS)
        ).scalars()
    )
    known = {
        row
        for row in session.execute(
            select(EvidenceRecord.observation_id).where(
                EvidenceRecord.task_id == task.id, EvidenceRecord.observation_id.is_not(None)
            )
        ).scalars()
    }
    created_evidence = skipped = created_claims = 0
    new_claims: list[Claim] = []
    for observation in observations:
        if observation.id in known:
            continue
        source = sources.get(observation.source_id)
        if source is None or observation.evidence_class == "unavailable":
            continue
        if not _evidence_text(observation):
            continue
        evidence = _create_evidence(session, task, observation, source)
        created_evidence += 1
        if observation.observation_type not in CLAIM_OBSERVATION_TYPES:
            skipped += 1
            continue
        claim_text = _claim_text(observation)
        if not claim_text:
            continue
        claim = _create_claim(
            session,
            task,
            text=claim_text,
            origin=origin_for_evidence_class(observation.evidence_class),
            evidence=evidence,
            observation=observation,
            actor=actor,
            uncertainty=observation.uncertainty,
        )
        created_claims += 1
        link_evidence(
            session,
            claim=claim,
            evidence=evidence,
            role="PRIMARY",
            relationship_type="direct",
            rationale="auto-linked: claim was generated from this observation",
            actor="evidence_builder",
            emit_event=False,
        )
        _extract_structured_values(session, claim, evidence)
        new_claims.append(claim)
        if observation.observation_type == "entity":
            _ensure_entity(session, task, observation, evidence)

    if created_evidence:
        for claim in new_claims:
            _recompute_claim(session, claim)
    contradictions = detect_contradictions(session, task, actor=actor)
    events = _ensure_timeline_events(session, task) + _ensure_evidence_timeline(session, task)

    version = _next_snapshot_version(session, task.id)
    counts = task_summary(session, task)
    snapshot = CesSnapshot(
        id=new_id("snp"),
        project_id=task.project_id,
        task_id=task.id,
        version=version,
        counts_json=_json(
            {
                "evidence": counts["evidence"]["total"],
                "claims": counts["claims"]["total"],
                "contradictions": counts["contradictions"]["total"],
                "entities": counts["entities"]["total"],
            }
        ),
        built_by=actor,
    )
    session.add(snapshot)
    session.flush()
    counts = task_summary(session, task)
    record_revision(
        session,
        project_id=task.project_id,
        task_id=task.id,
        record_type="ces_snapshot",
        record_id=snapshot.id,
        version=version,
        change_type="build",
        actor=actor,
        reason="CES build",
        after=json.loads(snapshot.counts_json),
    )
    emit(
        session,
        EventType.CES_UPDATED,
        task_id=task.id,
        payload={
            "snapshot_id": snapshot.id,
            "version": version,
            "evidence_created": created_evidence,
            "claims_created": created_claims,
            "contradictions_detected": len(contradictions),
            "events": events,
        },
    )
    return {
        "task_id": task.id,
        "snapshot_id": snapshot.id,
        "version": version,
        "observations": len(observations),
        "evidence_created": created_evidence,
        "skipped_non_claim_observations": skipped,
        "claims_created": created_claims,
        "contradictions_detected": len(contradictions),
        "timeline_events": events,
        "counts": counts,
        "note": "Only missing observation records are added. Human reviews and corrections are preserved.",
    }


def _next_snapshot_version(session: Session, task_id: str) -> int:
    current = session.execute(
        select(func.max(CesSnapshot.version)).where(CesSnapshot.task_id == task_id)
    ).scalar_one_or_none()
    return int(current or 0) + 1


def _ensure_entity(
    session: Session,
    task: Task,
    observation: MultimodalObservation,
    evidence: EvidenceRecord,
) -> CesEntity:
    name = (observation.text or observation.label or "").strip()[:300]
    existing = session.execute(
        select(CesEntity).where(
            CesEntity.task_id == task.id,
            CesEntity.name == name,
            CesEntity.entity_type == _entity_type(observation),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    entity = CesEntity(
        id=new_id("ent"),
        project_id=task.project_id,
        task_id=task.id,
        name=name,
        canonical_name=normalise_text(name)[:300],
        entity_type=_entity_type(observation),
        aliases_json=_json(sorted({name.lower()})),
        evidence_id=evidence.id,
        confidence=observation.confidence,
        resolution_status="proposed",
        resolution_reason="single observation; not merged with any other entity",
        classification=evidence.classification,
        version=1,
    )
    session.add(entity)
    session.flush()
    relationship = CesRelationship(
        id=new_id("rel"),
        project_id=task.project_id,
        task_id=task.id,
        subject_type="entity",
        subject_id=entity.id,
        predicate="appears_in",
        object_type="evidence",
        object_id=evidence.id,
        evidence_id=evidence.id,
        relationship_type="direct",
        rationale="entity extracted from this observation",
        status="active",
    )
    session.add(relationship)
    record_revision(
        session,
        project_id=task.project_id,
        task_id=task.id,
        record_type="entity",
        record_id=entity.id,
        version=1,
        change_type="create",
        actor="evidence_builder",
        reason=observation.observation_type,
        after={"name": entity.name, "entity_type": entity.entity_type, "evidence_id": evidence.id},
    )
    return entity


def _extract_structured_values(
    session: Session, claim: Claim, evidence: EvidenceRecord | None
) -> None:
    for quantity in quantities_in_text(claim.text):
        session.add(
            CesQuantity(
                id=new_id("qty"),
                project_id=claim.project_id,
                claim_id=claim.id,
                evidence_id=evidence.id if evidence else None,
                subject_key=quantity.subject_key,
                raw_text=quantity.raw_text[:120],
                original_value=quantity.original_value[:60],
                original_unit=quantity.original_unit,
                normalised_value=quantity.normalised_value,
                normalised_unit=quantity.normalised_unit,
                precision=quantity.precision,
                value_status=quantity.value_status,
                context=quantity.subject_key,
                classification=claim.classification,
            )
        )
    for temporal in temporals_in_text(claim.text):
        session.add(
            CesTemporal(
                id=new_id("tmp"),
                project_id=claim.project_id,
                claim_id=claim.id,
                evidence_id=evidence.id if evidence else None,
                subject_key=temporal.subject_key,
                raw_text=temporal.raw_text[:120],
                normalised=temporal.normalised,
                precision=temporal.precision,
                certainty=temporal.certainty,
                classification=claim.classification,
            )
        )
    session.flush()


def _ensure_timeline_events(session: Session, task: Task) -> int:
    created = 0
    rows = session.execute(
        select(CesTemporal, Claim)
        .join(Claim, Claim.id == CesTemporal.claim_id)
        .where(Claim.task_id == task.id, CesTemporal.normalised.is_not(None))
        .limit(2000)
    ).all()
    for temporal, claim in rows:
        exists = session.execute(
            select(CesEvent.id).where(
                CesEvent.task_id == task.id,
                CesEvent.description == claim.text[:4000],
                CesEvent.start_at.is_not(None),
            )
        ).first()
        start = _parse_normalised(temporal.normalised)
        if exists or start is None:
            continue
        session.add(
            CesEvent(
                id=new_id("evn"),
                project_id=task.project_id,
                task_id=task.id,
                description=claim.text[:4000],
                event_type="extracted_date",
                start_at=start,
                timezone=temporal.timezone,
                precision=temporal.precision,
                certainty=temporal.certainty,
                evidence_id=temporal.evidence_id,
            )
        )
        created += 1
    session.flush()
    return created


def _ensure_evidence_timeline(session: Session, task: Task) -> int:
    """Dates stated in evidence become timeline entries, even when no claim quotes them."""
    created = 0
    known = {
        (event.start_at, event.description)
        for event in session.execute(
            select(CesEvent).where(CesEvent.task_id == task.id, CesEvent.start_at.is_not(None))
        ).scalars()
    }
    evidence_rows = list(
        session.execute(
            select(EvidenceRecord)
            .where(EvidenceRecord.task_id == task.id, EvidenceRecord.lifecycle_status == "active")
            .order_by(EvidenceRecord.created_at)
            .limit(2000)
        ).scalars()
    )
    for evidence in evidence_rows:
        if created >= 200:
            break
        for temporal in temporals_in_text(evidence.text):
            start = _parse_normalised(temporal.normalised)
            description = evidence.text[:500]
            if start is None or (start, description) in known:
                continue
            session.add(
                CesEvent(
                    id=new_id("evn"),
                    project_id=task.project_id,
                    task_id=task.id,
                    description=description,
                    event_type="referenced_date",
                    start_at=start,
                    timezone=None,
                    precision=temporal.precision,
                    certainty=temporal.certainty,
                    evidence_id=evidence.id,
                )
            )
            known.add((start, description))
            created += 1
    session.flush()
    return created


def _parse_normalised(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        if len(value) == 7:
            return datetime.strptime(value, "%Y-%m").replace(tzinfo=UTC)
        if len(value) == 10:
            return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
        return datetime.fromisoformat(value).replace(tzinfo=UTC)
    except ValueError:
        return None


# --- contradictions ----------------------------------------------------------------


def detect_contradictions(session: Session, task: Task, *, actor: str = "prf_local") -> list[CesContradiction]:
    """Find value and date conflicts between claims in one task.

    Detection is deterministic: same subject key, same normalised unit, different
    values. It records a *potential* contradiction and changes no claim status. Only a
    reviewer can confirm or resolve it.
    """
    existing = {
        (row.left_claim_id, row.right_claim_id)
        for row in session.execute(
            select(CesContradiction).where(CesContradiction.task_id == task.id)
        ).scalars()
    }
    created: list[CesContradiction] = []
    quantity_rows = list(
        session.execute(
            select(CesQuantity, Claim)
            .join(Claim, Claim.id == CesQuantity.claim_id)
            .where(Claim.task_id == task.id, CesQuantity.normalised_value.is_not(None))
            .limit(2000)
        ).all()
    )
    groups: dict[tuple[str, str], list[tuple[CesQuantity, Claim]]] = {}
    for quantity, claim in quantity_rows:
        key = (quantity.subject_key, quantity.normalised_unit or "")
        groups.setdefault(key, []).append((quantity, claim))

    for (subject, unit), items in groups.items():
        if not any(ch.isalpha() for ch in subject):
            continue
        values = sorted({round(float(item[0].normalised_value), 6) for item in items if item[0].normalised_value is not None})
        if len(values) < 2:
            continue
        distinct_claims = {item[1].id: item for item in items}
        if len(distinct_claims) < 2:
            continue
        ordered = sorted(distinct_claims.values(), key=lambda item: item[1].created_at or _now())
        left_quantity, left_claim = ordered[0]
        right_quantity, right_claim = ordered[1]
        if (left_claim.id, right_claim.id) in existing:
            continue
        contradiction = CesContradiction(
            id=new_id("ctr"),
            project_id=task.project_id,
            task_id=task.id,
            kind="VALUE_CONFLICT",
            subject=f"{subject} ({unit or 'no unit'})"[:200],
            left_claim_id=left_claim.id,
            right_claim_id=right_claim.id,
            left_evidence_id=left_quantity.evidence_id,
            right_evidence_id=right_quantity.evidence_id,
            left_value=left_quantity.raw_text[:120],
            right_value=right_quantity.raw_text[:120],
            status="potential",
            resolution="unresolved",
        )
        session.add(contradiction)
        existing.add((left_claim.id, right_claim.id))
        created.append(contradiction)
        record_revision(
            session,
            project_id=task.project_id,
            task_id=task.id,
            record_type="contradiction",
            record_id=contradiction.id,
            version=1,
            change_type="create",
            actor=actor,
            reason="same subject and unit, different values",
            after={
                "left_claim_id": left_claim.id,
                "right_claim_id": right_claim.id,
                "subject": contradiction.subject,
            },
        )
        if len(created) >= MAX_CONTRADICTIONS_PER_TASK:
            break

    temporal_rows = list(
        session.execute(
            select(CesTemporal, Claim)
            .join(Claim, Claim.id == CesTemporal.claim_id)
            .where(Claim.task_id == task.id, CesTemporal.normalised.is_not(None))
            .limit(2000)
        ).all()
    )
    date_groups: dict[str, list[tuple[CesTemporal, Claim]]] = {}
    for temporal, claim in temporal_rows:
        date_groups.setdefault(temporal.subject_key, []).append((temporal, claim))
    for subject, items in date_groups.items():
        if not any(ch.isalpha() for ch in subject):
            continue
        values = sorted({item[0].normalised for item in items if item[0].normalised})
        if len(values) < 2:
            continue
        distinct_claims = {item[1].id: item for item in items}
        if len(distinct_claims) < 2:
            continue
        ordered = sorted(distinct_claims.values(), key=lambda item: item[1].created_at or _now())
        left_temporal, left_claim = ordered[0]
        right_temporal, right_claim = ordered[1]
        if (left_claim.id, right_claim.id) in existing:
            continue
        contradiction = CesContradiction(
            id=new_id("ctr"),
            project_id=task.project_id,
            task_id=task.id,
            kind="DATE_CONFLICT",
            subject=f"{subject} (date)"[:200],
            left_claim_id=left_claim.id,
            right_claim_id=right_claim.id,
            left_evidence_id=left_temporal.evidence_id,
            right_evidence_id=right_temporal.evidence_id,
            left_value=(left_temporal.normalised or "")[:120],
            right_value=(right_temporal.normalised or "")[:120],
            status="potential",
            resolution="unresolved",
        )
        session.add(contradiction)
        existing.add((left_claim.id, right_claim.id))
        created.append(contradiction)
        record_revision(
            session,
            project_id=task.project_id,
            task_id=task.id,
            record_type="contradiction",
            record_id=contradiction.id,
            version=1,
            change_type="create",
            actor=actor,
            reason="same subject, different dates",
            after={"left_claim_id": left_claim.id, "right_claim_id": right_claim.id},
        )
        if len(created) >= MAX_CONTRADICTIONS_PER_TASK:
            break

    session.flush()
    for contradiction in created:
        emit(
            session,
            EventType.CONTRADICTION_DETECTED,
            task_id=task.id,
            payload={
                "contradiction_id": contradiction.id,
                "kind": contradiction.kind,
                "status": contradiction.status,
            },
        )
    return created


# --- human actions -----------------------------------------------------------------


def create_user_claim(
    session: Session,
    task: Task,
    *,
    text: str,
    claim_kind: str = "FACT",
    evidence_id: str | None = None,
    uncertainty: str | None = None,
    time_period: str | None = None,
    actor: str = "prf_local",
) -> Claim:
    if claim_kind not in CLAIM_KINDS:
        raise CesRuleError("INVALID_CLAIM_KIND", f"Unknown claim kind {claim_kind!r}.")
    if not text.strip():
        raise CesRuleError("EMPTY_CLAIM", "A claim needs text.")
    evidence = get_evidence(session, evidence_id) if evidence_id else None
    if evidence is not None and evidence.task_id != task.id:
        raise DynamismError(
            ErrorCode.PROJECT_SCOPE_DENIED,
            403,
            "Evidence scope denied",
            "The evidence record belongs to a different task.",
        )
    claim = _create_claim(
        session,
        task,
        text=text.strip(),
        origin="user_provided",
        evidence=evidence,
        actor=actor,
        uncertainty=uncertainty,
    )
    claim.claim_kind = claim_kind
    claim.time_period = time_period
    claim.verification_status = "awaiting_review"
    claim.verification_basis = "pending_human_review"
    claim.human_review_status = "in_review"
    if evidence is not None:
        link_evidence(
            session,
            claim=claim,
            evidence=evidence,
            role="PRIMARY",
            relationship_type="direct",
            rationale="user selected this evidence when creating the claim",
            actor=actor,
        )
    _extract_structured_values(session, claim, evidence)
    session.flush()
    return claim


def update_claim(
    session: Session,
    claim: Claim,
    *,
    text: str,
    reason: str,
    claim_kind: str | None = None,
    actor: str = "prf_local",
) -> Claim:
    """Edit a claim by creating a new row. The old row stays, marked ``superseded``."""
    new_text = text.strip()
    if not new_text:
        raise CesRuleError("EMPTY_CLAIM", "A claim needs text.")
    if claim.verification_status in {"superseded", "withdrawn"}:
        raise CesRuleError("CLAIM_CLOSED", "A superseded or withdrawn claim cannot be edited.")
    before = _snapshot(claim, ("text", "verification_status", "claim_kind", "version"))
    successor = Claim(
        id=new_id("clm"),
        project_id=claim.project_id,
        task_id=claim.task_id,
        text=new_text[:8000],
        normalised_text=normalise_text(new_text)[:8000],
        claim_kind=claim_kind or claim.claim_kind,
        origin=claim.origin,
        verification_status="awaiting_review",
        human_review_status="not_reviewed",
        verification_basis="pending_human_review",
        extraction_confidence=claim.extraction_confidence,
        uncertainty=claim.uncertainty,
        time_period=claim.time_period,
        classification=claim.classification,
        classification_source=claim.classification_source,
        source_id=claim.source_id,
        observation_id=claim.observation_id,
        supersedes_claim_id=claim.id,
        version=1,
    )
    session.add(successor)
    session.flush()
    for link in active_links(session, claim.id):
        link_evidence(
            session,
            claim=successor,
            evidence=get_evidence(session, link.evidence_id),
            role=link.role,
            relationship_type=link.relationship_type,
            rationale=f"carried over from {claim.id}",
            actor=actor,
            confidence=link.confidence,
            emit_event=False,
        )
    claim.verification_status = "superseded"
    claim.human_review_status = "reverification_required"
    claim.version += 1
    record_revision(
        session,
        project_id=claim.project_id,
        task_id=claim.task_id,
        record_type="claim",
        record_id=claim.id,
        version=claim.version,
        change_type="supersede",
        actor=actor,
        reason=reason[:500],
        before=before,
        after={"superseded_by": successor.id, "verification_status": claim.verification_status},
    )
    record_revision(
        session,
        project_id=successor.project_id,
        task_id=successor.task_id,
        record_type="claim",
        record_id=successor.id,
        version=1,
        change_type="create",
        actor=actor,
        reason=f"replaces {claim.id}",
        after={"text_hash": _hash(successor.text), "supersedes_claim_id": claim.id},
    )
    _recompute_claim(session, successor)
    _audit(
        session,
        "ces.claim.supersede",
        "claim",
        claim.id,
        {"successor": successor.id, "from_status": before["verification_status"]},
        actor,
    )
    emit(
        session,
        EventType.CLAIM_UPDATED,
        task_id=claim.task_id,
        payload={"claim_id": successor.id, "supersedes": claim.id, "status": successor.verification_status},
    )
    return successor


def unlink_evidence(
    session: Session, link: ClaimEvidence, *, reason: str, actor: str = "prf_local"
) -> ClaimEvidence:
    if not reason.strip():
        raise CesRuleError("REASON_REQUIRED", "A reason is required to remove an evidence link.")
    if link.status != "active":
        raise CesRuleError("LINK_INACTIVE", "This link is not active.")
    claim = get_claim(session, link.claim_id)
    link.status = "removed"
    link.version += 1
    record_revision(
        session,
        project_id=link.project_id,
        task_id=claim.task_id,
        record_type="claim_evidence",
        record_id=link.id,
        version=link.version,
        change_type="unlink",
        actor=actor,
        reason=reason[:500],
        before={"status": "active", "role": link.role},
        after={"status": "removed"},
    )
    _recompute_claim(session, claim)
    claim.human_review_status = "reverification_required"
    record_revision(
        session,
        project_id=claim.project_id,
        task_id=claim.task_id,
        record_type="claim",
        record_id=claim.id,
        version=claim.version,
        change_type="unlink",
        actor=actor,
        reason=reason[:500],
        after={"removed_link_id": link.id, "evidence_id": link.evidence_id},
    )
    _audit(
        session,
        "ces.evidence.unlink",
        "claim_evidence",
        link.id,
        {"claim_id": claim.id, "evidence_id": link.evidence_id},
        actor,
    )
    emit(
        session,
        EventType.CLAIM_UPDATED,
        task_id=claim.task_id,
        payload={"claim_id": claim.id, "removed_link_id": link.id, "status": claim.verification_status},
    )
    session.flush()
    return link


def set_verification(
    session: Session,
    claim: Claim,
    *,
    status: str,
    reason: str,
    actor: str = "prf_local",
    actor_role: str = "",
) -> Claim:
    """A human review decision. This is the only path to a reviewed claim."""
    allowed = {
        "supported",
        "partially_supported",
        "contradicted",
        "insufficient_evidence",
        "rejected",
        "awaiting_review",
        "false_flag",
    }
    if status not in allowed:
        raise CesRuleError("INVALID_STATUS", f"A reviewer cannot set status {status!r}.")
    if not reason.strip():
        raise CesRuleError("REASON_REQUIRED", "A review decision needs a reason.")
    if status != "false_flag":
        if not can_transition(claim.verification_status, status):
            raise CesRuleError(
                "INVALID_TRANSITION",
                f"A claim cannot move from {claim.verification_status} to {status}.",
            )
        links = active_links(session, claim.id)
        if status in {"supported", "partially_supported"} and not any(
            link.role in SUPPORTING_ROLES for link in links
        ):
            raise DynamismError(
                ErrorCode.CONFLICT,
                409,
                "Claim has no supporting evidence",
                "A claim needs at least one primary or corroborating evidence link before a reviewer can support it.",
            )
        if claim.claim_kind in FACTUAL_KINDS and status in {"supported", "partially_supported"} and not links:
            raise DynamismError(
                ErrorCode.CONFLICT,
                409,
                "Claim has no evidence",
                "A factual claim cannot be supported without evidence.",
            )
    before = {
        "verification_status": claim.verification_status,
        "human_review_status": claim.human_review_status,
        "version": claim.version,
    }
    if status == "false_flag":
        # Preserve the original automated verification verdict for auditability.
        claim.human_review_status = "false_flag"
        claim.verification_basis = "human_review"
    else:
        claim.verification_status = status
        claim.verification_basis = "human_review"
        claim.human_review_status = (
            "confirmed" if status in {"supported", "partially_supported"} else "rejected" if status == "rejected" else "in_review"
        )
        claim.verified_at = _now() if status in {"supported", "partially_supported", "contradicted"} else None
    claim.version += 1
    record_revision(
        session,
        project_id=claim.project_id,
        task_id=claim.task_id,
        record_type="claim",
        record_id=claim.id,
        version=claim.version,
        change_type="verify",
        actor=actor,
        reason=reason[:500],
        before=before,
        after={
            "verification_status": claim.verification_status,
            "human_review_status": claim.human_review_status,
        },
    )
    _audit(
        session,
        "ces.claim.verify",
        "claim",
        claim.id,
        {
            "from": before["verification_status"],
            "to": status,
            "human_review_status": claim.human_review_status,
            "actor_role": actor_role,
            "reason": reason[:500],
        },
        actor,
    )
    emit(
        session,
        EventType.VERIFICATION_CHANGED,
        task_id=claim.task_id,
        payload={
            "claim_id": claim.id,
            "verification_status": claim.verification_status,
            "human_review_status": claim.human_review_status,
            "basis": "human_review",
            "actor": actor,
            "actor_role": actor_role,
        },
    )
    session.flush()
    return claim


def correct_evidence(
    session: Session,
    evidence: EvidenceRecord,
    *,
    corrected_text: str,
    reason: str,
    actor: str = "prf_local",
    relink: bool = False,
) -> EvidenceRecord:
    """Create a corrected evidence row. The original span is never overwritten."""
    text = corrected_text.strip()
    if not text:
        raise CesRuleError("EMPTY_CORRECTION", "A correction needs text.")
    if not reason.strip():
        raise CesRuleError("REASON_REQUIRED", "A correction needs a reason.")
    if evidence.lifecycle_status != "active":
        raise CesRuleError("EVIDENCE_NOT_ACTIVE", "Only active evidence can be corrected.")
    corrected = EvidenceRecord(
        id=new_id("evd"),
        project_id=evidence.project_id,
        task_id=evidence.task_id,
        source_id=evidence.source_id,
        observation_id=evidence.observation_id,
        segment_id=evidence.segment_id,
        source_version=evidence.source_version,
        source_content_hash=evidence.source_content_hash,
        modality=evidence.modality,
        evidence_kind="CORRECTION",
        text=text[:20_000],
        text_hash=_hash(text[:20_000]),
        location_type=evidence.location_type,
        page_number=evidence.page_number,
        slide_number=evidence.slide_number,
        sheet_name=evidence.sheet_name,
        row_number=evidence.row_number,
        cell_reference=evidence.cell_reference,
        section_path=evidence.section_path,
        timestamp_start_ms=evidence.timestamp_start_ms,
        timestamp_end_ms=evidence.timestamp_end_ms,
        bbox_json=evidence.bbox_json,
        extractor_id="human.correction",
        adapter_version="1.0",
        model_id=None,
        model_version=None,
        extraction_confidence=None,
        confidence_basis="human_correction",
        evidence_class="extracted",
        uncertainty="Corrected by a human reviewer. The original span is retained.",
        classification=evidence.classification,
        classification_source="inherited",
        lifecycle_status="active",
        version=1,
        correction_of=evidence.id,
        correction_reason=reason[:2000],
        corrected_by=actor,
    )
    session.add(corrected)
    session.flush()
    evidence.lifecycle_status = "superseded"
    evidence.version += 1
    record_revision(
        session,
        project_id=evidence.project_id,
        task_id=evidence.task_id,
        record_type="evidence",
        record_id=evidence.id,
        version=evidence.version,
        change_type="supersede",
        actor=actor,
        reason=reason[:500],
        before={"lifecycle_status": "active"},
        after={"lifecycle_status": "superseded", "corrected_by": corrected.id},
    )
    record_revision(
        session,
        project_id=corrected.project_id,
        task_id=corrected.task_id,
        record_type="evidence",
        record_id=corrected.id,
        version=1,
        change_type="correct",
        actor=actor,
        reason=reason[:500],
        after={"correction_of": evidence.id, "text_hash": corrected.text_hash},
    )
    affected = list(
        session.execute(
            select(ClaimEvidence).where(ClaimEvidence.evidence_id == evidence.id)
        ).scalars()
    )
    for link in affected:
        claim = get_claim(session, link.claim_id)
        if relink:
            link_evidence(
                session,
                claim=claim,
                evidence=corrected,
                role=link.role,
                relationship_type="direct",
                rationale=f"relinked after human correction of {evidence.id}",
                actor=actor,
            )
        claim.human_review_status = "reverification_required"
        _recompute_claim(session, claim)
    _audit(
        session,
        "ces.evidence.correct",
        "evidence",
        evidence.id,
        {"corrected_evidence_id": corrected.id, "affected_claims": len(affected), "relinked": relink},
        actor,
    )
    emit(
        session,
        EventType.EVIDENCE_CREATED,
        task_id=evidence.task_id,
        payload={"evidence_id": corrected.id, "correction_of": evidence.id, "relinked": relink},
    )
    emit(
        session,
        EventType.CES_UPDATED,
        task_id=evidence.task_id,
        payload={"evidence_id": evidence.id, "change": "corrected", "affected_claims": len(affected)},
    )
    return corrected


def resolve_contradiction(
    session: Session,
    contradiction: CesContradiction,
    *,
    status: str,
    resolution: str,
    rationale: str,
    actor: str = "prf_local",
) -> CesContradiction:
    if status not in CONTRADICTION_STATUSES - {"potential"}:
        raise CesRuleError("INVALID_STATUS", f"A reviewer cannot set contradiction status {status!r}.")
    if resolution not in CONTRADICTION_RESOLUTIONS:
        raise CesRuleError("INVALID_RESOLUTION", f"Unknown resolution {resolution!r}.")
    if not rationale.strip():
        raise CesRuleError("REASON_REQUIRED", "A contradiction decision needs a rationale.")
    before = _snapshot(contradiction, ("status", "resolution", "resolved_by"))
    contradiction.status = status
    contradiction.resolution = resolution
    contradiction.resolution_rationale = rationale[:4000]
    contradiction.resolved_by = actor
    contradiction.resolved_at = _now()
    record_revision(
        session,
        project_id=contradiction.project_id,
        task_id=contradiction.task_id,
        record_type="contradiction",
        record_id=contradiction.id,
        version=1,
        change_type="review",
        actor=actor,
        reason=rationale[:500],
        before=before,
        after={"status": status, "resolution": resolution},
    )
    _audit(
        session,
        "ces.contradiction.review",
        "contradiction",
        contradiction.id,
        {"status": status, "resolution": resolution},
        actor,
    )
    if status == "confirmed":
        for claim_id in (contradiction.left_claim_id, contradiction.right_claim_id):
            claim = get_claim(session, claim_id)
            if claim.verification_status != "contradicted":
                claim.verification_status = "contradicted"
                claim.verification_basis = "human_review"
                claim.human_review_status = "reverification_required"
                claim.version += 1
                record_revision(
                    session,
                    project_id=claim.project_id,
                    task_id=claim.task_id,
                    record_type="claim",
                    record_id=claim.id,
                    version=claim.version,
                    change_type="verify",
                    actor=actor,
                    reason=f"contradiction {contradiction.id} confirmed",
                    after={"verification_status": "contradicted"},
                )
    emit(
        session,
        EventType.CONTRADICTION_REVIEWED,
        task_id=contradiction.task_id,
        payload={"contradiction_id": contradiction.id, "status": status, "resolution": resolution},
    )
    session.flush()
    return contradiction


def create_event(
    session: Session,
    task: Task,
    *,
    description: str,
    event_type: str = "other",
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    timezone: str | None = None,
    certainty: str = "uncertain",
    evidence_id: str | None = None,
    entity_ids: list[str] | None = None,
    actor: str = "prf_local",
) -> CesEvent:
    if not description.strip():
        raise CesRuleError("EMPTY_EVENT", "An event needs a description.")
    if start_at and end_at and end_at < start_at:
        raise CesRuleError("INVALID_PERIOD", "The event end is before its start.")
    if certainty not in {"stated", "inferred", "uncertain"}:
        raise CesRuleError("INVALID_CERTAINTY", f"Unknown certainty {certainty!r}.")
    event = CesEvent(
        id=new_id("evn"),
        project_id=task.project_id,
        task_id=task.id,
        description=description.strip()[:4000],
        event_type=event_type[:60],
        start_at=start_at,
        end_at=end_at,
        timezone=timezone,
        precision="exact" if start_at and certainty == "stated" else "unknown",
        certainty=certainty,
        entity_ids_json=_json(entity_ids or []),
        evidence_id=evidence_id,
    )
    session.add(event)
    session.flush()
    record_revision(
        session,
        project_id=task.project_id,
        task_id=task.id,
        record_type="event",
        record_id=event.id,
        version=1,
        change_type="create",
        actor=actor,
        reason="manual event",
        after={"event_type": event.event_type, "certainty": certainty},
    )
    return event


def create_relationship(
    session: Session,
    task: Task,
    *,
    subject_type: str,
    subject_id: str,
    predicate: str,
    object_type: str,
    object_id: str,
    evidence_id: str | None = None,
    relationship_type: str = "direct",
    rationale: str,
    actor: str = "prf_local",
    confidence: float | None = None,
) -> CesRelationship:
    if subject_type not in {"entity", "claim", "evidence"} or object_type not in {"entity", "claim", "evidence"}:
        raise CesRuleError("INVALID_NODE_TYPE", "Relationships connect entities, claims and evidence.")
    if relationship_type not in RELATIONSHIP_TYPES:
        raise CesRuleError("INVALID_RELATIONSHIP_TYPE", f"Unknown relationship type {relationship_type!r}.")
    if subject_type == object_type == "entity" and subject_id == object_id:
        raise CesRuleError("INVALID_RELATIONSHIP", "An entity cannot relate to itself.")
    if not predicate.strip():
        raise CesRuleError("INVALID_PREDICATE", "A relationship needs a predicate.")
    relationship = CesRelationship(
        id=new_id("rel"),
        project_id=task.project_id,
        task_id=task.id,
        subject_type=subject_type,
        subject_id=subject_id,
        predicate=predicate.strip()[:80],
        object_type=object_type,
        object_id=object_id,
        evidence_id=evidence_id,
        relationship_type=relationship_type,
        confidence=confidence,
        rationale=rationale[:2000],
        status="active",
    )
    session.add(relationship)
    session.flush()
    record_revision(
        session,
        project_id=task.project_id,
        task_id=task.id,
        record_type="relationship",
        record_id=relationship.id,
        version=1,
        change_type="create",
        actor=actor,
        reason=rationale[:500],
        after={"predicate": relationship.predicate},
    )
    return relationship


# --- reads -------------------------------------------------------------------------


def evidence_for_task(
    session: Session,
    task_id: str,
    *,
    modality: str | None = None,
    source_id: str | None = None,
    lifecycle_status: str | None = "active",
    limit: int = 50,
    cursor: str | None = None,
) -> tuple[list[EvidenceRecord], str | None]:
    query = select(EvidenceRecord).where(EvidenceRecord.task_id == task_id)
    if modality:
        query = query.where(EvidenceRecord.modality == modality)
    if source_id:
        query = query.where(EvidenceRecord.source_id == source_id)
    if lifecycle_status:
        query = query.where(EvidenceRecord.lifecycle_status == lifecycle_status)
    if cursor:
        query = query.where(EvidenceRecord.id > cursor)
    rows = list(session.execute(query.order_by(EvidenceRecord.id).limit(limit + 1)).scalars())
    next_cursor = rows[limit - 1].id if len(rows) > limit else None
    return rows[:limit], next_cursor


def claims_for_task(
    session: Session,
    task_id: str,
    *,
    status: str | None = None,
    origin: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> tuple[list[Claim], str | None]:
    query = select(Claim).where(Claim.task_id == task_id)
    if status:
        query = query.where(Claim.verification_status == status)
    if origin:
        query = query.where(Claim.origin == origin)
    if cursor:
        query = query.where(Claim.id > cursor)
    rows = list(session.execute(query.order_by(Claim.id).limit(limit + 1)).scalars())
    next_cursor = rows[limit - 1].id if len(rows) > limit else None
    return rows[:limit], next_cursor


def contradictions_for_task(
    session: Session, task_id: str, *, status: str | None = None, limit: int = 100
) -> list[CesContradiction]:
    query = select(CesContradiction).where(CesContradiction.task_id == task_id)
    if status:
        query = query.where(CesContradiction.status == status)
    return list(session.execute(query.order_by(CesContradiction.created_at).limit(limit)).scalars())


def entities_for_task(session: Session, task_id: str, *, limit: int = 200) -> list[CesEntity]:
    return list(
        session.execute(
            select(CesEntity).where(CesEntity.task_id == task_id).order_by(CesEntity.created_at).limit(limit)
        ).scalars()
    )


def relationships_for_task(session: Session, task_id: str, *, limit: int = 200) -> list[CesRelationship]:
    return list(
        session.execute(
            select(CesRelationship)
            .where(CesRelationship.task_id == task_id, CesRelationship.status == "active")
            .order_by(CesRelationship.created_at)
            .limit(limit)
        ).scalars()
    )


def events_for_task(session: Session, task_id: str, *, limit: int = 100) -> list[CesEvent]:
    return list(
        session.execute(
            select(CesEvent).where(CesEvent.task_id == task_id).order_by(CesEvent.start_at, CesEvent.created_at).limit(limit)
        ).scalars()
    )


def quantities_for_claim(session: Session, claim_id: str) -> list[CesQuantity]:
    return list(session.execute(select(CesQuantity).where(CesQuantity.claim_id == claim_id)).scalars())


def temporals_for_claim(session: Session, claim_id: str) -> list[CesTemporal]:
    return list(session.execute(select(CesTemporal).where(CesTemporal.claim_id == claim_id)).scalars())


def attributes_for_entity(session: Session, entity_id: str) -> list[CesEntityAttribute]:
    return list(
        session.execute(
            select(CesEntityAttribute).where(CesEntityAttribute.entity_id == entity_id)
        ).scalars()
    )


def history_for(session: Session, record_type: str, record_id: str, *, limit: int = 100) -> list[CesRevision]:
    return list(
        session.execute(
            select(CesRevision)
            .where(CesRevision.record_type == record_type, CesRevision.record_id == record_id)
            .order_by(CesRevision.created_at, CesRevision.id)
            .limit(limit)
        ).scalars()
    )


def claims_for_evidence(session: Session, evidence_id: str) -> list[Claim]:
    claim_ids = list(
        session.execute(
            select(ClaimEvidence.claim_id).where(ClaimEvidence.evidence_id == evidence_id)
        ).scalars()
    )
    if not claim_ids:
        return []
    return list(
        session.execute(select(Claim).where(Claim.id.in_(claim_ids)).order_by(Claim.id)).scalars()
    )


def source_context(session: Session, evidence: EvidenceRecord, *, radius: int = 2) -> dict[str, Any]:
    """Return neighbouring extracted segments so a reviewer can read around the span."""
    content = session.execute(
        select(ExtractedContent).where(ExtractedContent.source_id == evidence.source_id)
    ).scalar_one_or_none()
    if content is None:
        return {"available": False, "reason": "No extracted content exists for this source.", "segments": []}
    query = select(ExtractedSegment).where(ExtractedSegment.content_id == content.id)
    if evidence.segment_id:
        anchor = session.get(ExtractedSegment, evidence.segment_id)
        if anchor is not None:
            query = query.where(
                ExtractedSegment.ordinal >= max(0, anchor.ordinal - radius),
                ExtractedSegment.ordinal <= anchor.ordinal + radius,
            )
    elif evidence.page_number is not None:
        query = query.where(ExtractedSegment.page_number == evidence.page_number)
    elif evidence.sheet_name is not None:
        query = query.where(ExtractedSegment.sheet_name == evidence.sheet_name)
    else:
        # No structural locator: find the segment that holds this span and read
        # around it. This is a deterministic text match, not a similarity guess.
        needle = normalise_text(evidence.text)[:400]
        anchor = None
        for segment in session.execute(
            query.order_by(ExtractedSegment.ordinal).limit(2000)
        ).scalars():
            haystack = normalise_text(segment.text)
            if needle and (needle in haystack or haystack in needle):
                anchor = segment
                break
        if anchor is None:
            return {
                "available": False,
                "reason": "No structural location was recorded and the span was not found in the extracted segments.",
                "segments": [],
            }
        query = query.where(
            ExtractedSegment.ordinal >= max(0, anchor.ordinal - radius),
            ExtractedSegment.ordinal <= anchor.ordinal + radius,
        )
    segment_rows = list(
        session.execute(query.order_by(ExtractedSegment.ordinal).limit(50)).scalars()
    )
    return {
        "available": True,
        "content_id": content.id,
        "source_id": evidence.source_id,
        "segments": [
            {
                "id": segment.id,
                "ordinal": segment.ordinal,
                "location_type": segment.location_type,
                "page_number": segment.page_number,
                "slide_number": segment.slide_number,
                "sheet_name": segment.sheet_name,
                "cell_reference": segment.cell_reference,
                "section_path": segment.section_path,
                "timestamp_start_ms": segment.timestamp_start_ms,
                "timestamp_end_ms": segment.timestamp_end_ms,
                "text": segment.text,
            }
            for segment in segment_rows
        ],
    }


def task_summary(session: Session, task: Task) -> dict[str, Any]:
    evidence_total = session.execute(
        select(func.count()).select_from(EvidenceRecord).where(EvidenceRecord.task_id == task.id)
    ).scalar_one()
    evidence_active = session.execute(
        select(func.count())
        .select_from(EvidenceRecord)
        .where(EvidenceRecord.task_id == task.id, EvidenceRecord.lifecycle_status == "active")
    ).scalar_one()
    by_status = {
        status: count
        for status, count in session.execute(
            select(Claim.verification_status, func.count())
            .where(Claim.task_id == task.id)
            .group_by(Claim.verification_status)
        ).all()
    }
    by_origin = {
        origin: count
        for origin, count in session.execute(
            select(Claim.origin, func.count()).where(Claim.task_id == task.id).group_by(Claim.origin)
        ).all()
    }
    by_modality = {
        modality: count
        for modality, count in session.execute(
            select(EvidenceRecord.modality, func.count())
            .where(EvidenceRecord.task_id == task.id)
            .group_by(EvidenceRecord.modality)
        ).all()
    }
    by_contradiction_status = {
        status: count
        for status, count in session.execute(
            select(CesContradiction.status, func.count())
            .where(CesContradiction.task_id == task.id)
            .group_by(CesContradiction.status)
        ).all()
    }
    claim_total = sum(by_status.values())
    snapshot = session.execute(
        select(CesSnapshot)
        .where(CesSnapshot.task_id == task.id)
        .order_by(CesSnapshot.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    return {
        "task_id": task.id,
        "project_id": task.project_id,
        "evidence": {"total": evidence_total, "active": evidence_active, "by_modality": by_modality},
        "claims": {"total": claim_total, "by_status": by_status, "by_origin": by_origin},
        "contradictions": {
            "total": sum(by_contradiction_status.values()),
            "by_status": by_contradiction_status,
        },
        "entities": {
            "total": session.execute(
                select(func.count()).select_from(CesEntity).where(CesEntity.task_id == task.id)
            ).scalar_one()
        },
        "relationships": {
            "total": session.execute(
                select(func.count())
                .select_from(CesRelationship)
                .where(CesRelationship.task_id == task.id, CesRelationship.status == "active")
            ).scalar_one()
        },
        "timeline_events": session.execute(
            select(func.count()).select_from(CesEvent).where(CesEvent.task_id == task.id)
        ).scalar_one(),
        "latest_snapshot": (
            {"id": snapshot.id, "version": snapshot.version, "built_by": snapshot.built_by,
             "created_at": snapshot.created_at.isoformat().replace("+00:00", "Z")}
            if snapshot
            else None
        ),
        "classification_ceiling": max_classification(
            *session.execute(
                select(EvidenceRecord.classification).where(EvidenceRecord.task_id == task.id)
            ).scalars()
        ),
        "note": "AI-derived claims stay awaiting review until a human decides. Evidence text is verbatim.",
    }


def claim_detail(session: Session, claim: Claim) -> dict[str, Any]:
    links = list(
        session.execute(
            select(ClaimEvidence)
            .where(ClaimEvidence.claim_id == claim.id)
            .order_by(ClaimEvidence.created_at, ClaimEvidence.id)
        ).scalars()
    )
    evidence_rows = {
        row.id: row
        for row in session.execute(
            select(EvidenceRecord).where(EvidenceRecord.id.in_([link.evidence_id for link in links]))
        ).scalars()
    } if links else {}
    contradiction_ids = list(
        session.execute(
            select(CesContradiction.id).where(
                (CesContradiction.left_claim_id == claim.id) | (CesContradiction.right_claim_id == claim.id)
            )
        ).scalars()
    )
    return {
        "links": links,
        "evidence": evidence_rows,
        "quantities": quantities_for_claim(session, claim.id),
        "temporals": temporals_for_claim(session, claim.id),
        "contradiction_ids": contradiction_ids,
        "history": history_for(session, "claim", claim.id),
        "supersedes": (
            session.get(Claim, claim.supersedes_claim_id) if claim.supersedes_claim_id else None
        ),
        "superseded_by": session.execute(
            select(Claim.id).where(Claim.supersedes_claim_id == claim.id).limit(1)
        ).scalar_one_or_none(),
    }


def validate_classification(value: str) -> str:
    try:
        return check_classification(value)
    except CesRuleError as exc:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid classification", exc.detail) from exc


def ensure_claim_scope(claim: Claim, project_id: str) -> None:
    if claim.project_id != project_id:
        raise DynamismError(
            ErrorCode.PROJECT_SCOPE_DENIED,
            403,
            "Project scope denied",
            "This claim belongs to a different project.",
        )


__all__ = [
    "CLAIM_ORIGINS",
    "CLASSIFICATIONS",
    "HUMAN_REVIEW_STATUSES",
    "EVIDENCE_KINDS",
    "build_task_ces",
    "claim_detail",
    "claims_for_evidence",
    "claims_for_task",
    "contradictions_for_task",
    "correct_evidence",
    "create_event",
    "create_relationship",
    "create_user_claim",
    "detect_contradictions",
    "entities_for_task",
    "events_for_task",
    "evidence_for_task",
    "get_claim",
    "get_contradiction",
    "get_evidence",
    "attributes_for_entity",
    "history_for",
    "link_evidence",
    "record_revision",
    "relationships_for_task",
    "resolve_contradiction",
    "set_verification",
    "source_context",
    "task_summary",
    "unlink_evidence",
    "update_claim",
]
