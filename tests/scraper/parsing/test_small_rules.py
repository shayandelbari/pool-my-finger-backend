from datetime import date, time

import pytest

from app.models.pool import Audience, DayOfWeek
from app.scraper.parsing.audience import classify_audience, names_lanes
from app.scraper.parsing.jsonld import parse_hours
from app.scraper.parsing.times import parse_clock


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("7:30 pm", time(19, 30)),
        ("10:00 am", time(10, 0)),
        ("12:00 pm", time(12, 0)),  # noon, not midnight
        ("12:15 am", time(0, 15)),
        ("6 p.m.", time(18, 0)),
        ("noon", time(12, 0)),
        (" 1:00  PM ", time(13, 0)),
    ],
)
def test_parse_clock(text: str, expected: time):
    assert parse_clock(text) == expected


@pytest.mark.parametrize("text", ["", "soon", "25:00 pm", "7:75 am", "19:30"])
def test_parse_clock_rejects_what_it_does_not_understand(text: str):
    with pytest.raises(ValueError):
        parse_clock(text)


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("For everyone", (Audience.EVERYONE, None, None)),
        ("For families", (Audience.FAMILIES, None, None)),
        ("For adults", (Audience.ADULTS, None, None)),
        ("For adults (Ages 16 and over)", (Audience.ADULTS, 16, None)),
        ("For children (Ages 9 and under)", (Audience.CHILDREN, None, 9)),
        ("For children (Ages 6 to 12)", (Audience.CHILDREN, 6, 12)),
        ("For lane swimming", (Audience.OTHER, None, None)),
        ("For lane swimming (Ages 18 and over)", (Audience.OTHER, 18, None)),
        ("For seniors", (Audience.SENIORS, None, None)),
        ("For seniors (Ages 50 and over)", (Audience.SENIORS, 50, None)),
        ("Pour les aînés (65 ans et plus)", (Audience.SENIORS, None, None)),
        ("For girls and women", (Audience.OTHER, None, None)),
        ("For the transgender community", (Audience.OTHER, None, None)),
    ],
)
def test_classify_audience(label: str, expected: tuple):
    assert classify_audience(label) == expected


@pytest.mark.parametrize(
    ("label", "in_lanes"),
    [
        ("For lane swimming", True),
        ("For lane swimming (Ages 18 and over)", True),
        ("Lap swimming", True),
        ("Bain en longueur", True),
        ("For everyone", False),
        ("For families", False),
        ("For adults (Ages 16 and over)", False),
    ],
)
def test_a_heading_naming_lane_swimming_says_the_slot_is_in_lanes(label: str, in_lanes: bool):
    assert names_lanes(label) is in_lanes


def test_hours_get_one_row_per_day_and_keep_their_dates():
    business = {
        "openingHoursSpecification": [
            {
                "dayOfWeek": ["Saturday", "https://schema.org/Sunday"],
                "opens": "13:00",
                "closes": "19:00",
                "validFrom": "2026-05-23",
                "validThrough": "2026-06-19",
            }
        ]
    }

    hours = parse_hours(business, [])

    assert [h.weekday for h in hours] == [DayOfWeek.SATURDAY, DayOfWeek.SUNDAY]
    assert (hours[0].valid_from, hours[0].valid_until) == (date(2026, 5, 23), date(2026, 6, 19))
    assert hours[0].is_closed is False


def test_midnight_to_midnight_means_closed():
    spec = {"opens": "00:00", "closes": "00:00", "validFrom": "2026-08-17"}

    (hours,) = parse_hours({"openingHoursSpecification": [spec]}, [])

    assert hours.is_closed is True
    assert hours.weekday is None


def test_bad_hours_entries_are_skipped_with_a_warning():
    warnings: list[str] = []
    specs = [
        {"dayOfWeek": "Monday", "opens": "soon", "closes": "19:00"},
        {
            "opens": "16:00",
            "closes": "19:00",
            "validFrom": "2026-08-17",
            "validThrough": "2026-08-16",
        },
        {"dayOfWeek": "Monday", "opens": "09:00", "closes": "19:00"},
    ]

    hours = parse_hours({"openingHoursSpecification": specs}, warnings)

    assert len(hours) == 1
    assert len(warnings) == 2
