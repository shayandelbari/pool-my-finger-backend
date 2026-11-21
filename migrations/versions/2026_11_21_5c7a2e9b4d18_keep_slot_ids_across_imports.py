"""keep slot ids across imports

swim_period and swim_slot get removed_at and a unique natural key, so the scraper can
update rows in place instead of replacing them. Before the period key is added, period
cards of one pool that share it (same activity, label and start date; 11 groups on
2026-11-21) are merged: their slots move to the oldest row and the others are deleted.
Reasoning: docs/model-changes.md.

Revision ID: 5c7a2e9b4d18
Revises: 8e5b1f0c2d47
Create Date: 2026-11-21 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5c7a2e9b4d18"
down_revision: str | Sequence[str] | None = "8e5b1f0c2d47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("swim_period", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("swim_slot", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))

    # Merge period cards that share the new key into the oldest of them.
    op.execute(
        """
        WITH keeper AS (
            SELECT id, MIN(id) OVER (PARTITION BY pool_id, activity, label, valid_from) AS keep_id
            FROM swim_period
        )
        UPDATE swim_slot SET period_id = keeper.keep_id
        FROM keeper
        WHERE swim_slot.period_id = keeper.id AND keeper.id <> keeper.keep_id
        """
    )
    op.execute(
        """
        DELETE FROM swim_period p
        USING swim_period older
        WHERE older.pool_id = p.pool_id AND older.activity = p.activity
          AND older.label = p.label AND older.valid_from = p.valid_from
          AND older.id < p.id
        """
    )

    op.create_unique_constraint(
        "uq_swim_period_key", "swim_period", ["pool_id", "activity", "label", "valid_from"]
    )
    op.create_unique_constraint(
        "uq_swim_slot_key",
        "swim_slot",
        ["period_id", "weekday", "start_time", "end_time", "audience_label", "source"],
    )


def downgrade() -> None:
    # The merged period cards are not split again: the next import doesn't need them split.
    op.drop_constraint("uq_swim_slot_key", "swim_slot", type_="unique")
    op.drop_constraint("uq_swim_period_key", "swim_period", type_="unique")
    op.drop_column("swim_slot", "removed_at")
    op.drop_column("swim_period", "removed_at")
