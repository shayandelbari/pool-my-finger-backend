"""The whole road from a page's free text to the catalog, with a scripted model."""

import json
from datetime import UTC, datetime, time, timedelta

from sqlmodel import Session, select

from app.llm.client import FakeClient
from app.llm.worker import WorkerConfig, run_batch
from app.models.llm import LlmJob
from app.models.pool import (
    Access,
    Audience,
    ClosureSource,
    DayOfWeek,
    Lanes,
    NoteKind,
    Pool,
    PoolNote,
    SlotSource,
    SwimPeriod,
    SwimSlot,
)
from app.models.scraper import PageSnapshot
from app.scraper import notes as notes_module
from app.scraper.catalog import LANE_LABEL
from app.scraper.checking import check_due
from app.scraper.importing import ImportReport, import_pending
from tests.scraper.fakes import FakeSite, add_target, page

NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
MARQUETTE = "piscine-pere-marquette"
LORANGE = "piscine-pierre-lorange"
AQUADOME = "michel-leduc-aquatic-complex-aquadome"
PIERREFONDS = "pierrefonds-roxboro-aquatic-complex"
BASIN_CLOSED = (
    "As of Friday November 13, the main swimming pool will be closed for mechanical "
    "inspections under further notice. The recreational pool remains open for all, but "
    "there will be no lanes for lap swimming."
)


def answer(**fields: object) -> str:
    base: dict[str, object] = {
        "closure_quote": None, "access": "unknown", "fees_quote": None,
        "external_schedule_url": None, "lane_slots": [], "notes": [],
    }  # fmt: skip
    return json.dumps(base | fields)


def lane(weekday: str, start: str, end: str, lanes: int | None, quote: str) -> dict[str, object]:
    times = {"start_time": start, "end_time": end}
    return {"weekday": weekday, **times, "lane_count": lanes, "quote": quote}


def scrape(session: Session, site: FakeSite, when: datetime = NOW) -> ImportReport:
    check_due(session, site, now=lambda: when)
    return import_pending(session, now=when)


def run_worker(session: Session, *answers: str, when: datetime = NOW) -> FakeClient:
    client = FakeClient(*answers)
    config = WorkerConfig(lambda budget: client, ("lite",), {"lite": 100})
    run_batch(session, config, now=lambda: when)
    return client


def start(session: Session, slug: str) -> tuple[FakeSite, Pool]:
    site = FakeSite()
    site.serve(add_target(session, slug))
    scrape(session, site)
    return site, session.exec(select(Pool).where(Pool.source_id == slug)).one()


def jobs(session: Session) -> list[LlmJob]:
    return list(session.exec(select(LlmJob)).all())


def test_closure_in_the_description_of_a_pool_with_no_timetable_reaches_the_pool(
    session: Session,
):
    site = FakeSite()
    # The same page without its timetable cards: only the description is left to go by.
    site.serve(add_target(session, MARQUETTE), page(MARQUETTE).replace("wrapper-complex", "x"))
    scrape(session, site)
    pool = session.exec(select(Pool)).one()
    quote = "The Piscine Père-Marquette is undergoing renovations."

    client = run_worker(session, answer(closure_quote=quote))
    report = scrape(session, site, when=NOW + timedelta(hours=1))

    assert "Text of the page:" in client.calls[0][1]
    assert report.notes_applied == 1 and report.notes_dropped == []
    assert (pool.closure_notice, pool.closure_source) == (quote, ClosureSource.DESCRIPTION)
    assert session.exec(select(PoolNote)).all() == []
    assert session.exec(select(PageSnapshot)).one().notes_imported_at == NOW + timedelta(hours=1)


def test_fees_and_schedule_link_reach_the_pool(session: Session):
    site, pool = start(session, AQUADOME)

    run_worker(
        session,
        answer(
            access="paid",
            fees_quote="- 17 to 54 years old: $3.30",
            external_schedule_url="https://inscriptionsaquadome.ca/fr/",
        ),
    )
    scrape(session, site, when=NOW + timedelta(hours=1))

    assert pool.access is Access.PAID
    assert pool.fees_note == "- 17 to 54 years old: $3.30"
    assert pool.external_schedule_url == "https://inscriptionsaquadome.ca/fr/"


def test_lane_times_become_slots_in_the_running_period(session: Session):
    site, pool = start(session, LORANGE)
    monday = "Monday: 10 to 11:55 a.m., noon to 12:55 p.m., 6 to 6:55 p.m. and 7:30 to 8:25 p.m."

    run_worker(
        session,
        answer(
            access="free",
            lane_slots=[
                lane("monday", "10:00", "11:55", 3, monday),
                lane("monday", "12:00", "12:55", 3, monday),
            ],
        ),
    )  # fmt: skip
    scrape(session, site, when=NOW + timedelta(hours=1))

    # Both times are in the timetable (everyone at 10, adults at noon): those slots say
    # they're in lanes, and no second slot is written for the same time.
    in_lanes = [s for s in session.exec(select(SwimSlot)).all() if s.lanes is Lanes.YES]
    assert [
        (s.start_time, s.end_time, s.audience_label, s.lane_count, s.lanes_from_notes)
        for s in sorted(in_lanes, key=lambda s: s.start_time)
    ] == [
        (time(10), time(11, 55), "For everyone", 3, True),
        (time(12), time(12, 55), "For adults", 3, True),
    ]
    period = session.get(SwimPeriod, in_lanes[0].period_id)
    assert period.label == "Schedule for the period"  # the one running on November 16
    assert pool.access is Access.FREE
    assert len(session.exec(select(SwimSlot)).all()) == 45  # no slot added


def test_lane_times_the_timetable_doesnt_list_become_their_own_slot(session: Session):
    site, _ = start(session, LORANGE)
    monday = "Monday: 10 to 11:55 a.m., noon to 12:55 p.m., 6 to 6:55 p.m. and 7:30 to 8:25 p.m."

    run_worker(session, answer(lane_slots=[lane("monday", "18:00", "18:55", 3, monday)]))
    scrape(session, site, when=NOW + timedelta(hours=1))

    (own,) = session.exec(select(SwimSlot).where(SwimSlot.source == SlotSource.LLM)).all()
    assert (own.start_time, own.audience, own.audience_label, own.lanes, own.lane_count) == (
        time(18), Audience.OTHER, LANE_LABEL, Lanes.YES, 3,
    )  # fmt: skip
    assert len(session.exec(select(SwimSlot)).all()) == 45 + 1


def test_lanes_survive_an_import_while_the_new_reading_is_pending(session: Session):
    site, pool = start(session, LORANGE)
    monday = "Monday: 10 to 11:55 a.m., noon to 12:55 p.m., 6 to 6:55 p.m. and 7:30 to 8:25 p.m."
    run_worker(session, answer(lane_slots=[lane("monday", "10:00", "11:55", 3, monday)]))
    scrape(session, site, when=NOW + timedelta(hours=1))

    # The text changes: the page is imported again, and the new reading isn't done yet.
    site.pages[pool.source_url] = page(LORANGE).replace("Three lanes", "Two lanes", 1)
    scrape(session, site, when=NOW + timedelta(days=1))

    (slot,) = [s for s in session.exec(select(SwimSlot)).all() if s.lanes is Lanes.YES]
    assert (slot.start_time, slot.lane_count, slot.lanes_from_notes) == (time(10), 3, True)


def test_lanes_the_model_no_longer_reads_go_back_to_unknown(session: Session):
    site, pool = start(session, LORANGE)
    monday = "Monday: 10 to 11:55 a.m., noon to 12:55 p.m., 6 to 6:55 p.m. and 7:30 to 8:25 p.m."
    run_worker(session, answer(lane_slots=[lane("monday", "10:00", "11:55", 3, monday)]))
    scrape(session, site, when=NOW + timedelta(hours=1))
    (slot,) = [s for s in session.exec(select(SwimSlot)).all() if s.lanes is Lanes.YES]

    site.pages[pool.source_url] = page(LORANGE).replace("Three lanes", "Two lanes", 1)
    scrape(session, site, when=NOW + timedelta(days=1))
    run_worker(session, answer(), when=NOW + timedelta(days=1))
    scrape(session, site, when=NOW + timedelta(days=1, hours=1))

    slot = session.get(SwimSlot, slot.id)
    assert (slot.lanes, slot.lane_count, slot.lanes_from_notes, slot.removed_at) == (
        Lanes.UNKNOWN, None, False, None,
    )  # fmt: skip


def test_a_day_the_page_lists_twice_is_kept_once_and_flagged(session: Session):
    site, _ = start(session, LORANGE)
    tuesday = "Tuesday: 1 to 1:55 p.m., 2 to 3:55 p.m., 6:30 to 7:25 p.m. and 7:30 to 8:25 p.m."
    slot = lane("tuesday", "13:00", "13:55", 3, tuesday)

    run_worker(session, answer(lane_slots=[slot, slot]))
    report = scrape(session, site, when=NOW + timedelta(hours=1))

    assert report.notes_dropped == [f"{LORANGE}: lane slot tuesday 13:00 is listed twice"]
    assert session.exec(select(SwimSlot).where(SwimSlot.source == SlotSource.LLM)).all() == []
    (adults,) = [s for s in session.exec(select(SwimSlot)).all() if s.lanes is Lanes.YES]
    assert (adults.weekday, adults.start_time, adults.audience_label) == (
        DayOfWeek.TUESDAY, time(13), "For adults",
    )  # fmt: skip
    (flag,) = session.exec(select(PoolNote)).all()
    assert (flag.kind, flag.text, flag.needs_review) == (NoteKind.LANES, tuesday, True)


def test_lane_times_without_a_timetable_become_a_note_for_review(session: Session):
    site, _ = start(session, "parc-hartenstein-outdoor-swimming-pool")
    quote = "Pool reserved for lap swimming from 12:00 PM to 1:00 PM."
    slot = lane("monday", "12:00", "13:00", None, quote)

    run_worker(session, answer(lane_slots=[slot]))
    scrape(session, site, when=NOW + timedelta(days=8))

    assert session.exec(select(SwimSlot)).all() == []
    (note,) = session.exec(select(PoolNote)).all()
    assert (note.kind, note.text, note.needs_review) == (NoteKind.LANES, quote, True)


def test_closure_only_the_description_states_does_not_hide_a_running_timetable(
    session: Session,
):
    site, pool = start(session, MARQUETTE)  # its timetable runs Aug 31 to Dec 23
    quote = "The Piscine Père-Marquette is undergoing renovations."
    general = "Le bain libre pour les 9 ans et moins ont lieux dans la pataugeoire adjacente à la piscine."  # noqa: E501

    run_worker(
        session,
        answer(
            closure_quote=quote, notes=[{"kind": "general", "quote": general, "language": "fr"}]
        ),
    )
    report = scrape(session, site, when=NOW + timedelta(hours=1))

    assert report.notes_dropped == []
    assert (pool.closure_notice, pool.closure_source) == (None, None)
    notes = session.exec(select(PoolNote).order_by(PoolNote.kind)).all()  # type: ignore[arg-type]
    assert [(n.kind, n.text, n.language, n.needs_review) for n in notes] == [
        (NoteKind.CLOSURE, quote, "en", True),
        (NoteKind.GENERAL, general, "fr", False),
    ]
    assert {n.llm_job_id for n in notes} == {jobs(session)[0].id}


def test_invented_closure_never_reaches_the_pool(session: Session):
    site, pool = start(session, MARQUETTE)

    run_worker(session, answer(closure_quote="This pool is permanently closed."))
    report = scrape(session, site, when=NOW + timedelta(hours=1))

    assert pool.closure_notice is None
    assert report.notes_dropped[0].startswith(f"{MARQUETTE}: closure: quote not found on the page")


def test_the_pages_own_alert_wins_over_the_description(session: Session):
    site, pool = start(session, "parc-hartenstein-outdoor-swimming-pool")
    quote = "The water quality is tested on a daily basis."

    run_worker(session, answer(closure_quote=quote))
    scrape(session, site, when=NOW + timedelta(days=8))

    assert pool.closure_source is ClosureSource.PAGE_ALERT
    assert pool.closure_notice == "Temporarily closed: Closed for renovation."


def test_new_timetable_with_the_same_text_reuses_the_job_and_keeps_the_notes(session: Session):
    site, pool = start(session, LORANGE)
    monday = "Monday: 8:30 to 9:25 p.m."
    slot = lane("monday", "20:30", "21:25", 6, monday)
    run_worker(session, answer(access="free", lane_slots=[slot]))
    scrape(session, site, when=NOW + timedelta(hours=1))
    lane_id = session.exec(select(SwimSlot.id).where(SwimSlot.source == SlotSource.LLM)).one()

    # A slot is cancelled on the page: the data changes, the free text doesn't.
    site.pages[pool.source_url] = page(LORANGE).replace(
        "<span>1:00&nbsp;pm</span> to <span>3:55&nbsp;pm</span>",
        "<span>1:00&nbsp;pm</span> to <span>3:55&nbsp;pm</span> - Cancelled",
        1,
    )
    report = scrape(session, site, when=NOW + timedelta(days=1))

    assert report.summary()["imported"] == 1 and report.notes_applied == 1
    assert len(jobs(session)) == 1  # the text was not sent to the model again
    first, second = session.exec(select(PageSnapshot).order_by(PageSnapshot.id)).all()  # type: ignore[arg-type]
    assert first.llm_job_id == second.llm_job_id and first.notes_hash == second.notes_hash
    assert pool.access is Access.FREE
    # The schedule was updated in place, and the lane slot is the same row as before.
    (lane_slot,) = session.exec(select(SwimSlot).where(SwimSlot.source == SlotSource.LLM)).all()
    assert lane_slot.id == lane_id and lane_slot.removed_at is None
    assert sum(slot.is_cancelled for slot in session.exec(select(SwimSlot)).all()) == 1


def test_reworded_text_queues_a_new_job_and_replaces_the_old_notes(session: Session):
    site, pool = start(session, MARQUETTE)
    quote = "The Piscine Père-Marquette is undergoing renovations."
    run_worker(session, answer(closure_quote=quote))
    scrape(session, site, when=NOW + timedelta(hours=1))
    assert [note.text for note in session.exec(select(PoolNote)).all()] == [quote]

    site.pages[pool.source_url] = page(MARQUETTE).replace(
        "is undergoing renovations", "has reopened"
    )
    scrape(session, site, when=NOW + timedelta(days=1))
    assert len(jobs(session)) == 2
    # Still the old reading until the new job has run.
    assert [note.text for note in session.exec(select(PoolNote)).all()] == [quote]

    run_worker(session, answer(), when=NOW + timedelta(days=1))
    scrape(session, site, when=NOW + timedelta(days=2))

    assert session.exec(select(PoolNote)).all() == []
    assert (pool.closure_notice, pool.closure_source) == (None, None)


def test_notes_wait_for_a_job_that_has_not_run(session: Session):
    site, pool = start(session, MARQUETTE)

    report = scrape(session, site, when=NOW + timedelta(days=1))

    assert report.notes_applied == 0
    assert pool.access is Access.UNKNOWN


def lane_notices(session: Session) -> dict[Lanes, set[str | None]]:
    found: dict[Lanes, set[str | None]] = {}
    for slot in session.exec(select(SwimSlot)).all():
        found.setdefault(slot.lanes, set()).add(slot.notice)
    return found


def test_partial_closure_that_stops_lane_swimming_flags_the_lane_slots(session: Session):
    site, pool = start(session, PIERREFONDS)
    partial = {"quote": BASIN_CLOSED, "affects_lane_swimming": "yes"}

    run_worker(session, answer(partial_closures=[partial]))
    report = scrape(session, site, when=NOW + timedelta(hours=1))

    assert report.notes_dropped == []
    assert (pool.closure_notice, pool.closure_source) == (None, None)  # the pool stays open
    (note,) = session.exec(select(PoolNote)).all()
    assert (note.kind, note.text, note.language) == (NoteKind.PARTIAL_CLOSURE, BASIN_CLOSED, "en")
    # The 16 lane slots stay as the page lists them, each with the city's sentence.
    lane_slots = session.exec(select(SwimSlot).where(SwimSlot.lanes == Lanes.YES)).all()
    assert len(lane_slots) == 16 and not any(slot.is_cancelled for slot in lane_slots)
    assert lane_notices(session) == {
        Lanes.YES: {BASIN_CLOSED},
        Lanes.UNKNOWN: {None},  # open swim in the recreational pool goes on
    }


def test_partial_closure_that_spares_lane_swimming_flags_nothing(session: Session):
    site, _ = start(session, PIERREFONDS)
    partial = {"quote": BASIN_CLOSED, "affects_lane_swimming": "no"}

    run_worker(session, answer(partial_closures=[partial]))
    scrape(session, site, when=NOW + timedelta(hours=1))

    assert [note.kind for note in session.exec(select(PoolNote)).all()] == [
        NoteKind.PARTIAL_CLOSURE
    ]
    assert all(notices == {None} for notices in lane_notices(session).values())


def test_lane_flag_goes_away_with_the_announcement(session: Session):
    site, pool = start(session, PIERREFONDS)
    run_worker(
        session,
        answer(partial_closures=[{"quote": BASIN_CLOSED, "affects_lane_swimming": "unclear"}]),
    )
    scrape(session, site, when=NOW + timedelta(hours=1))
    assert lane_notices(session)[Lanes.YES] == {BASIN_CLOSED}

    # The city takes the alert down: the text changes, the model reads it again.
    site.pages[pool.source_url] = page(PIERREFONDS).replace("alert-warning", "x-gone")
    scrape(session, site, when=NOW + timedelta(days=1))
    run_worker(session, answer(), when=NOW + timedelta(days=1))
    scrape(session, site, when=NOW + timedelta(days=1, hours=1))

    assert session.exec(select(PoolNote)).all() == []
    assert all(notices == {None} for notices in lane_notices(session).values())


def test_pages_read_by_older_instructions_are_read_again(session: Session):
    site, pool = start(session, MARQUETTE)
    run_worker(session, answer(access="free"))
    scrape(session, site, when=NOW + timedelta(hours=1))
    (old_job,) = jobs(session)
    old_job.input = {k: v for k, v in old_job.input.items() if k != "version"}  # version 1
    session.add(old_job)

    scrape(session, site, when=NOW + timedelta(days=1))  # the page is checked again

    new_job = next(job for job in jobs(session) if job.id != old_job.id)
    assert new_job.input["version"] == notes_module.NOTES_VERSION
    snapshot = session.exec(select(PageSnapshot)).one()
    assert snapshot.llm_job_id == new_job.id and snapshot.notes_imported_at is None
    assert pool.access is Access.FREE  # the old reading stays until the new one is done

    run_worker(session, answer(access="paid"), when=NOW + timedelta(days=1))
    scrape(session, site, when=NOW + timedelta(days=1, hours=1))
    assert pool.access is Access.PAID


def test_lane_times_the_model_no_longer_reads_are_marked_removed(session: Session):
    site, pool = start(session, LORANGE)
    monday = "Monday: 10 to 11:55 a.m., noon to 12:55 p.m., 6 to 6:55 p.m. and 7:30 to 8:25 p.m."
    # Two lane times the timetable doesn't list, so each is its own slot.
    morning = lane("monday", "18:00", "18:55", 3, monday)
    noon = lane("monday", "19:30", "20:25", 3, monday)
    run_worker(session, answer(lane_slots=[morning, noon]))
    scrape(session, site, when=NOW + timedelta(hours=1))
    ids = dict(
        session.exec(
            select(SwimSlot.start_time, SwimSlot.id).where(SwimSlot.source == SlotSource.LLM)
        ).all()
    )

    # The text changes, and the new reading has only the morning lanes.
    site.pages[pool.source_url] = page(LORANGE).replace("Three lanes", "Two lanes", 1)
    scrape(session, site, when=NOW + timedelta(days=1))
    run_worker(session, answer(lane_slots=[morning]), when=NOW + timedelta(days=1))
    scrape(session, site, when=NOW + timedelta(days=1, hours=1))

    assert session.get(SwimSlot, ids[time(18)]).removed_at is None  # same row, kept
    assert session.get(SwimSlot, ids[time(19, 30)]).removed_at is not None
