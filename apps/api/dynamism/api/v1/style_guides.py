"""Per-organization style guide endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...services.security.policy import Action, PolicyEnforcer
from ...services.style_guides import service as sg_service

router = APIRouter(tags=["style-guides"])


class StyleGuideCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    tone: str = Field(default="formal", max_length=40)
    detail_level: str = Field(default="standard", max_length=40)
    style: str = Field(default="neutral", max_length=40)
    summary_layout: str = Field(default="executive_grid", max_length=60)
    citation_style: str = Field(default="numbered", max_length=60)
    instructions: str = Field(default="", max_length=2000)
    is_default: bool = False


class StyleGuideUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    tone: str | None = Field(default=None, max_length=40)
    detail_level: str | None = Field(default=None, max_length=40)
    style: str | None = Field(default=None, max_length=40)
    summary_layout: str | None = Field(default=None, max_length=60)
    citation_style: str | None = Field(default=None, max_length=60)
    instructions: str | None = Field(default=None, max_length=2000)
    is_default: bool | None = None


@router.get("/style-guides")
def list_style_guides(
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.DELIVERABLE_READ)
    items = sg_service.list_style_guides(session)
    return {"items": items, "count": len(items)}


@router.post("/style-guides", status_code=201)
def create_style_guide(
    body: StyleGuideCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    row = sg_service.create_style_guide(
        session,
        enforcer,
        name=body.name,
        description=body.description,
        tone=body.tone,
        detail_level=body.detail_level,
        style=body.style,
        summary_layout=body.summary_layout,
        citation_style=body.citation_style,
        instructions=body.instructions,
        is_default=body.is_default,
    )
    return {"style_guide": sg_service.style_guide_to_dict(row)}


@router.patch("/style-guides/{style_guide_id}")
def update_style_guide(
    style_guide_id: str,
    body: StyleGuideUpdate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    row = sg_service.update_style_guide(
        session,
        enforcer,
        style_guide_id,
        name=body.name,
        description=body.description,
        tone=body.tone,
        detail_level=body.detail_level,
        style=body.style,
        summary_layout=body.summary_layout,
        citation_style=body.citation_style,
        instructions=body.instructions,
        is_default=body.is_default,
    )
    return {"style_guide": sg_service.style_guide_to_dict(row)}
