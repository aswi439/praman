"""Phase 12 RBAC accounts, sessions, and supervisor review requests.

Revision ID: f1a2b3c4d5e6
Revises: a1b2c3d4e5f6
Create Date: 2026-12-20
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_account",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="supervisor"),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("emp_id", sa.String(length=60), nullable=False),
        sa.Column("user_id", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_by", sa.String(length=40), nullable=False, server_default="system"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("emp_id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_user_account_role", "user_account", ["role"])
    op.create_index("ix_user_account_user_id", "user_account", ["user_id"])
    op.create_index("ix_user_account_emp_id", "user_account", ["emp_id"])

    op.create_table(
        "auth_session",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_account_id", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_account_id"], ["user_account.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_auth_session_token_hash", "auth_session", ["token_hash"])
    op.create_index("ix_auth_session_account", "auth_session", ["user_account_id"])

    op.create_table(
        "supervisor_review_request",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("project_id", sa.String(length=40), nullable=False),
        sa.Column("task_id", sa.String(length=40), nullable=False),
        sa.Column("transformation_id", sa.String(length=40), nullable=False),
        sa.Column("version_id", sa.String(length=40), nullable=True),
        sa.Column("artifact_id", sa.String(length=40), nullable=True),
        sa.Column("deliverable_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("output_format", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("supervisor_account_id", sa.String(length=40), nullable=False),
        sa.Column("supervisor_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("supervisor_emp_id", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("supervisor_user_id", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("security_outcome", sa.String(length=30), nullable=False, server_default="NEEDS_REVIEW"),
        sa.Column("security_reasons_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("request_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("decision_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("decided_by", sa.String(length=80), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supervisor_account_id"], ["user_account.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transformation_id"], ["transformation_request.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sup_review_status_created", "supervisor_review_request", ["status", "created_at"])
    op.create_index("ix_sup_review_supervisor", "supervisor_review_request", ["supervisor_account_id", "created_at"])
    op.create_index("ix_sup_review_transformation", "supervisor_review_request", ["transformation_id"])


def downgrade() -> None:
    op.drop_index("ix_sup_review_transformation", table_name="supervisor_review_request")
    op.drop_index("ix_sup_review_supervisor", table_name="supervisor_review_request")
    op.drop_index("ix_sup_review_status_created", table_name="supervisor_review_request")
    op.drop_table("supervisor_review_request")

    op.drop_index("ix_auth_session_account", table_name="auth_session")
    op.drop_index("ix_auth_session_token_hash", table_name="auth_session")
    op.drop_table("auth_session")

    op.drop_index("ix_user_account_emp_id", table_name="user_account")
    op.drop_index("ix_user_account_user_id", table_name="user_account")
    op.drop_index("ix_user_account_role", table_name="user_account")
    op.drop_table("user_account")
