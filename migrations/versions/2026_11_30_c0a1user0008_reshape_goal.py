"""reshape goal

A goal change is a new row, not an update of the week's row. The id is a UUID.
no_goal is a type with a null value; every other type has a value greater than 0.
Reasoning: docs/model-changes.md.

Revision ID: c0a1user0008
Revises: c0a1user0007
Create Date: 2026-11-30 14:37:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user0008"
down_revision: str | Sequence[str] | None = "c0a1user0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("goal")
    op.drop_index(op.f("ix_goal_profile_id"), table_name="goal")
    op.drop_table("goal")
    op.create_table(
        "goal",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("goal_value", sa.Integer(), nullable=True),
        sa.Column("effective_at", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(type = 'no_goal' AND goal_value IS NULL) OR (type <> 'no_goal' AND goal_value > 0)",
            name="ck_goal_value",
        ),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_goal_profile_id"), "goal", ["profile_id"], unique=False)
    op.create_index(
        "ix_goal_profile_effective", "goal", ["profile_id", "effective_at", "created_at"]
    )
    op.execute("ALTER TABLE goal ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_goal_profile_effective", table_name="goal")
    op.drop_index(op.f("ix_goal_profile_id"), table_name="goal")
    op.drop_table("goal")
    op.create_table(
        "goal",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("goal_value", sa.Integer(), nullable=False),
        sa.Column("value_achieved", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("goal_value > 0", name="ck_goal_value_positive"),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "week_start", name="uq_goal_profile_week"),
    )
    op.create_index(op.f("ix_goal_profile_id"), "goal", ["profile_id"], unique=False)
    op.execute("ALTER TABLE goal ENABLE ROW LEVEL SECURITY")
