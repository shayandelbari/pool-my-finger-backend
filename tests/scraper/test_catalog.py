from datetime import date, time

import pytest

from app.models.pool import Audience, DayOfWeek, Lanes
from app.scraper.catalog import fold_lane_rows, guess_language, merge_cards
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
    base: dict[str, object] = {
        "weekday": DayOfWeek.MONDAY,
        "start_time": time(hour),
        "end_time": time(hour + 1),
        "audience": Audience.EVERYONE,
        "audience_label": label,
    }
    return ParsedSlot.model_validate(base | fields)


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


def lane_row(hour: int, **fields: object) -> ParsedSlot:
    return slot(hour, "For lane swimming", audience=Audience.OTHER, lanes=Lanes.YES, **fields)


def test_a_time_under_lane_swimming_and_another_heading_is_one_slot_in_lanes():
    everyone = slot(15)

    (merged,) = fold_lane_rows([everyone, lane_row(15)])

    assert (merged.audience_label, merged.lanes) == ("For everyone", Lanes.YES)


def test_every_other_heading_at_that_time_takes_the_lane_row_in():
    folded = fold_lane_rows([slot(15), lane_row(15), slot(15, "For adults")])

    assert [(s.audience_label, s.lanes) for s in folded] == [
        ("For everyone", Lanes.YES),
        ("For adults", Lanes.YES),
    ]


@pytest.mark.parametrize(
    ("lane", "other"),
    [
        # Père-Marquette: the family swim is cancelled, lane swimming isn't.
        (lane_row(19), slot(19, "For families", is_cancelled=True)),
        # Lane swimming for adults during a family swim: two sessions at one time.
        (lane_row(19, min_age=18), slot(19, "For families")),
    ],
)
def test_a_lane_row_that_says_more_than_in_lanes_stays_its_own_slot(lane, other):
    folded = fold_lane_rows([other, lane])

    assert folded == [other, lane]


def test_a_lane_row_with_the_same_ages_or_alone_at_its_time():
    adults = slot(10, "For adults (Ages 18 and over)", min_age=18)
    alone = lane_row(20)

    folded = fold_lane_rows([adults, lane_row(10, min_age=18), alone])

    assert [(s.audience_label, s.lanes) for s in folded] == [
        ("For adults (Ages 18 and over)", Lanes.YES),
        ("For lane swimming", Lanes.YES),
    ]
