"""create scheduled_swim_invite

An invite from one planned swim to one Swim Buddy. Reasoning: docs/model-changes.md.

Revision ID: 4dff25c13042
Revises: 78016b5b4cf2
Create Date: 2026-11-23 12:06:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4dff25c13042"
down_revision: str | Sequence[str] | None = "78016b5b4cf2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduled_swim_invite",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("scheduled_swim_id", sa.BigInteger(), nullable=False),
        sa.Column("swim_buddy_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["scheduled_swim_id"], ["scheduled_swim.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["swim_buddy_id"], ["swim_buddy.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scheduled_swim_id", "swim_buddy_id", name="uq_scheduled_swim_invite_swim_buddy"
        ),
    )
    op.create_index(
        op.f("ix_scheduled_swim_invite_scheduled_swim_id"),
        "scheduled_swim_invite",
        ["scheduled_swim_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_scheduled_swim_invite_swim_buddy_id"),
        "scheduled_swim_invite",
        ["swim_buddy_id"],
        unique=False,
    )
    op.execute("ALTER TABLE scheduled_swim_invite ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(
        op.f("ix_scheduled_swim_invite_swim_buddy_id"), table_name="scheduled_swim_invite"
    )
    op.drop_index(
        op.f("ix_scheduled_swim_invite_scheduled_swim_id"), table_name="scheduled_swim_invite"
    )
    op.drop_table("scheduled_swim_invite")
