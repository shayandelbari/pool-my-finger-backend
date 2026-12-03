"""leaderboards and Apple Health import

profile gains the two leaderboard opt-ins. swim_session gains healthkit_uuid,
unique per profile, so one Apple Health workout is never imported twice. A partial
index on swim_session serves the weekly boards. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0019
Revises: c0a1user0018
Create Date: 2026-12-03 16:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c0a1user0019"
down_revision: str | Sequence[str] | None = "c0a1user0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "profile",
        sa.Column("on_leaderboards", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "profile",
        sa.Column(
            "on_public_leaderboard", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column("swim_session", sa.Column("healthkit_uuid", sa.Uuid(), nullable=True))
    op.create_unique_constraint(
        "uq_swim_session_profile_healthkit", "swim_session", ["profile_id", "healthkit_uuid"]
    )
    op.create_index(
        "ix_swim_session_health_started",
        "swim_session",
        ["started_at"],
        unique=False,
        postgresql_where=sa.text("is_health_kit"),
    )


def downgrade() -> None:
    op.drop_index("ix_swim_session_health_started", table_name="swim_session")
    op.drop_constraint("uq_swim_session_profile_healthkit", "swim_session", type_="unique")
    op.drop_column("swim_session", "healthkit_uuid")
    op.drop_column("profile", "on_public_leaderboard")
    op.drop_column("profile", "on_leaderboards")
