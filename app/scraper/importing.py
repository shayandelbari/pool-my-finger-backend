"""The import step: copy each pool's current page version into the catalog.

A pool needs importing when the catalog doesn't hold the version its target saw last.
Each pool is written inside its own savepoint, so one bad page never blocks the others,
and a page that fails validation is held (with the reason) instead of imported.
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, select

from app.models._columns import utc_now
from app.models.scraper import PageSnapshot, ScrapeTarget
from app.scraper import catalog, store
from app.scraper.parsing import ParsedPool
from app.scraper.validate import problems_for_import


@dataclass(frozen=True)
class ImportOutcome:
    source_id: str
    result: Literal["imported", "held"]
    detail: str = ""


@dataclass
class ImportReport:
    outcomes: list[ImportOutcome] = field(default_factory=list)
    up_to_date: int = 0  # pools whose catalog rows already match their page
    still_held: int = 0  # held earlier, and nobody has cleared them

    def summary(self) -> dict[str, int]:
        imported = sum(1 for outcome in self.outcomes if outcome.result == "imported")
        return {
            "imported": imported,
            "held": len(self.outcomes) - imported,
            "still_held": self.still_held,
            "up_to_date": self.up_to_date,
        }


def import_pending(
    session: Session, *, force: Collection[str] = (), now: datetime | None = None
) -> ImportReport:
    """Import every pool whose page changed since its last import.

    `force` lists source_ids to import even though validation objects: for a person who
    looked at a held page and decided it is right.
    """
    now = now or utc_now()
    report = ImportReport()
    targets = session.exec(
        select(ScrapeTarget)
        .where(col(ScrapeTarget.is_active), col(ScrapeTarget.last_content_hash).is_not(None))
        .order_by(col(ScrapeTarget.id))
    ).all()
    for target in targets:
        snapshot = store.current_snapshot(session, target)
        if snapshot is None or snapshot.id is None:
            continue
        forced = target.source_id in force
        pool = catalog.pool_by_source_id(session, target.source_id)
        if pool is not None and pool.source_snapshot_id == snapshot.id and not forced:
            report.up_to_date += 1
        elif snapshot.import_error is not None and not forced:
            report.still_held += 1
        else:
            report.outcomes.append(_import_one(session, snapshot, target.source_id, forced, now))
    return report


def _import_one(
    session: Session, snapshot: PageSnapshot, source_id: str, forced: bool, now: datetime
) -> ImportOutcome:
    assert snapshot.id is not None
    parsed = ParsedPool.model_validate(snapshot.parsed)
    pool = catalog.pool_by_source_id(session, source_id)
    previous = catalog.page_slot_count(session, pool.id) if pool and pool.id else None
    problems = problems_for_import(parsed, previous)
    if problems and forced:
        # Force overrides the "shrank" judgement call, never missing or impossible data.
        problems = [p for p in problems if not p.startswith("timetable shrank")]
    if not problems:
        try:
            with session.begin_nested():  # a savepoint: all of this pool, or none of it
                catalog.write_pool(session, parsed, snapshot.id, now)
        except SQLAlchemyError as error:
            problems = [f"database refused the import: {type(error).__name__}"]
    if problems:
        snapshot.import_error = "; ".join(problems)
        session.add(snapshot)
        session.flush()
        return ImportOutcome(source_id, "held", snapshot.import_error)
    snapshot.imported_at = now
    snapshot.import_error = None
    session.add(snapshot)
    session.flush()
    return ImportOutcome(source_id, "imported", f"{parsed.slot_count} slots")
