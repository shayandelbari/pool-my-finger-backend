"""create swim_set_rest

Timed rests inside a set. Reasoning: docs/model-changes.md.

Revision ID: bada832b196c
Revises: e9033ee5fe2c
Create Date: 2026-11-23 12:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bada832b196c"
down_revision: str | Sequence[str] | None = "e9033ee5fe2c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "swim_set_rest",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("set_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.CheckConstraint("seconds > 0", name="ck_swim_set_rest_seconds"),
        sa.ForeignKeyConstraint(["set_id"], ["swim_set.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_swim_set_rest_set_id"), "swim_set_rest", ["set_id"], unique=False)
    op.execute("ALTER TABLE swim_set_rest ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_swim_set_rest_set_id"), table_name="swim_set_rest")
    op.drop_table("swim_set_rest")
