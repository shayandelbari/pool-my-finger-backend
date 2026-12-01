"""drop user_schedule

The per-user schedule list was replaced by scheduled_swim. Nothing points at this
table. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0001
Revises: 5dfdaecf02ef
Create Date: 2026-11-30 14:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user0001"
down_revision: str | Sequence[str] | None = "5dfdaecf02ef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("user_schedule")
    op.drop_index(op.f("ix_user_schedule_profile_id"), table_name="user_schedule")
    op.drop_table("user_schedule")


def downgrade() -> None:
    op.create_table(
        "user_schedule",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_user_schedule_profile_id"), "user_schedule", ["profile_id"], unique=True
    )
    op.execute("ALTER TABLE user_schedule ENABLE ROW LEVEL SECURITY")
