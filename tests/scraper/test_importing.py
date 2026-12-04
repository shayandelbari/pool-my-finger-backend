from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlmodel import Session, select

from app.models.pool import (
    Access,
    Audience,
    ClosureSource,
    DayOfWeek,
    Lanes,
    OpeningHours,
    Pool,
    PoolType,
    Region,
    SlotSource,
    SwimPeriod,
    SwimSlot,
)
from app.models.scraper import PageSnapshot
from app.scraper.checking import check_due
from app.scraper.importing import ImportReport, import_pending
from app.scraper.store import current_snapshot
from tests.scraper.fakes import POOLS, FakeSite, add_target, page

NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
MARQUETTE = "piscine-pere-marquette"
# Père-Marquette with its one cancelled row (Monday 19:30, family swim) running again.
MARQUETTE_NOTHING_CANCELLED = (
    page(MARQUETTE).replace("&nbsp;-&nbsp;Cancelled", "").replace("text-danger-reversed", "")
)


def sync(session: Session, site: FakeSite, when: datetime = NOW, **options) -> ImportReport:
    """One scraper run: check every due page, then import what changed."""
    check_due(session, site, now=lambda: when)
    return import_pending(session, now=when, **options)


def one_pool(session: Session, slug: str, html: str | None = None) -> tuple[FakeSite, Pool]:
    site = FakeSite()
    site.serve(add_target(session, slug), html)
    sync(session, site)
    return site, session.exec(select(Pool).where(Pool.source_id == slug)).one()


def count(session: Session, model: type) -> int:
    return len(session.exec(select(model)).all())


def active_slots(session: Session) -> list[SwimSlot]:
    return [s for s in session.exec(select(SwimSlot)).all() if s.removed_at is None]


def slot_ids(session: Session) -> dict[tuple[object, ...], int]:
    return {
        (s.weekday, s.start_time, s.end_time, s.audience_label): s.id  # type: ignore[misc]
        for s in active_slots(session)
    }


def test_import_fills_the_pool_and_its_lookups(session: Session):
    _, pool = one_pool(session, MARQUETTE)

    assert pool.name == "Piscine Père-Marquette"
    assert pool.source_url == f"https://montreal.ca/en/places/{MARQUETTE}"
    assert (pool.street_address, pool.postal_code) == ("1600 Rue de Drucourt", "H2G1N6")
    assert (pool.latitude, pool.longitude) == (45.541125, -73.595401)
    assert pool.last_verified_at == NOW
    region = session.get(Region, pool.region_id)
    pool_type = session.get(PoolType, pool.pool_type_id)
    assert (region.code, region.name) == ("RPP", "Rosemont–La Petite-Patrie")
    assert (pool_type.code, pool_type.name) == ("PISI", "Indoor swimming pool")
    # Only the free text can tell these; they wait for the notes step.
    assert pool.access is Access.UNKNOWN
    assert pool.closure_notice is None


def test_import_writes_periods_slots_and_hours_from_the_page(session: Session):
    _, pool = one_pool(session, MARQUETTE)

    (period,) = session.exec(select(SwimPeriod)).all()
    assert (period.activity, period.label) == ("Open swim", "Regular schedule")
    assert (period.valid_from, period.valid_until) == (date(2026, 8, 31), date(2026, 12, 23))
    slots = session.exec(select(SwimSlot)).all()
    assert len(slots) == 30
    assert {slot.source for slot in slots} == {SlotSource.PAGE}
    (cancelled,) = [slot for slot in slots if slot.is_cancelled]
    assert (cancelled.weekday, cancelled.start_time, cancelled.audience) == (
        DayOfWeek.MONDAY,
        time(19, 30),
        Audience.FAMILIES,
    )
    assert count(session, OpeningHours) == 7
    snapshot = session.exec(select(PageSnapshot)).one()
    assert pool.source_snapshot_id == period.source_snapshot_id == snapshot.id
    assert snapshot.imported_at == NOW


@pytest.mark.parametrize("page_file", sorted(POOLS.glob("*.html")), ids=lambda p: p.stem)
def test_every_saved_page_imports(session: Session, page_file):
    site = FakeSite()
    site.serve(add_target(session, page_file.stem))

    report = sync(session, site)

    assert report.summary()["imported"] == 1, report.outcomes


def test_pool_without_a_postal_code_is_imported_without_one(session: Session):
    site = FakeSite()
    target = add_target(session, MARQUETTE)
    # As on a few real pages: the schema.org block says the postal code is null.
    site.serve(target, page(MARQUETTE).replace('"postalCode":"H2G1N6"', '"postalCode":null'))

    report = sync(session, site)

    assert report.summary()["imported"] == 1, report.outcomes
    pool = session.exec(select(Pool)).one()
    assert (pool.street_address, pool.postal_code) == ("1600 Rue de Drucourt", None)


def test_pools_share_regions_and_types(session: Session):
    site = FakeSite()
    for slug in (
        "centre-aquatique-de-riviere-des-prairies",
        "parc-hans-selye-outdoor-swimming-pool",
    ):
        site.serve(add_target(session, slug))

    sync(session, site)

    assert [region.code for region in session.exec(select(Region)).all()] == ["RDPPAT"]
    assert {t.code for t in session.exec(select(PoolType)).all()} == {"PISI", "PIEX"}


def test_closure_alert_becomes_the_pools_closure_notice(session: Session):
    site, pool = one_pool(session, "parc-hartenstein-outdoor-swimming-pool")
    assert pool.closure_notice == "Temporarily closed: Closed for renovation."
    assert pool.closure_source is ClosureSource.PAGE_ALERT

    reopened = page(pool.source_id).replace("alert-warning", "alert-gone")
    site.pages[pool.source_url] = reopened
    sync(session, site, when=NOW + timedelta(days=8))  # off-season outdoor pool: weekly

    assert (pool.closure_notice, pool.closure_source) == (None, None)


def test_nothing_to_do_when_the_page_did_not_change(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    # Stamped by the real clock (the column's onupdate), so compare it with itself,
    # never with the test's fixed NOW.
    updated_at = pool.updated_at
    tomorrow = NOW + timedelta(days=1)

    report = sync(session, site, when=tomorrow)

    assert report.summary() == {
        "imported": 0, "held": 0, "still_held": 0, "up_to_date": 1, "notes_applied": 0,
    }  # fmt: skip
    session.refresh(pool)
    assert pool.last_verified_at == tomorrow  # checked again, so verified again
    assert pool.updated_at == updated_at  # ...but not changed
    assert report.changed_pool_ids == set()  # nothing for planned swims' calendars


def test_changed_page_replaces_the_schedule_instead_of_adding_to_it(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    uncancelled = page(MARQUETTE).replace("&nbsp;-&nbsp;Cancelled", "")
    site.pages[pool.source_url] = uncancelled.replace("text-danger-reversed", "")

    report = sync(session, site, when=NOW + timedelta(days=1))

    assert report.summary()["imported"] == 1
    assert report.changed_pool_ids == {pool.id}  # its planned swims' events get rewritten
    assert count(session, Pool) == 1 and count(session, SwimPeriod) == 1
    slots = session.exec(select(SwimSlot)).all()
    assert len(slots) == 30 and not any(slot.is_cancelled for slot in slots)
    assert count(session, OpeningHours) == 7


def test_what_the_notes_step_learned_survives_a_structured_import(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    pool.access = Access.FREE
    pool.closure_notice = "undergoing renovations"
    pool.closure_source = ClosureSource.DESCRIPTION
    session.add(pool)
    # Un-cancel the slot so the structured data really changes and the pool is re-imported.
    uncancelled = page(MARQUETTE).replace("&nbsp;-&nbsp;Cancelled", "")
    site.pages[pool.source_url] = uncancelled.replace("text-danger-reversed", "")

    report = sync(session, site, when=NOW + timedelta(days=1))

    assert report.summary()["imported"] == 1
    assert pool.access is Access.FREE
    assert pool.closure_source is ClosureSource.DESCRIPTION


def test_page_that_lost_its_timetable_is_held_and_the_old_data_stays(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    # The timetable cards stop being recognisable, as after a redesign of the site.
    site.pages[pool.source_url] = page(MARQUETTE).replace("wrapper-complex", "wrapper-new")

    report = sync(session, site, when=NOW + timedelta(days=1))

    (outcome,) = report.outcomes
    assert outcome.result == "held"
    assert report.changed_pool_ids == set()
    assert outcome.detail.startswith("timetable shrank from 30 slots to 0")
    assert count(session, SwimSlot) == 30  # yesterday's data is still served
    target_snapshot = session.exec(
        select(PageSnapshot).where(PageSnapshot.import_error.is_not(None))  # type: ignore[union-attr]
    ).one()
    assert target_snapshot.imported_at is None

    again = sync(session, site, when=NOW + timedelta(days=2))
    assert again.summary() == {
        "imported": 0, "held": 0, "still_held": 1, "up_to_date": 0, "notes_applied": 0,
    }  # fmt: skip

    forced = import_pending(session, force=[MARQUETTE], now=NOW + timedelta(days=2))
    assert forced.summary()["imported"] == 1
    assert active_slots(session) == []  # kept, but no longer in the timetable
    assert all(slot.removed_at for slot in session.exec(select(SwimSlot)).all())
    assert target_snapshot.import_error is None


def test_one_bad_page_does_not_block_the_others(session: Session):
    site = FakeSite()
    bad = add_target(session, MARQUETTE)
    good = add_target(session, "piscine-pierre-lorange")
    site.serve(bad, page(MARQUETTE).replace("45.541125", "4.5"))
    site.serve(good)

    report = sync(session, site)

    assert {o.source_id: o.result for o in report.outcomes} == {
        MARQUETTE: "held",
        "piscine-pierre-lorange": "imported",
    }
    assert [pool.source_id for pool in session.exec(select(Pool)).all()] == [
        "piscine-pierre-lorange"
    ]
    held = current_snapshot(session, bad)
    assert held.import_error == "latitude 4.5 is not in Montreal"


def test_inactive_targets_are_not_imported(session: Session):
    site = FakeSite()
    target = add_target(session, MARQUETTE)
    site.serve(target)
    check_due(session, site, now=lambda: NOW)
    target.is_active = False

    report = import_pending(session, now=NOW)

    assert report.outcomes == [] and count(session, Pool) == 0


def test_cards_with_the_same_heading_and_dates_become_one_period(session: Session):
    # Bourbonnière lists "Open swim" on two cards with the same dates, one per audience.
    _, pool = one_pool(session, "parc-bourbonniere-outdoor-swimming-pool")

    periods = session.exec(select(SwimPeriod).order_by(SwimPeriod.id)).all()  # type: ignore[arg-type]
    assert [p.activity for p in periods] == ["Open swim", "Lap swimming"]
    by_period = {
        p.activity: {
            s.audience for s in session.exec(select(SwimSlot)).all() if s.period_id == p.id
        }
        for p in periods
    }
    assert by_period == {
        "Open swim": {Audience.EVERYONE, Audience.ADULTS},
        "Lap swimming": {Audience.OTHER},
    }
    lap = next(p for p in periods if p.activity == "Lap swimming")
    slots = session.exec(select(SwimSlot)).all()
    assert {s.lanes for s in slots if s.period_id == lap.id} == {Lanes.YES}
    assert count(session, SwimSlot) == 28


def test_reimport_updates_slots_in_place_so_their_ids_stay(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    before = slot_ids(session)
    (cancelled,) = [slot for slot in active_slots(session) if slot.is_cancelled]
    uncancelled = page(MARQUETTE).replace("&nbsp;-&nbsp;Cancelled", "")
    site.pages[pool.source_url] = uncancelled.replace("text-danger-reversed", "")

    sync(session, site, when=NOW + timedelta(days=1))

    # Monday 19:30 is listed for families and for lane swimming. While the family swim
    # was cancelled they were two sessions; now that it isn't, the lane row only says the
    # family swim is in lanes, so it's folded into it. Every other slot is the same row.
    lane_row = (DayOfWeek.MONDAY, time(19, 30), time(20, 25), "For lane swimming")
    assert slot_ids(session) == {k: v for k, v in before.items() if k != lane_row}
    assert session.get(SwimSlot, before[lane_row]).removed_at is not None
    family = session.get(SwimSlot, cancelled.id)
    assert (family.is_cancelled, family.lanes) == (False, Lanes.YES)
    assert count(session, SwimSlot) == 30 and count(session, SwimPeriod) == 1


def test_a_time_listed_under_lane_swimming_and_another_heading_is_one_slot(session: Session):
    # The Rosemont case: one time under "For families" and under "For lane swimming",
    # neither cancelled. It's one session, in lanes, and the lane row is never written.
    site, pool = one_pool(session, MARQUETTE, MARQUETTE_NOTHING_CANCELLED)

    monday = monday_1930(session)
    assert [(s.audience_label, s.lanes) for s in monday] == [("For families", Lanes.YES)]
    assert count(session, SwimSlot) == 29

    sync(session, site, when=NOW + timedelta(days=1))  # a re-import changes nothing
    assert [s.id for s in monday_1930(session)] == [monday[0].id]


def monday_1930(session: Session) -> list[SwimSlot]:
    return [
        s
        for s in active_slots(session)
        if (s.weekday, s.start_time) == (DayOfWeek.MONDAY, time(19, 30))
    ]


def test_lanes_the_page_stops_showing_go_back_to_unknown(session: Session):
    site, pool = one_pool(session, MARQUETTE, MARQUETTE_NOTHING_CANCELLED)
    (family,) = monday_1930(session)
    assert family.lanes is Lanes.YES

    # The lane heading becomes an age group: the family swim is no longer in lanes.
    site.pages[pool.source_url] = MARQUETTE_NOTHING_CANCELLED.replace(
        "For lane swimming", "For adults (Ages 18 and over)"
    )
    sync(session, site, when=NOW + timedelta(days=1))

    assert session.get(SwimSlot, family.id).lanes is Lanes.UNKNOWN
    assert not any(s.lanes is Lanes.YES for s in active_slots(session))


def test_a_dropped_slot_is_marked_removed_and_comes_back_with_its_id(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    (monday,) = [slot for slot in active_slots(session) if slot.is_cancelled]
    # The city drops the cancelled Monday family swim from the timetable.
    site.pages[pool.source_url] = _drop_row(page(MARQUETTE), "&nbsp;-&nbsp;Cancelled")
    sync(session, site, when=NOW + timedelta(days=1))

    assert session.get(SwimSlot, monday.id).removed_at == NOW + timedelta(days=1)
    assert len(active_slots(session)) == 29

    site.pages[pool.source_url] = page(MARQUETTE)  # and lists it again
    sync(session, site, when=NOW + timedelta(days=2))

    revived = session.get(SwimSlot, monday.id)
    assert revived.removed_at is None and revived.is_cancelled is True
    assert len(active_slots(session)) == 30 and count(session, SwimSlot) == 30


def test_a_new_time_is_a_new_slot_and_the_old_one_is_removed(session: Session):
    site, pool = one_pool(session, MARQUETTE)
    old = {slot.id for slot in active_slots(session) if slot.start_time == time(19, 30)}
    site.pages[pool.source_url] = page(MARQUETTE).replace("7:30&nbsp;pm", "7:45&nbsp;pm")

    sync(session, site, when=NOW + timedelta(days=1))

    moved = [slot for slot in active_slots(session) if slot.start_time == time(19, 45)]
    assert moved and old.isdisjoint(slot.id for slot in moved)
    assert all(session.get(SwimSlot, slot_id).removed_at for slot_id in old)


def test_a_period_the_page_dropped_is_removed_with_its_slots(session: Session):
    site, pool = one_pool(session, "piscine-schubert")
    term, holidays = session.exec(select(SwimPeriod).order_by(SwimPeriod.valid_from)).all()  # type: ignore[arg-type]
    holiday_slots = [s.id for s in active_slots(session) if s.period_id == holidays.id]
    site.pages[pool.source_url] = _without_period(page("piscine-schubert"), "Holiday schedule")

    sync(session, site, when=NOW + timedelta(days=1))

    assert holidays.removed_at == NOW + timedelta(days=1) and term.removed_at is None
    assert holiday_slots and all(
        session.get(SwimSlot, slot_id).removed_at for slot_id in holiday_slots
    )
    assert {s.period_id for s in active_slots(session)} == {term.id}


def _drop_row(html: str, marker: str) -> str:
    """The page without the one timetable row that holds this text."""
    assert html.count(marker) == 1
    at = html.index(marker)
    start, end = html.rindex("<tr>", 0, at), html.index("</tr>", at) + len("</tr>")
    return html[:start] + html[end:]


def _without_period(html: str, label: str) -> str:
    """The page without the timetable card whose label is this."""
    at = html.index(label)
    start = html.rindex('<div class="wrapper wrapper-complex', 0, at)
    nxt = html.find('<div class="wrapper wrapper-complex', at)
    end = nxt if nxt != -1 else html.index("</section>", at)
    return html[:start] + html[end:]
