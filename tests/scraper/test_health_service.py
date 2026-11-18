from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from app.models.scraper import PageSnapshot
from app.scraper import store
from app.scraper.seeds import SeedFile, SeedPool
from app.scraper.service import run_discover, scraper_health
from tests.scraper.fakes import add_target

SEEDS = SeedFile(
    source="test",
    note="test",
    pools=[SeedPool(source_id="a", url="https://montreal.ca/en/places/a", name="A")],
)


def test_health_after_discovery_is_in_sync_but_nothing_is_checked_yet(session: Session):
    run_discover(session, SEEDS)

    report = scraper_health(session, SEEDS)

    assert report.in_sync is True
    assert (report.seeds, report.active_targets, report.due_now) == (1, 1, 1)
    assert report.status == "degraded"
    assert report.problems == [
        "1 pages have never been checked: run `uv run python -m app.scraper check`"
    ]


def test_health_counts_overdue_failing_and_held_pages(session: Session):
    now = datetime(2026, 11, 16, tzinfo=UTC)
    fresh, late, overdue, failing, held = (add_target(session, slug) for slug in "abcde")
    for target in (fresh, late, overdue, failing, held):
        target.last_checked_at = now - timedelta(hours=1)
        target.next_check_at = now + timedelta(hours=5)
    late.next_check_at = now - timedelta(hours=2)  # the next hourly run will catch it
    overdue.next_check_at = now - timedelta(hours=4)  # three runs missed it
    failing.consecutive_failures = 3
    held.last_content_hash = "h" * 64
    session.add(
        PageSnapshot(
            target_id=held.id, content_hash="h" * 64, data_hash="d", notes_hash="n",
            raw_html=b"", parsed={}, parser_version=1, content="", http_status=200,
            import_error="lost most of its slots",
        )
    )  # fmt: skip
    session.flush()

    facts = store.target_facts(session, now)

    assert (facts.never_checked, facts.overdue, facts.failing, facts.held_imports) == (0, 1, 1, 1)
    assert facts.due_now == 2
    assert facts.last_checked_at == now - timedelta(hours=1)


def test_health_reports_a_database_failure_instead_of_raising(
    session: Session, monkeypatch: pytest.MonkeyPatch
):
    def broken(_session: Session) -> None:
        raise OperationalError("select", {}, Exception("connection refused"))

    monkeypatch.setattr(store, "target_facts", broken)

    report = scraper_health(session, SEEDS)

    assert report.status == "degraded"
    assert report.problems == ["database can't be read: OperationalError"]
