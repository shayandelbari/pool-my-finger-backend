"""Recompute one week's progress. The score is left alone."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlmodel import Session

from app.goals import store
from app.goals.weeks import week_start
from app.models.user.cflo import CFlo
from app.models.user.goal import Goal, GoalType
from app.models.user.profile import Profile
from app.swims.counting import counted


def recompute_weeks(session: Session, profile_id: UUID, *moments: datetime) -> None:
    profile = session.get(Profile, profile_id)
    if profile is None:
        return
    seen: set[date] = set()
    for moment in moments:
        week = week_start(moment, profile.timezone)
        if week in seen:
            continue
        seen.add(week)
        _write(session, profile, week)


def goal_on(goals: list[Goal], week: date) -> Goal | None:
    """The goal in effect: latest effective_at on or before the week, then latest created_at."""
    chosen = [goal for goal in goals if goal.effective_at <= week]
    if not chosen:
        return None
    return max(chosen, key=lambda goal: (goal.effective_at, goal.created_at))


def _write(session: Session, profile: Profile, week: date) -> None:
    goals = store.goals_for(session, profile.id)
    goal = goal_on(goals, week)
    active = goal is not None and goal.type is not GoalType.NO_GOAL
    achieved = _achieved(session, profile, week, goal.type) if active and goal is not None else None
    row = store.cflo_for(session, profile.id, week)
    if row is None:
        row = CFlo(
            id=uuid4(),
            profile_id=profile.id,
            week_start=week,
            score=None,
            goal_id=goal.id if active and goal is not None else None,
            value_achieved=achieved,
        )
    else:
        row.goal_id = goal.id if active and goal is not None else None
        row.value_achieved = achieved
    session.add(row)
    session.flush()


def _achieved(session: Session, profile: Profile, week: date, goal_type: GoalType) -> int:
    in_week = [
        swim
        for swim in store.swims_for(session, profile.id)
        if week_start(swim.started_at, profile.timezone) == week
    ]
    # Only swims that count (app/swims/counting.py) add to the goal, so the ring and
    # C.Flo agree. A week never splits a day, so counting within the week is enough.
    rows = counted(in_week, profile.timezone)
    if goal_type is GoalType.FREQUENCY:
        return len(rows)
    if goal_type is GoalType.DISTANCE_METERS:
        return sum(swim.total_meters for swim in rows)
    return sum(swim.total_seconds for swim in rows) // 60
