"""drop swim_exercise

An exercise is an item in the workout document on swim_session. Reasoning:
docs/model-changes.md.

Revision ID: c0a1user000e
Revises: c0a1user000d
Create Date: 2026-11-30 14:43:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user000e"
down_revision: str | Sequence[str] | None = "c0a1user000d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("swim_exercise")
    op.drop_index(op.f("ix_swim_exercise_set_id"), table_name="swim_exercise")
    op.drop_index(op.f("ix_swim_exercise_session_id"), table_name="swim_exercise")
    op.drop_table("swim_exercise")


def downgrade() -> None:
    op.create_table(
        "swim_exercise",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("set_id", sa.BigInteger(), nullable=True),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("stroke", sa.String(length=20), nullable=False),
        sa.Column("distance_meters", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("rest_after_seconds", sa.Integer(), nullable=True),
        sa.Column("repeat_count", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "COALESCE(distance_meters, 0) > 0 OR COALESCE(duration_seconds, 0) > 0",
            name="ck_swim_exercise_distance_or_time",
        ),
        sa.CheckConstraint("repeat_count BETWEEN 1 AND 50", name="ck_swim_exercise_repeat_count"),
        sa.CheckConstraint(
            "set_id IS NULL OR rest_after_seconds IS NULL", name="ck_swim_exercise_no_rest_in_set"
        ),
        sa.ForeignKeyConstraint(["session_id"], ["swim_session.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["set_id"], ["swim_set.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_swim_exercise_session_id"), "swim_exercise", ["session_id"], unique=False
    )
    op.create_index(op.f("ix_swim_exercise_set_id"), "swim_exercise", ["set_id"], unique=False)
    op.execute("ALTER TABLE swim_exercise ENABLE ROW LEVEL SECURITY")
