"""swim_session drop the scheduled_swim foreign key

scheduled_swim.id becomes a UUID. The log's link comes off here and returns, as a
UUID, after that key exists. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0003
Revises: c0a1user0002
Create Date: 2026-11-30 14:32:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0003"
down_revision: str | Sequence[str] | None = "c0a1user0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("swim_session_scheduled_swim_id_fkey", "swim_session", type_="foreignkey")


def downgrade() -> None:
    op.create_foreign_key(
        "swim_session_scheduled_swim_id_fkey",
        "swim_session",
        "scheduled_swim",
        ["scheduled_swim_id"],
        ["id"],
        ondelete="SET NULL",
    )
