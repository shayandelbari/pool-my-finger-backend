from datetime import datetime

from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class ScrapeTarget(SQLModel, table=True):
    """A montreal.ca pool page the scraper watches, from the seed list (seeds/pools.json).

    Discovery creates these. The scheduler fetches every active target whose next_check_at
    has passed, and each run moves next_check_at forward (policy in ARCHITECTURE.md).
    """

    __tablename__ = "scrape_target"

    id: int | None = Field(default=None, primary_key=True)
    # The page's slug on montreal.ca, e.g. "pool-centre-du-plateau". The pool table
    # uses the same value as its source_id, which is how the two are linked.
    source_id: str = Field(unique=True, index=True, max_length=200)
    url: str = Field(max_length=500)
    # Name shown on the listing page; only for logs, the real details come from the page.
    listing_title: str | None = Field(default=None, max_length=300)
    # Whether the scraper keeps checking this page. False once the pool leaves the seed
    # list or its page is gone (404/410). Never deleted: snapshots stay as history.
    # Was is_listed; see docs/model-changes.md.
    is_active: bool = True

    # New targets are due right away.
    next_check_at: datetime = Field(default_factory=utc_now, index=True)
    last_checked_at: datetime | None = None
    # When the page's content last changed (not just when it was fetched).
    last_changed_at: datetime | None = None
    # sha256 of the cleaned page text: a match means no model call is needed.
    last_content_hash: str | None = Field(default=None, max_length=64)
    # HTTP validators for conditional requests (If-None-Match / If-Modified-Since).
    etag: str | None = Field(default=None, max_length=200)
    last_modified: str | None = Field(default=None, max_length=100)
    # Reset to 0 on success; used to back off from pages that keep failing.
    consecutive_failures: int = 0

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now, sa_column_kwargs={"onupdate": utc_now})
