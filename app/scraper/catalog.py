"""Writing one pool's page into the catalog tables the API serves.

The page is the truth, but periods and slots are reconciled with it, not replaced:
users' planned swims point at slots, so a slot keeps its id while the page keeps listing
it. Each import updates the rows the page still lists (matched on their natural key),
inserts new ones, and sets `removed_at` on the ones it dropped, so nothing the city
deleted lingers in the current timetable. Opening hours have nothing pointing at them and
are simply replaced. Callers wrap this in a savepoint, so the app never sees a
half-written pool.
"""

from datetime import date, datetime

from sqlalchemy import delete, update
from sqlmodel import Session, col, func, select

from app.models.pool import (
    Access,
    Audience,
    ClosureSource,
    Lanes,
    NoteKind,
    OpeningHours,
    OpeningHoursImport,
    Pool,
    PoolImport,
    PoolNote,
    PoolNoteImport,
    PoolType,
    Region,
    SlotSource,
    SwimPeriod,
    SwimPeriodImport,
    SwimSlot,
    SwimSlotImport,
)
from app.scraper.notes import PoolNotes
from app.scraper.parsing import ParsedPeriod, ParsedPool, ParsedSlot

# Used when a page's breadcrumb doesn't name its type.
TYPE_NAMES = {"PISI": "Indoor swimming pool", "PIEX": "Outdoor swimming pool"}


def pool_by_source_id(session: Session, source_id: str) -> Pool | None:
    return session.exec(select(Pool).where(Pool.source_id == source_id)).first()


def page_slot_count(session: Session, pool_id: int) -> int:
    """How many timetable slots the pool has that came from the page itself."""
    return session.exec(
        select(func.count())
        .select_from(SwimSlot)
        .join(SwimPeriod, col(SwimPeriod.id) == col(SwimSlot.period_id))
        .where(
            SwimPeriod.pool_id == pool_id,
            SwimSlot.source == SlotSource.PAGE,
            col(SwimSlot.removed_at).is_(None),
        )
    ).one()


def mark_verified(session: Session, source_id: str, snapshot_id: int, now: datetime) -> None:
    """The pool's page was just checked and still matches what the catalog holds."""
    session.exec(  # type: ignore[call-overload]
        update(Pool)
        .where(col(Pool.source_id) == source_id, col(Pool.source_snapshot_id) == snapshot_id)
        # Keep updated_at: verifying isn't changing.
        .values(last_verified_at=now, updated_at=col(Pool.updated_at))
    )


def write_pool(session: Session, parsed: ParsedPool, snapshot_id: int, now: datetime) -> Pool:
    """Create or update the pool from a validated page, reconciling its timetables."""
    assert parsed.region_code and parsed.pool_type_code  # guaranteed by validation
    region = _lookup(session, Region, parsed.region_code, parsed.region_name)
    pool_type = _lookup(
        session, PoolType, parsed.pool_type_code,
        parsed.pool_type_name or TYPE_NAMES.get(parsed.pool_type_code),
    )  # fmt: skip
    existing = pool_by_source_id(session, parsed.source_id)

    closures = [alert.sentence for alert in parsed.alerts if alert.is_closure]
    if closures:
        closure_notice, closure_source = " ".join(closures), ClosureSource.PAGE_ALERT
    elif existing is not None and existing.closure_source is ClosureSource.DESCRIPTION:
        # Found in the free text by the model: not this step's to remove.
        closure_notice, closure_source = existing.closure_notice, existing.closure_source
    else:
        closure_notice = closure_source = None

    data = PoolImport(
        source_id=parsed.source_id,
        source_snapshot_id=snapshot_id,
        source_url=parsed.source_url,
        name=parsed.name,
        region_id=region.id,
        pool_type_id=pool_type.id,
        street_address=parsed.street_address,
        postal_code=parsed.postal_code,
        latitude=parsed.latitude,
        longitude=parsed.longitude,
        phone=parsed.phone,
        image_url=parsed.image_url,
        # What only the free text says is kept as it is; the notes import owns it.
        access=existing.access if existing else Access.UNKNOWN,
        fees_note=existing.fees_note if existing else None,
        external_schedule_url=existing.external_schedule_url if existing else None,
        closure_notice=closure_notice,
        closure_source=closure_source,
        last_verified_at=now,
    )
    if existing is None:
        pool = Pool.model_validate(data)
    else:
        pool = existing.sqlmodel_update(data.model_dump())
    session.add(pool)
    session.flush()
    assert pool.id is not None

    session.exec(delete(OpeningHours).where(col(OpeningHours.pool_id) == pool.id))  # type: ignore[call-overload]
    for hours in parsed.opening_hours:
        row = OpeningHoursImport(
            pool_id=pool.id, source_snapshot_id=snapshot_id, **hours.model_dump()
        )
        session.add(OpeningHours.model_validate(row))
    _reconcile_periods(session, pool.id, merge_cards(parsed.periods), snapshot_id, now)
    session.flush()
    return pool


def _reconcile_periods(
    session: Session, pool_id: int, periods: list[ParsedPeriod], snapshot_id: int, now: datetime
) -> None:
    existing = {
        (p.activity, p.label, p.valid_from): p
        for p in session.exec(select(SwimPeriod).where(SwimPeriod.pool_id == pool_id)).all()
    }
    listed: set[int] = set()
    for parsed_period in periods:
        fields = SwimPeriodImport(
            pool_id=pool_id,
            source_snapshot_id=snapshot_id,
            **parsed_period.model_dump(exclude={"slots"}),
        )
        row = existing.get((parsed_period.activity, parsed_period.label, parsed_period.valid_from))
        if row is None:
            row = SwimPeriod.model_validate(fields)
        else:
            row.sqlmodel_update(fields.model_dump())
            row.removed_at = None  # listed again
        session.add(row)
        session.flush()  # the slots need the period's id
        assert row.id is not None
        listed.add(row.id)
        _reconcile_page_slots(session, row.id, parsed_period.slots, now)
    for row in existing.values():
        if row.id not in listed and row.removed_at is None:
            row.removed_at = now
            session.add(row)
            _remove_slots(session, row.id, now)  # model-read lane slots go with it


def _reconcile_page_slots(
    session: Session, period_id: int, slots: list[ParsedSlot], now: datetime
) -> None:
    existing = {
        (s.weekday, s.start_time, s.end_time, s.audience_label): s
        for s in session.exec(
            select(SwimSlot).where(
                SwimSlot.period_id == period_id, SwimSlot.source == SlotSource.PAGE
            )
        ).all()
    }
    listed: set[tuple[object, ...]] = set()
    for slot in slots:
        key = slot_key(slot)
        listed.add(key)
        fields = SwimSlotImport(period_id=period_id, source=SlotSource.PAGE, **slot.model_dump())
        row = existing.get(key)  # type: ignore[arg-type]
        if row is None:
            row = SwimSlot.model_validate(fields)
        else:
            # Only what the page says changes. The notes import owns `notice`,
            # `lane_count`, and `lanes` when it set them from the description.
            page_says = fields.model_dump(exclude={"notice", "lane_count", "lanes"})
            row.sqlmodel_update(page_says)
            if slot.lanes is Lanes.YES:
                row.lanes, row.lanes_from_notes = Lanes.YES, False
            elif not row.lanes_from_notes:
                row.lanes = slot.lanes
            row.removed_at = None
        session.add(row)
    for key, row in existing.items():
        if key not in listed and row.removed_at is None:
            row.removed_at = now
            session.add(row)


def _remove_slots(session: Session, period_id: int, now: datetime) -> None:
    session.exec(  # type: ignore[call-overload]
        update(SwimSlot)
        .where(col(SwimSlot.period_id) == period_id, col(SwimSlot.removed_at).is_(None))
        .values(removed_at=now)
    )


def merge_cards(periods: list[ParsedPeriod]) -> list[ParsedPeriod]:
    """One period per (activity, label, start date): the page sometimes splits a timetable
    over several cards with the same heading and dates, one per audience (Bourbonnière).
    The audience is on each slot, so the cards' slots go together, in page order. A slot
    listed on two of them (same day, times and audience label) is kept once."""
    merged: dict[tuple[str, str, date], ParsedPeriod] = {}
    for period in periods:
        key = (period.activity, period.label, period.valid_from)
        if key not in merged:
            merged[key] = period.model_copy(update={"slots": list(period.slots)})
            continue
        into = merged[key]
        if into.valid_until is not None and (
            period.valid_until is None or period.valid_until > into.valid_until
        ):
            into.valid_until = period.valid_until  # the later end (or open-ended) wins
        into.slots.extend(period.slots)
    for period in merged.values():
        first: dict[tuple[object, ...], ParsedSlot] = {}
        for slot in period.slots:
            first.setdefault(slot_key(slot), slot)
        period.slots = fold_lane_rows(list(first.values()))
    return list(merged.values())


def fold_lane_rows(slots: list[ParsedSlot]) -> list[ParsedSlot]:
    """A time listed both under "For lane swimming" and under another heading is one
    session in lanes (Rosemont: "For everyone" and "For lane swimming", Sat 15:30–16:55):
    the other row gets lanes = yes and the lane row goes.

    Only when the lane row adds nothing else: the same cancelled state, and no ages of
    its own (or the same ones). Otherwise they're two sessions at one time, and both stay
    (Père-Marquette, Monday 19:30: family swim cancelled, lane swimming not). A lane row
    alone at its time stays too, with lanes = yes."""
    by_time: dict[tuple[object, ...], list[ParsedSlot]] = {}
    for slot in slots:
        by_time.setdefault((slot.weekday, slot.start_time, slot.end_time), []).append(slot)
    marked: set[int] = set()  # positions of rows that take a lane row in
    dropped: set[int] = set()  # positions of lane rows folded away
    for slot_at, slot in enumerate(slots):
        if slot.lanes is not Lanes.YES:
            continue
        same_time = by_time[(slot.weekday, slot.start_time, slot.end_time)]
        hosts = [
            slots.index(other)
            for other in same_time
            if other.lanes is not Lanes.YES and lane_row_folds_into(slot, other)
        ]
        if hosts:
            marked.update(hosts)
            dropped.add(slot_at)
    return [
        slot.model_copy(update={"lanes": Lanes.YES}) if at in marked else slot
        for at, slot in enumerate(slots)
        if at not in dropped
    ]


def lane_row_folds_into(lane_row: ParsedSlot, other: ParsedSlot) -> bool:
    """Does the lane row say only "this session is in lanes" about the other row?"""
    own_ages = (lane_row.min_age, lane_row.max_age)
    return lane_row.is_cancelled == other.is_cancelled and own_ages in (
        (None, None),
        (other.min_age, other.max_age),
    )


def slot_key(slot: ParsedSlot) -> tuple[object, ...]:
    """What makes two page slots of one period the same weekly window."""
    return (slot.weekday, slot.start_time, slot.end_time, slot.audience_label)


LANE_LABEL = "Lane swimming (from the page's description)"


def write_notes(
    session: Session,
    pool: Pool,
    notes: PoolNotes,
    review: list[str],
    job_id: int,
    today: date,
    now: datetime,
) -> None:
    """Apply what a model read in the page's free text, already checked against the page.

    Replaces everything an earlier reading produced for this pool. `review` lists what the
    check dropped or found odd; it turns the lane note into one a person should look at.
    """
    assert pool.id is not None
    periods = select(SwimPeriod.id).where(SwimPeriod.pool_id == pool.id)
    session.exec(delete(PoolNote).where(col(PoolNote.pool_id) == pool.id))  # type: ignore[call-overload]
    session.exec(  # type: ignore[call-overload]
        update(SwimSlot).where(col(SwimSlot.period_id).in_(periods)).values(notice=None)
    )
    # Lane facts an earlier reading put on timetable slots go; this reading puts back the
    # ones it still finds. Lanes the timetable itself shows are the page's and stay.
    session.exec(  # type: ignore[call-overload]
        update(SwimSlot)
        .where(col(SwimSlot.period_id).in_(periods), col(SwimSlot.lanes_from_notes))
        .values(lanes=Lanes.UNKNOWN, lanes_from_notes=False)
    )
    session.exec(  # type: ignore[call-overload]
        update(SwimSlot)
        .where(col(SwimSlot.period_id).in_(periods), SwimSlot.source == SlotSource.PAGE)
        .values(lane_count=None)
    )

    def add_note(kind: NoteKind, text: str, language: str = "en", **flags: bool) -> None:
        row = PoolNoteImport(
            pool_id=pool.id, kind=kind, text=text, language=language, llm_job_id=job_id, **flags
        )
        session.add(PoolNote.model_validate(row))

    pool.access = notes.access
    pool.fees_note = notes.fees_quote
    pool.external_schedule_url = notes.external_schedule_url
    if pool.closure_source is not ClosureSource.PAGE_ALERT:  # the page's own alert wins
        closure = notes.closure_quote
        if closure and _has_running_timetable(session, pool.id, today):
            # Only the description says closed, while the city still publishes swim times
            # for this week (Père-Marquette). The page contradicts itself: show the
            # timetable, keep the sentence, and ask a person which one is true.
            add_note(NoteKind.CLOSURE, closure, guess_language(closure), needs_review=True)
            closure = None
        pool.closure_notice = closure
        pool.closure_source = ClosureSource.DESCRIPTION if closure else None
    session.add(pool)

    for partial in notes.partial_closures:
        add_note(NoteKind.PARTIAL_CLOSURE, partial.quote, guess_language(partial.quote))

    for note in notes.notes:
        add_note(
            note.kind,
            note.quote,
            note.language,
            possibly_stale=note.possibly_stale,
            needs_review=note.needs_review,
        )

    period = _period_for_lanes(session, pool.id, today)
    lane_problems = [problem for problem in review if problem.startswith("lane slot")]
    lane_rows: list[SwimSlotImport] = []
    if period is not None and period.id is not None:
        timetable = _live_page_slots(session, period.id)
        for slot in notes.lane_slots:
            matches = timetable.get((slot.weekday, slot.start_time, slot.end_time), [])
            for row in matches:
                # The description says a timetable slot is in lanes: say it on that slot.
                if row.lanes is not Lanes.YES:
                    row.lanes, row.lanes_from_notes = Lanes.YES, True
                row.lane_count = slot.lane_count
                session.add(row)
            if not matches:
                # Lane times the timetable doesn't list: their own slot, in lanes.
                lane_rows.append(
                    SwimSlotImport(
                        period_id=period.id,
                        weekday=slot.weekday,
                        start_time=slot.start_time,
                        end_time=slot.end_time,
                        audience=Audience.OTHER,
                        audience_label=LANE_LABEL,
                        lanes=Lanes.YES,
                        lane_count=slot.lane_count,
                        source=SlotSource.LLM,
                    )
                )
    _reconcile_lane_slots(session, pool.id, lane_rows, now)
    if notes.lane_slots and (period is None or lane_problems):
        # Lane times with no timetable to attach them to, or times the page itself gets
        # wrong (a day listed twice): keep the page's words and ask a person to look.
        quotes = list(dict.fromkeys(slot.quote for slot in notes.lane_slots))
        add_note(NoteKind.LANES, "\n".join(quotes), needs_review=True)
    session.flush()

    # A partial closure that stops lane swimming, or might: flag every lane slot with the
    # city's words. The slots stay as the page lists them; the flag is cleared above and
    # rewritten on every reading, so it goes away when the announcement does.
    lane_notice = "\n".join(
        p.quote for p in notes.partial_closures if p.affects_lane_swimming != "no"
    )
    if lane_notice:
        session.exec(  # type: ignore[call-overload]
            update(SwimSlot)
            .where(
                col(SwimSlot.period_id).in_(periods),
                col(SwimSlot.lanes) == Lanes.YES,
                col(SwimSlot.removed_at).is_(None),
            )
            .values(notice=lane_notice)
        )
        session.flush()


def _has_running_timetable(session: Session, pool_id: int, today: date) -> bool:
    """Does the page itself list swim times, not all cancelled, in a period running today?"""
    running = session.exec(
        select(func.count())
        .select_from(SwimSlot)
        .join(SwimPeriod, col(SwimPeriod.id) == col(SwimSlot.period_id))
        .where(
            SwimPeriod.pool_id == pool_id,
            col(SwimPeriod.valid_from) <= today,
            (col(SwimPeriod.valid_until).is_(None)) | (col(SwimPeriod.valid_until) >= today),
            col(SwimPeriod.removed_at).is_(None),
            SwimSlot.source == SlotSource.PAGE,
            col(SwimSlot.is_cancelled).is_(False),
            col(SwimSlot.removed_at).is_(None),
        )
    ).one()
    return running > 0


_FRENCH_WORDS = frozenset("le la les est sont des du au aux pour une fermée fermé jusqu".split())


def guess_language(text: str) -> str:
    """'fr' or 'en' for a quote whose language the model didn't report. Rough, on purpose:
    it only decides how a note is labelled, never what it says."""
    words = text.casefold().replace("'", " ").replace("\u2019", " ").split()
    return "fr" if sum(word in _FRENCH_WORDS for word in words) >= 2 else "en"


def _period_for_lanes(session: Session, pool_id: int, today: date) -> SwimPeriod | None:
    """The timetable lane times belong to: the one running today, else the next to start."""
    periods = session.exec(
        select(SwimPeriod)
        .where(SwimPeriod.pool_id == pool_id, col(SwimPeriod.removed_at).is_(None))
        .order_by(col(SwimPeriod.valid_from))
    ).all()
    running = [p for p in periods if p.valid_from <= today <= (p.valid_until or date.max)]
    upcoming = [p for p in periods if p.valid_from > today]
    return (running or upcoming or [None])[0]


def _live_page_slots(session: Session, period_id: int) -> dict[tuple[object, ...], list[SwimSlot]]:
    """A period's timetable slots by (weekday, start, end)."""
    found: dict[tuple[object, ...], list[SwimSlot]] = {}
    rows = session.exec(
        select(SwimSlot)
        .where(
            SwimSlot.period_id == period_id,
            SwimSlot.source == SlotSource.PAGE,
            col(SwimSlot.removed_at).is_(None),
        )
        .order_by(col(SwimSlot.id))
    ).all()
    for row in rows:
        found.setdefault((row.weekday, row.start_time, row.end_time), []).append(row)
    return found


def _reconcile_lane_slots(
    session: Session, pool_id: int, wanted: list[SwimSlotImport], now: datetime
) -> None:
    """The lane times the model read that no timetable slot matches, matched to the
    slots an earlier reading wrote, so such a slot keeps its id across readings; the rest
    are marked removed (a lane time now matching a timetable slot is one of them)."""
    periods = select(SwimPeriod.id).where(SwimPeriod.pool_id == pool_id)
    existing = {
        (s.period_id, s.weekday, s.start_time, s.end_time): s
        for s in session.exec(
            select(SwimSlot).where(
                col(SwimSlot.period_id).in_(periods), SwimSlot.source == SlotSource.LLM
            )
        ).all()
    }
    listed: set[tuple[object, ...]] = set()
    for fields in wanted:
        key = (fields.period_id, fields.weekday, fields.start_time, fields.end_time)
        if key in listed:
            continue  # check_meaning already drops repeats; never write one twice
        listed.add(key)
        row = existing.get(key)  # type: ignore[arg-type]
        if row is None:
            row = SwimSlot.model_validate(fields)
        else:
            row.sqlmodel_update(fields.model_dump(exclude={"notice"}))
            row.removed_at = None
        session.add(row)
    for key, row in existing.items():
        if key not in listed and row.removed_at is None:
            row.removed_at = now
            session.add(row)


def _lookup[T: (Region, PoolType)](
    session: Session, model: type[T], code: str, name: str | None
) -> T:
    """The region or pool type with this code, created on first sight."""
    row = session.exec(select(model).where(model.code == code)).first()
    if row is None:
        row = model(code=code, name=name or code)
    elif name and row.name != name:
        row.name = name  # the city renamed it
    session.add(row)
    session.flush()
    return row
