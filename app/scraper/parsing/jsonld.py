"""The page's schema.org block: the pool's details and the building's opening hours.

This is the data the city publishes for search engines, so it's the most reliable part
of the page, and the only place where seasonal hours always carry their dates.
"""

import json
from datetime import date, time
from typing import Any

from bs4 import BeautifulSoup

from app.models.pool import DayOfWeek
from app.scraper.parsing.model import ParsedHours, ParseError

MIDNIGHT = time(0, 0)


def find_business(soup: BeautifulSoup) -> dict[str, Any]:
    """The LocalBusiness block of the page. Raises ParseError when there is none."""
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        for block in data if isinstance(data, list) else [data]:
            if isinstance(block, dict) and block.get("@type") == "LocalBusiness":
                return block
    raise ParseError("no schema.org LocalBusiness block on the page")


def parse_hours(business: dict[str, Any], warnings: list[str]) -> list[ParsedHours]:
    specifications = business.get("openingHoursSpecification") or []
    if isinstance(specifications, dict):
        specifications = [specifications]
    hours: list[ParsedHours] = []
    for spec in specifications:
        try:
            opens = time.fromisoformat(spec["opens"])
            closes = time.fromisoformat(spec["closes"])
            valid_from = _date(spec.get("validFrom"))
            valid_until = _date(spec.get("validThrough"))
            weekdays = _weekdays(spec.get("dayOfWeek"))
        except (KeyError, ValueError, TypeError) as error:
            warnings.append(f"opening hours entry skipped ({error}): {spec}")
            continue
        if valid_from and valid_until and valid_until < valid_from:
            # Seen on real pages: a leftover entry whose range ends the day before it starts.
            warnings.append(f"opening hours entry skipped, {valid_until} is before {valid_from}")
            continue
        for weekday in weekdays:
            hours.append(
                ParsedHours(
                    weekday=weekday,
                    opens=opens,
                    closes=closes,
                    valid_from=valid_from,
                    valid_until=valid_until,
                    # schema.org marks "closed" as opening and closing at midnight.
                    is_closed=opens == MIDNIGHT and closes == MIDNIGHT,
                )
            )
    return hours


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


def _weekdays(value: str | list[str] | None) -> list[DayOfWeek | None]:
    if value is None:
        return [None]  # no day named: the entry covers every day of its range
    names = [value] if isinstance(value, str) else value
    # Either "Monday" or "https://schema.org/Monday".
    return [DayOfWeek(name.rsplit("/", 1)[-1].lower()) for name in names]
