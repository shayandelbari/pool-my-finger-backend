"""rename scrape_target.is_listed to is_active

Discovery uses a seed list instead of crawling the listing (robots.txt forbids it), so
"listed" no longer describes the column. Reasoning: docs/model-changes.md.

Revision ID: f5b560f27f8e
Revises: b130dfd0a0e7
Create Date: 2026-11-09 00:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f5b560f27f8e"
down_revision: str | Sequence[str] | None = "b130dfd0a0e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A rename keeps the data; autogenerate would have dropped and re-added the column.
    op.alter_column("scrape_target", "is_listed", new_column_name="is_active")


def downgrade() -> None:
    op.alter_column("scrape_target", "is_active", new_column_name="is_listed")
