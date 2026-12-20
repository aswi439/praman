"""Phase 12 & Phase-2 RBAC accounts, sessions, review requests, claim flag overrides, and style guides."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, utcnow


class UserAccount(Base):
    __tablename__ = "user_account"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="supervisor"
    )  # admin | author | reviewer | supervisor
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    emp_id: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    user_id: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # active | disabled
    created_by: Mapped[str] = mapped_column(String(40), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sessions: Mapped[list[AuthSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_user_account_role", "role"),
        Index("ix_user_account_user_id", "user_id"),
        Index("ix_user_account_emp_id", "emp_id"),
    )


class AuthSession(Base):
    __tablename__ = "auth_session"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_account_id: Mapped[str] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[UserAccount] = relationship(back_populates="sessions")

    __table_args__ = (
        Index("ix_auth_session_token_hash", "token_hash"),
        Index("ix_auth_session_account", "user_account_id"),
    )


class SupervisorReviewRequest(Base):
    __tablename__ = "supervisor_review_request"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="RESTRICT"), nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    transformation_id: Mapped[str] = mapped_column(
        ForeignKey("transformation_request.id", ondelete="CASCADE"), nullable=False
    )
    version_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    artifact_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    deliverable_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    output_format: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    supervisor_account_id: Mapped[str] = mapped_column(
        ForeignKey("user_account.id", ondelete="RESTRICT"), nullable=False
    )
    supervisor_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    supervisor_emp_id: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    supervisor_user_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")  # PENDING | APPROVED | REJECTED
    security_outcome: Mapped[str] = mapped_column(String(30), nullable=False, default="NEEDS_REVIEW")
    security_reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    request_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decision_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (
        Index("ix_sup_review_status_created", "status", "created_at"),
        Index("ix_sup_review_supervisor", "supervisor_account_id", "created_at"),
        Index("ix_sup_review_transformation", "transformation_id"),
    )


class ClaimFlagOverride(Base):
    """Reviewer disposition over a flagged claim verification verdict.

    The original automated status is always preserved for auditability.
    """

    __tablename__ = "claim_flag_override"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    version_id: Mapped[str] = mapped_column(
        ForeignKey("deliverable_version.id", ondelete="CASCADE"), nullable=False
    )
    claim_key: Mapped[str] = mapped_column(String(128), nullable=False)
    original_status: Mapped[str] = mapped_column(String(30), nullable=False)
    resolution: Mapped[str] = mapped_column(String(30), nullable=False)  # false_flag | confirmed_issue
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewer_account_id: Mapped[str] = mapped_column(String(40), nullable=False)
    reviewer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    reviewer_role: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("version_id", "claim_key", name="uq_claim_flag_override_ver_key"),
        Index("ix_claim_flag_override_version", "version_id"),
    )


class OrgStyleGuide(Base):
    """Organization-level writing and layout guide applied to generated deliverables."""

    __tablename__ = "org_style_guide"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tone: Mapped[str] = mapped_column(String(40), nullable=False, default="formal")
    detail_level: Mapped[str] = mapped_column(String(40), nullable=False, default="standard")
    style: Mapped[str] = mapped_column(String(40), nullable=False, default="neutral")
    summary_layout: Mapped[str] = mapped_column(String(60), nullable=False, default="executive_grid")
    citation_style: Mapped[str] = mapped_column(String(60), nullable=False, default="numbered")
    instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[str] = mapped_column(String(40), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


__all__ = [
    "AuthSession",
    "ClaimFlagOverride",
    "OrgStyleGuide",
    "SupervisorReviewRequest",
    "UserAccount",
]
