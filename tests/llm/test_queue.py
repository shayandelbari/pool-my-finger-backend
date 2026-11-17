from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from app.llm import queue
from app.models.llm import JobStatus, LlmJob

NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)


def add(session: Session, **options) -> LlmJob:
    options.setdefault("not_before", NOW - timedelta(minutes=1))
    return queue.enqueue(
        session, kind="k", budget=options.pop("budget", "scraper"), input={}, **options
    )


def test_enqueued_job_is_queued_with_its_input(session: Session):
    job = queue.enqueue(session, kind="extract", budget="scraper", input={"text": "hello"})

    assert job.id is not None
    assert (job.status, job.attempts, job.input) == (JobStatus.QUEUED, 0, {"text": "hello"})


def test_claim_marks_the_job_running_with_a_lease(session: Session):
    job = add(session)

    claimed = queue.claim(session, NOW)

    assert claimed is job
    assert (job.status, job.attempts, job.started_at) == (JobStatus.RUNNING, 1, NOW)
    assert job.locked_until == NOW + queue.LEASE
    assert queue.claim(session, NOW) is None  # nothing else to take


def test_claim_order_is_priority_then_age(session: Session):
    old, urgent, new = add(session), add(session, priority=10), add(session)

    order = [queue.claim(session, NOW) for _ in range(3)]

    assert order == [urgent, old, new]


def test_jobs_are_not_claimed_before_their_time_or_for_paused_budgets(session: Session):
    add(session, not_before=NOW + timedelta(hours=1))
    plans = add(session, budget="plans")

    assert queue.claim(session, NOW, skip_budgets=["plans"]) is None
    assert queue.claim(session, NOW) is plans


def test_a_specific_job_can_be_claimed(session: Session):
    add(session)
    wanted = add(session)

    assert queue.claim(session, NOW, job_id=wanted.id) is wanted


def test_abandoned_job_is_claimed_again_after_its_lease(session: Session):
    job = add(session)
    queue.claim(session, NOW)

    assert queue.claim(session, NOW + timedelta(minutes=4)) is None  # still leased
    again = queue.claim(session, NOW + timedelta(minutes=6))

    assert again is job and job.attempts == 2


def test_job_abandoned_on_its_last_attempt_is_buried(session: Session):
    job = add(session, max_attempts=1)
    queue.claim(session, NOW)

    assert queue.claim(session, NOW + timedelta(minutes=6)) is None
    assert job.status is JobStatus.DEAD
    assert job.last_error == "worker stopped during the last attempt"


def test_complete_stores_the_result(session: Session):
    job = add(session)
    queue.claim(session, NOW)

    queue.complete(
        session, job, result={"ok": True}, model="m", input_tokens=10, output_tokens=5, now=NOW
    )

    assert (job.status, job.result, job.model) == (JobStatus.SUCCEEDED, {"ok": True}, "m")
    assert (job.locked_until, job.finished_at, job.last_error) == (None, NOW, None)


def test_failed_attempt_is_retried_later_until_attempts_run_out(session: Session):
    job = add(session, max_attempts=2)
    queue.claim(session, NOW)

    status = queue.retry_or_bury(session, job, "timeout", NOW, delay=timedelta(minutes=2))
    assert status is JobStatus.QUEUED
    assert (job.not_before, job.last_error) == (NOW + timedelta(minutes=2), "timeout")

    queue.claim(session, NOW + timedelta(minutes=3))
    assert (
        queue.retry_or_bury(session, job, "timeout again", NOW, delay=timedelta()) is JobStatus.DEAD
    )
    assert job.finished_at == NOW


def test_released_job_keeps_its_attempts(session: Session):
    job = add(session)
    queue.claim(session, NOW)

    queue.release(session, job, not_before=NOW + timedelta(hours=9), reason="no quota left")

    assert (job.status, job.attempts) == (JobStatus.QUEUED, 0)
    assert (job.not_before, job.last_error) == (NOW + timedelta(hours=9), "no quota left")
