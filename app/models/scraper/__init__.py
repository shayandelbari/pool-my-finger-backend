"""Tables the scraper uses for its own bookkeeping.

The API never serves these. The app reads pools and schedules from their own tables,
which the scraper's import step fills in, so these internals can change without
breaking what the iOS app depends on.
"""

from app.models.scraper.page_snapshot import PageSnapshot
from app.models.scraper.scrape_target import ScrapeTarget

__all__ = ["PageSnapshot", "ScrapeTarget"]
