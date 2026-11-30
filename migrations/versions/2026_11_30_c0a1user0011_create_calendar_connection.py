"""create calendar_connection

One Google Calendar connection per profile. The refresh token is stored encrypted.
Access tokens are not stored. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0011
Revises: c0a1user0010
Create Date: 2026-11-30 14:46:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c0a1user0011"
down_revision: str | Sequence[str] | None = "c0a1user0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "calendar_connection",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("google_account_email", sa.Text(), nullable=False),
        sa.Column("google_subject", sa.Text(), nullable=False),
        sa.Column("calendar_id", sa.Text(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=False),
        sa.Column("granted_scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sync_token", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("profile_id"),
    )
    op.execute("ALTER TABLE calendar_connection ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("calendar_connection")
