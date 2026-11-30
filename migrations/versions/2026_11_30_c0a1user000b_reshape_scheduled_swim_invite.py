"""reshape scheduled_swim_invite

The id and both foreign keys become UUIDs. The keys were removed before the parents
changed; this puts them back. Reasoning: docs/model-changes.md.

Revision ID: c0a1user000b
Revises: c0a1user000a
Create Date: 2026-11-30 14:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user000b"
down_revision: str | Sequence[str] | None = "c0a1user000a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("scheduled_swim_invite")
    op.drop_index(
        op.f("ix_scheduled_swim_invite_swim_buddy_id"), table_name="scheduled_swim_invite"
    )
    op.drop_index(
        op.f("ix_scheduled_swim_invite_scheduled_swim_id"), table_name="scheduled_swim_invite"
    )
    op.drop_table("scheduled_swim_invite")
    op.create_table(
        "scheduled_swim_invite",
        sa.Column("scheduled_swim_id", sa.Uuid(), nullable=False),
        sa.Column("swim_buddy_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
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
    """Restore bigint columns with the foreign keys still off.

    Both parents are still UUIDs until their own migrations are reversed.
    """
    op.drop_index(
        op.f("ix_scheduled_swim_invite_swim_buddy_id"), table_name="scheduled_swim_invite"
    )
    op.drop_index(
        op.f("ix_scheduled_swim_invite_scheduled_swim_id"), table_name="scheduled_swim_invite"
    )
    op.drop_table("scheduled_swim_invite")
    op.create_table(
        "scheduled_swim_invite",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("scheduled_swim_id", sa.BigInteger(), nullable=False),
        sa.Column("swim_buddy_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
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
