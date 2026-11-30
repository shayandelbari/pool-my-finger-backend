"""create swim_group

The people swimming together in one session. Each person's planned swim points here;
nobody's swim holds the group. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0007
Revises: c0a1user0006
Create Date: 2026-11-30 14:36:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c0a1user0007"
down_revision: str | Sequence[str] | None = "c0a1user0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "swim_group",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slot_id", "on_date", name="uq_swim_group_slot_date"),
    )
    op.create_index(op.f("ix_swim_group_slot_id"), "swim_group", ["slot_id"], unique=False)
    op.execute("ALTER TABLE swim_group ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_swim_group_slot_id"), table_name="swim_group")
    op.drop_table("swim_group")
