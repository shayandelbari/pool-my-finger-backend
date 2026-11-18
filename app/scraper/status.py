"""Health rules for the scraper. Pure code: the facts come from service.scraper_health().

`ok` means the scraper's view of the world is complete and fresh: the seed list is valid,
exactly the seeded pools are being watched, and every page has been checked recently
without trouble. Each later step adds its own checks here, so the health endpoint and a
future admin panel keep reading one object.
"""

from collections.abc import Set
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel

DISCOVER_HINT = "run `uv run python -m app.scraper discover`"
CHECK_HINT = "run `uv run python -m app.scraper check`"

# The scheduled run checks due pages every hour, so a page whose check time passed this
# long ago means the run isn't happening (or can't keep up).
OVERDUE_AFTER = timedelta(hours=3)
# This many failed checks in a row is a problem, not a blip.
FAILING_AFTER = 3


@dataclass(frozen=True)
class TargetFacts:
    """What the database says about the scrape targets right now."""

    active_ids: frozenset[str] = frozenset()
    inactive_count: int = 0
    due_now: int = 0  # active targets whose next check time has passed
    never_checked: int = 0  # active targets that have never been fetched
    overdue: int = 0  # active targets due for more than OVERDUE_AFTER
    failing: int = 0  # active targets with FAILING_AFTER or more failures in a row
    held_imports: int = 0  # current page versions whose import was held back
    last_checked_at: datetime | None = None  # most recent fetch of any page


class ScraperHealth(BaseModel):
    status: Literal["ok", "degraded"]
    seeds: int  # pools in the seed list (0 if the file can't be read)
    active_targets: int
    inactive_targets: int
    in_sync: bool  # active targets are exactly the seeded pools
    due_now: int
    never_checked: int
    overdue: int
    failing: int
    held_imports: int
    last_checked_at: datetime | None
    problems: list[str]


def build_health(
    *,
    seed_ids: Set[str] | None,
    seed_error: str | None = None,
    facts: TargetFacts | None,
    database_error: str | None = None,
) -> ScraperHealth:
    """Turn raw facts into a health report.

    seed_ids is None when the seed file couldn't be read, and facts is None when the
    database couldn't: the report then says so instead of the endpoint crashing.
    """
    problems: list[str] = []
    if seed_ids is None:
        problems.append(f"seed list can't be read: {seed_error}")
        seed_ids = frozenset()
    in_sync = False
    if facts is None:
        problems.append(f"database can't be read: {database_error}")
        facts = TargetFacts()
    else:
        missing = seed_ids - facts.active_ids
        extra = facts.active_ids - seed_ids
        in_sync = bool(seed_ids) and not missing and not extra
        if missing:
            problems.append(f"{len(missing)} seeded pools have no active target: {DISCOVER_HINT}")
        if extra:
            problems.append(f"{len(extra)} active targets aren't in the seed list: {DISCOVER_HINT}")
        if not facts.active_ids and not problems:
            problems.append(f"no active targets: {DISCOVER_HINT}")
        if facts.never_checked:
            problems.append(f"{facts.never_checked} pages have never been checked: {CHECK_HINT}")
        if facts.overdue:
            hours = int(OVERDUE_AFTER.total_seconds() // 3600)
            problems.append(
                f"{facts.overdue} pages are more than {hours} hours past their check time: "
                f"is the scheduled run working? ({CHECK_HINT})"
            )
        if facts.failing:
            problems.append(f"{facts.failing} pages keep failing: see scrape_target.last_error")
        if facts.held_imports:
            problems.append(
                f"{facts.held_imports} page versions were held back from import: "
                "see page_snapshot.import_error"
            )
    return ScraperHealth(
        status="degraded" if problems else "ok",
        seeds=len(seed_ids),
        active_targets=len(facts.active_ids),
        inactive_targets=facts.inactive_count,
        in_sync=in_sync,
        due_now=facts.due_now,
        never_checked=facts.never_checked,
        overdue=facts.overdue,
        failing=facts.failing,
        held_imports=facts.held_imports,
        last_checked_at=facts.last_checked_at,
        problems=problems,
    )
