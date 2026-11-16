"""When to look at a page again. Pure code.

Fetching is cheap (about a hundred pages, most answered with "not modified"), so the
default is daily: that is what keeps cancellations and new periods current. The only
pages checked less often are outdoor pools with nothing to announce, outside spring.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.scraper.parsing import ParsedPool

MONTREAL = ZoneInfo("America/Montreal")
OUTDOOR = "PIEX"

DAILY = timedelta(days=1)
WEEKLY = timedelta(days=7)
# Failing pages are retried after 6h, 12h, 24h, 48h, then every 3 days.
FIRST_RETRY = timedelta(hours=6)
LONGEST_RETRY = timedelta(days=3)


def next_check_after_success(parsed: ParsedPool, now: datetime) -> datetime:
    today = now.astimezone(MONTREAL).date()
    if parsed.pool_type_code == OUTDOOR and not _has_upcoming_schedule(parsed, today):
        # Summer hours are usually posted between mid-May and the end of June.
        announcing_season = (5, 10) <= (today.month, today.day) <= (6, 30)
        return now + (DAILY if announcing_season else WEEKLY)
    return now + DAILY


def next_check_after_failure(consecutive_failures: int, now: datetime) -> datetime:
    wait = FIRST_RETRY * 2 ** max(consecutive_failures - 1, 0)
    return now + min(wait, LONGEST_RETRY)


def _has_upcoming_schedule(parsed: ParsedPool, today: date) -> bool:
    """Is anything on the page still running or yet to start?"""
    for period in parsed.periods:
        if period.valid_until is None or period.valid_until >= today:
            return True
    for hours in parsed.opening_hours:
        if not hours.is_closed and (hours.valid_until is None or hours.valid_until >= today):
            return True
    return False
