"""create goal

Weekly goals, one row per profile per week. Reasoning: docs/model-changes.md.

Revision ID: fbdf9c14e097
Revises: bada832b196c
Create Date: 2026-11-23 12:11:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fbdf9c14e097"
down_revision: str | Sequence[str] | None = "bada832b196c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_index(op.f("ix_goal_profile_id"), table_name="goal")
    op.drop_table("goal")
