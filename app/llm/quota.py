"""Daily request quotas per budget and model. Nothing here commits.

Gemini counts requests per day per Google project, and the day rolls over at midnight
Pacific time. Each budget ("scraper", "plans") is its own Google project, so each has
its own counters.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models.llm import LlmQuotaUsage

PACIFIC = ZoneInfo("America/Los_Angeles")


def quota_day(now: datetime) -> date:
    return now.astimezone(PACIFIC).date()


def next_reset(now: datetime) -> datetime:
    """The next midnight Pacific, when the daily counters start again."""
    tomorrow = quota_day(now) + timedelta(days=1)
    return datetime.combine(tomorrow, time(0), tzinfo=PACIFIC).astimezone(now.tzinfo)


def reserve(session: Session, budget: str, model: str, limit: int, now: datetime) -> bool:
    """Count one request against today's quota. False if the quota is used up or blocked.

    The check and the increment are one UPDATE, so two workers can never both take the
    last request. Commit before calling the model, so the count survives a crash.
    """
    usage = _row(session, budget, model, now)
    blocked = col(LlmQuotaUsage.blocked_until)
    taken = session.exec(  # type: ignore[call-overload]
        update(LlmQuotaUsage)
        .where(
            col(LlmQuotaUsage.budget) == budget,
            col(LlmQuotaUsage.model) == model,
            col(LlmQuotaUsage.day) == usage.day,
            col(LlmQuotaUsage.requests) < limit,
            or_(blocked.is_(None), blocked <= now),
        )
        .values(requests=col(LlmQuotaUsage.requests) + 1, updated_at=now)
    )
    session.refresh(usage)
    return taken.rowcount == 1


def record_tokens(
    session: Session,
    budget: str,
    model: str,
    now: datetime,
    *,
    input_tokens: int,
    output_tokens: int,
) -> None:
    usage = _row(session, budget, model, now)
    usage.input_tokens += input_tokens
    usage.output_tokens += output_tokens
    session.add(usage)
    session.flush()


def block(session: Session, budget: str, model: str, until: datetime, now: datetime) -> None:
    """The API said "rate limited": don't offer this model to this budget until then."""
    usage = _row(session, budget, model, now)
    usage.blocked_until = until
    session.add(usage)
    session.flush()


def available_again(
    session: Session, budget: str, models: list[str], limits: dict[str, int], now: datetime
) -> datetime:
    """When the first of these models can take a request again."""
    reset = next_reset(now)
    times = []
    for model in models:
        usage = _row(session, budget, model, now)
        if usage.requests >= limits.get(model, 0):
            times.append(reset)
        else:
            times.append(min(usage.blocked_until or now, reset))
    return min(times, default=reset)


def usage_today(session: Session, now: datetime) -> list[LlmQuotaUsage]:
    return list(
        session.exec(
            select(LlmQuotaUsage)
            .where(LlmQuotaUsage.day == quota_day(now))
            .order_by(col(LlmQuotaUsage.budget), col(LlmQuotaUsage.model))
        ).all()
    )


def _row(session: Session, budget: str, model: str, now: datetime) -> LlmQuotaUsage:
    """Today's counter row, created on first use."""
    key = (budget, model, quota_day(now))
    usage = session.get(LlmQuotaUsage, key)
    if usage is None:
        try:
            with session.begin_nested():
                session.add(LlmQuotaUsage(budget=budget, model=model, day=key[2]))
        except IntegrityError:
            pass  # another worker created it a moment ago
        usage = session.get(LlmQuotaUsage, key)
        assert usage is not None
    return usage
