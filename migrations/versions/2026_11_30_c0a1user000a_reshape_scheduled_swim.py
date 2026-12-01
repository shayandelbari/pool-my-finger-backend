"""reshape scheduled_swim

One planned swim on one date, with a UUID id. The City's status is computed, so the
stored status goes away. calendar_state tracks the Google event. The series link
requires the same user. group_id replaces group_root_id. Joined-swim columns stay
out. Reasoning: docs/model-changes.md.

Revision ID: c0a1user000a
Revises: c0a1user0009
Create Date: 2026-11-30 14:39:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.empty import refuse_if_rows

revision: str = "c0a1user000a"
down_revision: str | Sequence[str] | None = "c0a1user0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    refuse_if_rows("scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_group_root_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_invited_from_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_series_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_slot_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_profile_id"), table_name="scheduled_swim")
    op.drop_table("scheduled_swim")
    op.create_table(
        "scheduled_swim",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("google_event_id", sa.Text(), nullable=True),
        sa.Column("calendar_state", sa.String(length=20), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("series_id", sa.Uuid(), nullable=True),
        sa.Column("invited_from_id", sa.Uuid(), nullable=True),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_scheduled_swim_ends_after_start"),
        sa.UniqueConstraint(
            "profile_id", "slot_id", "on_date", name="uq_scheduled_swim_profile_slot_date"
        ),
        sa.UniqueConstraint("profile_id", "id", name="uq_scheduled_swim_profile"),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["profile_id", "series_id"],
            ["scheduled_swim_series.profile_id", "scheduled_swim_series.id"],
            name="fk_scheduled_swim_series_same_user",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["invited_from_id"], ["scheduled_swim.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["group_id"], ["swim_group.id"], ondelete="SET NULL"),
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
        op.f("ix_scheduled_swim_group_id"), "scheduled_swim", ["group_id"], unique=False
    )
    op.create_index(
        "ix_scheduled_swim_profile_starts", "scheduled_swim", ["profile_id", "starts_at"]
    )
    op.execute("ALTER TABLE scheduled_swim ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Restore the table as it was after its foreign keys were dropped.

    The series key is still a UUID until that table's own migration is reversed, so
    these columns come back without their foreign keys. That migration's downgrade
    puts the keys back once both sides are bigints again.
    """
    op.drop_index("ix_scheduled_swim_profile_starts", table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_group_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_invited_from_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_series_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_slot_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_profile_id"), table_name="scheduled_swim")
    op.drop_table("scheduled_swim")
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
