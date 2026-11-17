from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.db import get_session
from app.llm.status import LlmHealth, QueueFacts
from app.llm.status import build_health as build_llm_health
from app.main import app
from app.routers import health as health_router
from app.scraper.status import ScraperHealth, TargetFacts, build_health
from tests.test_db import requires_db

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.fixture
def fake_scraper(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[ScraperHealth]]:
    """Serve /health/scraper from a canned report, without a database."""
    reports: list[ScraperHealth] = []
    app.dependency_overrides[get_session] = lambda: None
    monkeypatch.setattr(health_router, "scraper_health", lambda session: reports[0])
    yield reports
    app.dependency_overrides.clear()


def report(active_ids: set[str]) -> ScraperHealth:
    return build_health(seed_ids={"a", "b"}, facts=TargetFacts(active_ids=frozenset(active_ids)))


def test_scraper_health_is_200_when_in_sync(fake_scraper: list[ScraperHealth]):
    fake_scraper.append(report({"a", "b"}))

    response = client.get("/health/scraper")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["in_sync"] is True


def test_scraper_health_is_503_with_problems_when_degraded(fake_scraper: list[ScraperHealth]):
    fake_scraper.append(report({"a"}))

    response = client.get("/health/scraper")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["problems"]


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[LlmHealth]]:
    """Serve /health/llm from a canned report, without a database."""
    reports: list[LlmHealth] = []
    app.dependency_overrides[get_session] = lambda: None
    monkeypatch.setattr(health_router, "llm_health", lambda session: reports[0])
    yield reports
    app.dependency_overrides.clear()


def test_llm_health_is_200_when_nothing_is_wrong(fake_llm: list[LlmHealth]):
    fake_llm.append(build_llm_health(QueueFacts(queued=4, succeeded=10)))

    response = client.get("/health/llm")

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["queued"]) == ("ok", 4)


def test_llm_health_is_503_when_jobs_are_dead(fake_llm: list[LlmHealth]):
    fake_llm.append(build_llm_health(QueueFacts(dead=1)))

    response = client.get("/health/llm")

    assert response.status_code == 503
    assert response.json()["problems"] == ["1 jobs failed for good: see llm_job.last_error"]


@requires_db
def test_scraper_health_against_the_database():
    response = client.get("/health/scraper")

    assert response.status_code in (200, 503)
    assert ScraperHealth.model_validate(response.json())
