"""create scheduled_swim_series

Weekly repeats of a planned swim: one row per series, one scheduled_swim per date.
Reasoning: docs/model-changes.md.

Revision ID: 2193a3bebec9
Revises: 1bf624713690
Create Date: 2026-11-23 12:04:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2193a3bebec9"
down_revision: str | Sequence[str] | None = "1bf624713690"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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
        op.f("ix_scheduled_swim_series_slot_id"), "scheduled_swim_series", ["slot_id"], unique=False
    )
    op.execute("ALTER TABLE scheduled_swim_series ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_scheduled_swim_series_slot_id"), table_name="scheduled_swim_series")
    op.drop_index(op.f("ix_scheduled_swim_series_profile_id"), table_name="scheduled_swim_series")
    op.drop_table("scheduled_swim_series")
