"""reshape cflo

The id becomes a UUID. The score can be null until it is calculated, and the row
keeps the goal in effect that week plus the progress toward it.
Reasoning: docs/model-changes.md.

Revision ID: c0a1user0009
Revises: c0a1user0008
Create Date: 2026-11-30 14:38:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user0009"
down_revision: str | Sequence[str] | None = "c0a1user0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("cflo")
    op.drop_index(op.f("ix_cflo_profile_id"), table_name="cflo")
    op.drop_table("cflo")
    op.create_table(
        "cflo",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("goal_id", sa.Uuid(), nullable=True),
        sa.Column("value_achieved", sa.Integer(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["goal_id"], ["goal.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "week_start", name="uq_cflo_profile_week"),
    )
    op.create_index(op.f("ix_cflo_profile_id"), "cflo", ["profile_id"], unique=False)
    op.execute("ALTER TABLE cflo ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_cflo_profile_id"), table_name="cflo")
    op.drop_table("cflo")
    op.create_table(
        "cflo",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "week_start", name="uq_cflo_profile_week"),
    )
    op.create_index(op.f("ix_cflo_profile_id"), "cflo", ["profile_id"], unique=False)
    op.execute("ALTER TABLE cflo ENABLE ROW LEVEL SECURITY")
