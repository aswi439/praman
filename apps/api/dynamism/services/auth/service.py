"""Authentication, supervisor account CRUD, and admin approval workflow for supervisor exports."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db.auth_models import AuthSession, SupervisorReviewRequest, UserAccount
from ...db.deliverable_models import Artifact, TransformationRequest
from ...db.models import (
    ApprovalRecord,
    Deliverable,
    DeliverableVersion,
    IngestionSource,
    Project,
    ReviewSession,
    Task,
)
from ...errors import DynamismError, ErrorCode
from ...ids import new_id
from ..events.service import emit
from ..security import audit
from ..security import service as security_service
from ..security.policy import Action, PolicyEnforcer, Role

DEFAULT_ADMIN_ID = "usr_admin_local"
DEFAULT_ADMIN_NAME = "Workspace Admin"
DEFAULT_ADMIN_EMP_ID = "ADM-001"
DEFAULT_ADMIN_USER_ID = "admin"
DEFAULT_AUTHOR_ID = "usr_author_local"
DEFAULT_AUTHOR_NAME = "Demo Author"
DEFAULT_AUTHOR_EMP_ID = "AUT-001"
DEFAULT_AUTHOR_USER_ID = "author"
DEFAULT_REVIEWER_ID = "usr_reviewer_local"
DEFAULT_REVIEWER_NAME = "Demo Reviewer"
DEFAULT_REVIEWER_EMP_ID = "REV-001"
DEFAULT_REVIEWER_USER_ID = "reviewer"
SUPPORTED_LOGIN_ROLES = {"admin", "author", "reviewer", "supervisor"}
SESSION_COOKIE_NAME = "dynamism_session"
SESSION_TTL_DAYS = 7
PBKDF2_ITERATIONS = 120_000


def _now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _iso(value: datetime | None) -> str | None:
    utc = _as_utc(value)
    return utc.isoformat().replace("+00:00", "Z") if utc else None


def _loads(raw: str | None, fallback: Any) -> Any:
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return fallback


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    if not password or len(password) < 4:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Invalid password",
            "Password must contain at least 4 characters.",
        )
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return (
        f"pbkdf2_sha256${PBKDF2_ITERATIONS}$"
        f"{base64.urlsafe_b64encode(salt).decode('ascii')}$"
        f"{base64.urlsafe_b64encode(digest).decode('ascii')}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_raw, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_raw)
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_b64.encode("ascii"))
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def account_to_dict(account: UserAccount, *, review_counts: dict[str, int] | None = None) -> dict[str, Any]:
    counts = review_counts or {"total": 0, "pending": 0, "approved": 0, "rejected": 0}
    return {
        "id": account.id,
        "role": account.role,
        "name": account.name,
        "emp_id": account.emp_id,
        "user_id": account.user_id,
        "status": account.status,
        "created_by": account.created_by,
        "created_at": _iso(account.created_at),
        "updated_at": _iso(account.updated_at),
        "last_login_at": _iso(account.last_login_at),
        "review_counts": counts,
    }


def ensure_default_admin(session: Session) -> UserAccount:
    existing = session.execute(
        select(UserAccount).where(UserAccount.role == "admin").limit(1)
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    by_user = session.execute(
        select(UserAccount).where(UserAccount.user_id == DEFAULT_ADMIN_USER_ID).limit(1)
    ).scalar_one_or_none()
    if by_user is not None:
        return by_user
    default_pw = os.environ.get("DYNAMISM_ADMIN_DEFAULT_PASSWORD") or "admin123"
    now = _now()
    admin = UserAccount(
        id=DEFAULT_ADMIN_ID,
        role="admin",
        name=DEFAULT_ADMIN_NAME,
        emp_id=DEFAULT_ADMIN_EMP_ID,
        user_id=DEFAULT_ADMIN_USER_ID,
        password_hash=hash_password(default_pw),
        status="active",
        created_by="system",
        created_at=now,
        updated_at=now,
    )
    session.add(admin)
    session.flush()
    return admin


def ensure_default_accounts(session: Session) -> dict[str, UserAccount]:
    """Ensure local demo admin, author, and reviewer accounts exist (PBKDF2 hashed)."""
    admin = ensure_default_admin(session)
    now = _now()

    def _ensure_role(
        *,
        acct_id: str,
        role: str,
        name: str,
        emp_id: str,
        user_id: str,
        env_var: str,
        fallback_pw: str,
    ) -> UserAccount:
        existing = session.execute(
            select(UserAccount).where(UserAccount.user_id == user_id).limit(1)
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        row = UserAccount(
            id=acct_id,
            role=role,
            name=name,
            emp_id=emp_id,
            user_id=user_id,
            password_hash=hash_password(os.environ.get(env_var) or fallback_pw),
            status="active",
            created_by="system",
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        return row

    author = _ensure_role(
        acct_id=DEFAULT_AUTHOR_ID,
        role="author",
        name=DEFAULT_AUTHOR_NAME,
        emp_id=DEFAULT_AUTHOR_EMP_ID,
        user_id=DEFAULT_AUTHOR_USER_ID,
        env_var="DYNAMISM_AUTHOR_DEFAULT_PASSWORD",
        fallback_pw="author123",
    )
    reviewer = _ensure_role(
        acct_id=DEFAULT_REVIEWER_ID,
        role="reviewer",
        name=DEFAULT_REVIEWER_NAME,
        emp_id=DEFAULT_REVIEWER_EMP_ID,
        user_id=DEFAULT_REVIEWER_USER_ID,
        env_var="DYNAMISM_REVIEWER_DEFAULT_PASSWORD",
        fallback_pw="reviewer123",
    )
    return {"admin": admin, "author": author, "reviewer": reviewer}


def login_account(
    session: Session,
    *,
    user_id: str,
    password: str,
    expected_role: str | None = None,
) -> tuple[UserAccount, str]:
    ensure_default_accounts(session)
    normalized_user = (user_id or "").strip().lower()
    if not normalized_user or not password:
        raise DynamismError(
            ErrorCode.UNAUTHORIZED,
            401,
            "Invalid credentials",
            "Enter both a User ID and password.",
        )
    account = session.execute(
        select(UserAccount).where(UserAccount.user_id == normalized_user)
    ).scalar_one_or_none()
    if account is None or not verify_password(password, account.password_hash):
        emit(
            session,
            "auth.login_failed",
            payload={
                "user_id": normalized_user[:80],
                "role": "unknown",
                "action": "auth.login_failed",
                "timestamp": _iso(_now()),
            },
        )
        session.commit()
        raise DynamismError(
            ErrorCode.UNAUTHORIZED,
            401,
            "Invalid credentials",
            "The User ID or password is incorrect.",
        )
    if account.status != "active":
        raise DynamismError(
            ErrorCode.FORBIDDEN,
            403,
            "Account disabled",
            "This account is currently disabled by an administrator.",
        )
    if expected_role:
        exp = expected_role.strip().lower()
        compatible = (
            account.role == exp
            or (exp == "author" and account.role == "supervisor")
            or (exp == "supervisor" and account.role == "author")
        )
        if exp in SUPPORTED_LOGIN_ROLES and not compatible:
            target_label = account.role.capitalize()
            raise DynamismError(
                ErrorCode.FORBIDDEN,
                403,
                "Wrong portal card",
                f"This account belongs to the {target_label} portal. Use the {target_label} login card.",
            )

    raw_token = secrets.token_urlsafe(32)
    now = _now()
    auth_session = AuthSession(
        id=new_id("ses"),
        token_hash=_token_digest(raw_token),
        user_account_id=account.id,
        created_at=now,
        expires_at=now + timedelta(days=SESSION_TTL_DAYS),
    )
    account.last_login_at = now
    session.add(auth_session)
    session.flush()
    payload = {
        "user_id": account.user_id,
        "actor_id": account.id,
        "emp_id": account.emp_id,
        "role": account.role,
        "action": f"auth.login.{account.role}",
        "timestamp": _iso(now),
    }
    audit.record(
        session,
        action=f"auth.login.{account.role}",
        resource_type="user_account",
        resource_id=account.id,
        payload=payload,
        actor=account.id,
    )
    emit(session, "auth.login", payload=payload)
    return account, raw_token


def resolve_session_token(session: Session, raw_token: str | None) -> UserAccount | None:
    if not raw_token or not raw_token.strip():
        return None
    digest = _token_digest(raw_token.strip())
    auth_session = session.execute(
        select(AuthSession).where(AuthSession.token_hash == digest)
    ).scalar_one_or_none()
    if auth_session is None or auth_session.revoked_at is not None:
        return None
    expires_at = _as_utc(auth_session.expires_at)
    if expires_at is None or expires_at <= _now():
        return None
    account = session.get(UserAccount, auth_session.user_account_id)
    if account is None or account.status != "active":
        return None
    return account


def logout_session(session: Session, raw_token: str | None) -> None:
    if not raw_token or not raw_token.strip():
        return
    digest = _token_digest(raw_token.strip())
    auth_session = session.execute(
        select(AuthSession).where(AuthSession.token_hash == digest)
    ).scalar_one_or_none()
    if auth_session is not None and auth_session.revoked_at is None:
        now = _now()
        auth_session.revoked_at = now
        account = session.get(UserAccount, auth_session.user_account_id)
        session.flush()
        payload = {
            "user_id": account.user_id if account else auth_session.user_account_id,
            "role": account.role if account else "unknown",
            "action": "auth.logout",
            "timestamp": _iso(now),
        }
        audit.record(
            session,
            action="auth.logout",
            resource_type="user_account",
            resource_id=auth_session.user_account_id,
            payload=payload,
            actor=auth_session.user_account_id,
        )
        emit(session, "auth.logout", payload=payload)


def require_admin(enforcer: PolicyEnforcer) -> None:
    if enforcer.principal.role != Role.ADMINISTRATOR.value:
        raise DynamismError(
            ErrorCode.FORBIDDEN,
            403,
            "Administrator access required",
            "Only an administrator may perform this action.",
        )


def list_supervisors(session: Session, enforcer: PolicyEnforcer) -> list[dict[str, Any]]:
    require_admin(enforcer)
    rows = list(
        session.execute(
            select(UserAccount)
            .where(UserAccount.role == "supervisor")
            .order_by(UserAccount.created_at.desc())
        ).scalars()
    )
    req_rows = list(
        session.execute(
            select(
                SupervisorReviewRequest.supervisor_account_id,
                SupervisorReviewRequest.status,
                func.count(SupervisorReviewRequest.id),
            ).group_by(SupervisorReviewRequest.supervisor_account_id, SupervisorReviewRequest.status)
        ).all()
    )
    counts_by_sup: dict[str, dict[str, int]] = {}
    for sup_id, status_val, cnt in req_rows:
        bucket = counts_by_sup.setdefault(sup_id, {"total": 0, "pending": 0, "approved": 0, "rejected": 0})
        bucket["total"] += int(cnt)
        key = str(status_val or "").lower()
        if key in bucket:
            bucket[key] += int(cnt)
    return [account_to_dict(row, review_counts=counts_by_sup.get(row.id)) for row in rows]


def create_supervisor(
    session: Session,
    enforcer: PolicyEnforcer,
    *,
    name: str,
    emp_id: str,
    user_id: str,
    password: str,
) -> UserAccount:
    require_admin(enforcer)
    clean_name = " ".join((name or "").split()).strip()
    clean_emp_id = (emp_id or "").strip().upper()
    clean_user_id = (user_id or "").strip().lower()
    if not clean_name or len(clean_name) > 120:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid name", "Provide the supervisor's full name.")
    if not clean_emp_id or len(clean_emp_id) > 60:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid Emp ID", "Provide a valid Employee ID.")
    if not clean_user_id or len(clean_user_id) < 3 or len(clean_user_id) > 80 or " " in clean_user_id:
        raise DynamismError(
            ErrorCode.VALIDATION_FAILED,
            422,
            "Invalid User ID",
            "User ID must be 3-80 characters without spaces.",
        )

    dup_user = session.execute(
        select(UserAccount).where(UserAccount.user_id == clean_user_id)
    ).scalar_one_or_none()
    if dup_user is not None:
        raise DynamismError(
            ErrorCode.CONFLICT,
            409,
            "User ID already exists",
            f"A user account with User ID '{clean_user_id}' already exists.",
        )
    dup_emp = session.execute(
        select(UserAccount).where(func.upper(UserAccount.emp_id) == clean_emp_id)
    ).scalar_one_or_none()
    if dup_emp is not None:
        raise DynamismError(
            ErrorCode.CONFLICT,
            409,
            "Employee ID already exists",
            f"A user account with Emp ID '{clean_emp_id}' already exists.",
        )

    now = _now()
    supervisor = UserAccount(
        id=new_id("usr"),
        role="supervisor",
        name=clean_name,
        emp_id=clean_emp_id,
        user_id=clean_user_id,
        password_hash=hash_password(password),
        status="active",
        created_by=enforcer.principal.id,
        created_at=now,
        updated_at=now,
    )
    session.add(supervisor)
    session.flush()
    audit.record(
        session,
        action="supervisor.created",
        resource_type="user_account",
        resource_id=supervisor.id,
        payload={
            "emp_id": supervisor.emp_id,
            "user_id": supervisor.user_id,
            "role": supervisor.role,
            "action": "supervisor.created",
            "timestamp": _iso(now),
        },
        actor=enforcer.principal.id,
    )
    emit(
        session,
        "supervisor.created",
        payload={
            "emp_id": supervisor.emp_id,
            "user_id": enforcer.principal.id,
            "target_user_id": supervisor.user_id,
            "role": enforcer.principal.role,
            "action": "supervisor.created",
            "timestamp": _iso(now),
        },
    )
    return supervisor


def update_supervisor(
    session: Session,
    enforcer: PolicyEnforcer,
    supervisor_id: str,
    *,
    name: str | None = None,
    emp_id: str | None = None,
    status: str | None = None,
    password: str | None = None,
) -> UserAccount:
    require_admin(enforcer)
    supervisor = session.get(UserAccount, supervisor_id)
    if supervisor is None or supervisor.role != "supervisor":
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Supervisor not found", "That supervisor account does not exist.")
    if name is not None and name.strip():
        supervisor.name = " ".join(name.split()).strip()[:120]
    if emp_id is not None and emp_id.strip():
        clean_emp = emp_id.strip().upper()
        other = session.execute(
            select(UserAccount).where(func.upper(UserAccount.emp_id) == clean_emp, UserAccount.id != supervisor.id)
        ).scalar_one_or_none()
        if other is not None:
            raise DynamismError(ErrorCode.CONFLICT, 409, "Employee ID already exists", f"Emp ID '{clean_emp}' is in use.")
        supervisor.emp_id = clean_emp
    if status is not None:
        normalized_status = status.strip().lower()
        if normalized_status not in {"active", "disabled"}:
            raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid status", "Status must be active or disabled.")
        supervisor.status = normalized_status
        if normalized_status == "disabled":
            now = _now()
            sessions = list(
                session.execute(
                    select(AuthSession).where(AuthSession.user_account_id == supervisor.id, AuthSession.revoked_at.is_(None))
                ).scalars()
            )
            for item in sessions:
                item.revoked_at = now
    if password is not None and password.strip():
        supervisor.password_hash = hash_password(password.strip())
    supervisor.updated_at = _now()
    session.flush()
    audit.record(
        session,
        action="supervisor.updated",
        resource_type="user_account",
        resource_id=supervisor.id,
        payload={
            "status": supervisor.status,
            "emp_id": supervisor.emp_id,
            "role": supervisor.role,
            "action": "supervisor.updated",
            "timestamp": _iso(supervisor.updated_at),
        },
        actor=enforcer.principal.id,
    )
    emit(
        session,
        "supervisor.updated",
        payload={
            "emp_id": supervisor.emp_id,
            "user_id": enforcer.principal.id,
            "target_user_id": supervisor.user_id,
            "role": enforcer.principal.role,
            "status": supervisor.status,
            "action": "supervisor.updated",
            "timestamp": _iso(supervisor.updated_at),
        },
    )
    return supervisor


def _collect_transformation_security(
    session: Session,
    request: TransformationRequest,
) -> dict[str, Any]:
    artifacts = list(
        session.execute(
            select(Artifact)
            .where(Artifact.request_id == request.id)
            .order_by(Artifact.created_at.asc())
        ).scalars()
    )
    reasons: list[str] = []
    highest_outcome = "PASS"
    severity_rank = {"PASS": 0, "NEEDS_REVIEW": 1, "INCOMPLETE": 2, "FAIL": 3, "BLOCKED": 4}
    for art in artifacts:
        summary = security_service.artifact_security_summary(art)
        outcome = str(summary.get("outcome") or getattr(art, "security_status", "PENDING") or "PENDING").upper()
        if severity_rank.get(outcome, 1) > severity_rank.get(highest_outcome, 0):
            highest_outcome = outcome
        for r in summary.get("blocking_reasons") or []:
            if r and str(r) not in reasons:
                reasons.append(str(r))
        for r in summary.get("review_reasons") or []:
            if r and str(r) not in reasons:
                reasons.append(str(r))
        block_reason = security_service.release_block_reason(art, strict_incomplete=False)
        if block_reason and not reasons:
            reasons.append(f"Security check status is '{outcome}' ({block_reason}).")
    needs_review = highest_outcome != "PASS" or bool(reasons)
    return {
        "needs_admin_review": needs_review,
        "security_outcome": highest_outcome if artifacts else "PENDING",
        "reasons": reasons,
        "artifacts": artifacts,
    }


def supervisor_security_assessment(
    session: Session,
    artifact: Artifact,
    *,
    expected_audience: str | None = None,
) -> dict[str, Any]:
    summary = security_service.artifact_security_summary(artifact)
    outcome = str(summary.get("outcome") or getattr(artifact, "security_status", "PENDING") or "PENDING").upper()
    block_reason = security_service.release_block_reason(
        artifact,
        strict_incomplete=False,
        expected_audience=expected_audience,
    )
    blocking_reasons = [str(x) for x in (summary.get("blocking_reasons") or []) if x]
    review_reasons = [str(x) for x in (summary.get("review_reasons") or []) if x]
    reasons = list(dict.fromkeys([*blocking_reasons, *review_reasons]))
    needs_admin_review = bool(
        block_reason is not None
        or outcome in {"BLOCKED", "FAIL", "NEEDS_REVIEW", "INCOMPLETE", "PENDING"}
        or reasons
    )
    if needs_admin_review and not reasons:
        reasons = [f"Security gate outcome is {outcome} ({block_reason or 'admin clearance required'})."]

    admin_approved = is_admin_approved_for_artifact(session, artifact)
    return {
        "needs_admin_review": needs_admin_review,
        "admin_approved": admin_approved,
        "supervisor_can_download": (not needs_admin_review) or admin_approved,
        "security_outcome": outcome,
        "reasons": reasons,
    }


def is_admin_approved_for_artifact(session: Session, artifact: Artifact) -> bool:
    if getattr(artifact, "content_version_id", None):
        version = session.get(DeliverableVersion, artifact.content_version_id)
        if version is not None and version.status in {"APPROVED", "EXPORT_READY", "DOWNLOADED"}:
            return True
    rows = list(
        session.execute(
            select(SupervisorReviewRequest)
            .where(SupervisorReviewRequest.transformation_id == artifact.request_id)
            .where(SupervisorReviewRequest.status == "APPROVED")
        ).scalars()
    )
    for row in rows:
        if row.artifact_id is None or row.artifact_id == artifact.id:
            return True
        if getattr(artifact, "content_version_id", None) and row.version_id == artifact.content_version_id:
            return True
    return False


def review_request_to_dict(session: Session, row: SupervisorReviewRequest) -> dict[str, Any]:
    project = session.get(Project, row.project_id)
    tr = session.get(TransformationRequest, row.transformation_id)
    reasons = _loads(row.security_reasons_json, [])
    if not isinstance(reasons, list):
        reasons = []
    return {
        "id": row.id,
        "project_id": row.project_id,
        "project_name": project.name if project else row.project_id,
        "task_id": row.task_id,
        "transformation_id": row.transformation_id,
        "transformation_status": tr.status if tr else None,
        "version_id": row.version_id,
        "artifact_id": row.artifact_id,
        "deliverable_name": row.deliverable_name or (tr.request_text[:80] if tr and tr.request_text else "Transformation output"),
        "output_format": row.output_format,
        "supervisor_account_id": row.supervisor_account_id,
        "supervisor_name": row.supervisor_name,
        "supervisor_emp_id": row.supervisor_emp_id,
        "supervisor_user_id": row.supervisor_user_id,
        "status": row.status,
        "security_outcome": row.security_outcome,
        "security_reasons": [str(item) for item in reasons],
        "request_note": row.request_note,
        "decision_note": row.decision_note,
        "decided_by": row.decided_by,
        "decided_at": _iso(row.decided_at),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def create_review_request(
    session: Session,
    enforcer: PolicyEnforcer,
    *,
    transformation_id: str,
    version_id: str | None = None,
    artifact_id: str | None = None,
    request_note: str = "",
) -> SupervisorReviewRequest:
    tr = session.get(TransformationRequest, transformation_id)
    if tr is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Transformation not found", "The transformation does not exist.")
    enforcer.enforce(Action.TASK_READ, project_id=tr.project_id)

    # Identify supervisor account cleanly
    sup_account = session.get(UserAccount, enforcer.principal.id)
    if sup_account is None:
        # Local or principal registry caller: resolve creator metadata or default admin fallback
        cfg = _loads(tr.config_json, {})
        meta = cfg.get("_created_by") if isinstance(cfg, dict) else None
        if isinstance(meta, dict) and meta.get("id"):
            sup_account = session.get(UserAccount, str(meta["id"]))
    if sup_account is None:
        sup_account = ensure_default_admin(session)

    # Return active pending request if one already exists for this transformation/artifact
    existing_stmt = (
        select(SupervisorReviewRequest)
        .where(SupervisorReviewRequest.transformation_id == tr.id)
        .where(SupervisorReviewRequest.status == "PENDING")
        .order_by(SupervisorReviewRequest.created_at.desc())
        .limit(1)
    )
    existing = session.execute(existing_stmt).scalar_one_or_none()
    if existing is not None:
        if request_note.strip():
            existing.request_note = request_note.strip()[:2000]
            existing.updated_at = _now()
            session.flush()
        return existing

    sec_info = _collect_transformation_security(session, tr)
    outputs = sorted(tr.outputs, key=lambda o: o.ordinal)
    artifacts: list[Artifact] = sec_info["artifacts"]
    chosen_art = (
        next((a for a in artifacts if a.id == artifact_id), None)
        if artifact_id
        else (artifacts[0] if artifacts else None)
    )
    chosen_version = (
        version_id
        or (chosen_art.content_version_id if chosen_art else None)
        or (outputs[0].content_version_id if outputs else None)
    )
    deliv_names = ", ".join(dict.fromkeys(o.deliverable_name for o in outputs if o.deliverable_name))
    formats = ", ".join(dict.fromkeys(a.format.upper() for a in artifacts if a.format))
    reasons = sec_info["reasons"] or [
        "Supervisor requested admin security clearance prior to PDF/output download."
    ]

    now = _now()
    row = SupervisorReviewRequest(
        id=new_id("srv"),
        project_id=tr.project_id,
        task_id=tr.task_id,
        transformation_id=tr.id,
        version_id=chosen_version,
        artifact_id=chosen_art.id if chosen_art else artifact_id,
        deliverable_name=deliv_names or (tr.request_text[:120] or tr.id),
        output_format=formats or (chosen_art.format.upper() if chosen_art else "PDF"),
        supervisor_account_id=sup_account.id,
        supervisor_name=sup_account.name,
        supervisor_emp_id=sup_account.emp_id,
        supervisor_user_id=sup_account.user_id,
        status="PENDING",
        security_outcome=str(sec_info["security_outcome"]),
        security_reasons_json=_dumps(reasons),
        request_note=(request_note or "").strip()[:2000],
        decision_note="",
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.flush()
    emit(
        session,
        event_type="review.supervisor_requested",
        task_id=tr.task_id,
        payload={
            "review_request_id": row.id,
            "transformation_id": tr.id,
            "supervisor_name": row.supervisor_name,
            "supervisor_emp_id": row.supervisor_emp_id,
            "security_outcome": row.security_outcome,
        },
    )
    audit.record(
        session,
        action="supervisor_review.requested",
        resource_type="supervisor_review_request",
        resource_id=row.id,
        payload={
            "transformation_id": tr.id,
            "project_id": tr.project_id,
            "supervisor_emp_id": row.supervisor_emp_id,
        },
        actor=enforcer.principal.id,
    )
    return row


def list_review_requests(
    session: Session,
    enforcer: PolicyEnforcer,
    *,
    status: str | None = None,
    supervisor_id: str | None = None,
    project_id: str | None = None,
    transformation_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    enforcer.enforce(Action.TASK_READ)
    stmt = select(SupervisorReviewRequest).order_by(SupervisorReviewRequest.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(SupervisorReviewRequest.status == status.strip().upper())
    if supervisor_id:
        stmt = stmt.where(SupervisorReviewRequest.supervisor_account_id == supervisor_id.strip())
    if project_id:
        stmt = stmt.where(SupervisorReviewRequest.project_id == project_id.strip())
    if transformation_id:
        stmt = stmt.where(SupervisorReviewRequest.transformation_id == transformation_id.strip())
    rows = list(session.execute(stmt).scalars())
    return [review_request_to_dict(session, row) for row in rows]


def get_review_request_detail(
    session: Session,
    request_id: str,
    enforcer: PolicyEnforcer,
) -> dict[str, Any]:
    row = session.get(SupervisorReviewRequest, request_id)
    if row is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Review request not found", "That supervisor review request does not exist.")
    enforcer.enforce(Action.TASK_READ, project_id=row.project_id)

    from ..deliverables import service as deliverables_service

    tr = session.get(TransformationRequest, row.transformation_id)
    task = session.get(Task, row.task_id)
    project = session.get(Project, row.project_id)
    sources = list(
        session.execute(
            select(IngestionSource)
            .where(IngestionSource.task_id == row.task_id)
            .order_by(IngestionSource.created_at.asc())
        ).scalars()
    )
    artifacts = list(
        session.execute(
            select(Artifact)
            .where(Artifact.request_id == row.transformation_id)
            .order_by(Artifact.created_at.asc())
        ).scalars()
    )
    version_ids = sorted(
        {
            vid
            for vid in [
                row.version_id,
                *[a.content_version_id for a in artifacts],
                *[o.content_version_id for o in (tr.outputs if tr else [])],
            ]
            if vid
        }
    )
    versions_payload = []
    for vid in version_ids:
        ver = session.get(DeliverableVersion, vid)
        if ver is None:
            continue
        deliv = session.get(Deliverable, ver.deliverable_id)
        versions_payload.append(
            {
                "version_id": ver.id,
                "version_number": ver.version_number,
                "deliverable_id": ver.deliverable_id,
                "deliverable_title": deliv.title if deliv else ver.deliverable_id,
                "status": ver.status,
                "content_hash": ver.content_hash,
                "content": _loads(ver.content_json, {}),
            }
        )

    return {
        "request": review_request_to_dict(session, row),
        "project": {
            "id": project.id,
            "name": project.name,
            "description": project.description,
        }
        if project
        else None,
        "task": {
            "id": task.id,
            "title": task.title,
            "objective": task.objective,
            "status": task.status,
            "audience": task.audience,
            "tone": task.tone,
            "style": task.style,
            "created_at": _iso(task.created_at),
        }
        if task
        else None,
        "transformation": deliverables_service.request_to_dict(session, tr) if tr else None,
        "sources": [
            {
                "id": src.id,
                "source_type": src.source_type,
                "source_name": src.source_name,
                "original_filename": src.original_filename,
                "submitted_url": src.submitted_url,
                "status": src.ingestion_status,
                "word_count": (src.extracted[0].word_count if src.extracted else 0),
                "char_count": (src.extracted[0].char_count if src.extracted else 0),
                "created_at": _iso(src.created_at),
            }
            for src in sources
        ],
        "artifacts": [deliverables_service.artifact_to_dict(a) for a in artifacts],
        "versions": versions_payload,
    }


def approve_review_request(
    session: Session,
    request_id: str,
    enforcer: PolicyEnforcer,
    *,
    note: str = "",
) -> SupervisorReviewRequest:
    require_admin(enforcer)
    enforcer.enforce(Action.RELEASE_APPROVE)
    row = session.get(SupervisorReviewRequest, request_id)
    if row is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Review request not found", "That supervisor review request does not exist.")
    now = _now()
    row.status = "APPROVED"
    row.decision_note = (note or "").strip()[:1000]
    row.decided_by = f"{enforcer.principal.display_name} ({enforcer.principal.emp_id or enforcer.principal.user_id or enforcer.principal.id})"
    row.decided_at = now
    row.updated_at = now

    # Bind approval onto the linked DeliverableVersion(s) cleanly too
    tr = session.get(TransformationRequest, row.transformation_id)
    version_ids = {
        vid
        for vid in [
            row.version_id,
            *([o.content_version_id for o in tr.outputs] if tr else []),
        ]
        if vid
    }
    for vid in version_ids:
        ver = session.get(DeliverableVersion, vid)
        if ver is not None:
            ver.status = "APPROVED"
            rev_session = session.execute(
                select(ReviewSession)
                .where(ReviewSession.deliverable_version_id == ver.id)
                .order_by(ReviewSession.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if rev_session is None:
                rev_session = ReviewSession(
                    id=new_id("rvs"),
                    deliverable_version_id=ver.id,
                    status="APPROVED",
                    created_at=now,
                )
                session.add(rev_session)
                session.flush()
            else:
                rev_session.status = "APPROVED"
            session.add(
                ApprovalRecord(
                    id=new_id("apr"),
                    review_session_id=rev_session.id,
                    decision="approved",
                    actor=enforcer.principal.id,
                    version_hash=ver.content_hash,
                    note=row.decision_note or "Approved via Admin Supervisor Review",
                    content_hash_at_approval=ver.content_hash,
                    approver_role=enforcer.principal.role,
                    approver_clearance=enforcer.principal.clearance,
                    reason=row.decision_note or "Approved via Admin Supervisor Review",
                    policy_version="10.0.0",
                    created_at=now,
                )
            )

    session.flush()
    emit(
        session,
        event_type="approval.supervisor_granted",
        task_id=row.task_id,
        payload={
            "review_request_id": row.id,
            "transformation_id": row.transformation_id,
            "decided_by": row.decided_by,
        },
    )
    audit.record(
        session,
        action="supervisor_review.approved",
        resource_type="supervisor_review_request",
        resource_id=row.id,
        payload={"transformation_id": row.transformation_id, "supervisor_emp_id": row.supervisor_emp_id},
        actor=enforcer.principal.id,
    )
    return row


def reject_review_request(
    session: Session,
    request_id: str,
    enforcer: PolicyEnforcer,
    *,
    reason: str = "",
) -> SupervisorReviewRequest:
    require_admin(enforcer)
    enforcer.enforce(Action.RELEASE_APPROVE)
    row = session.get(SupervisorReviewRequest, request_id)
    if row is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Review request not found", "That supervisor review request does not exist.")
    clean_reason = (reason or "").strip()[:1000]
    if not clean_reason:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Reason required", "Provide a rejection reason.")
    now = _now()
    row.status = "REJECTED"
    row.decision_note = clean_reason
    row.decided_by = f"{enforcer.principal.display_name} ({enforcer.principal.emp_id or enforcer.principal.user_id or enforcer.principal.id})"
    row.decided_at = now
    row.updated_at = now
    session.flush()
    emit(
        session,
        event_type="approval.supervisor_rejected",
        task_id=row.task_id,
        payload={
            "review_request_id": row.id,
            "transformation_id": row.transformation_id,
            "reason": clean_reason,
        },
    )
    audit.record(
        session,
        action="supervisor_review.rejected",
        resource_type="supervisor_review_request",
        resource_id=row.id,
        payload={"transformation_id": row.transformation_id, "supervisor_emp_id": row.supervisor_emp_id},
        actor=enforcer.principal.id,
    )
    return row
