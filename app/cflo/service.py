"""C.Flo for `GET /me/cflo`. Takes a session and does not commit (it only reads).

C.Flo is worked out on every read (decided 2026-11-30): the goal history and the swims
that count are turned into one `WeekInput` per finished week, and `replay` turns those
into ratings. Nothing is written, so a late, edited or deleted swim is reflected at once.
The `cflo.score` column is left empty (whether to store scores instead is a TBD).
"""

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlmodel import Session

from app.cflo.replay import WeekInput, replay
from app.cflo.rules import displayed
from app.core.errors import APIError
from app.core.tokens import AuthUser
from app.goals import store
from app.goals.progress import goal_on
from app.goals.target import week_target
from app.goals.weeks import week_start
from app.goals.wire import CFloWeek
from app.models.user.goal import Goal, GoalType
from app.models.user.profile import Profile
from app.models.user.swim_session import SwimSession
from app.swims.counting import counted


def read_cflo(session: Session, user: AuthUser, *, weeks: int, now: datetime) -> list[CFloWeek]:
    """The last `weeks` finished weeks, oldest first. Empty before the first finished week
    with a goal. The current week isn't over, so it is never included."""
    profile = session.get(Profile, user.id)
    if profile is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    current = week_start(now, profile.timezone)
    goals = store.goals_for(session, profile.id)
    swims = store.swims_for(session, profile.id)
    results = replay(week_inputs(goals, swims, profile.timezone, current))
    earliest = current - timedelta(weeks=weeks)
    return [
        CFloWeek(week_start=result.week_start, score=displayed(result.rating))
        for result in results
        if result.week_start >= earliest
    ]


def week_inputs(
    goals: list[Goal], swims: list[SwimSession], timezone: str, current: date
) -> list[WeekInput]:
    """One input per finished week, from the first goal's week to last week."""
    if not goals:
        return []
    by_week: dict[date, list[SwimSession]] = defaultdict(list)
    for swim in counted(swims, timezone):
        by_week[week_start(swim.started_at, timezone)].append(swim)
    inputs: list[WeekInput] = []
    week = min(goal.effective_at for goal in goals)
    while week < current:
        goal = goal_on(goals, week)
        target = week_target(goal, week, timezone)
        if goal is None or goal.type is GoalType.NO_GOAL or target is None:
            inputs.append(WeekInput(week, None, None, 0))
        else:
            inputs.append(WeekInput(week, str(goal.type), target, _done(goal.type, by_week[week])))
        week += timedelta(weeks=1)
    return inputs


def _done(goal_type: GoalType, swims: list[SwimSession]) -> float:
    """What the week's counted swims add up to, in the goal's unit."""
    if goal_type is GoalType.FREQUENCY:
        return len(swims)
    if goal_type is GoalType.DISTANCE_METERS:
        return sum(swim.total_meters for swim in swims)
    # Minutes, kept fractional so 59.5 minutes isn't scored as 59.
    return sum(swim.total_seconds for swim in swims) / 60
