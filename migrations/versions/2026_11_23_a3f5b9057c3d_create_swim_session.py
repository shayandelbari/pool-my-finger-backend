"""create swim_session

Logged swims. The id is a UUID the app creates. Reasoning: docs/model-changes.md.

Revision ID: a3f5b9057c3d
Revises: 4dff25c13042
Create Date: 2026-11-23 12:07:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3f5b9057c3d"
down_revision: str | Sequence[str] | None = "4dff25c13042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "swim_session",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pool_id", sa.BigInteger(), nullable=True),
        sa.Column("other_pool_name", sa.Text(), nullable=True),
        sa.Column("pool_length_meters", sa.SmallInteger(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_health_kit", sa.Boolean(), nullable=False),
        sa.Column("scheduled_swim_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "pool_id IS NULL OR other_pool_name IS NULL", name="ck_swim_session_one_pool"
        ),
        sa.CheckConstraint("pool_length_meters > 0", name="ck_swim_session_pool_length"),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pool_id"], ["pool.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scheduled_swim_id"], ["scheduled_swim.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scheduled_swim_id"),
    )
    op.create_index(
        op.f("ix_swim_session_profile_id"), "swim_session", ["profile_id"], unique=False
    )
    op.create_index(op.f("ix_swim_session_pool_id"), "swim_session", ["pool_id"], unique=False)
    op.execute("ALTER TABLE swim_session ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_swim_session_pool_id"), table_name="swim_session")
    op.drop_index(op.f("ix_swim_session_profile_id"), table_name="swim_session")
    op.drop_table("swim_session")
