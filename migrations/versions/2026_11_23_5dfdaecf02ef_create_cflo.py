"""create cflo

Weekly C.Flo scores. Reasoning: docs/model-changes.md.

Revision ID: 5dfdaecf02ef
Revises: fbdf9c14e097
Create Date: 2026-11-23 12:12:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5dfdaecf02ef"
down_revision: str | Sequence[str] | None = "fbdf9c14e097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cflo",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["profile.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_id", "week_start", name="uq_cflo_profile_week"),
    )
    op.create_index(op.f("ix_cflo_profile_id"), "cflo", ["profile_id"], unique=False)
    op.execute("ALTER TABLE cflo ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_cflo_profile_id"), table_name="cflo")
    op.drop_table("cflo")
