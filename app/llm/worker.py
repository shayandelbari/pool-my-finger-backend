"""Running jobs: claim one, find a model with quota, call it, check the answer, save it.

This is the one place that commits on its own. A claim and a quota reservation must be
visible to other workers before the model call starts, and holding a transaction (and
its row locks) open across a call that takes seconds would block them.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import ValidationError
from sqlmodel import Session

from app.llm import kinds, queue, quota
from app.llm.client import (
    ClientFactory,
    LlmError,
    Misconfigured,
    PermanentError,
    RateLimited,
)
from app.models._columns import utc_now
from app.models.llm import JobStatus, LlmJob

# When the API says "slow down" without saying for how long.
DEFAULT_RATE_LIMIT_WAIT = timedelta(minutes=1)
# After a setup problem (missing key, unknown model), look again this much later.
SETUP_RETRY = timedelta(minutes=30)


class Outcome(StrEnum):
    SUCCEEDED = "succeeded"
    RETRY = "retry"  # failed; queued again for a later attempt
    DEAD = "dead"  # failed for good
    WAITING = "waiting"  # put back untouched: no quota or no key for its budget right now


@dataclass(frozen=True)
class WorkerConfig:
    client_for: ClientFactory  # budget -> client, or None when the budget has no API key
    models: tuple[str, ...]  # default model chain, cheapest first
    daily_limits: dict[str, int]  # model -> requests per day, per budget


@dataclass
class BatchReport:
    counts: dict[str, int] = field(default_factory=lambda: {o.value: 0 for o in Outcome})
    paused_budgets: dict[str, str] = field(default_factory=dict)  # budget -> why
    out_of_time: bool = False


def run_batch(
    session: Session,
    config: WorkerConfig,
    *,
    time_budget: float | None = None,
    max_jobs: int | None = None,
    min_interval: float = 0.0,
    now: Callable[[], datetime] = utc_now,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> BatchReport:
    """Work through the queue until it's empty, time is up, or every budget has to wait."""
    report = BatchReport()
    started = clock()
    done = 0
    while max_jobs is None or done < max_jobs:
        if time_budget is not None and clock() - started >= time_budget:
            report.out_of_time = True
            break
        job = queue.claim(session, now(), skip_budgets=list(report.paused_budgets))
        session.commit()
        if job is None:
            break
        if done and min_interval:
            sleep(min_interval)  # stay under the per-minute limit
        outcome = run_job(session, job, config, now=now)
        report.counts[outcome.value] += 1
        if outcome is Outcome.WAITING:
            # Don't cycle through every job of a budget that can't run any of them.
            report.paused_budgets[job.budget] = job.last_error or "waiting"
        done += 1
    return report


def run_one(session: Session, job_id: int, config: WorkerConfig) -> Outcome | None:
    """Claim and run one specific job now (for a user who is waiting). None if not runnable."""
    job = queue.claim(session, utc_now(), job_id=job_id)
    session.commit()
    return run_job(session, job, config) if job is not None else None


def run_job(
    session: Session, job: LlmJob, config: WorkerConfig, *, now: Callable[[], datetime] = utc_now
) -> Outcome:
    """Run a job that has been claimed. Commits its outcome."""
    outcome = _run(session, job, config, now)
    session.commit()
    return outcome


def _run(
    session: Session, job: LlmJob, config: WorkerConfig, now: Callable[[], datetime]
) -> Outcome:
    try:
        kind = kinds.get(job.kind)
        prompt = kind.build_prompt(job.input or {})
    except Exception as error:  # an unknown kind, or input its prompt builder can't use
        queue.bury(session, job, f"can't build the prompt: {type(error).__name__}: {error}", now())
        return Outcome.DEAD
    client = config.client_for(job.budget)
    if client is None:
        return _wait(session, job, now() + SETUP_RETRY, f"no API key for budget {job.budget!r}")

    chain = list(kind.models or config.models)
    # Each retry starts one model further up the chain: if the cheap model's answer
    # didn't validate, the next attempt asks a stronger one.
    first = min(job.attempts - 1, len(chain) - 1)
    for model in chain[first:] + chain[:first]:
        if not quota.reserve(session, job.budget, model, config.daily_limits.get(model, 0), now()):
            continue
        session.commit()  # the reservation counts even if we crash during the call
        try:
            response = client.generate(model=model, prompt=prompt)
        except RateLimited as error:
            wait = timedelta(seconds=error.retry_after) if error.retry_after else None
            until = (
                quota.next_reset(now())
                if error.daily
                else now() + (wait or DEFAULT_RATE_LIMIT_WAIT)
            )
            quota.block(session, job.budget, model, until, now())
            continue  # try the next model
        except Misconfigured as error:
            return _wait(session, job, now() + SETUP_RETRY, f"setup problem with {model}: {error}")
        except PermanentError as error:
            queue.bury(session, job, f"{model}: {error}", now())
            return Outcome.DEAD
        except LlmError as error:  # temporary
            return _retry(session, job, f"{model}: {error}", now(), wait_minutes=2**job.attempts)
        quota.record_tokens(
            session, job.budget, model, now(),
            input_tokens=response.input_tokens, output_tokens=response.output_tokens,
        )  # fmt: skip
        try:
            answer = kind.response_model.model_validate_json(response.text)
        except ValidationError as error:
            reason = f"{model} answered in the wrong shape: {error.error_count()} errors, first: "
            return _retry(
                session, job, reason + str(error.errors()[0]["msg"]), now(), wait_minutes=0
            )
        queue.complete(
            session, job, result=answer.model_dump(mode="json"), model=model,
            input_tokens=response.input_tokens, output_tokens=response.output_tokens, now=now(),
        )  # fmt: skip
        return Outcome.SUCCEEDED
    available = quota.available_again(session, job.budget, chain, config.daily_limits, now())
    return _wait(session, job, available, f"no quota left for budget {job.budget!r}")


def _wait(session: Session, job: LlmJob, until: datetime, reason: str) -> Outcome:
    queue.release(session, job, not_before=until, reason=reason)
    return Outcome.WAITING


def _retry(
    session: Session, job: LlmJob, error: str, now: datetime, *, wait_minutes: int
) -> Outcome:
    status = queue.retry_or_bury(session, job, error, now, delay=timedelta(minutes=wait_minutes))
    return Outcome.DEAD if status is JobStatus.DEAD else Outcome.RETRY
