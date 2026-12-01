"""drop swim_set

A set is an item in the workout document on swim_session. Reasoning:
docs/model-changes.md.

Revision ID: c0a1user000f
Revises: c0a1user000e
Create Date: 2026-11-30 14:44:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user000f"
down_revision: str | Sequence[str] | None = "c0a1user000e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("swim_set")
    op.drop_index(op.f("ix_swim_set_session_id"), table_name="swim_set")
    op.drop_table("swim_set")


def downgrade() -> None:
    op.create_table(
        "swim_set",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("rounds", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("rounds BETWEEN 1 AND 50", name="ck_swim_set_rounds"),
        sa.ForeignKeyConstraint(["session_id"], ["swim_session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "position", name="uq_swim_set_position"),
    )
    op.create_index(op.f("ix_swim_set_session_id"), "swim_set", ["session_id"], unique=False)
    op.execute("ALTER TABLE swim_set ENABLE ROW LEVEL SECURITY")
