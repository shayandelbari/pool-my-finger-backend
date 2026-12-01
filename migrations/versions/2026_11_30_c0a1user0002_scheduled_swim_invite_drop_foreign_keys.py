"""scheduled_swim_invite drop foreign keys

The swim and the buddy connection both change their primary key to a UUID. Postgres
will not do that while this table still points at them, so the keys come off here and
go back on once both parents are UUIDs. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0002
Revises: c0a1user0001
Create Date: 2026-11-30 14:31:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0002"
down_revision: str | Sequence[str] | None = "c0a1user0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "scheduled_swim_invite_scheduled_swim_id_fkey",
        "scheduled_swim_invite",
        type_="foreignkey",
    )
    op.drop_constraint(
        "scheduled_swim_invite_swim_buddy_id_fkey",
        "scheduled_swim_invite",
        type_="foreignkey",
    )


def downgrade() -> None:
    op.create_foreign_key(
        "scheduled_swim_invite_swim_buddy_id_fkey",
        "scheduled_swim_invite",
        "swim_buddy",
        ["swim_buddy_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "scheduled_swim_invite_scheduled_swim_id_fkey",
        "scheduled_swim_invite",
        "scheduled_swim",
        ["scheduled_swim_id"],
        ["id"],
        ondelete="CASCADE",
    )
