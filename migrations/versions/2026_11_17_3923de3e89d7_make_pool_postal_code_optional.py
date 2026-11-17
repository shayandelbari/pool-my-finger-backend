"""make pool.postal_code optional

montreal.ca publishes no postal code for some pools. Reasoning: docs/model-changes.md.

Revision ID: 3923de3e89d7
Revises: f025de0781b9
Create Date: 2026-11-17 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3923de3e89d7"
down_revision: str | Sequence[str] | None = "f025de0781b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("pool", "postal_code", existing_type=sa.Text(), nullable=True)


def downgrade() -> None:
    # Fails while any pool has no postal code: decide what to do with those rows first.
    op.alter_column("pool", "postal_code", existing_type=sa.Text(), nullable=False)
