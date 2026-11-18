from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.scraper.parsing import ParsedHours, ParsedPeriod, ParsedPool
from app.scraper.policy import next_check_after_failure, next_check_after_success

NOVEMBER = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
LATE_MAY = datetime(2026, 5, 20, 15, 0, tzinfo=UTC)


def pool(type_code: str, hours: list[ParsedHours] | None = None, periods: list | None = None):
    return ParsedPool(
        source_id="p", source_url="u", name="P", pool_type_code=type_code,
        pool_type_name=None, region_code="R", region_name="R", street_address="1 rue",
        postal_code="H1H1H1", latitude=45.5, longitude=-73.6, phone=None, image_url=None,
        opening_hours=hours or [], periods=periods or [], alerts=[], free_text={},
    )  # fmt: skip


def hours(valid_until: date | None, is_closed: bool = False) -> ParsedHours:
    return ParsedHours(
        weekday=None, opens=time(11), closes=time(20), valid_until=valid_until, is_closed=is_closed
    )


def test_indoor_pools_are_checked_every_six_hours():
    assert next_check_after_success(pool("PISI"), NOVEMBER) == NOVEMBER + timedelta(hours=6)


def test_outdoor_pool_in_season_is_checked_every_six_hours():
    in_season = pool("PIEX", hours=[hours(valid_until=date(2026, 11, 30))])

    assert next_check_after_success(in_season, NOVEMBER) == NOVEMBER + timedelta(hours=6)


def test_outdoor_pool_with_a_running_period_is_checked_every_six_hours():
    period = ParsedPeriod(
        activity="Open swim", label="", valid_from=date(2026, 6, 1), valid_until=None, slots=[]
    )

    assert next_check_after_success(
        pool("PIEX", periods=[period]), NOVEMBER
    ) == NOVEMBER + timedelta(hours=6)


def test_outdoor_pool_off_season_is_checked_weekly():
    off_season = pool(
        "PIEX",
        hours=[hours(date(2026, 9, 6)), hours(date(2027, 5, 22), is_closed=True)],
    )

    assert next_check_after_success(off_season, NOVEMBER) == NOVEMBER + timedelta(days=7)


def test_outdoor_pool_is_checked_daily_while_summer_hours_are_being_posted():
    assert next_check_after_success(pool("PIEX"), LATE_MAY) == LATE_MAY + timedelta(days=1)


def test_today_is_the_date_in_montreal_not_in_utc():
    # 02:00 UTC on Sept 7 is still Sept 6 in Montreal: hours valid until Sept 6 still count.
    just_after_midnight_utc = datetime(2026, 9, 7, 2, 0, tzinfo=UTC)
    last_day = pool("PIEX", hours=[hours(valid_until=date(2026, 9, 6))])

    assert next_check_after_success(last_day, just_after_midnight_utc) == (
        just_after_midnight_utc + timedelta(hours=6)
    )


@pytest.mark.parametrize(
    ("failures", "wait"),
    [
        (1, timedelta(hours=6)),
        (2, timedelta(hours=12)),
        (3, timedelta(days=1)),
        (9, timedelta(days=3)),
    ],
)
def test_failing_pages_are_retried_less_and_less_often(failures: int, wait: timedelta):
    assert next_check_after_failure(failures, NOVEMBER) == NOVEMBER + wait
