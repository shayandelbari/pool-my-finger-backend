"""The scraper's entry points, shared by the CLI, the API and (later) an admin panel.

Each function takes a session and doesn't commit, so the caller controls the transaction:
the CLI commits, tests roll back, and an admin action could preview a change first.
"""

from collections.abc import Callable, Collection

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from app.scraper import checking, importing, store
from app.scraper.checking import CheckOutcome, CheckReport, PageFetcher
from app.scraper.discovery import SyncPlan, plan_sync
from app.scraper.importing import ImportReport
from app.scraper.seeds import SeedFile, load_seed_file
from app.scraper.status import ScraperHealth, TargetFacts, build_health


def run_discover(session: Session, seed_file: SeedFile | None = None) -> SyncPlan:
    """Make the scrape targets match the seed list (default: seeds/pools.json)."""
    seeds = (seed_file or load_seed_file()).pools
    plan = plan_sync(store.target_states(session), seeds)
    store.apply_sync(session, plan)
    return plan


def run_check(
    session: Session,
    client: PageFetcher,
    *,
    limit: int | None = None,
    time_budget: float | None = None,
    after_each: Callable[[CheckOutcome], None] | None = None,
) -> CheckReport:
    """Fetch and parse every due page, recording the version seen (see checking.py)."""
    return checking.check_due(
        session, client, limit=limit, time_budget=time_budget, after_each=after_each
    )


def run_import(session: Session, *, force: Collection[str] = ()) -> ImportReport:
    """Copy every changed page version into the catalog (see importing.py).

    `force` names pools to import even though their timetable shrank a lot.
    """
    report = importing.import_pending(session, force=force)
    # A City change can shorten a swim that spans sessions. The notice is the API's.
    from app.models._columns import utc_now
    from app.plans.service import note_shortened_after_import

    note_shortened_after_import(session, utc_now())
    return report


def scraper_health(session: Session, seed_file: SeedFile | None = None) -> ScraperHealth:
    seed_ids: set[str] | None
    facts: TargetFacts | None
    seed_error = database_error = None
    try:
        seed_ids = {p.source_id for p in (seed_file or load_seed_file()).pools}
    except (OSError, ValidationError) as error:
        seed_ids = None
        seed_error = type(error).__name__  # class only, so health never leaks file paths
    try:
        facts = store.target_facts(session)
    except SQLAlchemyError as error:
        facts = None
        # Class only: health is public, and messages can hold connection details.
        database_error = type(error).__name__
    return build_health(
        seed_ids=seed_ids, seed_error=seed_error, facts=facts, database_error=database_error
    )
