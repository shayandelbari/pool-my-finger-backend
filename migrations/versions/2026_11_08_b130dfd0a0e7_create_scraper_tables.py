"""create scraper target and snapshot tables

Revision ID: b130dfd0a0e7
Revises: 1ac153b3272e
Create Date: 2026-11-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b130dfd0a0e7"
down_revision: str | Sequence[str] | None = "1ac153b3272e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scrape_target",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("listing_title", sa.String(length=300), nullable=True),
        sa.Column("is_listed", sa.Boolean(), nullable=False),
        sa.Column("next_check_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_content_hash", sa.String(length=64), nullable=True),
        sa.Column("etag", sa.String(length=200), nullable=True),
        sa.Column("last_modified", sa.String(length=100), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_scrape_target_source_id"), "scrape_target", ["source_id"], unique=True)
    op.create_index(
        op.f("ix_scrape_target_next_check_at"), "scrape_target", ["next_check_at"], unique=False
    )

    op.create_table(
        "page_snapshot",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("llm_job_id", sa.Integer(), nullable=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_id"], ["scrape_target.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["llm_job_id"], ["llm_job.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_id", "content_hash", name="uq_page_snapshot_target_hash"),
        sa.UniqueConstraint("llm_job_id"),
    )

    # Only this backend should touch these tables. It connects as the postgres role,
    # which bypasses RLS; with RLS on and no policies, Supabase's public Data API can't.
    op.execute("ALTER TABLE scrape_target ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE page_snapshot ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("page_snapshot")
    op.drop_index(op.f("ix_scrape_target_next_check_at"), table_name="scrape_target")
    op.drop_index(op.f("ix_scrape_target_source_id"), table_name="scrape_target")
    op.drop_table("scrape_target")
