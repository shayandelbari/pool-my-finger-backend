"""drop swim_set_rest

A rest is an item in the workout document on swim_session. Reasoning:
docs/model-changes.md.

Revision ID: c0a1user000d
Revises: c0a1user000c
Create Date: 2026-11-30 14:42:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user000d"
down_revision: str | Sequence[str] | None = "c0a1user000c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("swim_set_rest")
    op.drop_index(op.f("ix_swim_set_rest_set_id"), table_name="swim_set_rest")
    op.drop_table("swim_set_rest")


def downgrade() -> None:
    op.create_table(
        "swim_set_rest",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("set_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.CheckConstraint("seconds > 0", name="ck_swim_set_rest_seconds"),
        sa.ForeignKeyConstraint(["set_id"], ["swim_set.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_swim_set_rest_set_id"), "swim_set_rest", ["set_id"], unique=False)
    op.execute("ALTER TABLE swim_set_rest ENABLE ROW LEVEL SECURITY")
