"""Goals and weekly progress. Takes a session and does not commit; the route does."""

from datetime import datetime, timedelta

from sqlmodel import Session

from app.core.errors import APIError
from app.core.tokens import AuthUser
from app.goals import store
from app.goals.progress import goal_on, recompute_weeks
from app.goals.target import week_target
from app.goals.weeks import next_monday, week_start
from app.goals.wire import CFloWeek, CurrentGoal, GoalIn, GoalOut, GoalWeek
from app.models.user.goal import Goal, GoalType
from app.models.user.profile import Profile


def read_current(session: Session, user: AuthUser, *, now: datetime) -> CurrentGoal:
    profile = _profile(session, user)
    week = week_start(now, profile.timezone)
    goals = store.goals_for(session, profile.id)
    current = goal_on(goals, week)
    return CurrentGoal(
        goal=None if current is None or current.type is GoalType.NO_GOAL else _out(current),
        next_goal=_next(goals, week),
        week_start=week,
        value_achieved=_progress(session, profile.id, week, current),
        week_target=week_target(current, week, profile.timezone),
    )


def save_goal(
    session: Session, user: AuthUser, body: GoalIn, *, now: datetime
) -> tuple[int, GoalOut]:
    profile = _profile(session, user)
    existing = store.get_goal(session, body.id)
    if existing is not None:
        if existing.profile_id != user.id:
            raise APIError(404, "not_found", "That goal isn't yours.")
        if existing.type is body.type and existing.goal_value == body.goal_value:
            return 200, _out(existing)
        raise APIError(409, "id_conflict", "This goal id was already saved with different details.")
    week = week_start(now, profile.timezone)
    current = goal_on(store.goals_for(session, profile.id), week)
    effective = week if current is None or current.type is GoalType.NO_GOAL else next_monday(week)
    row = Goal(
        id=body.id,
        profile_id=profile.id,
        type=body.type,
        goal_value=body.goal_value,
        effective_at=effective,
        # The same clock as effective_at: a goal set mid-week shortens that week's target
        # by the day it was created (app/goals/target.py).
        created_at=now,
    )
    session.add(row)
    session.flush()
    if effective == week:
        recompute_weeks(session, profile.id, now)
    return 201, _out(row)


def read_history(session: Session, user: AuthUser, *, weeks: int, now: datetime) -> list[GoalWeek]:
    profile = _profile(session, user)
    current = week_start(now, profile.timezone)
    earliest = current - timedelta(days=7 * weeks)
    goals = store.goals_for(session, profile.id)
    weeks_out: list[GoalWeek] = []
    for row in store.cflo_weeks(session, profile.id):
        if not earliest <= row.week_start < current:
            continue
        goal = goal_on(goals, row.week_start)
        weeks_out.append(
            GoalWeek(
                week_start=row.week_start,
                goal=None if goal is None or goal.type is GoalType.NO_GOAL else _out(goal),
                value_achieved=row.value_achieved,
                week_target=week_target(goal, row.week_start, profile.timezone),
            )
        )
    return weeks_out


def read_cflo(session: Session, user: AuthUser, *, weeks: int, now: datetime) -> list[CFloWeek]:
    profile = _profile(session, user)
    current = week_start(now, profile.timezone)
    earliest = current - timedelta(days=7 * (weeks - 1))
    return [
        CFloWeek(week_start=row.week_start, score=row.score)
        for row in store.cflo_weeks(session, profile.id)
        if row.week_start >= earliest
    ]


def _profile(session: Session, user: AuthUser) -> Profile:
    profile = session.get(Profile, user.id)
    if profile is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    return profile


def _progress(session: Session, profile_id, week, current: Goal | None) -> int:
    if current is None or current.type is GoalType.NO_GOAL:
        return 0
    row = store.cflo_for(session, profile_id, week)
    if row is None or row.value_achieved is None:
        return 0
    return row.value_achieved


def _next(goals: list[Goal], week) -> GoalOut | None:
    future = [goal for goal in goals if goal.effective_at > week]
    if not future:
        return None
    nearest = min(goal.effective_at for goal in future)
    chosen = max(
        (goal for goal in future if goal.effective_at == nearest), key=lambda goal: goal.created_at
    )
    return _out(chosen)


def _out(goal: Goal) -> GoalOut:
    return GoalOut(
        id=goal.id,
        type=goal.type,
        goal_value=goal.goal_value,
        effective_at=goal.effective_at,
        created_at=goal.created_at,
    )
