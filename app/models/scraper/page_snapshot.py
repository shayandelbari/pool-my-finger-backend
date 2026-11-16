from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class PageSnapshot(SQLModel, table=True):
    """One version of a target's page: the raw HTML and what the parser read from it.

    A row is written only when the parsed content is new for that target (content_hash).
    If a page goes back to an earlier version, the existing row is reused, along with
    what a model already extracted from it, so no model call is needed.

    Lifecycle: created by the check step → imported into the catalog (imported_at, or
    import_error if it was held back) → if the free text needs reading, a job is queued
    (llm_job_id) and its result is imported later.
    """

    __tablename__ = "page_snapshot"
    __table_args__ = (
        sa.UniqueConstraint("target_id", "content_hash", name="uq_page_snapshot_target_hash"),
    )

    id: int | None = Field(default=None, primary_key=True)
    # No separate index needed: the unique constraint above starts with target_id.
    target_id: int = Field(foreign_key="scrape_target.id", ondelete="CASCADE")
    # sha256 over data_hash + notes_hash: identifies this version as a whole.
    content_hash: str = Field(max_length=64)
    # Fingerprint of the structured data (hours, periods, slots, alerts): a change means
    # the catalog must be re-imported. No model call needed.
    data_hash: str = Field(max_length=64)
    # Fingerprint of the free text: only a change here is worth a model call.
    notes_hash: str = Field(max_length=64)
    # The page as fetched, gzip-compressed. Kept so any stored value can be traced back
    # to its source, and so pages can be parsed again when the parser improves.
    raw_html: bytes = Field(sa_type=sa.LargeBinary)
    # The parser's output (a ParsedPool as JSON), and which parser version produced it.
    parsed: dict[str, Any] = Field(sa_type=JSONB)
    parser_version: int
    # The free text a model reads (alerts, description, fees, rules, timetable notes).
    content: str = Field(sa_type=sa.Text)
    http_status: int

    # The model job that reads this version's free text. The snapshot points to the job,
    # never the reverse (see ARCHITECTURE.md). Versions of a page with the same free text
    # (same notes_hash) share one job, so the same text is never paid for twice.
    # SET NULL: deleting old jobs keeps the snapshot.
    llm_job_id: int | None = Field(
        default=None, foreign_key="llm_job.id", index=True, ondelete="SET NULL"
    )
    # When the job's result was applied to the catalog for this version.
    notes_imported_at: datetime | None = None
    # When this version's structured data was imported into the catalog.
    imported_at: datetime | None = None
    # Why the import was held back (failed validation); None when there's no problem.
    # A held version is not retried until someone clears this.
    import_error: str | None = Field(default=None, sa_type=sa.Text)

    first_seen_at: datetime = Field(default_factory=utc_now)
    last_seen_at: datetime = Field(default_factory=utc_now)
