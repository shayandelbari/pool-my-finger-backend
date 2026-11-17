"""add snapshot pipeline columns

page_snapshot keeps the raw page, the parser's output and two fingerprints;
scrape_target records its last error. Reasoning: docs/model-changes.md.

Revision ID: 4336dbd05bd7
Revises: 6c113802097f
Create Date: 2026-11-16 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "4336dbd05bd7"
down_revision: str | Sequence[str] | None = "6c113802097f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The new page_snapshot columns are required and have no default. That works because
    # nothing has written a snapshot yet: the table is empty everywhere.
    op.add_column("page_snapshot", sa.Column("data_hash", sa.String(length=64), nullable=False))
    op.add_column("page_snapshot", sa.Column("notes_hash", sa.String(length=64), nullable=False))
    op.add_column("page_snapshot", sa.Column("raw_html", sa.LargeBinary(), nullable=False))
    op.add_column(
        "page_snapshot",
        sa.Column("parsed", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    )
    op.add_column("page_snapshot", sa.Column("parser_version", sa.Integer(), nullable=False))
    op.add_column("page_snapshot", sa.Column("import_error", sa.Text(), nullable=True))
    op.add_column("scrape_target", sa.Column("last_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("scrape_target", "last_error")
    op.drop_column("page_snapshot", "import_error")
    op.drop_column("page_snapshot", "parser_version")
    op.drop_column("page_snapshot", "parsed")
    op.drop_column("page_snapshot", "raw_html")
    op.drop_column("page_snapshot", "notes_hash")
    op.drop_column("page_snapshot", "data_hash")
