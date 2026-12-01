"""create calendar_outbox

A Google Calendar write waiting to be tried again. swim_id is not a foreign key: a
delete is still owed after the swim is gone. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0012
Revises: c0a1user0011
Create Date: 2026-11-30 14:47:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c0a1user0012"
down_revision: str | Sequence[str] | None = "c0a1user0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "calendar_outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("swim_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_calendar_outbox_profile_id"), "calendar_outbox", ["profile_id"], unique=False
    )
    op.execute("ALTER TABLE calendar_outbox ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_calendar_outbox_profile_id"), table_name="calendar_outbox")
    op.drop_table("calendar_outbox")
