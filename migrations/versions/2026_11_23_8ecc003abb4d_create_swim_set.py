"""create swim_set

Sets in a logged swim's workout. Reasoning: docs/model-changes.md.

Revision ID: 8ecc003abb4d
Revises: a3f5b9057c3d
Create Date: 2026-11-23 12:08:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8ecc003abb4d"
down_revision: str | Sequence[str] | None = "a3f5b9057c3d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "swim_set",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("rounds", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("rounds BETWEEN 1 AND 50", name="ck_swim_set_rounds"),
        sa.ForeignKeyConstraint(["session_id"], ["swim_session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "position", name="uq_swim_set_position"),
    )
    op.create_index(op.f("ix_swim_set_session_id"), "swim_set", ["session_id"], unique=False)
    op.execute("ALTER TABLE swim_set ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_swim_set_session_id"), table_name="swim_set")
    op.drop_table("swim_set")
