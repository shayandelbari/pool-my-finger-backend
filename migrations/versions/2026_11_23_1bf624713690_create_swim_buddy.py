"""create swim_buddy

Swim Buddy connections: one row per pair of profiles. Reasoning: docs/model-changes.md.

Revision ID: 1bf624713690
Revises: 46ff0c02a017
Create Date: 2026-11-23 12:03:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1bf624713690"
down_revision: str | Sequence[str] | None = "46ff0c02a017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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
    # One row per pair, whichever of the two asked. Not in the model: SQLite (the tests'
    # database) has no least/greatest.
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


def downgrade() -> None:
    op.drop_index("uq_swim_buddy_pair", table_name="swim_buddy")
    op.drop_index(op.f("ix_swim_buddy_addressee_id"), table_name="swim_buddy")
    op.drop_index(op.f("ix_swim_buddy_requester_id"), table_name="swim_buddy")
    op.drop_table("swim_buddy")
