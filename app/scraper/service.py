"""The scraper's entry points, shared by the CLI, the API and (later) an admin panel.

Each function takes a session and doesn't commit, so the caller controls the transaction:
the CLI commits, tests roll back, and an admin action could preview a change first.
"""

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from app.scraper import store
from app.scraper.discovery import SyncPlan, plan_sync
from app.scraper.seeds import SeedFile, load_seed_file
from app.scraper.status import ScraperHealth, build_health


def run_discover(session: Session, seed_file: SeedFile | None = None) -> SyncPlan:
    """Make the scrape targets match the seed list (default: seeds/pools.json)."""
    seeds = (seed_file or load_seed_file()).pools
    plan = plan_sync(store.target_states(session), seeds)
    store.apply_sync(session, plan)
    return plan


def scraper_health(session: Session, seed_file: SeedFile | None = None) -> ScraperHealth:
    seed_ids: set[str] | None
    seed_error = None
    try:
        seed_ids = {p.source_id for p in (seed_file or load_seed_file()).pools}
    except (OSError, ValidationError) as error:
        seed_ids = None
        seed_error = type(error).__name__  # class only, so health never leaks file paths
    database_error = None
    try:
        facts = store.target_facts(session)
    except SQLAlchemyError as error:
        # Only the error's class: health is public, and messages can hold connection details.
        database_error = type(error).__name__
        facts = store.TargetFacts(frozenset(), 0, 0, None)
    return build_health(
        seed_ids=seed_ids,
        seed_error=seed_error,
        active_ids=facts.active_ids,
        inactive_count=facts.inactive_count,
        due_now=facts.due_now,
        last_checked_at=facts.last_checked_at,
        database_error=database_error,
    )
