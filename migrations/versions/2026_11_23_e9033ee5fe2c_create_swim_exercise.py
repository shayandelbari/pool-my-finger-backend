"""create swim_exercise

Exercises in a logged swim's workout, outside or inside a set. Reasoning: docs/model-
changes.md.

Revision ID: e9033ee5fe2c
Revises: 8ecc003abb4d
Create Date: 2026-11-23 12:09:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e9033ee5fe2c"
down_revision: str | Sequence[str] | None = "8ecc003abb4d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_index(op.f("ix_swim_exercise_set_id"), table_name="swim_exercise")
    op.drop_index(op.f("ix_swim_exercise_session_id"), table_name="swim_exercise")
    op.drop_table("swim_exercise")
