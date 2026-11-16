"""create pool catalog and profile tables

Revision ID: 6c113802097f
Revises: f5b560f27f8e
Create Date: 2026-11-11 23:34:50.974783

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6c113802097f"
down_revision: str | Sequence[str] | None = "f5b560f27f8e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "region",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_region_code"), "region", ["code"], unique=True)

    op.create_table(
        "pool_type",
        sa.Column("id", sa.SmallInteger(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pool_type_code"), "pool_type", ["code"], unique=True)

    op.create_table(
        "pool",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("region_id", sa.BigInteger(), nullable=False),
        sa.Column("pool_type_id", sa.SmallInteger(), nullable=False),
        sa.Column("street_address", sa.Text(), nullable=False),
        sa.Column("postal_code", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=False),
        sa.Column("longitude", sa.Double(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("access", sa.String(length=20), nullable=False),
        sa.Column("fees_note", sa.Text(), nullable=True),
        sa.Column("external_schedule_url", sa.Text(), nullable=True),
        sa.Column("closure_notice", sa.Text(), nullable=True),
        sa.Column("closure_source", sa.String(length=20), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("source_snapshot_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["region_id"], ["region.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pool_type_id"], ["pool_type.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_snapshot_id"], ["page_snapshot.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pool_region_id"), "pool", ["region_id"], unique=False)
    op.create_index(op.f("ix_pool_pool_type_id"), "pool", ["pool_type_id"], unique=False)
    op.create_index(op.f("ix_pool_source_id"), "pool", ["source_id"], unique=True)
    op.create_index(
        op.f("ix_pool_source_snapshot_id"), "pool", ["source_snapshot_id"], unique=False
    )

    op.create_table(
        "swim_period",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("pool_id", sa.BigInteger(), nullable=False),
        sa.Column("activity", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("source_snapshot_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["pool_id"], ["pool.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_snapshot_id"], ["page_snapshot.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_swim_period_pool_id"), "swim_period", ["pool_id"], unique=False)
    op.create_index(
        op.f("ix_swim_period_source_snapshot_id"),
        "swim_period",
        ["source_snapshot_id"],
        unique=False,
    )

    op.create_table(
        "swim_slot",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("period_id", sa.BigInteger(), nullable=False),
        sa.Column("weekday", sa.String(length=20), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("audience", sa.String(length=20), nullable=False),
        sa.Column("audience_label", sa.Text(), nullable=False),
        sa.Column("min_age", sa.SmallInteger(), nullable=True),
        sa.Column("max_age", sa.SmallInteger(), nullable=True),
        sa.Column("is_cancelled", sa.Boolean(), nullable=False),
        sa.Column("lane_count", sa.SmallInteger(), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(["period_id"], ["swim_period.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_swim_slot_period_id"), "swim_slot", ["period_id"], unique=False)

    op.create_table(
        "opening_hours",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("pool_id", sa.BigInteger(), nullable=False),
        sa.Column("weekday", sa.String(length=20), nullable=True),
        sa.Column("opens", sa.Time(), nullable=False),
        sa.Column("closes", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False),
        sa.Column("source_snapshot_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["pool_id"], ["pool.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_snapshot_id"], ["page_snapshot.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_opening_hours_pool_id"), "opening_hours", ["pool_id"], unique=False)
    op.create_index(
        op.f("ix_opening_hours_source_snapshot_id"),
        "opening_hours",
        ["source_snapshot_id"],
        unique=False,
    )

    op.create_table(
        "pool_note",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("pool_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("possibly_stale", sa.Boolean(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("llm_job_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["pool_id"], ["pool.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["llm_job_id"], ["llm_job.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pool_note_pool_id"), "pool_note", ["pool_id"], unique=False)
    op.create_index(op.f("ix_pool_note_llm_job_id"), "pool_note", ["llm_job_id"], unique=False)

    op.create_table(
        "profile",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("avatar_url", sa.Text(), nullable=False),
        sa.Column("home_region_id", sa.BigInteger(), nullable=True),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["home_region_id"], ["region.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_profile_username"), "profile", ["username"], unique=True)
    op.create_index(op.f("ix_profile_home_region_id"), "profile", ["home_region_id"], unique=False)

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

    # Only this backend should touch these tables. It connects as the postgres role,
    # which bypasses RLS; with RLS on and no policies, Supabase's public Data API can't.
    op.execute("ALTER TABLE region ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pool_type ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pool ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE swim_period ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE swim_slot ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE opening_hours ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pool_note ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE profile ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE user_schedule ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_user_schedule_profile_id"), table_name="user_schedule")
    op.drop_table("user_schedule")
    op.drop_index(op.f("ix_profile_home_region_id"), table_name="profile")
    op.drop_index(op.f("ix_profile_username"), table_name="profile")
    op.drop_table("profile")
    op.drop_index(op.f("ix_pool_note_llm_job_id"), table_name="pool_note")
    op.drop_index(op.f("ix_pool_note_pool_id"), table_name="pool_note")
    op.drop_table("pool_note")
    op.drop_index(op.f("ix_swim_slot_period_id"), table_name="swim_slot")
    op.drop_table("swim_slot")
    op.drop_index(op.f("ix_opening_hours_source_snapshot_id"), table_name="opening_hours")
    op.drop_index(op.f("ix_opening_hours_pool_id"), table_name="opening_hours")
    op.drop_table("opening_hours")
    op.drop_index(op.f("ix_swim_period_source_snapshot_id"), table_name="swim_period")
    op.drop_index(op.f("ix_swim_period_pool_id"), table_name="swim_period")
    op.drop_table("swim_period")
    op.drop_index(op.f("ix_pool_source_snapshot_id"), table_name="pool")
    op.drop_index(op.f("ix_pool_source_id"), table_name="pool")
    op.drop_index(op.f("ix_pool_pool_type_id"), table_name="pool")
    op.drop_index(op.f("ix_pool_region_id"), table_name="pool")
    op.drop_table("pool")
    op.drop_index(op.f("ix_pool_type_code"), table_name="pool_type")
    op.drop_table("pool_type")
    op.drop_index(op.f("ix_region_code"), table_name="region")
    op.drop_table("region")
