"""The check step: fetch each due page, parse it, and record the version we saw.

The outcome of a check is a `page_snapshot` row (new, or an existing one seen again) and
an updated `scrape_target`. No model calls here, and the only catalog write is confirming
that a pool whose page didn't change is still current.
"""

import gzip
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol

from sqlmodel import Session

from app.models._columns import utc_now
from app.models.scraper import PageSnapshot, ScrapeTarget
from app.scraper import catalog, notes, store
from app.scraper.http import FetchError, FetchResult, StopRun
from app.scraper.parsing import PARSER_VERSION, ParsedPool, ParseError, parse_pool_page
from app.scraper.policy import next_check_after_failure, next_check_after_success

Result = Literal["new_version", "unchanged", "gone", "failed"]


class PageFetcher(Protocol):
    """What the check step needs from an HTTP client (PoliteClient, or a fake in tests)."""

    def fetch(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FetchResult: ...


@dataclass(frozen=True)
class CheckOutcome:
    source_id: str
    result: Result
    detail: str = ""


@dataclass
class CheckReport:
    outcomes: list[CheckOutcome] = field(default_factory=list)
    # Set when the run had to stop early (robots.txt refusal, rate limit...).
    stopped: str | None = None
    out_of_time: bool = False

    def summary(self) -> dict[str, int]:
        counts = {"new_version": 0, "unchanged": 0, "gone": 0, "failed": 0}
        for outcome in self.outcomes:
            counts[outcome.result] += 1
        return counts


def check_due(
    session: Session,
    client: PageFetcher,
    *,
    limit: int | None = None,
    time_budget: float | None = None,
    after_each: Callable[[CheckOutcome], None] | None = None,
    now: Callable[[], datetime] = utc_now,
    clock: Callable[[], float] = time.monotonic,
) -> CheckReport:
    """Check every due target, the most overdue first.

    Stops when `time_budget` seconds have passed (the rest stay due for the next run), or
    at once if the client says the run must stop. `after_each` is called after every
    page: the command line uses it to commit, so a crash loses one page at most.
    """
    report = CheckReport()
    started = clock()
    for target in store.due_targets(session, now(), limit):
        if time_budget is not None and clock() - started >= time_budget:
            report.out_of_time = True
            break
        try:
            outcome = check_target(session, client, target, now())
        except StopRun as error:
            report.stopped = str(error)
            break
        report.outcomes.append(outcome)
        if after_each is not None:
            after_each(outcome)
    return report


def check_target(
    session: Session, client: PageFetcher, target: ScrapeTarget, now: datetime
) -> CheckOutcome:
    assert target.id is not None
    current = store.current_snapshot(session, target)
    # "Not modified" would skip parsing, so only allow it when the stored version was
    # read by today's parser. After a parser change, every page is fetched in full once.
    conditional = current is not None and current.parser_version == PARSER_VERSION
    try:
        fetched = client.fetch(
            target.url,
            etag=target.etag if conditional else None,
            last_modified=target.last_modified if conditional else None,
        )
    except FetchError as error:
        return _failed(session, target, str(error), now)

    if fetched.not_modified and current is not None:
        current.last_seen_at = now
        session.add(current)
        parsed = ParsedPool.model_validate(current.parsed)
        notes.ensure_job(session, current, parsed, now)  # in case the instructions changed
        return _succeeded(session, target, fetched, parsed, current, now, changed=False)
    if fetched.status in (404, 410):
        target.is_active = False
        target.last_checked_at = now
        target.last_error = f"HTTP {fetched.status}: the page is gone"
        session.add(target)
        session.flush()
        return CheckOutcome(target.source_id, "gone", target.last_error)
    if fetched.status != 200 or fetched.html is None:
        return _failed(session, target, f"unexpected HTTP {fetched.status}", now)

    try:
        parsed = parse_pool_page(fetched.html, target.source_id, target.url)
    except ParseError as error:
        return _failed(session, target, f"not a pool page: {error}", now)
    except Exception as error:
        # A parser bug on one page must not stop the other hundred.
        return _failed(session, target, f"parser crashed: {type(error).__name__}: {error}", now)

    snapshot = store.find_snapshot(session, target.id, parsed.content_hash)
    if snapshot is None:
        snapshot = PageSnapshot(
            target_id=target.id,
            content_hash=parsed.content_hash,
            data_hash=parsed.data_hash,
            notes_hash=parsed.notes_hash,
            raw_html=gzip.compress(fetched.html.encode("utf-8"), mtime=0),
            parsed=parsed.model_dump(mode="json"),
            parser_version=PARSER_VERSION,
            content=parsed.notes_text,
            http_status=fetched.status,
            first_seen_at=now,
            last_seen_at=now,
        )
    else:  # a version we already have (unchanged, or the page went back to it)
        snapshot.last_seen_at = now
        snapshot.parser_version = PARSER_VERSION
    session.add(snapshot)
    session.flush()
    notes.ensure_job(session, snapshot, parsed, now)  # queued only if the text is new
    changed = target.last_content_hash != parsed.content_hash
    return _succeeded(session, target, fetched, parsed, snapshot, now, changed=changed)


def _succeeded(
    session: Session,
    target: ScrapeTarget,
    fetched: FetchResult,
    parsed: ParsedPool,
    snapshot: PageSnapshot,
    now: datetime,
    *,
    changed: bool,
) -> CheckOutcome:
    target.last_checked_at = now
    if changed:
        target.last_changed_at = now
        target.last_content_hash = parsed.content_hash
    if not fetched.not_modified:  # a 304 carries no new validators
        target.etag = fetched.etag
        target.last_modified = fetched.last_modified
    target.consecutive_failures = 0
    target.last_error = None
    target.next_check_at = next_check_after_success(parsed, now)
    session.add(target)
    session.flush()
    if snapshot.id is not None:
        # If the catalog already holds this version, the pool was just confirmed current.
        catalog.mark_verified(session, target.source_id, snapshot.id, now)
    detail = "; ".join(parsed.warnings)
    return CheckOutcome(target.source_id, "new_version" if changed else "unchanged", detail)


def _failed(session: Session, target: ScrapeTarget, reason: str, now: datetime) -> CheckOutcome:
    target.last_checked_at = now
    target.consecutive_failures += 1
    target.last_error = reason
    target.next_check_at = next_check_after_failure(target.consecutive_failures, now)
    session.add(target)
    session.flush()
    return CheckOutcome(target.source_id, "failed", reason)
