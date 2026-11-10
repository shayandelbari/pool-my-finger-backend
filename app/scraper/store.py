"""Every database read and write the scraper does. Nothing here commits: callers decide."""

from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, col, select

from app.models._columns import utc_now
from app.models.scraper import ScrapeTarget
from app.scraper.discovery import SyncPlan, TargetState


def target_states(session: Session) -> list[TargetState]:
    targets = session.exec(select(ScrapeTarget)).all()
    return [
        TargetState(
            source_id=t.source_id, url=t.url, listing_title=t.listing_title, is_active=t.is_active
        )
        for t in targets
    ]


def apply_sync(session: Session, plan: SyncPlan) -> None:
    """Write a discovery plan. Flushes so errors surface here, but doesn't commit."""
    changed_ids = [s.source_id for s in plan.to_update + plan.to_reactivate] + plan.to_deactivate
    targets = {
        t.source_id: t
        for t in session.exec(
            select(ScrapeTarget).where(col(ScrapeTarget.source_id).in_(changed_ids))
        ).all()
    }
    for seed in plan.to_add:
        session.add(ScrapeTarget(source_id=seed.source_id, url=seed.url, listing_title=seed.name))
    for seed in plan.to_update + plan.to_reactivate:
        target = targets[seed.source_id]
        target.url = seed.url
        target.listing_title = seed.name
        target.is_active = True
        session.add(target)
    for source_id in plan.to_deactivate:
        targets[source_id].is_active = False
        session.add(targets[source_id])
    session.flush()


@dataclass(frozen=True)
class TargetFacts:
    active_ids: frozenset[str]
    inactive_count: int
    due_now: int
    last_checked_at: datetime | None


def target_facts(session: Session, now: datetime | None = None) -> TargetFacts:
    """The facts the health check needs. A few hundred rows at most, so one query is fine."""
    now = now or utc_now()
    targets = session.exec(select(ScrapeTarget)).all()
    active = [t for t in targets if t.is_active]
    checked = [t.last_checked_at for t in targets if t.last_checked_at is not None]
    return TargetFacts(
        active_ids=frozenset(t.source_id for t in active),
        inactive_count=len(targets) - len(active),
        due_now=sum(1 for t in active if t.next_check_at <= now),
        last_checked_at=max(checked, default=None),
    )
