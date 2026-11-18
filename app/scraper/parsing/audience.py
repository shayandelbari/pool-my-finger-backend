"""Who a swim slot is for, from the group heading above each timetable."""

import re

from app.models.pool import Audience

# First match wins, so "lane" is checked before the audiences it could be combined with.
_KEYWORDS: list[tuple[Audience, tuple[str, ...]]] = [
    (Audience.LANE_SWIMMING, ("lane", "lap ", "laps", "length")),
    (Audience.FAMILIES, ("famil",)),
    (Audience.CHILDREN, ("child", "kid", "youth")),
    # Before adults: "seniors" pages give an age (50, 55 or 65 and over), not "adults".
    (Audience.SENIORS, ("senior", "aîné", "âge d'or")),
    (Audience.ADULTS, ("adult",)),
    (Audience.EVERYONE, ("everyone", "all ages", "general public")),
]

_RANGE = re.compile(r"ages?\s+(\d{1,2})\s*(?:to|-|–)\s*(\d{1,2})", re.IGNORECASE)
_AND_OVER = re.compile(r"ages?\s+(\d{1,2})\s*(?:and|or)\s*(?:over|older|up)|(\d{1,2})\s*\+", re.I)
_AND_UNDER = re.compile(r"ages?\s+(\d{1,2})\s*(?:and|or)\s*(?:under|younger)", re.IGNORECASE)


def classify_audience(label: str) -> tuple[Audience, int | None, int | None]:
    """Return (audience, min_age, max_age) for a heading like "For adults (Ages 16 and over)".

    Unknown wording becomes Audience.OTHER; the label itself is always kept by the caller.
    """
    text = label.casefold()
    audience = next(
        (found for found, words in _KEYWORDS if any(word in text for word in words)),
        Audience.OTHER,
    )
    min_age = max_age = None
    if match := _RANGE.search(label):
        min_age, max_age = int(match[1]), int(match[2])
    elif match := _AND_OVER.search(label):
        min_age = int(match[1] or match[2])
    elif match := _AND_UNDER.search(label):
        max_age = int(match[1])
    return audience, min_age, max_age
