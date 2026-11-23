"""make profile.display_name optional

The app shows the username when a profile has no display name. Reasoning: docs/model-
changes.md.

Revision ID: d809587ecac0
Revises: 80f6239c9e46
Create Date: 2026-11-23 12:01:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d809587ecac0"
down_revision: str | Sequence[str] | None = "80f6239c9e46"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("profile", "display_name", existing_type=sa.Text(), nullable=True)


def downgrade() -> None:
    # Fails while any profile has no display name: fill those rows first.
    op.alter_column("profile", "display_name", existing_type=sa.Text(), nullable=False)
