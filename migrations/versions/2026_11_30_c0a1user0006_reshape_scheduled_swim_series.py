"""reshape scheduled_swim_series

The id becomes a UUID the app creates. (profile_id, id) is unique so a planned swim
can reference a series owned by the same user. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0006
Revises: c0a1user0005
Create Date: 2026-11-30 14:35:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user0006"
down_revision: str | Sequence[str] | None = "c0a1user0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("scheduled_swim_series")
    op.drop_index(op.f("ix_scheduled_swim_series_slot_id"), table_name="scheduled_swim_series")
    op.drop_index(op.f("ix_scheduled_swim_series_profile_id"), table_name="scheduled_swim_series")
    op.drop_table("scheduled_swim_series")
    op.create_table(
        "scheduled_swim_series",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("first_date", sa.Date(), nullable=False),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "id", name="uq_scheduled_swim_series_profile"),
    )
    op.create_index(
        op.f("ix_scheduled_swim_series_profile_id"),
        "scheduled_swim_series",
        ["profile_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_scheduled_swim_series_slot_id"),
        "scheduled_swim_series",
        ["slot_id"],
        unique=False,
    )
    op.execute("ALTER TABLE scheduled_swim_series ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_scheduled_swim_series_slot_id"), table_name="scheduled_swim_series")
    op.drop_index(op.f("ix_scheduled_swim_series_profile_id"), table_name="scheduled_swim_series")
    op.drop_table("scheduled_swim_series")
    op.create_table(
        "scheduled_swim_series",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("first_date", sa.Date(), nullable=False),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_scheduled_swim_series_profile_id"),
        "scheduled_swim_series",
        ["profile_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_scheduled_swim_series_slot_id"),
        "scheduled_swim_series",
        ["slot_id"],
        unique=False,
    )
    op.execute("ALTER TABLE scheduled_swim_series ENABLE ROW LEVEL SECURITY")
