"""Security engine orchestration.

One function evaluates a generated artifact: classification, sensitive detection,
audience disclosure, full-file inspection, CES verification and the release gate. It
persists masked findings and the decision, then updates the artifact's security state.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.ces_models import EvidenceRecord
from ...db.security_models import (
    ClassificationAssignment,
    DisclosureDecisionRecord,
    SecurityFinding,
    SecurityGateResult,
)
from ...ids import new_id
from ..events.service import EventType, emit
from . import audit
from .classification import POLICY_VERSION, classify_text, max_classification, normalise, to_base
from .detection import redact_text, scan_text
from .disclosure import (
    audience_for_deliverable,
)
from .disclosure import (
    evaluate as evaluate_disclosure,
)
from .gate import GateDecision, evaluate_gate
from .inspection import InspectionFinding, InspectionResult, inspect_bytes, inspect_filename
from .untrusted import scan_instruction_signals
from .verification import VerificationResult, verify_content


def _loads(raw: str | None, fallback: Any) -> Any:
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return fallback


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def content_text(content: dict[str, Any] | None) -> str:
    """Flatten any strings in structured content for scanning. Bounded."""
    pieces: list[str] = []

    def walk(value: Any, depth: int = 0) -> None:
        if depth > 8 or len(pieces) > 4000:
            return
        if isinstance(value, str):
            if value.strip():
                pieces.append(value)
        elif isinstance(value, dict):
            for key, item in value.items():
                if key not in {"metadata", "created_at", "updated_at"}:
                    walk(item, depth + 1)
        elif isinstance(value, list):
            for item in value[:500]:
                walk(item, depth + 1)

    walk(content or {})
    return "\n".join(pieces)[:2_000_000]


def record_classification(
    session: Session,
    *,
    project_id: str | None,
    resource_type: str,
    resource_id: str,
    classification: str,
    previous: str,
    source: str,
    actor: str,
    reason: str,
) -> ClassificationAssignment:
    row = ClassificationAssignment(
        id=new_id("cls"),
        project_id=project_id,
        resource_type=resource_type,
        resource_id=resource_id,
        classification=classification,
        previous_classification=previous,
        source=source,
        actor=actor,
        reason=reason[:500],
        policy_version=POLICY_VERSION,
    )
    session.add(row)
    return row


def record_findings(
    session: Session,
    *,
    project_id: str,
    task_id: str | None,
    resource_type: str,
    resource_id: str,
    findings: list[Any],
) -> list[SecurityFinding]:
    rows: list[SecurityFinding] = []
    for finding in findings:
        row = SecurityFinding(
            id=new_id("scf"),
            project_id=project_id,
            task_id=task_id,
            resource_type=resource_type,
            resource_id=resource_id,
            category=finding.category,
            severity=finding.severity,
            location=finding.location[:200],
            method=finding.method[:60],
            confidence=float(finding.confidence),
            classification=finding.classification,
            action=finding.action,
            status="open",
            masked_value=(finding.masked_value or "")[:160],
            policy_version=POLICY_VERSION,
        )
        session.add(row)
        rows.append(row)
    return rows


def evaluate_artifact(
    session: Session,
    *,
    artifact: Any,
    data: bytes,
    content: dict[str, Any] | None,
    audience_config: str,
    actor: str = "prf_local",
    block_on_incomplete: bool = False,
    evidence_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Run every security check for one generated file and persist the decision."""
    audience = audience_for_deliverable(audience_config)
    inspection: InspectionResult = inspect_bytes(artifact.format, data)
    inspection.findings.extend(inspect_filename(artifact.filename))

    body_text = content_text(content)
    combined_text = "\n".join(part for part in (body_text, inspection.text) if part)
    detected = scan_text(combined_text)
    declared_base = "PUBLIC" if audience == "PUBLIC" else "INTERNAL"
    classification_decision = classify_text(
        combined_text,
        current=declared_base,
        source="detection",
    )
    cited_ids = evidence_ids if evidence_ids is not None else artifact_evidence_ids(session, artifact)
    evidence_classification = (
        max_classification(*[effective_evidence_classification(row, audience) for row in evidence_rows(session, cited_ids)])
        if cited_ids
        else "PUBLIC"
    )
    classification = max_classification(
        classification_decision.classification,
        evidence_classification,
        *[item.classification for item in inspection.findings],
    )

    inspection.findings.extend(
        InspectionFinding(
            category=item.category,
            location="content",
            method=item.method,
            confidence=item.confidence,
            classification=item.classification,
            action=item.action,
            masked_value=item.masked_value,
            severity="high" if item.action == "BLOCK" else "medium",
        )
        for item in detected
    )

    disclosure = evaluate_disclosure(
        combined_text,
        audience=audience,
        classification=classification,
        resource_type="artifact",
        resource_id=artifact.id,
        detections=detected,
    )
    verification: VerificationResult = verify_content(
        session,
        project_id=artifact.project_id,
        task_id=artifact.task_id,
        content=content or {},
    )

    blocking_findings = sum(1 for item in inspection.findings if item.action == "BLOCK")
    review_findings = sum(1 for item in inspection.findings if item.action in {"REDACT", "GENERALISE", "ESCALATE"})
    integrity_ok = hashlib.sha256(data).hexdigest() == artifact.content_sha256
    injection_detected = bool(scan_instruction_signals(combined_text))

    decision: GateDecision = evaluate_gate(
        authorized=True,
        project_access=True,
        audience=audience,
        classification=classification,
        disclosure_action=disclosure.action,
        inspection=inspection,
        verification=verification,
        integrity_ok=integrity_ok,
        blocking_findings=blocking_findings,
        review_findings=review_findings,
        approval_status="NOT_REQUIRED",
        block_on_incomplete=block_on_incomplete,
        injection_detected=injection_detected,
    )

    rows = record_findings(
        session,
        project_id=artifact.project_id,
        task_id=artifact.task_id,
        resource_type="artifact",
        resource_id=artifact.id,
        findings=inspection.findings,
    )
    record_classification(
        session,
        project_id=artifact.project_id,
        resource_type="artifact",
        resource_id=artifact.id,
        classification=classification,
        previous=declared_base,
        source="detection",
        actor=actor,
        reason="Classification from deterministic detection and cited evidence.",
    )
    disclosure_row = DisclosureDecisionRecord(
        id=new_id("dsc"),
        project_id=artifact.project_id,
        task_id=artifact.task_id,
        resource_type="artifact",
        resource_id=artifact.id,
        audience=audience,
        classification=classification,
        action=disclosure.action,
        reason=disclosure.reason[:500],
        categories_json=_dumps(list(disclosure.categories)),
        policy_version=POLICY_VERSION,
    )
    session.add(disclosure_row)

    gate_row = SecurityGateResult(
        id=new_id("sgt"),
        project_id=artifact.project_id,
        task_id=artifact.task_id,
        resource_type="artifact",
        resource_id=artifact.id,
        transformation_id=artifact.request_id,
        audience=audience,
        classification=classification,
        outcome=decision.outcome,
        release_blocked=decision.release_blocked,
        checks_json=_dumps([item.as_dict() for item in decision.checks]),
        blocking_reasons_json=_dumps(decision.blocking_reasons),
        review_reasons_json=_dumps(decision.review_reasons),
        finding_ids_json=_dumps([row.id for row in rows]),
        inspection_json=_dumps(inspection.as_dict()),
        verification_json=_dumps(verification.as_dict()),
        policy_version=POLICY_VERSION,
        actor=actor,
    )
    session.add(gate_row)

    artifact.security_status = decision.outcome
    artifact.security_json = _dumps(
        {
            "outcome": decision.outcome,
            "release_blocked": decision.release_blocked,
            "audience": audience,
            "classification": classification,
            "disclosure_action": disclosure.action,
            "checks": [item.as_dict() for item in decision.checks],
            "blocking_reasons": decision.blocking_reasons,
            "review_reasons": decision.review_reasons,
            "inspection": inspection.as_dict(),
            "verification": verification.as_dict(),
            "gate_id": gate_row.id,
            "content_sha256": getattr(artifact, "content_sha256", None),
            "policy_version": POLICY_VERSION,
        }
    )
    session.flush()

    audit.record(
        session,
        action="security.gate.evaluated",
        resource_type="artifact",
        resource_id=artifact.id,
        payload={
            "artifact_id": artifact.id,
            "transformation_id": artifact.request_id,
            "outcome": decision.outcome,
            "release_blocked": decision.release_blocked,
            "classification": classification,
            "audience": audience,
            "finding_count": len(rows),
            "blocking_findings": blocking_findings,
            "inspection_status": inspection.status,
            "verification_status": verification.status,
            "policy_version": POLICY_VERSION,
        },
        actor=actor,
    )
    emit(
        session,
        EventType.SECURITY_GATE_EVALUATED,
        task_id=artifact.task_id,
        payload={
            "artifact_id": artifact.id,
            "transformation_id": artifact.request_id,
            "outcome": decision.outcome,
            "release_blocked": decision.release_blocked,
            "finding_count": len(rows),
        },
    )
    return {
        "outcome": decision.outcome,
        "release_blocked": decision.release_blocked,
        "classification": classification,
        "audience": audience,
        "disclosure_action": disclosure.action,
        "gate_id": gate_row.id,
        "inspection_status": inspection.status,
        "verification_status": verification.status,
        "finding_count": len(rows),
        "blocking_findings": blocking_findings,
        "review_findings": review_findings,
    }


def effective_evidence_classification(row: Any, audience: str) -> str:
    """Return effective classification for an evidence row under ``audience``."""
    classification = str(getattr(row, "classification", None) or "INTERNAL")
    source = str(getattr(row, "classification_source", None) or "default")
    if (audience or "").strip().upper() == "PUBLIC" and source == "default" and classification == "INTERNAL":
        return "PUBLIC"
    return classification


def evidence_rows(session: Session, evidence_ids: list[str]) -> list[EvidenceRecord]:
    if not evidence_ids:
        return []
    return list(
        session.execute(
            select(EvidenceRecord).where(EvidenceRecord.id.in_(evidence_ids))
        ).scalars()
    )


def artifact_evidence_ids(session: Session, artifact: Any) -> list[str]:
    """Read the cited evidence ids from the stored content version."""
    version_id = getattr(artifact, "content_version_id", None)
    if not version_id:
        return []
    from ...db.models import DeliverableVersion

    version = session.get(DeliverableVersion, version_id)
    if version is None:
        return []
    content = _loads(version.content_json, {})
    if not isinstance(content, dict):
        return []
    ids: list[str] = []
    for section in content.get("sections") or []:
        if not isinstance(section, dict):
            continue
        for block in section.get("blocks") or []:
            if isinstance(block, dict):
                for identifier in block.get("evidence_ids") or []:
                    if str(identifier) not in ids:
                        ids.append(str(identifier))
    return ids


def gate_for_artifact(session: Session, artifact_id: str) -> SecurityGateResult | None:
    return session.execute(
        select(SecurityGateResult)
        .where(SecurityGateResult.resource_type == "artifact", SecurityGateResult.resource_id == artifact_id)
        .order_by(SecurityGateResult.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def artifact_security_summary(artifact: Any) -> dict[str, Any]:
    payload = _loads(getattr(artifact, "security_json", "{}"), {})
    return payload if isinstance(payload, dict) else {}


RELEASE_BLOCKED_STATES = frozenset({"FAIL", "BLOCKED"})


def release_block_reason(
    artifact: Any, *, strict_incomplete: bool = False, expected_audience: str | None = None
) -> str | None:
    """Return why this file may not be released, or ``None`` when it may.

    A stored decision is valid only for the exact file, audience and policy version it
    evaluated. This function compares all three, so a changed file, a changed audience
    or a changed policy cannot inherit an earlier pass.
    """
    status = str(getattr(artifact, "security_status", "PENDING") or "PENDING")
    payload = artifact_security_summary(artifact)
    if status in RELEASE_BLOCKED_STATES:
        return "blocked"
    if status == "PENDING":
        return "pending"
    if not payload.get("gate_id"):
        # A state without a persisted decision is not a verified release.
        return "pending"
    if payload.get("policy_version") != POLICY_VERSION:
        return "stale"
    if expected_audience and payload.get("audience") != expected_audience:
        return "stale"
    inspected_hash = payload.get("content_sha256")
    if not inspected_hash or inspected_hash != getattr(artifact, "content_sha256", None):
        return "stale"
    if bool(payload.get("release_blocked")):
        return "blocked"
    if status == "INCOMPLETE" and strict_incomplete:
        return "incomplete"
    return None


def classify_text_request(
    text: str,
    *,
    current: str = "INTERNAL",
    source: str = "detection",
) -> dict[str, Any]:
    decision = classify_text(text, current=current, source=source)
    detections = scan_text(text)
    sanitised, report = redact_text(text, detections)
    return {
        "classification": decision.classification,
        "base_classification": to_base(decision.classification),
        "previous_classification": decision.previous,
        "source": decision.source,
        "accepted": decision.accepted,
        "requires_review": decision.requires_review,
        "reason": decision.reason,
        "detections": [item.as_dict() for item in detections],
        "redaction_report": report,
        "redacted_preview": sanitised[:2000],
        "policy_version": POLICY_VERSION,
    }


def disclosure_preview(text: str, *, audience: str, classification: str = "INTERNAL") -> dict[str, Any]:
    decision = evaluate_disclosure(text, audience=audience, classification=normalise(classification))
    return decision.as_dict()
