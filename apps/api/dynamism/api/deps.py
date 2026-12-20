"""Request dependencies: database session and policy enforcer."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..context import get_settings
from ..db.models import Project
from ..db.session import session_scope
from ..errors import DynamismError, ErrorCode
from ..services.auth.service import SESSION_COOKIE_NAME, resolve_session_token
from ..services.security.policy import (
    ROLE_ACTIONS,
    ROLE_CLEARANCE,
    PolicyEnforcer,
    Principal,
    PrincipalConfigError,
    Role,
    bearer_token,
    local_principal,
    principal_from_token,
)


def db_session() -> Iterator[Session]:
    session = session_scope()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def extract_session_token(request: Request) -> str | None:
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    header_token = request.headers.get("X-Session-Token")
    if header_token and header_token.strip():
        return header_token.strip()
    auth_bearer = bearer_token(request.headers.get("Authorization"))
    if auth_bearer:
        return auth_bearer
    return None


def principal_from_account(account) -> Principal:  # type: ignore[no-untyped-def]
    raw_role = (getattr(account, "role", "") or "").strip().lower()
    if raw_role == "admin":
        role = Role.ADMINISTRATOR.value
    elif raw_role == "reviewer":
        role = Role.REVIEWER.value
    else:
        # Both 'author' and legacy 'supervisor' map to non-approving creator permissions.
        role = Role.SUPERVISOR.value
    return Principal(
        id=account.id,
        display_name=account.name,
        is_local=True,
        project_scope=None,
        role=role,
        tenant_id=None,
        clearance=ROLE_CLEARANCE[role],
        allowed_actions=ROLE_ACTIONS[role],
        emp_id=account.emp_id,
        user_id=account.user_id,
    )


def policy(request: Request, session: Session = Depends(db_session)) -> PolicyEnforcer:
    """Resolve the request principal and build the enforcer."""
    return _policy_for(request, session)


def _policy_for(request: Request, session: Session) -> PolicyEnforcer:
    raw_registry = getattr(get_settings(), "security_principals_json", None)
    if raw_registry:
        try:
            principal = principal_from_token(bearer_token(request.headers.get("Authorization")), raw_registry)
        except PrincipalConfigError as exc:
            raise DynamismError(
                ErrorCode.UNAUTHORIZED,
                401,
                "Authentication unavailable",
                "The principal registry is not valid; access is refused.",
            ) from exc
        if principal is None:
            raise DynamismError(
                ErrorCode.UNAUTHORIZED,
                401,
                "Authentication required",
                "Send a valid bearer token for a configured principal.",
            )
        return PolicyEnforcer(_with_tenant_scope(session, principal), session=session)

    session_token = extract_session_token(request)
    if session_token:
        account = resolve_session_token(session, session_token)
        if account is None:
            raise DynamismError(
                ErrorCode.UNAUTHORIZED,
                401,
                "Session expired or invalid",
                "Sign in again to continue.",
            )
        return PolicyEnforcer(principal_from_account(account), session=session)

    if getattr(get_settings(), "require_auth", False):
        raise DynamismError(
            ErrorCode.UNAUTHORIZED,
            401,
            "Authentication required",
            "Sign in with a valid account session to access this endpoint.",
        )

    return PolicyEnforcer(local_principal(), session=session)


def _with_tenant_scope(session: Session, principal: Principal) -> Principal:
    if not principal.tenant_id:
        return principal
    tenant_projects = frozenset(
        session.execute(select(Project.id).where(Project.tenant_id == principal.tenant_id)).scalars()
    )
    if principal.project_scope is not None:
        tenant_projects = tenant_projects & principal.project_scope
    return replace(principal, project_scope=tenant_projects)


def principal() -> Principal:
    return local_principal()
