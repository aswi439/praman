"""Per-organization writing and layout style guides (Step 4 / R3).

Seeded with 2 built-in guides ('Formal Executive' and 'Concise Public Comms').
Writes require administrator role (HTTP 403 for all other roles) and emit audit events.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.auth_models import OrgStyleGuide
from ...errors import DynamismError, ErrorCode
from ...ids import new_id
from ..events.service import emit
from ..security import audit
from ..security.policy import PolicyEnforcer, Role

BUILTIN_GUIDES: list[dict[str, Any]] = [
    {
        "id": "stg_formal_exec",
        "name": "Formal Executive",
        "description": "Concise, formal executive prose with numbered citations and structured grid summary layout.",
        "tone": "formal",
        "detail_level": "standard",
        "style": "neutral",
        "summary_layout": "executive_grid",
        "citation_style": "numbered",
        "instructions": (
            "Use concise formal language, numbered evidence references, and lead with decisions and verified metrics."
        ),
        "is_builtin": True,
        "is_default": True,
    },
    {
        "id": "stg_concise_public",
        "name": "Concise Public Comms",
        "description": "Plain-language, action-first bullets designed for accessible public updates and card layouts.",
        "tone": "friendly",
        "detail_level": "concise",
        "style": "persuasive",
        "summary_layout": "editorial_cards",
        "citation_style": "inline",
        "instructions": (
            "Write in clear plain language using short scannable bullets, action-first takeaways, and accessible phrasing."
        ),
        "is_builtin": True,
        "is_default": False,
    },
]


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def style_guide_to_dict(row: OrgStyleGuide) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "tone": row.tone,
        "detail_level": row.detail_level,
        "style": row.style,
        "summary_layout": row.summary_layout,
        "citation_style": row.citation_style,
        "instructions": row.instructions,
        "is_builtin": bool(row.is_builtin),
        "is_default": bool(row.is_default),
        "created_by": row.created_by,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def ensure_default_style_guides(session: Session) -> list[OrgStyleGuide]:
    existing_ids = {
        row.id for row in session.execute(select(OrgStyleGuide)).scalars()
    }
    now = _now()
    added = False
    for spec in BUILTIN_GUIDES:
        if spec["id"] in existing_ids:
            continue
        by_name = session.execute(
            select(OrgStyleGuide).where(OrgStyleGuide.name == spec["name"])
        ).scalar_one_or_none()
        if by_name is not None:
            continue
        session.add(
            OrgStyleGuide(
                id=spec["id"],
                name=spec["name"],
                description=spec["description"],
                tone=spec["tone"],
                detail_level=spec["detail_level"],
                style=spec["style"],
                summary_layout=spec["summary_layout"],
                citation_style=spec["citation_style"],
                instructions=spec["instructions"],
                is_builtin=True,
                is_default=spec["is_default"],
                created_by="system",
                created_at=now,
                updated_at=now,
            )
        )
        added = True
    if added:
        session.flush()
    return list(
        session.execute(
            select(OrgStyleGuide).order_by(OrgStyleGuide.is_default.desc(), OrgStyleGuide.is_builtin.desc(), OrgStyleGuide.name.asc())
        ).scalars()
    )


def list_style_guides(session: Session) -> list[dict[str, Any]]:
    rows = ensure_default_style_guides(session)
    return [style_guide_to_dict(row) for row in rows]


def get_style_guide(session: Session, style_guide_id: str | None) -> OrgStyleGuide | None:
    if not style_guide_id:
        return None
    ensure_default_style_guides(session)
    return session.get(OrgStyleGuide, style_guide_id)


def _require_admin(enforcer: PolicyEnforcer) -> None:
    if enforcer.principal.role != Role.ADMINISTRATOR.value:
        raise DynamismError(
            ErrorCode.FORBIDDEN,
            403,
            "Administrator access required",
            "Only an administrator may create or update organization style guides.",
        )


def create_style_guide(
    session: Session,
    enforcer: PolicyEnforcer,
    *,
    name: str,
    description: str = "",
    tone: str = "formal",
    detail_level: str = "standard",
    style: str = "neutral",
    summary_layout: str = "executive_grid",
    citation_style: str = "numbered",
    instructions: str = "",
    is_default: bool = False,
) -> OrgStyleGuide:
    _require_admin(enforcer)
    ensure_default_style_guides(session)
    clean_name = (name or "").strip()
    if len(clean_name) < 2:
        raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid name", "Style guide name is required.")
    dup = session.execute(select(OrgStyleGuide).where(OrgStyleGuide.name == clean_name)).scalar_one_or_none()
    if dup is not None:
        raise DynamismError(ErrorCode.CONFLICT, 409, "Duplicate style guide", "A style guide with that name already exists.")
    now = _now()
    if is_default:
        for other in session.execute(select(OrgStyleGuide)).scalars():
            other.is_default = False
    row = OrgStyleGuide(
        id=new_id("stg"),
        name=clean_name[:120],
        description=(description or "").strip()[:500],
        tone=(tone or "formal").strip().lower()[:40],
        detail_level=(detail_level or "standard").strip().lower()[:40],
        style=(style or "neutral").strip().lower()[:40],
        summary_layout=(summary_layout or "executive_grid").strip().lower()[:60],
        citation_style=(citation_style or "numbered").strip().lower()[:60],
        instructions=(instructions or "").strip()[:2000],
        is_builtin=False,
        is_default=bool(is_default),
        created_by=enforcer.principal.id,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.flush()
    payload = {
        "user_id": enforcer.principal.user_id or enforcer.principal.id,
        "role": enforcer.principal.role,
        "style_guide_id": row.id,
        "name": row.name,
        "timestamp": _iso(now),
    }
    audit.record(
        session,
        action="style_guide.created",
        resource_type="org_style_guide",
        resource_id=row.id,
        payload=payload,
        actor=enforcer.principal.id,
    )
    emit(session, "style_guide.created", payload=payload)
    return row


def update_style_guide(
    session: Session,
    enforcer: PolicyEnforcer,
    style_guide_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
    tone: str | None = None,
    detail_level: str | None = None,
    style: str | None = None,
    summary_layout: str | None = None,
    citation_style: str | None = None,
    instructions: str | None = None,
    is_default: bool | None = None,
) -> OrgStyleGuide:
    _require_admin(enforcer)
    ensure_default_style_guides(session)
    row = session.get(OrgStyleGuide, style_guide_id)
    if row is None:
        raise DynamismError(ErrorCode.NOT_FOUND, 404, "Style guide not found", "No such organization style guide.")
    if name is not None:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise DynamismError(ErrorCode.VALIDATION_FAILED, 422, "Invalid name", "Style guide name is too short.")
        dup = session.execute(
            select(OrgStyleGuide).where(OrgStyleGuide.name == clean_name, OrgStyleGuide.id != row.id)
        ).scalar_one_or_none()
        if dup is not None:
            raise DynamismError(ErrorCode.CONFLICT, 409, "Duplicate style guide", "Another style guide uses that name.")
        row.name = clean_name[:120]
    if description is not None:
        row.description = description.strip()[:500]
    if tone is not None:
        row.tone = tone.strip().lower()[:40]
    if detail_level is not None:
        row.detail_level = detail_level.strip().lower()[:40]
    if style is not None:
        row.style = style.strip().lower()[:40]
    if summary_layout is not None:
        row.summary_layout = summary_layout.strip().lower()[:60]
    if citation_style is not None:
        row.citation_style = citation_style.strip().lower()[:60]
    if instructions is not None:
        row.instructions = instructions.strip()[:2000]
    if is_default is True:
        for other in session.execute(select(OrgStyleGuide)).scalars():
            other.is_default = other.id == row.id
    elif is_default is False:
        row.is_default = False
    now = _now()
    row.updated_at = now
    session.flush()
    payload = {
        "user_id": enforcer.principal.user_id or enforcer.principal.id,
        "role": enforcer.principal.role,
        "style_guide_id": row.id,
        "name": row.name,
        "timestamp": _iso(now),
    }
    audit.record(
        session,
        action="style_guide.updated",
        resource_type="org_style_guide",
        resource_id=row.id,
        payload=payload,
        actor=enforcer.principal.id,
    )
    emit(session, "style_guide.updated", payload=payload)
    return row
