"""Who a swim slot is for, and whether it's in lanes, from the group heading above each
timetable."""

import re

from app.models.pool import Audience

# Lane swimming is not an audience (contract, 2026-11-26): a heading naming it says the
# slot is in lanes, and who it's for comes from the rest of the heading, if anything.
_LANE_WORDS = ("lane", "lap ", "laps", "length", "couloir", "longueur")

# First match wins.
_KEYWORDS: list[tuple[Audience, tuple[str, ...]]] = [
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


def names_lanes(label: str) -> bool:
    """Does the heading say the slot is lane swimming ("For lane swimming")?"""
    text = label.casefold() + " "
    return any(word in text for word in _LANE_WORDS)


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
