"""share notes jobs between snapshots

page_snapshot.llm_job_id is no longer unique (versions with the same free text share a
job), and notes_imported_at records when the job's result was applied.
Reasoning: docs/model-changes.md.

Revision ID: f025de0781b9
Revises: 4336dbd05bd7
Create Date: 2026-11-16 00:00:01.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f025de0781b9"
down_revision: str | Sequence[str] | None = "4336dbd05bd7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The unique constraint was created without a name, so it has Postgres's default one.
    op.drop_constraint("page_snapshot_llm_job_id_key", "page_snapshot", type_="unique")
    op.create_index(
        op.f("ix_page_snapshot_llm_job_id"), "page_snapshot", ["llm_job_id"], unique=False
    )
    op.add_column(
        "page_snapshot",
        sa.Column("notes_imported_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    # Fails if two snapshots share a job by then; that is the point of the constraint.
    op.drop_column("page_snapshot", "notes_imported_at")
    op.drop_index(op.f("ix_page_snapshot_llm_job_id"), table_name="page_snapshot")
    op.create_unique_constraint("page_snapshot_llm_job_id_key", "page_snapshot", ["llm_job_id"])
