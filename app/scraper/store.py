"""Every database read and write the scraper does. Nothing here commits: callers decide."""

from datetime import datetime

from sqlmodel import Session, col, func, select

from app.models._columns import utc_now
from app.models.scraper import PageSnapshot, ScrapeTarget
from app.scraper.discovery import SyncPlan, TargetState
from app.scraper.status import FAILING_AFTER, STALE_AFTER, TargetFacts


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


def target_facts(session: Session, now: datetime | None = None) -> TargetFacts:
    """The facts the health check needs. About a hundred rows, so loading them all is fine."""
    now = now or utc_now()
    targets = session.exec(select(ScrapeTarget)).all()
    active = [t for t in targets if t.is_active]
    checked = [t.last_checked_at for t in targets if t.last_checked_at is not None]
    held = session.exec(
        select(func.count())
        .select_from(ScrapeTarget)
        .join(
            PageSnapshot,
            (col(PageSnapshot.target_id) == col(ScrapeTarget.id))
            & (col(PageSnapshot.content_hash) == col(ScrapeTarget.last_content_hash)),
        )
        .where(col(ScrapeTarget.is_active), col(PageSnapshot.import_error).is_not(None))
    ).one()
    return TargetFacts(
        active_ids=frozenset(t.source_id for t in active),
        inactive_count=len(targets) - len(active),
        due_now=sum(1 for t in active if t.next_check_at <= now),
        never_checked=sum(1 for t in active if t.last_checked_at is None),
        stale=sum(1 for t in active if t.last_checked_at and t.last_checked_at < now - STALE_AFTER),
        failing=sum(1 for t in active if t.consecutive_failures >= FAILING_AFTER),
        held_imports=held,
        last_checked_at=max(checked, default=None),
    )


def due_targets(session: Session, now: datetime, limit: int | None = None) -> list[ScrapeTarget]:
    """Active targets whose check time has passed, the most overdue first."""
    query = (
        select(ScrapeTarget)
        .where(col(ScrapeTarget.is_active), col(ScrapeTarget.next_check_at) <= now)
        .order_by(col(ScrapeTarget.next_check_at), col(ScrapeTarget.id))
    )
    if limit is not None:
        query = query.limit(limit)
    return list(session.exec(query).all())


def find_snapshot(session: Session, target_id: int, content_hash: str) -> PageSnapshot | None:
    return session.exec(
        select(PageSnapshot).where(
            PageSnapshot.target_id == target_id, PageSnapshot.content_hash == content_hash
        )
    ).first()


def current_snapshot(session: Session, target: ScrapeTarget) -> PageSnapshot | None:
    """The version of the page seen at the target's last successful check."""
    if target.id is None or target.last_content_hash is None:
        return None
    return find_snapshot(session, target.id, target.last_content_hash)
