"""create notification

One in-app notice. kind is a string so a new kind does not need a migration.
One open notice per swim and kind. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0010
Revises: c0a1user000f
Create Date: 2026-11-30 14:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c0a1user0010"
down_revision: str | Sequence[str] | None = "c0a1user000f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notification",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("swim_id", sa.Uuid(), nullable=True),
        sa.Column("on_date", sa.Date(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("city_text", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["swim_id"], ["scheduled_swim.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_notification_profile_id"), "notification", ["profile_id"], unique=False
    )
    op.create_index(op.f("ix_notification_swim_id"), "notification", ["swim_id"], unique=False)
    op.create_index(
        "uq_notification_open_swim_kind",
        "notification",
        ["swim_id", "kind"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL AND swim_id IS NOT NULL"),
    )
    op.execute("ALTER TABLE notification ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("uq_notification_open_swim_kind", table_name="notification")
    op.drop_index(op.f("ix_notification_swim_id"), table_name="notification")
    op.drop_index(op.f("ix_notification_profile_id"), table_name="notification")
    op.drop_table("notification")
