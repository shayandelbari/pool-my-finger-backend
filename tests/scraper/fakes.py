"""Stand-ins for montreal.ca used by the scraper's tests."""

from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session

from app.models.scraper import ScrapeTarget
from app.scraper.http import FetchError, FetchResult

LONG_AGO = datetime(2026, 1, 1, tzinfo=UTC)
POOLS = Path(__file__).parents[1] / "fixtures" / "montreal" / "pools"


def page(slug: str) -> str:
    return (POOLS / f"{slug}.html").read_text(encoding="utf-8")


def add_target(session: Session, slug: str) -> ScrapeTarget:
    target = ScrapeTarget(
        source_id=slug,
        url=f"https://montreal.ca/en/places/{slug}",
        next_check_at=LONG_AGO,  # due, whatever "now" a test uses
    )
    session.add(target)
    session.flush()
    return target


class FakeSite:
    """Serves saved pages by URL, like PoliteClient would. Set `pages[url]` to change a page.

    A value can be HTML (served as 200 with an ETag), an int (that status, no body) or an
    exception (raised). A request carrying the current ETag gets a 304.
    """

    def __init__(self) -> None:
        self.pages: dict[str, str | int | Exception] = {}
        self.requests: list[tuple[str, str | None]] = []

    def serve(self, target: ScrapeTarget, content: str | int | Exception | None = None) -> None:
        self.pages[target.url] = page(target.source_id) if content is None else content

    def fetch(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FetchResult:
        self.requests.append((url, etag))
        content = self.pages.get(url, 404)
        if isinstance(content, Exception):
            raise content
        if isinstance(content, int):
            return FetchResult(url, content, None, None, None)
        current_etag = f'"{hash(content)}"'
        if etag == current_etag:
            return FetchResult(url, 304, None, None, None)
        return FetchResult(url, 200, content, current_etag, None)


__all__ = ["FakeSite", "FetchError", "add_target", "page"]
