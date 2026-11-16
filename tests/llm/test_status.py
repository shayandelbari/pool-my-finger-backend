from datetime import UTC, datetime

from sqlmodel import Session

from app.core.config import Settings
from app.llm import kinds, queue, quota
from app.llm.kinds import JobKind
from app.llm.service import llm_health, queue_facts, worker_config
from app.llm.status import LlmHealth, QueueFacts, build_health
from app.models.llm import JobStatus

NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
kinds.register(JobKind("test_status_kind", lambda data: "p", LlmHealth))


def test_empty_queue_is_healthy():
    report = build_health(QueueFacts())

    assert report.status == "ok" and report.problems == []


def test_dead_jobs_missing_keys_and_unknown_kinds_are_problems():
    facts = QueueFacts(
        queued=3,
        dead=2,
        queued_budgets=frozenset({"scraper", "plans"}),
        queued_kinds=frozenset({"known", "mystery"}),
    )

    report = build_health(
        facts, budgets_with_key=frozenset({"scraper"}), known_kinds=frozenset({"known"})
    )

    assert report.status == "degraded"
    assert report.problems == [
        "2 jobs failed for good: see llm_job.last_error",
        "jobs are waiting for budget 'plans', which has no API key",
        "jobs of unknown kind 'mystery' are waiting: is it imported in app/kinds.py?",
    ]


def test_database_failure_is_reported():
    report = build_health(None, database_error="OperationalError")

    assert report.problems == ["database can't be read: OperationalError"]


def test_facts_are_counted_from_the_tables(session: Session):
    waiting = queue.enqueue(session, kind="test_status_kind", budget="scraper", input={})
    dead = queue.enqueue(session, kind="test_status_kind", budget="scraper", input={})
    dead.status = JobStatus.DEAD
    quota.reserve(session, "scraper", "lite", 5, NOW)
    session.flush()

    facts = queue_facts(session, NOW, {"lite": 5})

    assert (facts.queued, facts.running, facts.dead, facts.succeeded) == (1, 0, 1, 0)
    assert facts.oldest_queued_at == waiting.created_at
    assert facts.queued_budgets == {"scraper"} and facts.queued_kinds == {"test_status_kind"}
    (line,) = facts.quota
    assert (line.budget, line.model, line.requests, line.limit) == ("scraper", "lite", 1, 5)


def test_health_knows_which_budgets_have_a_key(session: Session):
    queue.enqueue(session, kind="test_status_kind", budget="scraper", input={})
    with_key = Settings(_env_file=None, gemini_api_key_scraper="k")
    without_key = Settings(_env_file=None)

    assert llm_health(session, with_key).status == "ok"
    assert llm_health(session, without_key).problems == [
        "jobs are waiting for budget 'scraper', which has no API key"
    ]


def test_worker_config_comes_from_settings():
    settings = Settings(
        _env_file=None,
        gemini_api_key_scraper="k",
        llm_models=["a", "b"],
        llm_daily_requests={"a": 7},
    )

    config = worker_config(settings)

    assert (config.models, config.daily_limits) == (("a", "b"), {"a": 7})
    assert config.client_for("scraper") is config.client_for("scraper")  # one client per budget
    assert config.client_for("plans") is None  # no key
    assert config.client_for("unknown-budget") is None
