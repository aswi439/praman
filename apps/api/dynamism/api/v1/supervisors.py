"""Phase 12 supervisor account management and supervisor-to-admin review request routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...services.auth import service as auth_service
from ...services.security.policy import PolicyEnforcer

router = APIRouter(tags=["supervisors"])


class SupervisorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    emp_id: str = Field(min_length=1, max_length=60)
    user_id: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=4, max_length=200)


class SupervisorUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    emp_id: str | None = Field(default=None, max_length=60)
    status: str | None = Field(default=None, max_length=20)
    password: str | None = Field(default=None, max_length=200)


class SupervisorReviewCreate(BaseModel):
    transformation_id: str = Field(min_length=3, max_length=40)
    version_id: str | None = Field(default=None, max_length=40)
    artifact_id: str | None = Field(default=None, max_length=40)
    request_note: str = Field(default="", max_length=2000)


class SupervisorReviewApprove(BaseModel):
    note: str = Field(default="", max_length=1000)


class SupervisorReviewReject(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


@router.get("/supervisors")
def list_supervisors(
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    items = auth_service.list_supervisors(session, enforcer)
    return {"items": items, "count": len(items)}


@router.post("/supervisors", status_code=201)
def create_supervisor(
    body: SupervisorCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    sup = auth_service.create_supervisor(
        session,
        enforcer,
        name=body.name,
        emp_id=body.emp_id,
        user_id=body.user_id,
        password=body.password,
    )
    return {"supervisor": auth_service.account_to_dict(sup)}


@router.patch("/supervisors/{supervisor_id}")
def update_supervisor(
    supervisor_id: str,
    body: SupervisorUpdate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    sup = auth_service.update_supervisor(
        session,
        enforcer,
        supervisor_id,
        name=body.name,
        emp_id=body.emp_id,
        status=body.status,
        password=body.password,
    )
    return {"supervisor": auth_service.account_to_dict(sup)}


@router.get("/supervisor-reviews")
def list_supervisor_reviews(
    status: str | None = Query(default=None, max_length=20),
    supervisor_id: str | None = Query(default=None, max_length=40),
    project_id: str | None = Query(default=None, max_length=40),
    transformation_id: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    items = auth_service.list_review_requests(
        session,
        enforcer,
        status=status,
        supervisor_id=supervisor_id,
        project_id=project_id,
        transformation_id=transformation_id,
        limit=limit,
    )
    return {"items": items, "count": len(items)}


@router.post("/supervisor-reviews", status_code=201)
def create_supervisor_review(
    body: SupervisorReviewCreate,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    row = auth_service.create_review_request(
        session,
        enforcer,
        transformation_id=body.transformation_id,
        version_id=body.version_id,
        artifact_id=body.artifact_id,
        request_note=body.request_note,
    )
    return {"request": auth_service.review_request_to_dict(session, row)}


@router.get("/supervisor-reviews/{request_id}")
def get_supervisor_review(
    request_id: str,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    return auth_service.get_review_request_detail(session, request_id, enforcer)


@router.post("/supervisor-reviews/{request_id}/approve")
def approve_supervisor_review(
    request_id: str,
    body: SupervisorReviewApprove | None = None,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    row = auth_service.approve_review_request(
        session,
        request_id,
        enforcer,
        note=(body.note if body else ""),
    )
    return {"request": auth_service.review_request_to_dict(session, row)}


@router.post("/supervisor-reviews/{request_id}/reject")
def reject_supervisor_review(
    request_id: str,
    body: SupervisorReviewReject,
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    row = auth_service.reject_review_request(
        session,
        request_id,
        enforcer,
        reason=body.reason,
    )
    return {"request": auth_service.review_request_to_dict(session, row)}
