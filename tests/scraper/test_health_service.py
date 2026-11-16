import pytest
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from app.scraper import store
from app.scraper.seeds import SeedFile, SeedPool
from app.scraper.service import run_discover, scraper_health

SEEDS = SeedFile(
    source="test",
    note="test",
    pools=[SeedPool(source_id="a", url="https://montreal.ca/en/places/a", name="A")],
)


def test_health_is_ok_after_discovery(session: Session):
    run_discover(session, SEEDS)

    report = scraper_health(session, SEEDS)

    assert report.status == "ok"
    assert (report.seeds, report.active_targets, report.due_now) == (1, 1, 1)


def test_health_reports_a_database_failure_instead_of_raising(
    session: Session, monkeypatch: pytest.MonkeyPatch
):
    def broken(_session: Session) -> None:
        raise OperationalError("select", {}, Exception("connection refused"))

    monkeypatch.setattr(store, "target_facts", broken)

    report = scraper_health(session, SEEDS)

    assert report.status == "degraded"
    assert report.problems == ["database can't be read: OperationalError"]
