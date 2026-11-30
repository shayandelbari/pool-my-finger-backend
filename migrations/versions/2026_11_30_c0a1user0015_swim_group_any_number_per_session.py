"""swim_group: any number of groups per session

The unique (slot_id, on_date) allowed one group per session in the whole app, so
people who don't know each other would have shared a group. Reasoning:
docs/model-changes.md.

Revision ID: c0a1user0015
Revises: c0a1user0014
Create Date: 2026-11-30 21:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0015"
down_revision: str | Sequence[str] | None = "c0a1user0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_swim_group_slot_date", "swim_group", type_="unique")


def downgrade() -> None:
    # Fails if a session already has two groups; that is the state this undoes.
    op.create_unique_constraint("uq_swim_group_slot_date", "swim_group", ["slot_id", "on_date"])
