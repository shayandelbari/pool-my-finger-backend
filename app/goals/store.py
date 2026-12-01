"""Goal and C.Flo rows."""

from datetime import date
from uuid import UUID

from sqlmodel import Session, col, select

from app.models.user.cflo import CFlo
from app.models.user.goal import Goal
from app.models.user.swim_session import SwimSession


def goals_for(session: Session, profile_id: UUID) -> list[Goal]:
    return list(
        session.exec(
            select(Goal)
            .where(Goal.profile_id == profile_id)
            .order_by(col(Goal.effective_at).desc(), col(Goal.created_at).desc())
        )
    )


def get_goal(session: Session, goal_id: UUID) -> Goal | None:
    return session.get(Goal, goal_id)


def cflo_for(session: Session, profile_id: UUID, week: date) -> CFlo | None:
    return session.exec(
        select(CFlo).where(CFlo.profile_id == profile_id, CFlo.week_start == week)
    ).first()


def cflo_weeks(session: Session, profile_id: UUID) -> list[CFlo]:
    return list(
        session.exec(
            select(CFlo).where(CFlo.profile_id == profile_id).order_by(col(CFlo.week_start))
        )
    )


def swims_for(session: Session, profile_id: UUID) -> list[SwimSession]:
    return list(session.exec(select(SwimSession).where(SwimSession.profile_id == profile_id)))
