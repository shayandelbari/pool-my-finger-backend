"""Health rules for the scraper. Pure code: the facts come from service.scraper_health().

`ok` means the scraper's view of the world is complete: the seed list is valid and every
seeded pool has an active target, and nothing else is active. Later steps add their own
checks here (e.g. pages not fetched for too long), so the health endpoint and a future
admin panel keep reading one object.
"""

from collections.abc import Set
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

DISCOVER_HINT = "run `uv run python -m app.scraper discover`"


class ScraperHealth(BaseModel):
    status: Literal["ok", "degraded"]
    seeds: int  # pools in the seed list (0 if the file can't be read)
    active_targets: int
    inactive_targets: int
    in_sync: bool  # active targets are exactly the seeded pools
    due_now: int  # active targets whose next check time has passed
    last_checked_at: datetime | None  # most recent fetch of any page (None: never)
    problems: list[str]


def build_health(
    *,
    seed_ids: Set[str] | None,
    seed_error: str | None,
    active_ids: Set[str],
    inactive_count: int,
    due_now: int,
    last_checked_at: datetime | None,
    database_error: str | None = None,
) -> ScraperHealth:
    """Turn raw facts into a health report.

    seed_ids is None when the seed file failed. database_error is set when the targets
    couldn't be read; the report then says so instead of the endpoint crashing.
    """
    problems: list[str] = []
    if database_error is not None:
        problems.append(f"database can't be read: {database_error}")
    if seed_ids is None:
        problems.append(f"seed list can't be read: {seed_error}")
        seed_ids = frozenset()
    missing = seed_ids - active_ids
    extra = active_ids - seed_ids
    if database_error is None:
        if missing:
            problems.append(f"{len(missing)} seeded pools have no active target: {DISCOVER_HINT}")
        if extra:
            problems.append(f"{len(extra)} active targets aren't in the seed list: {DISCOVER_HINT}")
        if not active_ids and not problems:
            problems.append(f"no active targets: {DISCOVER_HINT}")
    return ScraperHealth(
        status="degraded" if problems else "ok",
        seeds=len(seed_ids),
        active_targets=len(active_ids),
        inactive_targets=inactive_count,
        in_sync=database_error is None and bool(seed_ids) and not missing and not extra,
        due_now=due_now,
        last_checked_at=last_checked_at,
        problems=problems,
    )
