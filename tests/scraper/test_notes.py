import json
from datetime import time

from app.models.pool import Access, DayOfWeek, NoteKind
from app.scraper.notes import (
    LaneSlot,
    Note,
    PartialClosure,
    PoolNotes,
    build_prompt,
    check_meaning,
)

TEXT = """[description]
Free of charge
The Piscine Père-Marquette is undergoing renovations.
Three lanes are available for swimmers:
Monday: 10 to 11:55 a.m.
Tuesday: 1 to 1:55 p.m.
Visit inscriptionsaquadome.ca (https://inscriptionsaquadome.ca/fr/) for the schedule.
[note above 'Open swim' schedule]
Le bain libre pour les 9 ans et moins a lieu dans la pataugeoire."""


def notes(**changes: object) -> PoolNotes:
    fields: dict[str, object] = dict(
        closure_quote=None, access=Access.UNKNOWN, fees_quote=None,
        external_schedule_url=None, lane_slots=[], notes=[],
    )  # fmt: skip
    return PoolNotes(**(fields | changes))  # type: ignore[arg-type]


def lane(day: DayOfWeek, start: time, end: time, quote: str) -> LaneSlot:
    return LaneSlot(weekday=day, start_time=start, end_time=end, lane_count=3, quote=quote)


def test_prompt_holds_the_pool_the_schema_and_the_page_text():
    prompt = build_prompt(
        {"today": "2026-11-16", "pool_name": "Bain Émard", "pool_type": "Indoor", "text": TEXT}
    )

    assert "Today's date: 2026-11-16" in prompt and "Pool: Bain Émard (Indoor)" in prompt
    assert prompt.rstrip().endswith("la pataugeoire.\n---")
    schema_line = next(line for line in prompt.splitlines() if line.startswith('{"$defs"'))
    assert set(json.loads(schema_line)["properties"]) == set(PoolNotes.model_fields)


def test_answer_from_a_model_validates_including_clock_times():
    answer = """{"closure_quote": null, "access": "free", "fees_quote": null,
      "external_schedule_url": null, "notes": [],
      "lane_slots": [{"weekday": "monday", "start_time": "10:00", "end_time": "11:55",
                      "lane_count": 3, "quote": "Monday: 10 to 11:55 a.m."}]}"""

    parsed = PoolNotes.model_validate_json(answer)

    assert parsed.access is Access.FREE
    assert parsed.lane_slots[0].start_time == time(10, 0)


def test_backed_claims_are_kept():
    claims = notes(
        closure_quote="The Piscine Père-Marquette is undergoing renovations.",
        access=Access.FREE,
        external_schedule_url="https://inscriptionsaquadome.ca/fr/",
        lane_slots=[lane(DayOfWeek.MONDAY, time(10), time(11, 55), "Monday: 10 to 11:55 a.m.")],
        notes=[
            Note(
                kind=NoteKind.GENERAL,
                quote="Le bain libre pour les 9 ans et moins a lieu dans la pataugeoire.",
                language="fr",
            )
        ],
    )

    cleaned, dropped = check_meaning(claims, TEXT)

    assert cleaned == claims
    assert dropped == []


def test_quotes_may_differ_in_spacing_case_and_typographic_quotes():
    text = "L’accès est gratuit –  pour tous."
    claims = notes(
        notes=[Note(kind=NoteKind.ACCESS, quote="l'accès est gratuit - pour tous.", language="fr")]
    )

    cleaned, dropped = check_meaning(claims, text)

    assert len(cleaned.notes) == 1 and dropped == []


def test_invented_claims_are_dropped_and_reported():
    claims = notes(
        closure_quote="The pool is closed until 2028.",
        fees_quote="Adults: $5",
        external_schedule_url="https://example.com/schedule",
        notes=[Note(kind=NoteKind.HOURS, quote="Open 24 hours a day.", language="en")],
        lane_slots=[lane(DayOfWeek.FRIDAY, time(7), time(8), "Friday: 7 to 8 a.m.")],
    )

    cleaned, dropped = check_meaning(claims, TEXT)

    assert cleaned == notes()  # nothing survived
    assert [problem.split(":")[0] for problem in dropped] == [
        "closure", "fees", "schedule link not found on the page", "lane slot friday", "hours note",
    ]  # fmt: skip


def test_impossible_and_repeated_lane_slots_are_dropped():
    monday = lane(DayOfWeek.MONDAY, time(10), time(11, 55), "Monday: 10 to 11:55 a.m.")
    backwards = lane(DayOfWeek.TUESDAY, time(13, 55), time(13), "Tuesday: 1 to 1:55 p.m.")

    cleaned, dropped = check_meaning(notes(lane_slots=[monday, monday, backwards]), TEXT)

    assert cleaned.lane_slots == [monday]
    assert dropped == [
        "lane slot monday 10:00 is listed twice",
        "lane slot tuesday: ends before it starts",
    ]


def test_partial_closures_must_quote_the_page_too():
    backed = PartialClosure(
        quote="Three lanes are available for swimmers:", affects_lane_swimming="unclear"
    )
    invented = PartialClosure(quote="The diving pool is closed.", affects_lane_swimming="no")

    cleaned, dropped = check_meaning(notes(partial_closures=[backed, invented]), TEXT)

    assert cleaned.partial_closures == [backed]
    assert dropped == ["partial closure: quote not found on the page: 'The diving pool is closed.'"]


def test_an_answer_stored_before_partial_closures_existed_still_loads():
    stored = {
        "closure_quote": None, "access": "free", "fees_quote": None,
        "external_schedule_url": None, "lane_slots": [], "notes": [],
    }  # fmt: skip

    assert PoolNotes.model_validate(stored).partial_closures == []
