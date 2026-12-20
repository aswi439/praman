"""Phase-2 claim flag overrides and per-organization style guides.

Revision ID: g1b2c3d4e5f7
Revises: f1a2b3c4d5e6
Create Date: 2026-12-20
"""

from __future__ import annotations

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "g1b2c3d4e5f7"
down_revision: str | None = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "claim_flag_override",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("version_id", sa.String(length=40), nullable=False),
        sa.Column("claim_key", sa.String(length=128), nullable=False),
        sa.Column("original_status", sa.String(length=30), nullable=False),
        sa.Column("resolution", sa.String(length=30), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("reviewer_account_id", sa.String(length=40), nullable=False),
        sa.Column("reviewer_name", sa.String(length=120), nullable=False),
        sa.Column("reviewer_role", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["deliverable_version.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "claim_key", name="uq_claim_flag_override_ver_key"),
    )
    op.create_index("ix_claim_flag_override_version", "claim_flag_override", ["version_id"])

    op.create_table(
        "org_style_guide",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("tone", sa.String(length=40), nullable=False, server_default="formal"),
        sa.Column("detail_level", sa.String(length=40), nullable=False, server_default="standard"),
        sa.Column("style", sa.String(length=40), nullable=False, server_default="neutral"),
        sa.Column("summary_layout", sa.String(length=60), nullable=False, server_default="executive_grid"),
        sa.Column("citation_style", sa.String(length=60), nullable=False, server_default="numbered"),
        sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.String(length=40), nullable=False, server_default="system"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    now = datetime.now(UTC)
    style_table = sa.table(
        "org_style_guide",
        sa.column("id", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("tone", sa.String),
        sa.column("detail_level", sa.String),
        sa.column("style", sa.String),
        sa.column("summary_layout", sa.String),
        sa.column("citation_style", sa.String),
        sa.column("instructions", sa.Text),
        sa.column("is_builtin", sa.Boolean),
        sa.column("is_default", sa.Boolean),
        sa.column("created_by", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        style_table,
        [
            {
                "id": "stg_formal_exec",
                "name": "Formal Executive",
                "description": "Concise, formal executive prose with numbered citations and structured grid summary layout.",
                "tone": "formal",
                "detail_level": "standard",
                "style": "neutral",
                "summary_layout": "executive_grid",
                "citation_style": "numbered",
                "instructions": "Use concise formal language, numbered evidence references, and lead with decisions and verified metrics.",
                "is_builtin": True,
                "is_default": True,
                "created_by": "system",
                "created_at": now,
                "updated_at": now,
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
                "instructions": "Write in clear plain language using short scannable bullets, action-first takeaways, and accessible phrasing.",
                "is_builtin": True,
                "is_default": False,
                "created_by": "system",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("org_style_guide")
    op.drop_index("ix_claim_flag_override_version", table_name="claim_flag_override")
    op.drop_table("claim_flag_override")
