"""The swim timetables: one period per card, one slot per time range.

Every period is in the HTML, including the ones the page hides: the Previous / Next
buttons only toggle a CSS class. Dates are read from <time datetime="..."> and nowhere else.
"""

import re
from datetime import date

from bs4 import BeautifulSoup, Tag

from app.models.pool import DayOfWeek, Lanes
from app.scraper.parsing.audience import classify_audience, names_lanes
from app.scraper.parsing.model import ParsedPeriod, ParsedSlot
from app.scraper.parsing.times import parse_clock

_RANGE = re.compile(r"(.+?)\s+to\s+(.+?)(?:\s*-.*)?$", re.IGNORECASE)


def parse_periods(soup: BeautifulSoup, warnings: list[str]) -> list[ParsedPeriod]:
    periods: list[ParsedPeriod] = []
    for card in soup.select("div.wrapper-complex"):
        section = card.find_parent("section")
        heading = section.find("h2") if section else None
        activity = _text(heading) if heading else "Schedule"
        period = _parse_card(card, activity, warnings)
        if period is not None:
            periods.append(period)
    return periods


def _parse_card(card: Tag, activity: str, warnings: list[str]) -> ParsedPeriod | None:
    header = card.select_one(".wrapper-header")
    # The date part only: "2026-08-31T00:00:00-0400" is August 31 in Montreal whatever
    # the offset says, so no time zone arithmetic is needed (or wanted).
    dates = [
        date.fromisoformat(t["datetime"][:10])
        for t in card.select(".wrapper-header time[datetime]")
    ]
    label_tag = header.select_one(".w-100 > div") if header else None
    label = _text(label_tag) if label_tag else ""
    if not dates:
        warnings.append(f"{activity}: period {label!r} skipped, it has no dates")
        return None
    slots: list[ParsedSlot] = []
    for group in card.select(".wrapper-body .content-module-stacked"):
        title = group.find("h3")
        table = group.find("table")
        if title is None or table is None:
            continue
        slots.extend(_parse_group(_text(title), table, activity, warnings))
    return ParsedPeriod(
        activity=activity,
        label=label,
        valid_from=dates[0],
        valid_until=dates[1] if len(dates) > 1 else None,
        slots=slots,
    )


def _parse_group(label: str, table: Tag, activity: str, warnings: list[str]) -> list[ParsedSlot]:
    audience, min_age, max_age = classify_audience(label)
    lanes = Lanes.YES if names_lanes(label) else Lanes.UNKNOWN
    slots: list[ParsedSlot] = []
    for row in table.select("tbody tr"):
        cells = row.find_all("td")
        if len(cells) < 2:
            continue
        try:
            weekday = DayOfWeek(_text(cells[0]).lower())
        except ValueError:
            warnings.append(f"{activity} / {label}: row skipped, unknown day {_text(cells[0])!r}")
            continue
        # Several ranges on one day are each in their own <div>; a single range isn't.
        entries = cells[1].find_all("div", recursive=False) or [cells[1]]
        for entry in entries:
            text = _text(entry)
            try:
                start, end = _time_range(entry, text)
            except ValueError:
                warnings.append(f"{activity} / {label} / {weekday.value}: skipped {text!r}")
                continue
            slots.append(
                ParsedSlot(
                    weekday=weekday,
                    start_time=start,
                    end_time=end,
                    audience=audience,
                    audience_label=label,
                    lanes=lanes,
                    min_age=min_age,
                    max_age=max_age,
                    is_cancelled="cancel" in text.casefold()
                    or any("danger" in name for name in entry.get("class") or []),
                )
            )
    return slots


def _time_range(entry: Tag, text: str) -> tuple:
    spans = entry.find_all("span")
    if len(spans) >= 2:
        return parse_clock(_text(spans[0])), parse_clock(_text(spans[1]))
    match = _RANGE.match(text)  # fallback: "7:30 pm to 8:25 pm - Cancelled"
    if match is None:
        raise ValueError(text)
    return parse_clock(match[1]), parse_clock(match[2])


def _text(tag: Tag) -> str:
    return " ".join(tag.get_text(" ", strip=True).split())
