"""add swim_slot.notice

A flag on a slot that something on the page may stop it from running (a partial
closure that affects lane swimming). Reasoning: docs/model-changes.md.

Revision ID: 8e5b1f0c2d47
Revises: 3923de3e89d7
Create Date: 2026-11-18 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e5b1f0c2d47"
down_revision: str | Sequence[str] | None = "3923de3e89d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("swim_slot", sa.Column("notice", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("swim_slot", "notice")
