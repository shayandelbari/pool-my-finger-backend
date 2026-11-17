from datetime import date, time

from app.models.pool import Audience, DayOfWeek
from app.scraper.parsing import ParsedAlert, ParsedPeriod, ParsedPool, ParsedSlot
from app.scraper.validate import problems_for_import


def slot(start: time = time(9), end: time = time(10), **ages: int) -> ParsedSlot:
    return ParsedSlot(
        weekday=DayOfWeek.MONDAY, start_time=start, end_time=end,
        audience=Audience.EVERYONE, audience_label="For everyone", **ages,
    )  # fmt: skip


def pool(slots: list[ParsedSlot] | None = None, **changes: object) -> ParsedPool:
    period = ParsedPeriod(
        activity="Open swim", label="Regular schedule",
        valid_from=date(2026, 9, 1), valid_until=date(2026, 12, 20), slots=slots or [slot()],
    )  # fmt: skip
    fields: dict[str, object] = dict(
        source_id="p", source_url="u", name="P", pool_type_code="PISI", pool_type_name="Indoor",
        region_code="VRD", region_name="Verdun", street_address="1 rue", postal_code="H1H1H1",
        latitude=45.5, longitude=-73.6, phone=None, image_url=None, opening_hours=[],
        periods=[period], alerts=[], free_text={},
    )  # fmt: skip
    return ParsedPool(**(fields | changes))  # type: ignore[arg-type]


def test_a_sound_page_has_no_problems():
    assert problems_for_import(pool()) == []
    assert problems_for_import(pool(), previous_slot_count=1) == []


def test_missing_details_are_named():
    problems = problems_for_import(pool(street_address=None, region_code=None))

    assert problems == ["the page has no address", "the page has no borough"]


def test_a_page_without_a_postal_code_can_be_imported():
    assert problems_for_import(pool(postal_code=None)) == []


def test_coordinates_must_be_in_montreal():
    assert problems_for_import(pool(latitude=0.0, longitude=0.0)) == [
        "latitude 0.0 is not in Montreal",
        "longitude 0.0 is not in Montreal",
    ]


def test_slot_must_end_after_it_starts():
    (problem,) = problems_for_import(pool([slot(start=time(20), end=time(8))]))

    assert problem == (
        "Open swim / Regular schedule: monday slot ends at 08:00, not after its start 20:00"
    )


def test_impossible_ages_and_period_dates_are_problems():
    backwards = pool().periods[0].model_copy(update={"valid_until": date(2026, 8, 1)})

    assert len(problems_for_import(pool([slot(min_age=16, max_age=9)]))) == 1
    assert "before it starts" in problems_for_import(pool(periods=[backwards]))[0]


def test_losing_most_of_the_timetable_is_held_back():
    shrunk = pool([slot(), slot()])

    assert problems_for_import(shrunk, previous_slot_count=4) == []  # exactly half is fine
    (problem,) = problems_for_import(shrunk, previous_slot_count=40)
    assert problem.startswith("timetable shrank from 40 slots to 2")


def test_a_shrinking_timetable_is_expected_when_a_closure_is_announced():
    closing = pool([slot()], alerts=[ParsedAlert(heading="Temporarily closed", text="Renovation.")])

    assert problems_for_import(closing, previous_slot_count=40) == []
