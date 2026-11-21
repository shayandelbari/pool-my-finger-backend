from datetime import date, time

import pytest

from app.models.pool import Audience, DayOfWeek
from app.scraper.catalog import guess_language, merge_cards
from app.scraper.parsing import ParsedPeriod, ParsedSlot


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("The Piscine Père-Marquette is undergoing renovations.", "en"),
        ("La piscine est fermée jusqu'à nouvel ordre.", "fr"),
        ("Le bassin principal sera fermé pour des inspections.", "fr"),
        ("Closed for the season.", "en"),
    ],
)
def test_a_quotes_language_is_guessed_from_common_french_words(text: str, language: str):
    assert guess_language(text) == language


def period(activity: str, *slots: ParsedSlot, label: str = "Summer", **dates: date) -> ParsedPeriod:
    return ParsedPeriod(
        activity=activity,
        label=label,
        valid_from=dates.get("valid_from", date(2026, 6, 15)),
        valid_until=dates.get("valid_until", date(2026, 8, 22)),
        slots=list(slots),
    )


def slot(hour: int, label: str = "For everyone", **fields: object) -> ParsedSlot:
    return ParsedSlot(
        weekday=DayOfWeek.MONDAY,
        start_time=time(hour),
        end_time=time(hour + 1),
        audience=Audience.EVERYONE,
        audience_label=label,
        **fields,  # type: ignore[arg-type]
    )


def test_cards_sharing_a_heading_label_and_start_date_merge_in_page_order():
    everyone, adults, lanes = slot(9), slot(12, "For adults"), slot(7, "For lane swimming")

    merged = merge_cards(
        [period("Open swim", everyone), period("Lap", lanes), period("Open swim", adults)]
    )

    assert [(p.activity, p.slots) for p in merged] == [
        ("Open swim", [everyone, adults]),
        ("Lap", [lanes]),
    ]


def test_merged_cards_keep_a_repeated_slot_once_and_the_later_end_date():
    first = period("Open swim", slot(9), valid_until=date(2026, 8, 1))
    second = period(
        "Open swim", slot(9, is_cancelled=True), slot(10), valid_until=date(2026, 8, 22)
    )

    (merged,) = merge_cards([first, second])

    assert merged.valid_until == date(2026, 8, 22)
    assert [(s.start_time, s.is_cancelled) for s in merged.slots] == [
        (time(9), False), (time(10), False),
    ]  # fmt: skip


def test_cards_with_another_label_or_start_date_stay_apart():
    periods = [
        period("Open swim", slot(9)),
        period("Open swim", slot(9), label="Holidays"),
        period("Open swim", slot(9), valid_from=date(2026, 9, 1)),
    ]

    assert len(merge_cards(periods)) == 3
