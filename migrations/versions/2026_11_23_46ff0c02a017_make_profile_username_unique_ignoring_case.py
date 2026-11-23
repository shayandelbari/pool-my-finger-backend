"""make profile.username unique ignoring case

"Ada" and "ada" are the same username. Reasoning: docs/model-changes.md.

Revision ID: 46ff0c02a017
Revises: d809587ecac0
Create Date: 2026-11-23 12:02:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel  # noqa: F401  (autogenerate can write SQLModel types, e.g. AutoString)
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "46ff0c02a017"
down_revision: str | Sequence[str] | None = "d809587ecac0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Fails if two existing usernames differ only by case: rename one first.
    op.drop_index(op.f("ix_profile_username"), table_name="profile")
    op.create_index(
        "uq_profile_username_lower", "profile", [sa.text("lower(username)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_profile_username_lower", table_name="profile")
    op.create_index(op.f("ix_profile_username"), "profile", ["username"], unique=True)
