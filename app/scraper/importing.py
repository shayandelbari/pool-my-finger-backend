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
from app.models.llm import JobStatus, LlmJob
from app.models.scraper import PageSnapshot, ScrapeTarget
from app.scraper import catalog, notes, store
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
    notes_applied: int = 0  # pools whose free-text reading was applied
    notes_dropped: list[str] = field(default_factory=list)  # claims the page didn't back up
    # Pools whose schedule or notes changed in this run, so planned swims there can be told.
    changed_pool_ids: set[int] = field(default_factory=set)

    def summary(self) -> dict[str, int]:
        imported = sum(1 for outcome in self.outcomes if outcome.result == "imported")
        return {
            "imported": imported,
            "held": len(self.outcomes) - imported,
            "still_held": self.still_held,
            "up_to_date": self.up_to_date,
            "notes_applied": self.notes_applied,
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
            outcome = _import_one(session, snapshot, target.source_id, forced, now)
            report.outcomes.append(outcome)
            imported = catalog.pool_by_source_id(session, target.source_id)
            if outcome.result == "imported" and imported is not None and imported.id is not None:
                report.changed_pool_ids.add(imported.id)
    import_notes(session, report, now=now)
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
    # Replacing the schedule removed any lane slots a model had added: apply them again.
    snapshot.notes_imported_at = None
    session.add(snapshot)
    session.flush()
    return ImportOutcome(source_id, "imported", f"{parsed.slot_count} slots")


def import_notes(session: Session, report: ImportReport, *, now: datetime | None = None) -> None:
    """Apply finished `extract_pool_notes` jobs to pools whose page version is imported.

    Runs after the structured import. A job that isn't finished yet is simply picked up
    by a later run.
    """
    now = now or utc_now()
    ready = session.exec(
        select(ScrapeTarget, PageSnapshot, LlmJob)
        .join(
            PageSnapshot,
            (col(PageSnapshot.target_id) == col(ScrapeTarget.id))
            & (col(PageSnapshot.content_hash) == col(ScrapeTarget.last_content_hash)),
        )
        .join(LlmJob, col(LlmJob.id) == col(PageSnapshot.llm_job_id))
        .where(
            col(ScrapeTarget.is_active),
            col(PageSnapshot.notes_imported_at).is_(None),
            col(LlmJob.status) == JobStatus.SUCCEEDED,
        )
        .order_by(col(ScrapeTarget.id))
    ).all()
    for target, snapshot, job in ready:
        pool = catalog.pool_by_source_id(session, target.source_id)
        if pool is None or pool.source_snapshot_id != snapshot.id or job.id is None:
            continue  # the structured import comes first (it may be held)
        extracted = notes.PoolNotes.model_validate(job.result)
        cleaned, dropped = notes.check_meaning(extracted, snapshot.content)
        with session.begin_nested():
            catalog.write_notes(
                session, pool, cleaned, dropped, job.id, notes.today_in_montreal(now), now
            )
            snapshot.notes_imported_at = now
            session.add(snapshot)
        report.notes_applied += 1
        report.changed_pool_ids.add(pool.id)
        report.notes_dropped += [f"{target.source_id}: {problem}" for problem in dropped]
