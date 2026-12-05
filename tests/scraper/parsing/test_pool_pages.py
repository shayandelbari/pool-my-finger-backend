"""The parser against real pages saved from montreal.ca (tests/fixtures/montreal/pools)."""

from collections import Counter
from datetime import date, time
from pathlib import Path

import pytest

from app.models.pool import Audience, DayOfWeek, Lanes
from app.scraper.parsing import ParsedPool, ParseError, parse_pool_page

POOLS = Path(__file__).parents[2] / "fixtures" / "montreal" / "pools"


def load(slug: str) -> ParsedPool:
    html = (POOLS / f"{slug}.html").read_text(encoding="utf-8")
    return parse_pool_page(html, slug, f"https://montreal.ca/en/places/{slug}")


def audiences(pool: ParsedPool, period: int = 0) -> Counter:
    return Counter(slot.audience for slot in pool.periods[period].slots)


@pytest.mark.parametrize("page", sorted(POOLS.glob("*.html")), ids=lambda page: page.stem)
def test_every_saved_page_parses_without_warnings_except_known_ones(page: Path):
    pool = load(page.stem)

    assert pool.name
    assert pool.pool_type_code in {"PISI", "PIEX"}
    assert pool.region_code and pool.region_name
    assert pool.street_address and pool.postal_code
    assert 45 < pool.latitude < 46 and -74 < pool.longitude < -73
    unexpected = [w for w in pool.warnings if "opening hours entry skipped" not in w]
    assert unexpected == []


def test_details_come_from_the_structured_data():
    pool = load("centre-aquatique-de-riviere-des-prairies")

    assert pool.name == "Centre aquatique de Rivière-des-Prairies"
    assert (pool.pool_type_code, pool.pool_type_name) == ("PISI", "Indoor swimming pool")
    assert pool.region_code == "RDPPAT"
    assert pool.region_name == "Rivière-des-Prairies–Pointe-aux-Trembles"
    assert (pool.street_address, pool.postal_code) == ("12515 Boulevard Rodolphe-Forget", "H1E6P6")
    assert pool.phone == "5148729322"
    assert pool.image_url.startswith("https://res.cloudinary.com/")


def test_indoor_pool_has_weekly_hours_and_one_period():
    pool = load("centre-aquatique-de-riviere-des-prairies")

    assert [h.weekday for h in pool.opening_hours][:2] == [DayOfWeek.MONDAY, DayOfWeek.TUESDAY]
    assert (pool.opening_hours[0].opens, pool.opening_hours[0].closes) == (
        time(6, 30),
        time(17, 30),
    )
    assert all(h.valid_from is None and not h.is_closed for h in pool.opening_hours)

    (period,) = pool.periods
    assert (period.activity, period.label) == ("Open swim", "Schedule for the period")
    # The page says -0400 for August and -0500 for December; both are plain Montreal dates.
    assert (period.valid_from, period.valid_until) == (date(2026, 8, 31), date(2026, 12, 20))
    assert audiences(pool) == {Audience.ADULTS: 14, Audience.FAMILIES: 15, Audience.EVERYONE: 11}


def test_five_audiences_with_ages_and_a_cancelled_slot():
    pool = load("piscine-pere-marquette")
    (period,) = pool.periods

    assert audiences(pool) == {
        Audience.FAMILIES: 3,
        Audience.EVERYONE: 2,
        Audience.ADULTS: 11,
        Audience.CHILDREN: 12,
        Audience.OTHER: 2,  # "For lane swimming": in lanes, for no named audience
    }
    assert [s.audience_label for s in period.slots if s.lanes is Lanes.YES] == [
        "For lane swimming",
        "For lane swimming",
    ]
    adults = next(s for s in period.slots if s.audience is Audience.ADULTS)
    children = next(s for s in period.slots if s.audience is Audience.CHILDREN)
    assert (adults.audience_label, adults.min_age, adults.max_age) == (
        "For adults (Ages 16 and over)",
        16,
        None,
    )
    assert (children.min_age, children.max_age) == (None, 9)

    cancelled = [s for s in period.slots if s.is_cancelled]
    assert [(s.weekday, s.start_time, s.end_time, s.audience) for s in cancelled] == [
        (DayOfWeek.MONDAY, time(19, 30), time(20, 25), Audience.FAMILIES)
    ]


def test_two_time_ranges_on_one_day_are_two_slots():
    pool = load("piscine-pere-marquette")

    monday_adults = [
        (s.start_time, s.end_time)
        for s in pool.periods[0].slots
        if s.weekday is DayOfWeek.MONDAY and s.audience is Audience.ADULTS
    ]

    assert monday_adults == [(time(15, 0), time(16, 25)), (time(20, 30), time(21, 55))]


def test_hidden_periods_are_read_too():
    pool = load("piscine-pierre-lorange")

    assert [(p.label, p.valid_from, p.valid_until, len(p.slots)) for p in pool.periods] == [
        ("Summer schedule", date(2026, 6, 20), date(2026, 8, 23), 20),  # hidden on the page
        ("Schedule for the period", date(2026, 9, 12), date(2027, 6, 18), 25),
    ]
    assert pool.opening_hours == []  # "Not specified" on the page, yet it has timetables


def test_outdoor_pool_has_dated_seasonal_hours():
    pool = load("parc-hans-selye-outdoor-swimming-pool")

    assert pool.pool_type_code == "PIEX"
    assert pool.periods == []
    ranges = Counter((h.valid_from, h.valid_until, h.is_closed) for h in pool.opening_hours)
    assert ranges == {
        (date(2026, 5, 23), date(2026, 6, 19), False): 7,  # pre-season
        (date(2026, 6, 20), date(2026, 8, 16), False): 7,  # summer
        (date(2026, 8, 17), date(2026, 9, 6), False): 7,  # end of season
        (date(2026, 9, 7), date(2027, 5, 22), True): 1,  # closed until next year
    }
    # The page also carries leftover entries that end before they start.
    assert sum("is before" in w for w in pool.warnings) == 8


def test_closed_range_without_a_weekday():
    pool = load("natatorium-de-verdun")

    (hours,) = pool.opening_hours
    assert hours.is_closed and hours.weekday is None
    assert (hours.valid_from, hours.valid_until) == (date(2026, 8, 17), date(2027, 8, 16))


def test_closure_alert_is_read_and_the_feedback_widget_is_not():
    pool = load("parc-hartenstein-outdoor-swimming-pool")

    (alert,) = pool.alerts
    assert (alert.heading, alert.text) == ("Temporarily closed", "Closed for renovation.")
    assert alert.is_closure
    assert alert.sentence == "Temporarily closed: Closed for renovation."
    assert load("piscine-pere-marquette").alerts == []


def test_week_by_week_periods_date_their_cancellations():
    pool = load("complexe-sportif-claude-robillard-swimming-pool")

    assert [(p.valid_from, p.valid_until, len(p.slots)) for p in pool.periods] == [
        (date(2026, 11, 9), date(2026, 11, 15), 12),
        (date(2026, 11, 16), date(2026, 11, 22), 13),
    ]
    # The two-and-a-half-day closure shows up as cancelled rows in that week only,
    # and Thursday's reopening at noon is its own slot.
    assert not any(s.is_cancelled for s in pool.periods[0].slots)
    cancelled = [
        (s.weekday, s.start_time, s.end_time) for s in pool.periods[1].slots if s.is_cancelled
    ]
    assert cancelled == [
        (DayOfWeek.TUESDAY, time(9, 0), time(15, 55)),
        (DayOfWeek.TUESDAY, time(20, 0), time(21, 55)),
        (DayOfWeek.WEDNESDAY, time(9, 0), time(15, 55)),
        (DayOfWeek.WEDNESDAY, time(20, 0), time(21, 55)),
        (DayOfWeek.THURSDAY, time(9, 0), time(12, 0)),
    ]
    assert pool.alerts == []


def test_cancelled_rows_in_a_long_period_carry_no_date():
    pool = load("piscine-schubert")
    term, holidays = pool.periods

    assert (term.valid_from, term.valid_until) == (date(2026, 9, 26), date(2026, 12, 23))
    # Only the weekday is marked: the page doesn't say which Wednesday is cancelled.
    cancelled = [(s.weekday, s.start_time, s.audience) for s in term.slots if s.is_cancelled]
    assert cancelled == [
        (DayOfWeek.WEDNESDAY, time(14, 0), Audience.ADULTS),
        (DayOfWeek.WEDNESDAY, time(15, 0), Audience.OTHER),
        (DayOfWeek.WEDNESDAY, time(20, 0), Audience.OTHER),
    ]
    lanes = [(s.start_time, s.lanes) for s in term.slots if s.is_cancelled]
    assert lanes[1:] == [(time(15, 0), Lanes.YES), (time(20, 0), Lanes.YES)]
    assert (holidays.label, holidays.valid_from, holidays.valid_until) == (
        "Holiday schedule",
        date(2026, 12, 27),
        date(2027, 1, 4),
    )
    assert not any(s.is_cancelled for s in holidays.slots)


def test_one_activity_on_several_cards_is_several_periods():
    pool = load("parc-bourbonniere-outdoor-swimming-pool")

    summer = (date(2026, 6, 15), date(2026, 8, 22))
    assert [(p.activity, (p.valid_from, p.valid_until)) for p in pool.periods] == [
        ("Open swim", summer),
        ("Lap swimming", summer),
        ("Open swim", summer),
    ]
    assert [audiences(pool, i) for i in range(3)] == [
        {Audience.EVERYONE: 7},
        {Audience.OTHER: 14},
        {Audience.ADULTS: 7},
    ]
    assert {s.lanes for s in pool.periods[1].slots} == {Lanes.YES}
    assert {s.lanes for s in pool.periods[0].slots} == {Lanes.UNKNOWN}
    (alert,) = pool.alerts
    assert alert.is_closure and alert.text == "Off-season. See you next summer!"


def test_dated_closure_alert_keeps_its_date_in_the_text():
    pool = load("pool-cegep-du-vieux-montreal")

    (alert,) = pool.alerts
    assert alert.is_closure
    assert alert.text == "The pool is closed on November 12, 2026, due to a student strike."
    # The date is only in the words: nothing in the parsed data says the closure is over.
    assert [p.label for p in pool.periods] == ["Summer schedule", "Fall schedule"]


def test_alert_about_part_of_the_pool_is_kept_but_not_read_as_a_closure():
    pool = load("pierrefonds-roxboro-aquatic-complex")

    (alert,) = pool.alerts
    assert alert.heading == "Swimming pool" and not alert.is_closure
    assert "no lanes for lap swimming" in alert.text
    # The lap-swimming timetable is still published, though the alert says it isn't running.
    lap = next(p for p in pool.periods if p.activity == "Lap swimming")
    assert audiences(pool, pool.periods.index(lap)) == {Audience.OTHER: 16}
    assert {s.lanes for s in lap.slots} == {Lanes.YES}
    assert not any(s.is_cancelled for s in lap.slots)


def test_free_text_keeps_sections_and_external_links():
    aquadome = load("michel-leduc-aquatic-complex-aquadome")

    assert list(aquadome.free_text) == ["description", "fees"]
    assert "(https://inscriptionsaquadome.ca/fr/)" in aquadome.free_text["description"]
    assert "4 to 16 years old: $2.30" in aquadome.free_text["fees"].splitlines()[3]


def test_note_above_a_timetable_is_free_text_not_schedule():
    pool = load("piscine-pere-marquette")

    note = pool.free_text["note above 'Open swim' schedule"]
    assert note.startswith("Le bain libre pour les 9 ans et moins")
    assert "undergoing renovations" in pool.free_text["description"]
    assert "[description]" in pool.notes_text


def test_fingerprints_tell_data_changes_from_text_changes():
    pool = load("piscine-pere-marquette")
    same = load("piscine-pere-marquette")
    assert (pool.data_hash, pool.notes_hash) == (same.data_hash, same.notes_hash)

    reworded = pool.model_copy(update={"free_text": {"description": "Reopened!"}})
    assert reworded.data_hash == pool.data_hash
    assert reworded.notes_hash != pool.notes_hash

    uncancelled = pool.model_copy(deep=True)
    for slot in uncancelled.periods[0].slots:
        slot.is_cancelled = False
    assert uncancelled.data_hash != pool.data_hash
    assert uncancelled.notes_hash == pool.notes_hash
    assert len({pool.content_hash, reworded.content_hash, uncancelled.content_hash}) == 3


def test_opened_today_line_does_not_change_the_fingerprints():
    slug = "piscine-pere-marquette"
    html = (POOLS / f"{slug}.html").read_text(encoding="utf-8")
    assert "Opened today" in html

    tomorrow = parse_pool_page(html.replace("Opened today", "Closed today"), slug, "u")

    assert tomorrow.content_hash == parse_pool_page(html, slug, "u").content_hash


def test_a_page_that_is_not_a_pool_page_is_rejected():
    with pytest.raises(ParseError):
        parse_pool_page("<html><body><h1>Page not found</h1></body></html>", "x", "u")
