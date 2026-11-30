"""create idempotency_key

A retried POST with the same Idempotency-Key returns the first answer.
Reasoning: docs/model-changes.md.

Revision ID: c0a1user0014
Revises: c0a1user0013
Create Date: 2026-11-30 20:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c0a1user0014"
down_revision: str | Sequence[str] | None = "c0a1user0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "idempotency_key",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "key", name="uq_idempotency_profile_key"),
    )
    op.create_index(
        op.f("ix_idempotency_key_profile_id"), "idempotency_key", ["profile_id"], unique=False
    )
    op.execute("ALTER TABLE idempotency_key ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_idempotency_key_profile_id"), table_name="idempotency_key")
    op.drop_table("idempotency_key")
