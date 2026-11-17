from datetime import UTC, datetime, timedelta

import pytest
from pydantic import BaseModel
from sqlmodel import Session, select

from app.llm import kinds, queue, quota
from app.llm.client import (
    FakeClient,
    LlmResponse,
    Misconfigured,
    PermanentError,
    RateLimited,
    TemporaryError,
)
from app.llm.kinds import JobKind
from app.llm.worker import Outcome, WorkerConfig, run_batch, run_one
from app.models.llm import JobStatus, LlmJob

NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
GOOD = '{"city": "Montreal", "pools": 103}'


class Answer(BaseModel):
    city: str
    pools: int


def build_prompt(data: dict) -> str:
    return f"How many pools in {data['city']}?"


kinds.register(JobKind("test_count_pools", build_prompt, Answer))


def config(client: FakeClient | None, **limits: int) -> WorkerConfig:
    return WorkerConfig(
        client_for=lambda budget: client if budget == "scraper" else None,
        models=("lite", "flash"),
        daily_limits=limits or {"lite": 100, "flash": 100},
    )


def add(session: Session, budget: str = "scraper", **options) -> LlmJob:
    job = queue.enqueue(
        session, kind=options.pop("kind", "test_count_pools"), budget=budget,
        input=options.pop("input", {"city": "Montreal"}),
        not_before=NOW - timedelta(minutes=1), **options,
    )  # fmt: skip
    session.commit()
    return job


def work(session: Session, client: FakeClient | None, when: datetime = NOW, **limits: int):
    return run_batch(session, config(client, **limits), now=lambda: when)


def test_job_runs_and_its_validated_answer_is_stored(session: Session):
    job = add(session)
    client = FakeClient(LlmResponse(GOOD, input_tokens=40, output_tokens=12))

    report = work(session, client)

    assert report.counts["succeeded"] == 1
    assert client.calls == [("lite", "How many pools in Montreal?")]  # cheapest model first
    assert job.status is JobStatus.SUCCEEDED
    assert job.result == {"city": "Montreal", "pools": 103}
    assert (job.model, job.input_tokens, job.output_tokens) == ("lite", 40, 12)
    (usage,) = quota.usage_today(session, NOW)
    assert (usage.requests, usage.input_tokens, usage.output_tokens) == (1, 40, 12)


def test_queue_is_worked_until_empty(session: Session):
    for _ in range(3):
        add(session)

    report = work(session, FakeClient(GOOD, GOOD, GOOD))

    assert report.counts["succeeded"] == 3
    assert report.paused_budgets == {}


def test_wrong_shape_is_retried_on_the_stronger_model(session: Session):
    job = add(session)
    client = FakeClient('{"city": "Montreal"}', GOOD)

    report = work(session, client)

    assert report.counts == {"succeeded": 1, "retry": 1, "dead": 0, "waiting": 0}
    assert [model for model, _ in client.calls] == ["lite", "flash"]
    assert (job.status, job.attempts, job.model) == (JobStatus.SUCCEEDED, 2, "flash")


def test_answer_that_is_never_valid_ends_dead_with_the_reason(session: Session):
    job = add(session, max_attempts=2)

    report = work(session, FakeClient("not json", "still not json"))

    assert report.counts["dead"] == 1
    assert job.status is JobStatus.DEAD
    assert "answered in the wrong shape" in job.last_error
    assert job.result is None


def test_temporary_error_is_retried_later(session: Session):
    job = add(session)

    report = work(session, FakeClient(TemporaryError("HTTP 503")))

    assert report.counts["retry"] == 1
    assert (job.status, job.attempts) == (JobStatus.QUEUED, 1)
    assert job.not_before == NOW + timedelta(minutes=2)
    assert job.last_error == "lite: HTTP 503"


def test_permanent_error_buries_the_job_at_once(session: Session):
    job = add(session)

    work(session, FakeClient(PermanentError("HTTP 400: prompt too long")))

    assert (job.status, job.attempts) == (JobStatus.DEAD, 1)


def test_rate_limited_model_is_blocked_and_the_next_one_is_tried(session: Session):
    job = add(session)
    client = FakeClient(RateLimited("HTTP 429", retry_after=30), GOOD)

    work(session, client)

    assert [model for model, _ in client.calls] == ["lite", "flash"]
    assert job.status is JobStatus.SUCCEEDED
    lite = next(u for u in quota.usage_today(session, NOW) if u.model == "lite")
    assert lite.blocked_until == NOW + timedelta(seconds=30)


def test_daily_limit_from_the_api_blocks_until_the_reset(session: Session):
    add(session)
    client = FakeClient(RateLimited("HTTP 429", daily=True), RateLimited("HTTP 429", daily=True))

    report = work(session, client)

    assert report.counts["waiting"] == 1
    assert {u.blocked_until for u in quota.usage_today(session, NOW)} == {quota.next_reset(NOW)}


def test_out_of_quota_jobs_wait_for_the_reset_without_losing_an_attempt(session: Session):
    first, second = add(session), add(session)
    client = FakeClient(GOOD)

    report = work(session, client, lite=1, flash=0)

    assert report.counts == {"succeeded": 1, "retry": 0, "dead": 0, "waiting": 1}
    assert report.paused_budgets == {"scraper": "no quota left for budget 'scraper'"}
    assert first.status is JobStatus.SUCCEEDED
    assert (second.status, second.attempts) == (JobStatus.QUEUED, 0)
    assert second.not_before == quota.next_reset(NOW)
    assert len(client.calls) == 1  # no call was made without a reservation

    tomorrow = quota.next_reset(NOW) + timedelta(minutes=1)
    assert work(session, FakeClient(GOOD), when=tomorrow, lite=1).counts["succeeded"] == 1


def test_budget_without_an_api_key_waits_and_other_budgets_still_run(session: Session):
    plans = add(session, budget="plans", priority=5)
    scraper = add(session)

    report = work(session, FakeClient(GOOD))

    assert report.paused_budgets == {"plans": "no API key for budget 'plans'"}
    assert (plans.status, plans.attempts) == (JobStatus.QUEUED, 0)
    assert scraper.status is JobStatus.SUCCEEDED


def test_setup_problem_does_not_cost_the_job_an_attempt(session: Session):
    job = add(session)

    report = work(session, FakeClient(Misconfigured("HTTP 403: API key not valid")))

    assert report.counts["waiting"] == 1
    assert (job.status, job.attempts) == (JobStatus.QUEUED, 0)
    assert job.last_error.startswith("setup problem with lite")


@pytest.mark.parametrize(
    ("options", "reason"),
    [({"kind": "never_registered"}, "UnknownKind"), ({"input": {}}, "KeyError")],
)
def test_job_whose_prompt_cannot_be_built_is_buried(session: Session, options: dict, reason: str):
    job = add(session, **options)

    report = work(session, FakeClient())

    assert report.counts["dead"] == 1
    assert reason in job.last_error


def test_max_jobs_time_budget_and_pacing(session: Session):
    for _ in range(3):
        add(session)
    sleeps: list[float] = []

    limited = run_batch(
        session, config(FakeClient(GOOD, GOOD)), max_jobs=2, min_interval=6.0,
        now=lambda: NOW, sleep=sleeps.append,
    )  # fmt: skip
    assert limited.counts["succeeded"] == 2
    assert sleeps == [6.0]  # a pause between calls, none before the first

    ticks = iter([0.0, 100.0])
    timed = run_batch(session, config(FakeClient()), time_budget=60, clock=lambda: next(ticks))
    assert timed.out_of_time
    assert session.exec(select(LlmJob).where(LlmJob.status == JobStatus.QUEUED)).one()


def test_one_job_can_be_run_right_away(session: Session):
    add(session)
    wanted = add(session)

    outcome = run_one(session, wanted.id, config(FakeClient(GOOD)))

    assert outcome is Outcome.SUCCEEDED
    assert wanted.status is JobStatus.SUCCEEDED
    assert run_one(session, wanted.id, config(FakeClient())) is None  # already done
