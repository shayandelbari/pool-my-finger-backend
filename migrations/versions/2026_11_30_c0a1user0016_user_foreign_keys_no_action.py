"""user foreign keys: NO ACTION instead of RESTRICT

Three foreign keys join two tables that both cascade from profile. RESTRICT is checked
at once, so deleting a profile failed whenever Postgres removed the referenced row
first. NO ACTION is checked at the end of the statement: the cascade goes through, and
a direct delete of a referenced row is still refused. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0016
Revises: c0a1user0015
Create Date: 2026-11-30 21:01:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0016"
down_revision: str | Sequence[str] | None = "c0a1user0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (name, table, columns, referred table, referred columns)
KEYS = [
    (
        "fk_swim_session_scheduled_swim_same_user",
        "swim_session",
        ["profile_id", "scheduled_swim_id"],
        "scheduled_swim",
        ["profile_id", "id"],
    ),
    (
        "fk_scheduled_swim_series_same_user",
        "scheduled_swim",
        ["profile_id", "series_id"],
        "scheduled_swim_series",
        ["profile_id", "id"],
    ),
    ("cflo_goal_id_fkey", "cflo", ["goal_id"], "goal", ["id"]),
]


def upgrade() -> None:
    for name, table, columns, referred, referred_columns in KEYS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, referred, columns, referred_columns)


def downgrade() -> None:
    for name, table, columns, referred, referred_columns in KEYS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, referred, columns, referred_columns, ondelete="RESTRICT")
