"""drop profile.avatar_url

The app has no avatars, and a new user had to send one. Reasoning: docs/model-
changes.md.

Revision ID: 80f6239c9e46
Revises: 5c7a2e9b4d18
Create Date: 2026-11-23 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "80f6239c9e46"
down_revision: str | Sequence[str] | None = "5c7a2e9b4d18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("profile", "avatar_url")


def downgrade() -> None:
    # Comes back nullable: the dropped values are gone.
    op.add_column("profile", sa.Column("avatar_url", sa.Text(), nullable=True))
