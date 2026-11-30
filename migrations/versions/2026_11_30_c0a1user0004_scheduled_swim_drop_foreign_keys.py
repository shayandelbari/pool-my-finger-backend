"""scheduled_swim drop foreign keys that point at keys about to change

series_id points at a key that becomes a UUID, and invited_from_id and group_root_id
point at this table's own key. Those three come off here. The series link and the
invite-source link return, as UUIDs, when this table takes its new shape.
group_root_id does not return. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0004
Revises: c0a1user0003
Create Date: 2026-11-30 14:33:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0004"
down_revision: str | Sequence[str] | None = "c0a1user0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("scheduled_swim_series_id_fkey", "scheduled_swim", type_="foreignkey")
    op.drop_constraint("scheduled_swim_invited_from_id_fkey", "scheduled_swim", type_="foreignkey")
    op.drop_constraint("scheduled_swim_group_root_id_fkey", "scheduled_swim", type_="foreignkey")


def downgrade() -> None:
    op.create_foreign_key(
        "scheduled_swim_group_root_id_fkey",
        "scheduled_swim",
        "scheduled_swim",
        ["group_root_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "scheduled_swim_invited_from_id_fkey",
        "scheduled_swim",
        "scheduled_swim",
        ["invited_from_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "scheduled_swim_series_id_fkey",
        "scheduled_swim",
        "scheduled_swim_series",
        ["series_id"],
        ["id"],
        ondelete="SET NULL",
    )
