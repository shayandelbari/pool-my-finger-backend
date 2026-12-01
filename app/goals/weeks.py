"""Which Monday a moment belongs to. A user's weeks follow the profile timezone."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


def week_start(moment: datetime, timezone: str) -> date:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo("UTC"))
    local = moment.astimezone(ZoneInfo(timezone))
    return local.date() - timedelta(days=local.weekday())


def next_monday(monday: date) -> date:
    return monday + timedelta(days=7)
