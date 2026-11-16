from datetime import datetime

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class ScrapeTarget(SQLModel, table=True):
    """A montreal.ca pool page the scraper watches.

    Discovery creates these from a seed list. The scheduler fetches every target whose
    next_check_at has passed, and each run moves next_check_at forward (policy in
    ARCHITECTURE.md).
    """

    __tablename__ = "scrape_target"

    id: int | None = Field(default=None, primary_key=True)
    # The page's slug on montreal.ca, e.g. "pool-centre-du-plateau". The pool table
    # uses the same value as its source_id, which is how the two are linked.
    source_id: str = Field(unique=True, index=True, max_length=200)
    url: str = Field(max_length=500)
    # Name shown on the listing page; only for logs, the real details come from the page.
    listing_title: str | None = Field(default=None, max_length=300)
    # False once the pool is closed or removed and should no longer be checked.
    is_active: bool = True

    # New targets are due right away.
    next_check_at: datetime = Field(default_factory=utc_now, index=True)
    last_checked_at: datetime | None = None
    # When the page's content last changed (not just when it was fetched).
    last_changed_at: datetime | None = None
    # content_hash of the version seen at the last successful check (see PageSnapshot).
    last_content_hash: str | None = Field(default=None, max_length=64)
    # HTTP validators for conditional requests (If-None-Match / If-Modified-Since).
    etag: str | None = Field(default=None, max_length=200)
    last_modified: str | None = Field(default=None, max_length=100)
    # Reset to 0 on success; used to back off from pages that keep failing.
    consecutive_failures: int = 0
    # What went wrong at the last check, for health and a future admin panel.
    # None after a successful check.
    last_error: str | None = Field(default=None, sa_type=sa.Text)

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now, sa_column_kwargs={"onupdate": utc_now})
