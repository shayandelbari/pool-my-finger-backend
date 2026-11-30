"""reshape swim_session

The workout becomes one JSON document on the log, with totals the backend writes.
scheduled_swim_id becomes a UUID and must belong to the same user. The foreign key
uses ON DELETE RESTRICT: a composite key cannot null only the swim id while
profile_id stays. The API clears the link before deleting a planned swim.
Reasoning: docs/model-changes.md.

Revision ID: c0a1user000c
Revises: c0a1user000b
Create Date: 2026-11-30 14:41:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.empty import refuse_if_rows

revision: str = "c0a1user000c"
down_revision: str | Sequence[str] | None = "c0a1user000b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMPTY_WORKOUT = """'{"version": 1, "items": []}'"""


def upgrade() -> None:
    refuse_if_rows("swim_session")
    op.drop_constraint("swim_session_scheduled_swim_id_key", "swim_session", type_="unique")
    op.drop_column("swim_session", "scheduled_swim_id")
    op.add_column(
        "swim_session",
        sa.Column(
            "workout",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text(_EMPTY_WORKOUT),
        ),
    )
    op.add_column(
        "swim_session",
        sa.Column("total_meters", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "swim_session",
        sa.Column("total_seconds", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column("swim_session", sa.Column("scheduled_swim_id", sa.Uuid(), nullable=True))
    op.create_check_constraint("ck_swim_session_meters", "swim_session", "total_meters >= 0")
    op.create_check_constraint("ck_swim_session_seconds", "swim_session", "total_seconds >= 0")
    op.create_unique_constraint("uq_swim_session_profile", "swim_session", ["profile_id", "id"])
    op.create_unique_constraint(
        "uq_swim_session_scheduled_swim", "swim_session", ["scheduled_swim_id"]
    )
    op.create_foreign_key(
        "fk_swim_session_scheduled_swim_same_user",
        "swim_session",
        "scheduled_swim",
        ["profile_id", "scheduled_swim_id"],
        ["profile_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_swim_session_profile_started",
        "swim_session",
        ["profile_id", sa.text("started_at DESC")],
    )


def downgrade() -> None:
    """Restore the bigint link with its foreign key still off.

    scheduled_swim.id is still a UUID until that table's migration is reversed.
    """
    op.drop_index("ix_swim_session_profile_started", table_name="swim_session")
    op.drop_constraint(
        "fk_swim_session_scheduled_swim_same_user", "swim_session", type_="foreignkey"
    )
    op.drop_constraint("uq_swim_session_scheduled_swim", "swim_session", type_="unique")
    op.drop_constraint("uq_swim_session_profile", "swim_session", type_="unique")
    op.drop_constraint("ck_swim_session_seconds", "swim_session", type_="check")
    op.drop_constraint("ck_swim_session_meters", "swim_session", type_="check")
    op.drop_column("swim_session", "scheduled_swim_id")
    op.drop_column("swim_session", "total_seconds")
    op.drop_column("swim_session", "total_meters")
    op.drop_column("swim_session", "workout")
    op.add_column("swim_session", sa.Column("scheduled_swim_id", sa.BigInteger(), nullable=True))
    op.create_unique_constraint(
        "swim_session_scheduled_swim_id_key", "swim_session", ["scheduled_swim_id"]
    )
