"""Discovery and health against the real database, inside a rolled-back transaction."""

from sqlmodel import Session, select

from app.models.scraper import ScrapeTarget
from app.scraper.seeds import SeedFile, SeedPool, load_seed_file
from app.scraper.service import run_discover, scraper_health
from tests.test_db import requires_db

pytestmark = requires_db

# Slugs that can't collide with real pools.
SLUGS = ["zz-test-pool-a", "zz-test-pool-b"]


def seed_file(slugs: list[str]) -> SeedFile:
    pools = [
        SeedPool(source_id=s, url=f"https://montreal.ca/en/places/{s}", name=s.upper())
        for s in slugs
    ]
    return SeedFile(source="test", note="test", pools=pools)


def target(session: Session, slug: str) -> ScrapeTarget | None:
    return session.exec(select(ScrapeTarget).where(ScrapeTarget.source_id == slug)).first()


def test_discover_adds_seeded_pools(db_session: Session):
    run_discover(db_session, seed_file(SLUGS))

    added = target(db_session, SLUGS[0])
    assert added is not None
    assert added.is_active is True
    assert added.listing_title == SLUGS[0].upper()


def test_discover_twice_changes_nothing(db_session: Session):
    run_discover(db_session, seed_file(SLUGS))

    assert not run_discover(db_session, seed_file(SLUGS)).has_changes


def test_pool_removed_from_seeds_is_deactivated_and_kept(db_session: Session):
    run_discover(db_session, seed_file(SLUGS))

    plan = run_discover(db_session, seed_file(SLUGS[:1]))

    assert SLUGS[1] in plan.to_deactivate
    kept = target(db_session, SLUGS[1])
    assert kept is not None and kept.is_active is False


def test_health_is_ok_after_discovering_the_real_seed_list(db_session: Session):
    run_discover(db_session)

    report = scraper_health(db_session)

    assert report.status == "ok", report.problems
    assert report.seeds == len(load_seed_file().pools) == report.active_targets
