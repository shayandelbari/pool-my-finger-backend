"""The LLM worker's entry points, shared by the CLI, the API and (later) an admin panel."""

from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, func, select

from app import kinds as _wiring  # noqa: F401  (registers every producer's job kinds)
from app.core.config import Settings, get_settings
from app.llm import kinds, quota, worker
from app.llm.client import GeminiClient, LlmClient
from app.llm.status import LlmHealth, QueueFacts, QuotaLine, build_health
from app.llm.worker import BatchReport, Outcome, WorkerConfig
from app.models._columns import utc_now
from app.models.llm import JobStatus, LlmJob


def worker_config(settings: Settings | None = None) -> WorkerConfig:
    """How the worker runs in this deployment: real Gemini clients, limits from settings."""
    settings = settings or get_settings()
    clients: dict[str, LlmClient] = {}

    def client_for(budget: str) -> LlmClient | None:
        key = settings.llm_api_key(budget)
        if not key:
            return None
        if budget not in clients:
            clients[budget] = GeminiClient(key)
        return clients[budget]

    return WorkerConfig(
        client_for=client_for,
        models=tuple(settings.llm_models),
        daily_limits=dict(settings.llm_daily_requests),
    )


def run_batch(
    session: Session,
    *,
    time_budget: float | None = None,
    max_jobs: int | None = None,
    config: WorkerConfig | None = None,
) -> BatchReport:
    """Work through the queue (see worker.run_batch). Commits as it goes."""
    return worker.run_batch(
        session,
        config or worker_config(),
        time_budget=time_budget,
        max_jobs=max_jobs,
        min_interval=get_settings().llm_min_interval_seconds,
    )


def run_job_now(
    session: Session, job_id: int, config: WorkerConfig | None = None
) -> Outcome | None:
    """Run one job right away, for a request a user is waiting on."""
    return worker.run_one(session, job_id, config or worker_config())


def llm_health(session: Session, settings: Settings | None = None) -> LlmHealth:
    settings = settings or get_settings()
    try:
        facts = queue_facts(session, utc_now(), dict(settings.llm_daily_requests))
    except SQLAlchemyError as error:
        return build_health(None, database_error=type(error).__name__)
    return build_health(
        facts,
        budgets_with_key=frozenset(b for b in facts.queued_budgets if settings.llm_api_key(b)),
        known_kinds=frozenset(kinds.registered()),
    )


def queue_facts(session: Session, now: datetime, limits: dict[str, int]) -> QueueFacts:
    counts = dict(
        session.exec(select(LlmJob.status, func.count()).group_by(col(LlmJob.status))).all()
    )
    waiting = session.exec(
        select(LlmJob.budget, LlmJob.kind, func.min(LlmJob.created_at))
        .where(LlmJob.status == JobStatus.QUEUED)
        .group_by(col(LlmJob.budget), col(LlmJob.kind))
    ).all()
    return QueueFacts(
        queued=counts.get(JobStatus.QUEUED, 0),
        running=counts.get(JobStatus.RUNNING, 0),
        dead=counts.get(JobStatus.DEAD, 0),
        succeeded=counts.get(JobStatus.SUCCEEDED, 0),
        oldest_queued_at=min((created for _, _, created in waiting), default=None),
        queued_budgets=frozenset(budget for budget, _, _ in waiting),
        queued_kinds=frozenset(kind for _, kind, _ in waiting),
        quota=[
            QuotaLine(
                budget=usage.budget,
                model=usage.model,
                requests=usage.requests,
                limit=limits.get(usage.model, 0),
                blocked_until=usage.blocked_until,
            )
            for usage in quota.usage_today(session, now)
        ],
    )
