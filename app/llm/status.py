"""Health rules for the LLM worker. Pure code: the facts come from service.llm_health()."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class QuotaLine(BaseModel):
    budget: str
    model: str
    requests: int
    limit: int
    blocked_until: datetime | None


@dataclass(frozen=True)
class QueueFacts:
    queued: int = 0
    running: int = 0
    dead: int = 0
    succeeded: int = 0
    oldest_queued_at: datetime | None = None
    queued_budgets: frozenset[str] = frozenset()  # budgets that have jobs waiting
    queued_kinds: frozenset[str] = frozenset()
    quota: list[QuotaLine] = field(default_factory=list)  # today's usage


class LlmHealth(BaseModel):
    status: Literal["ok", "degraded"]
    queued: int
    running: int
    dead: int
    succeeded: int
    oldest_queued_at: datetime | None
    quota_today: list[QuotaLine]
    problems: list[str]


def build_health(
    facts: QueueFacts | None,
    *,
    budgets_with_key: frozenset[str] = frozenset(),
    known_kinds: frozenset[str] = frozenset(),
    database_error: str | None = None,
) -> LlmHealth:
    problems: list[str] = []
    if facts is None:
        problems.append(f"database can't be read: {database_error}")
        facts = QueueFacts()
    if facts.dead:
        problems.append(f"{facts.dead} jobs failed for good: see llm_job.last_error")
    for budget in sorted(facts.queued_budgets - budgets_with_key):
        problems.append(f"jobs are waiting for budget {budget!r}, which has no API key")
    for kind in sorted(facts.queued_kinds - known_kinds):
        problems.append(
            f"jobs of unknown kind {kind!r} are waiting: is it imported in app/kinds.py?"
        )
    return LlmHealth(
        status="degraded" if problems else "ok",
        queued=facts.queued,
        running=facts.running,
        dead=facts.dead,
        succeeded=facts.succeeded,
        oldest_queued_at=facts.oldest_queued_at,
        quota_today=facts.quota,
        problems=problems,
    )
