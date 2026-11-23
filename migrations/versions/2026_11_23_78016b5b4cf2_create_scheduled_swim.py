"""create scheduled_swim

Planned swims (the in-app calendar), owned by a profile, pointing at a slot. Reasoning:
docs/model-changes.md.

Revision ID: 78016b5b4cf2
Revises: 2193a3bebec9
Create Date: 2026-11-23 12:05:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "78016b5b4cf2"
down_revision: str | Sequence[str] | None = "2193a3bebec9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduled_swim",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reminder_minutes_before", sa.SmallInteger(), nullable=True),
        sa.Column("google_event_id", sa.Text(), nullable=True),
        sa.Column("series_id", sa.BigInteger(), nullable=True),
        sa.Column("invited_from_id", sa.BigInteger(), nullable=True),
        sa.Column("group_root_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_scheduled_swim_ends_after_start"),
        sa.CheckConstraint(
            "reminder_minutes_before IS NULL OR reminder_minutes_before > 0",
            name="ck_scheduled_swim_reminder_positive",
        ),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["series_id"], ["scheduled_swim_series.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["invited_from_id"], ["scheduled_swim.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["group_root_id"], ["scheduled_swim.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_scheduled_swim_profile_id"), "scheduled_swim", ["profile_id"], unique=False
    )
    op.create_index(op.f("ix_scheduled_swim_slot_id"), "scheduled_swim", ["slot_id"], unique=False)
    op.create_index(
        op.f("ix_scheduled_swim_series_id"), "scheduled_swim", ["series_id"], unique=False
    )
    op.create_index(
        op.f("ix_scheduled_swim_invited_from_id"),
        "scheduled_swim",
        ["invited_from_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_scheduled_swim_group_root_id"), "scheduled_swim", ["group_root_id"], unique=False
    )
    op.execute("ALTER TABLE scheduled_swim ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_scheduled_swim_group_root_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_invited_from_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_series_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_slot_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_profile_id"), table_name="scheduled_swim")
    op.drop_table("scheduled_swim")
