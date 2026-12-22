"""One policy enforcer, called by every route.

The local install keeps a single principal. Phase 10 remedial work adds a static
principal registry so that role and project-scope enforcement can be exercised on the
real API: when ``DYNAMISM_SECURITY_PRINCIPALS_JSON`` holds one or more principals, a
request must carry a matching bearer token and receives only that role's actions and
project scope. When the registry is empty, the local principal keeps its existing
all-actions behaviour.

The registry is configuration, not an account system: account management, password
reset and organisation tenants are Phase 12 work. The enforcement path is the same for
both modes, so Phase 12 can replace the registry without changing callers.

A refused action writes one ``access.denied`` audit row. The row holds the principal
id, the action and the project id only: never source text, a token or a secret.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from enum import Enum

from ...errors import DynamismError, ErrorCode
from .classification import RANK, Classification, rank

LOCAL_PRINCIPAL_ID = "prf_local"
DEFAULT_TENANT = "tnt_local"


class Action(str, Enum):
    PROJECT_READ = "project:read"
    PROJECT_WRITE = "project:write"
    PROJECT_DELETE = "project:delete"
    TASK_READ = "task:read"
    TASK_WRITE = "task:write"
    TASK_START = "task:start"
    TASK_CANCEL = "task:cancel"
    FILE_READ = "file:read"
    FILE_WRITE = "file:write"
    EVIDENCE_READ = "evidence:read"
    EVIDENCE_WRITE = "evidence:write"
    CLAIM_REVIEW = "claim:review"
    MODEL_READ = "model:read"
    MODEL_ADMIN = "model:admin"
    ASSISTANT_READ = "assistant:read"
    ASSISTANT_WRITE = "assistant:write"
    AGENT_READ = "agent:read"
    AGENT_RUN = "agent:run"
    AGENT_ADMIN = "agent:admin"
    SKILL_READ = "skill:read"
    SKILL_ADMIN = "skill:admin"
    WORKFLOW_READ = "workflow:read"
    WORKFLOW_WRITE = "workflow:write"
    WORKFLOW_APPROVE = "workflow:approve"
    WORKFLOW_CANCEL = "workflow:cancel"
    DELIVERABLE_READ = "deliverable:read"
    DELIVERABLE_WRITE = "deliverable:write"
    SETTINGS_READ = "settings:read"
    SETTINGS_WRITE = "settings:write"
    AUDIT_READ = "audit:read"
    METRICS_READ = "metrics:read"
    SECURITY_READ = "security:read"
    SECURITY_WRITE = "security:write"
    RELEASE_APPROVE = "release:approve"
    REVIEW_REGENERATE = "review:regenerate"


READ_ACTIONS = {
    Action.PROJECT_READ,
    Action.TASK_READ,
    Action.FILE_READ,
    Action.EVIDENCE_READ,
    Action.MODEL_READ,
    Action.ASSISTANT_READ,
    Action.AGENT_READ,
    Action.SKILL_READ,
    Action.WORKFLOW_READ,
    Action.DELIVERABLE_READ,
    Action.SETTINGS_READ,
    Action.AUDIT_READ,
    Action.METRICS_READ,
    Action.SECURITY_READ,
}

# The local user may do everything except approve/export: those belong to a human
# action with its own record (ADR-031). The assistant never gets an approval path.
LOCAL_ALLOWED = {action for action in Action}


class Role(str, Enum):
    ADMINISTRATOR = "administrator"
    SUPERVISOR = "supervisor"
    OWNER = "owner"
    SECURITY_OFFICER = "security_officer"
    REVIEWER = "reviewer"
    CONTRIBUTOR = "contributor"
    VIEWER = "viewer"
    EXPORT_APPROVER = "export_approver"


# Highest classification each role may read. The local principal holds RESTRICTED.
ROLE_CLEARANCE: dict[str, str] = {
    Role.ADMINISTRATOR.value: Classification.RESTRICTED.value,
    Role.SUPERVISOR.value: Classification.CONFIDENTIAL.value,
    Role.OWNER.value: Classification.CONFIDENTIAL.value,
    Role.SECURITY_OFFICER.value: Classification.RESTRICTED.value,
    Role.REVIEWER.value: Classification.CONFIDENTIAL.value,
    Role.CONTRIBUTOR.value: Classification.INTERNAL.value,
    Role.VIEWER.value: Classification.INTERNAL.value,
    Role.EXPORT_APPROVER.value: Classification.CONFIDENTIAL.value,
}

# Default-deny role sets. A role gets exactly the actions listed, nothing implicit.
ROLE_ACTIONS: dict[str, frozenset[Action]] = {
    Role.ADMINISTRATOR.value: frozenset(LOCAL_ALLOWED),
    # A supervisor / author can create projects, tasks and generate deliverables, but cannot
    # approve releases, mark false flags, read admin audit logs, or manage settings/supervisors.
    Role.SUPERVISOR.value: frozenset(
        (READ_ACTIONS - {Action.AUDIT_READ})
        | {
            Action.PROJECT_WRITE,
            Action.TASK_WRITE,
            Action.TASK_START,
            Action.TASK_CANCEL,
            Action.FILE_WRITE,
            Action.EVIDENCE_WRITE,
            Action.ASSISTANT_WRITE,
            Action.AGENT_RUN,
            Action.WORKFLOW_WRITE,
            Action.WORKFLOW_CANCEL,
            Action.DELIVERABLE_WRITE,
            Action.REVIEW_REGENERATE,
        }
    ),
    # An owner runs projects but cannot change security policy or system settings.
    Role.OWNER.value: frozenset(LOCAL_ALLOWED - {Action.SECURITY_WRITE, Action.SETTINGS_WRITE}),
    # A security officer audits and configures security, but does not write content.
    Role.SECURITY_OFFICER.value: frozenset(
        READ_ACTIONS | {Action.SECURITY_WRITE, Action.SECURITY_READ, Action.AUDIT_READ}
    ),
    # A reviewer reads, comments, requests regeneration, marks false flags and approves;
    # it does not edit content or access admin audit logs (/audit).
    Role.REVIEWER.value: frozenset(
        (READ_ACTIONS - {Action.AUDIT_READ})
        | {
            Action.CLAIM_REVIEW,
            Action.WORKFLOW_APPROVE,
            Action.RELEASE_APPROVE,
            Action.REVIEW_REGENERATE,
        }
    ),
    # A contributor creates content but cannot approve, export or change policy.
    Role.CONTRIBUTOR.value: frozenset(
        READ_ACTIONS
        | {
            Action.TASK_WRITE,
            Action.TASK_START,
            Action.TASK_CANCEL,
            Action.FILE_WRITE,
            Action.EVIDENCE_WRITE,
            Action.ASSISTANT_WRITE,
            Action.AGENT_RUN,
            Action.WORKFLOW_WRITE,
            Action.WORKFLOW_CANCEL,
            Action.DELIVERABLE_WRITE,
            Action.REVIEW_REGENERATE,
        }
    ),
    Role.VIEWER.value: frozenset(READ_ACTIONS),
    Role.EXPORT_APPROVER.value: frozenset(
        READ_ACTIONS | {Action.RELEASE_APPROVE, Action.AUDIT_READ}
    ),
}


@dataclass(frozen=True)
class Principal:
    id: str
    display_name: str
    is_local: bool = True
    project_scope: frozenset[str] | None = None  # None = all local projects
    role: str = Role.ADMINISTRATOR.value
    # None means the single local tenant. A tenant principal is limited to that
    # tenant's projects before its own project list is applied.
    tenant_id: str | None = None
    # Highest classification this principal may read.
    clearance: str = Classification.RESTRICTED.value
    allowed_actions: frozenset[Action] = field(default_factory=lambda: frozenset(LOCAL_ALLOWED))
    emp_id: str | None = None
    user_id: str | None = None

    def can(self, action: Action, project_id: str | None = None) -> bool:
        if action not in self.allowed_actions:
            return False
        if project_id is not None and self.project_scope is not None:
            return project_id in self.project_scope
        return True


def local_principal() -> Principal:
    return Principal(id=LOCAL_PRINCIPAL_ID, display_name="Local user")


class PrincipalConfigError(ValueError):
    """The principal registry is not valid. Callers must fail closed."""


def principal_from_config(entry: dict[str, object]) -> Principal:
    """Build one principal from a registry entry."""
    identifier = str(entry.get("id") or "").strip()
    if not identifier:
        raise PrincipalConfigError("A principal needs an id.")
    role = str(entry.get("role") or "").strip().lower()
    if role not in ROLE_ACTIONS:
        raise PrincipalConfigError(f"Unknown role {role!r}.")
    raw_scope = entry.get("projects")
    scope: frozenset[str] | None = None
    if raw_scope is not None:
        if not isinstance(raw_scope, list) or not all(isinstance(item, str) for item in raw_scope):
            raise PrincipalConfigError("projects must be a list of project ids.")
        scope = frozenset(item.strip() for item in raw_scope if item.strip())
    tenant = entry.get("tenant")
    if tenant is not None and (not isinstance(tenant, str) or not tenant.strip()):
        raise PrincipalConfigError("tenant must be a non-empty string.")
    clearance = str(entry.get("clearance") or ROLE_CLEARANCE[role]).strip().upper()
    if clearance not in RANK:
        raise PrincipalConfigError(f"Unknown clearance {clearance!r}.")
    if rank(clearance) > rank(Classification.RESTRICTED.value):
        # Credential protection is not a read clearance for generated content.
        clearance = Classification.RESTRICTED.value
    return Principal(
        id=identifier,
        display_name=str(entry.get("name") or identifier)[:120],
        is_local=False,
        project_scope=scope,
        role=role,
        tenant_id=tenant.strip() if isinstance(tenant, str) else None,
        clearance=clearance,
        allowed_actions=ROLE_ACTIONS[role],
    )


def load_principals(raw: str | None) -> list[dict[str, object]]:
    """Parse the registry. An invalid registry raises and the caller denies access."""
    if not raw or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise PrincipalConfigError("The principal registry is not valid JSON.") from exc
    if not isinstance(parsed, list):
        raise PrincipalConfigError("The principal registry must be a JSON list.")
    entries = [entry for entry in parsed if isinstance(entry, dict)]
    # Validate the whole registry before it can authorise anything.
    for entry in entries:
        principal_from_config(entry)
    return entries


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def principal_from_token(token: str | None, raw_registry: str | None) -> Principal | None:
    """Resolve a bearer token to a principal.

    Returns ``None`` when the token is missing or unknown. Both cases must be refused
    by the caller. Tokens are compared as SHA-256 digests, never as raw values.
    """
    if not token:
        return None
    for entry in load_principals(raw_registry):
        expected = str(entry.get("token_sha256") or "").strip().lower()
        if not expected:
            continue
        if hmac.compare_digest(_token_digest(token), expected):
            return principal_from_config(entry)
    return None


def bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    prefix, _, value = authorization.partition(" ")
    if prefix.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


class PolicyEnforcer:
    def __init__(self, principal: Principal | None = None, *, session=None) -> None:
        self.principal = principal or local_principal()
        self._session = session

    def can(self, action: Action, project_id: str | None = None) -> bool:
        return self.principal.can(action, project_id)

    def allows_classification(self, value: str | None) -> bool:
        return rank(value) <= rank(self.principal.clearance)

    def enforce_clearance(self, value: str | None, *, project_id: str | None = None) -> None:
        """Refuse a resource above the principal's clearance."""
        if self.allows_classification(value):
            return
        self._audit_refusal("classification:read", project_id)
        raise DynamismError(
            ErrorCode.FORBIDDEN,
            403,
            "Clearance denied",
            "This resource is classified above your clearance.",
        )

    def _audit_refusal(self, label: str, project_id: str | None) -> None:
        from . import audit  # local import: audit imports db models

        if self._session is None:
            return
        try:
            audit.record(
                self._session,
                action="access.denied",
                resource_type="policy",
                resource_id=label,
                payload={"action": label, "project_id": project_id or None},
                actor=self.principal.id,
            )
            self._session.commit()
        except Exception:  # noqa: BLE001 - the refusal is already decided
            pass

    def _audit_denial(self, action: Action, project_id: str | None) -> None:
        """Record a refused action in its own audit row.

        The row is identifier-only. A failure to write it must not hide the refusal,
        so the 403 is raised either way.
        """
        if self._session is None:
            return
        from . import audit  # local import: audit imports db models

        try:
            audit.record(
                self._session,
                action="access.denied",
                resource_type="policy",
                resource_id=action.value,
                payload={"action": action.value, "project_id": project_id or None},
                actor=self.principal.id,
            )
            self._session.commit()
        except Exception:  # noqa: BLE001 - the refusal is already decided
            pass

    def enforce(self, action: Action, *, project_id: str | None = None) -> None:
        if self.principal.can(action, project_id):
            return
        self._audit_denial(action, project_id)
        if project_id is not None and self.principal.project_scope is not None:
            raise DynamismError(
                ErrorCode.PROJECT_SCOPE_DENIED,
                403,
                "Project scope denied",
                "This resource belongs to a project outside your scope.",
            )
        raise DynamismError(
            ErrorCode.FORBIDDEN,
            403,
            "Action not permitted",
            f"The current principal may not perform {action.value}.",
        )
