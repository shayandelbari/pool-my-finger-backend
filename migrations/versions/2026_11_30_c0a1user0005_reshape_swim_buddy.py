"""reshape swim_buddy

One row per pair, stored in order, with a UUID id. This replaces the least/greatest
index, which SQLite could not enforce and which made alembic check fail.
Reasoning: docs/model-changes.md.

Revision ID: c0a1user0005
Revises: c0a1user0004
Create Date: 2026-11-30 14:34:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user0005"
down_revision: str | Sequence[str] | None = "c0a1user0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("swim_buddy")
    op.drop_index("uq_swim_buddy_pair", table_name="swim_buddy")
    op.drop_index(op.f("ix_swim_buddy_addressee_id"), table_name="swim_buddy")
    op.drop_index(op.f("ix_swim_buddy_requester_id"), table_name="swim_buddy")
    op.drop_table("swim_buddy")
    op.create_table(
        "swim_buddy",
        sa.Column("user_low_id", sa.Uuid(), nullable=False),
        sa.Column("user_high_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("blocked_by", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("declined_count", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("user_low_id < user_high_id", name="ck_swim_buddy_ordered_pair"),
        sa.UniqueConstraint("user_low_id", "user_high_id", name="uq_swim_buddy_pair"),
        sa.CheckConstraint(
            "requested_by = user_low_id OR requested_by = user_high_id",
            name="ck_swim_buddy_requested_by_pair",
        ),
        sa.CheckConstraint(
            "blocked_by IS NULL OR blocked_by = user_low_id OR blocked_by = user_high_id",
            name="ck_swim_buddy_blocked_by_pair",
        ),
        sa.ForeignKeyConstraint(["user_low_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_high_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocked_by"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("ALTER TABLE swim_buddy ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("swim_buddy")
    op.create_table(
        "swim_buddy",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("requester_id", sa.Uuid(), nullable=False),
        sa.Column("addressee_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("declined_count", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("requester_id <> addressee_id", name="ck_swim_buddy_not_self"),
        sa.ForeignKeyConstraint(["requester_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["addressee_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_swim_buddy_requester_id"), "swim_buddy", ["requester_id"], unique=False
    )
    op.create_index(
        op.f("ix_swim_buddy_addressee_id"), "swim_buddy", ["addressee_id"], unique=False
    )
    op.create_index(
        "uq_swim_buddy_pair",
        "swim_buddy",
        [
            sa.text("least(requester_id, addressee_id)"),
            sa.text("greatest(requester_id, addressee_id)"),
        ],
        unique=True,
    )
    op.execute("ALTER TABLE swim_buddy ENABLE ROW LEVEL SECURITY")
