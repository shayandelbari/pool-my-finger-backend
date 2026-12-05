"""The catalog's dated schedule, with no database.

The cases follow ARCHITECTURE.md ("Reading the data") and the pool days in
docs/contract/api-contract.md.
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.pools.schedule import (
    HoursFact,
    NoteFact,
    PeriodFact,
    PoolSchedule,
    SlotFact,
    build_days,
    detail_hours,
    detail_periods,
    occurrence_state,
    plannable_dates,
)

ZONE = ZoneInfo("America/Toronto")
TUESDAY = date(2026, 11, 24)
WEDNESDAY = date(2026, 11, 25)
NEXT_WEDNESDAY = date(2026, 12, 2)
MONDAY_A = date(2026, 11, 23)
MONDAY_B = date(2026, 11, 30)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


def slot(**overrides: object) -> SlotFact:
    values: dict[str, object] = {
        "id": 1,
        "weekday": "wednesday",
        "start_time": time(14, 0),
        "end_time": time(15, 0),
        "audience": "adults",
        "audience_label": "Adults",
        "min_age": None,
        "max_age": None,
        "lane_count": None,
        "source": "page",
        "notice": None,
        "is_cancelled": False,
    }
    values.update(overrides)
    return SlotFact(**values)  # type: ignore[arg-type]


def period(*slots: SlotFact, **overrides: object) -> PeriodFact:
    values: dict[str, object] = {
        "id": 1,
        "activity": "free swim",
        "label": "Autumn",
        "valid_from": date(2026, 9, 1),
        "valid_until": date(2026, 12, 31),
        "slots": slots,
    }
    values.update(overrides)
    return PeriodFact(**values)  # type: ignore[arg-type]


def schedule(*periods: PeriodFact, **overrides: object) -> PoolSchedule:
    values: dict[str, object] = {
        "closure_notice": None,
        "closure_source": None,
        "last_verified_at": at(TUESDAY, 10),
        "periods": periods,
        "opening_hours": (),
        "notes": (),
    }
    values.update(overrides)
    return PoolSchedule(**values)  # type: ignore[arg-type]


def test_a_tuesday_check_cancels_the_coming_wednesday():
    facts = schedule(period(slot(is_cancelled=True)))

    state = occurrence_state(
        slot(is_cancelled=True), WEDNESDAY, facts, now=at(TUESDAY, 12), zone=ZONE
    )

    assert state == "cancelled"
    day = build_days(facts, start=TUESDAY, count=2, now=at(TUESDAY, 12), zone=ZONE)[1]
    assert day.date == WEDNESDAY
    assert day.sessions[0].state == "cancelled"
    assert day.sessions[0].notice is None


def test_a_thursday_check_cancels_the_following_wednesday_only():
    verified = at(date(2026, 11, 26), 10)
    facts = schedule(period(slot(is_cancelled=True)), last_verified_at=verified)
    marked = slot(is_cancelled=True)

    assert occurrence_state(marked, WEDNESDAY, facts, now=verified, zone=ZONE) == "on"
    assert occurrence_state(marked, NEXT_WEDNESDAY, facts, now=verified, zone=ZONE) == "cancelled"


def test_a_stale_cancellation_is_dropped_once_that_occurrence_has_ended():
    facts = schedule(period(slot(is_cancelled=True)), last_verified_at=at(TUESDAY, 10))

    # The scheduler never checked again. Friday is past Wednesday's 15:00 end.
    state = occurrence_state(
        slot(is_cancelled=True), NEXT_WEDNESDAY, facts, now=at(date(2026, 11, 27), 9), zone=ZONE
    )

    assert state == "on"


def test_an_uncancelled_slot_stays_on():
    facts = schedule(period(slot()))

    assert occurrence_state(slot(), WEDNESDAY, facts, now=at(TUESDAY, 12), zone=ZONE) == "on"


def test_the_later_period_wins_when_two_overlap():
    early = period(
        slot(id=1, weekday="monday", start_time=time(9, 0), end_time=time(10, 0)),
        id=1,
        valid_from=date(2026, 11, 1),
        valid_until=date(2026, 11, 30),
    )
    late = period(
        slot(
            id=2,
            weekday="monday",
            start_time=time(11, 0),
            end_time=time(12, 0),
            audience="everyone",
            audience_label="Everyone",
        ),
        id=2,
        label="Winter",
        valid_from=date(2026, 11, 25),
        valid_until=date(2026, 12, 31),
    )
    facts = schedule(early, late, last_verified_at=at(date(2026, 11, 1), 8))

    before = build_days(facts, start=MONDAY_A, count=1, now=at(MONDAY_A, 8), zone=ZONE)[0]
    after = build_days(facts, start=MONDAY_B, count=1, now=at(MONDAY_B, 8), zone=ZONE)[0]

    assert [(session.slot_id, session.start_time) for session in before.sessions] == [
        (1, time(9, 0))
    ]
    assert [(session.slot_id, session.start_time) for session in after.sessions] == [
        (2, time(11, 0))
    ]


def test_a_closure_notice_closes_the_day_and_hides_its_sessions():
    facts = schedule(
        period(slot()),
        closure_notice="Closed for maintenance.",
        closure_source="page_alert",
    )

    day = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[0]

    assert day.closed is True
    assert day.notice == "Closed for maintenance."
    assert day.sessions == []
    assert day.weekday == "wednesday"


def test_closed_opening_hours_close_that_weekday_only():
    facts = schedule(
        period(slot(weekday="monday"), slot()),
        opening_hours=(
            HoursFact(
                weekday="wednesday",
                opens=time(0, 0),
                closes=time(0, 0),
                valid_from=None,
                valid_until=None,
                is_closed=True,
            ),
        ),
        notes=(NoteFact(id=7, kind="hours", text="Closed Wednesdays.", language="en"),),
        last_verified_at=at(MONDAY_A, 8),
    )

    monday, tuesday, wednesday = build_days(
        facts, start=MONDAY_A, count=3, now=at(MONDAY_A, 8), zone=ZONE
    )

    assert monday.closed is False and monday.sessions
    assert tuesday.closed is False and tuesday.sessions == []
    assert wednesday.closed is True
    assert wednesday.notice == "Closed Wednesdays."
    assert wednesday.sessions == []


def test_a_partial_closure_keeps_the_session_and_its_notice():
    facts = schedule(
        period(slot(notice="No lanes for lap swimming.")),
        notes=(
            NoteFact(
                id=3, kind="partial_closure", text="The diving pool is closed.", language="en"
            ),
        ),
    )

    day = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[0]

    assert day.closed is False
    assert day.sessions[0].state == "on"
    assert day.sessions[0].notice == "No lanes for lap swimming."
    assert day.sessions[0].original_start_time is None
    assert day.sessions[0].original_end_time is None


def test_lanes_come_from_the_slot_and_the_audience_stays_its_own():
    facts = schedule(
        period(slot(audience="everyone", audience_label="For everyone", lanes="yes", lane_count=4))
    )

    session = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[
        0
    ].sessions[0]

    assert (session.audience, session.lanes, session.lane_count) == ("everyone", "yes", 4)


def test_a_legacy_lane_swimming_row_reads_as_other():
    # Written by an older version during a deploy; the migration already set its lanes.
    facts = schedule(
        period(slot(audience="lane_swimming", audience_label="Lane swimming", lanes="yes"))
    )

    session = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[
        0
    ].sessions[0]

    assert (session.audience, session.lanes) == ("other", "yes")


def test_one_session_per_time_when_lanes_are_on_the_slot():
    facts = schedule(
        period(
            slot(id=1, audience="everyone", audience_label="For everyone", lanes="yes"),
            slot(id=2, start_time=time(16, 0), end_time=time(17, 0)),
        )
    )

    day = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[0]

    assert [(s.slot_id, s.start_time, s.lanes) for s in day.sessions] == [
        (1, time(14, 0), "yes"),
        (2, time(16, 0), "unknown"),
    ]


def test_any_other_audience_has_unknown_lanes():
    facts = schedule(period(slot(audience="adults")))

    session = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[
        0
    ].sessions[0]

    assert session.audience == "adults"
    assert session.lanes == "unknown"


def test_sessions_are_ordered_by_start_then_id():
    facts = schedule(
        period(
            slot(id=2, start_time=time(16, 0), end_time=time(17, 0)),
            slot(id=1, start_time=time(9, 0), end_time=time(10, 0)),
        )
    )

    sessions = build_days(facts, start=WEDNESDAY, count=1, now=at(WEDNESDAY, 8), zone=ZONE)[
        0
    ].sessions

    assert [session.slot_id for session in sessions] == [1, 2]


def test_detail_keeps_periods_and_hours_that_overlap_the_window():
    current = period(slot(), id=1, valid_from=date(2026, 11, 1), valid_until=date(2026, 12, 31))
    later = period(slot(id=9), id=2, label="Spring", valid_from=date(2027, 3, 1), valid_until=None)
    ended = period(
        slot(id=8),
        id=3,
        label="Summer",
        valid_from=date(2026, 6, 1),
        valid_until=date(2026, 8, 31),
    )
    facts = schedule(ended, later, current)
    hours = (
        HoursFact(None, time(8, 0), time(21, 0), date(2026, 11, 1), date(2026, 12, 31), False),
        HoursFact(None, time(9, 0), time(17, 0), date(2027, 3, 1), None, False),
    )

    periods = detail_periods(facts, start=MONDAY_B, days=7)
    kept_hours = detail_hours(schedule(current, opening_hours=hours), start=MONDAY_B, days=7)

    assert [item.id for item in periods] == [1]
    assert [item.slots[0].id for item in periods] == [1]
    assert periods[0].slots[0].lanes == "unknown"
    assert [(item.opens, item.closes) for item in kept_hours] == [(time(8, 0), time(21, 0))]


def test_the_date_picker_offers_only_dates_the_slot_can_be_planned_on():
    marked = slot(is_cancelled=True)
    facts = schedule(period(marked), last_verified_at=at(TUESDAY, 10))
    # Wednesday is the cancelled occurrence. Thursday is the wrong weekday.
    # A Wednesday whose session has already ended is past.
    dates = plannable_dates(
        marked,
        facts,
        start=TUESDAY,
        end=NEXT_WEDNESDAY,
        # 14:30 is during the 14:00–15:00 session, so this Wednesday is excluded
        # because it is cancelled, not because it has already ended.
        now=at(WEDNESDAY, 14, 30),
        zone=ZONE,
    )

    assert WEDNESDAY not in dates
    assert NEXT_WEDNESDAY in dates
    assert all(day.weekday() == WEDNESDAY.weekday() for day in dates)
