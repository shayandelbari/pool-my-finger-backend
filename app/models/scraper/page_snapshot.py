from datetime import datetime

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class PageSnapshot(SQLModel, table=True):
    """The cleaned text of a target's page, stored once per distinct version.

    A row is written only when the content hash is new for that target. If a page
    goes back to an earlier version, the existing row is reused, along with what was
    already extracted from it, so no model call is needed.

    Lifecycle: created with no job → the scraper queues an extraction job and sets
    llm_job_id → the worker fills in the job's result → the scraper's import step
    reads it and sets imported_at.
    """

    __tablename__ = "page_snapshot"
    __table_args__ = (
        sa.UniqueConstraint("target_id", "content_hash", name="uq_page_snapshot_target_hash"),
    )

    id: int | None = Field(default=None, primary_key=True)
    # No separate index needed: the unique constraint above starts with target_id.
    target_id: int = Field(foreign_key="scrape_target.id", ondelete="CASCADE")
    content_hash: str = Field(max_length=64)
    # Main content only (navigation, scripts and footer removed): this is what the
    # model reads, and it is far smaller than the raw HTML.
    content: str = Field(sa_type=sa.Text)
    http_status: int

    # The extraction job for this version. The snapshot points to the job, never the
    # reverse (see ARCHITECTURE.md). Unique: one job per version, so the same content is
    # never paid for twice. SET NULL: deleting old jobs keeps the snapshot.
    llm_job_id: int | None = Field(
        default=None, foreign_key="llm_job.id", unique=True, ondelete="SET NULL"
    )
    # When the job's result was imported into the pool and schedule tables.
    imported_at: datetime | None = None

    first_seen_at: datetime = Field(default_factory=utc_now)
    last_seen_at: datetime = Field(default_factory=utc_now)
