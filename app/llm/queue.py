"""The job queue's database operations. Nothing here commits: the worker decides when.

Statuses: queued -> running -> succeeded, or back to queued (retry), or dead.
"""

from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from app.models._columns import utc_now
from app.models.llm import JobStatus, LlmJob

# How long a claimed job is reserved for its worker. A model call takes seconds; if the
# lease runs out, the worker is assumed dead and the job can be claimed again.
LEASE = timedelta(minutes=5)


def enqueue(
    session: Session,
    *,
    kind: str,
    budget: str,
    input: dict[str, Any],
    priority: int = 0,
    not_before: datetime | None = None,
    max_attempts: int = 3,
) -> LlmJob:
    job = LlmJob(
        kind=kind,
        budget=budget,
        input=input,
        priority=priority,
        max_attempts=max_attempts,
        not_before=not_before or utc_now(),
    )
    session.add(job)
    session.flush()
    return job


def claim(
    session: Session,
    now: datetime,
    *,
    skip_budgets: Collection[str] = (),
    job_id: int | None = None,
    lease: timedelta = LEASE,
) -> LlmJob | None:
    """Take the next runnable job (or the given one) and mark it running.

    FOR UPDATE SKIP LOCKED makes this safe with several workers: a row another worker is
    claiming right now is skipped, not waited for. Commit straight after claiming.
    """
    ready = and_(col(LlmJob.status) == JobStatus.QUEUED, col(LlmJob.not_before) <= now)
    abandoned = and_(col(LlmJob.status) == JobStatus.RUNNING, col(LlmJob.locked_until) < now)
    query = select(LlmJob).where(or_(ready, abandoned))
    if skip_budgets:
        query = query.where(col(LlmJob.budget).not_in(skip_budgets))
    if job_id is not None:
        query = query.where(LlmJob.id == job_id)
    query = (
        query.order_by(col(LlmJob.priority).desc(), col(LlmJob.id))
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    while (job := session.exec(query).first()) is not None:
        if job.attempts >= job.max_attempts:
            # Its worker died during the last allowed attempt.
            _finish(session, job, JobStatus.DEAD, now, "worker stopped during the last attempt")
            continue
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.locked_until = now + lease
        job.started_at = now
        session.add(job)
        session.flush()
        return job
    return None


def complete(
    session: Session,
    job: LlmJob,
    *,
    result: dict[str, Any],
    model: str,
    input_tokens: int,
    output_tokens: int,
    now: datetime,
) -> None:
    job.result = result
    job.model = model
    job.input_tokens = input_tokens
    job.output_tokens = output_tokens
    _finish(session, job, JobStatus.SUCCEEDED, now, error=None)


def retry_or_bury(
    session: Session, job: LlmJob, error: str, now: datetime, *, delay: timedelta
) -> JobStatus:
    """A failed attempt: queue the job again after `delay`, or bury it if none are left."""
    if job.attempts >= job.max_attempts:
        _finish(session, job, JobStatus.DEAD, now, error)
    else:
        job.status = JobStatus.QUEUED
        job.not_before = now + delay
        job.locked_until = None
        job.last_error = error
        session.add(job)
        session.flush()
    return job.status


def bury(session: Session, job: LlmJob, error: str, now: datetime) -> None:
    """Give up on a job that can never work, whatever attempts it has left."""
    _finish(session, job, JobStatus.DEAD, now, error)


def release(session: Session, job: LlmJob, *, not_before: datetime, reason: str) -> None:
    """Put a claimed job back untouched: the wait is ours (quota, setup), not its fault."""
    job.status = JobStatus.QUEUED
    job.attempts = max(job.attempts - 1, 0)
    job.not_before = not_before
    job.locked_until = None
    job.last_error = reason
    session.add(job)
    session.flush()


def _finish(
    session: Session, job: LlmJob, status: JobStatus, now: datetime, error: str | None
) -> None:
    job.status = status
    job.locked_until = None
    job.finished_at = now
    job.last_error = error
    session.add(job)
    session.flush()
