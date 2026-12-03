"""The target for one week: the goal's value, shortened when the goal starts mid-week.

Pure: no database or network. Decided 2026-12-01 by Brett.

A goal applies at once when the user has no goal in effect (a first goal, or a goal set
again after no_goal), so it can start on any day. That first week only has the days left,
counting the day it was set through Sunday, so its target is the goal times days left
divided by 7, rounded half up to the goal sheet's step and never below one step. From the
next Monday the target is the full goal. A goal change always starts on a Monday, so it is
never shortened. The saved goal never changes; this is worked out each time it's read.
"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.models.user.goal import Goal, GoalType

DAYS_IN_WEEK = 7

# The goal sheet's step for each type: 1 swim, 100 m, 15 minutes.
STEP = {
    GoalType.FREQUENCY: 1,
    GoalType.DISTANCE_METERS: 100,
    GoalType.TIME_MINS: 15,
}


def week_target(goal: Goal | None, week: date, timezone: str) -> int | None:
    """The target for the week starting on Monday `week`, or None with no goal."""
    if goal is None or goal.type is GoalType.NO_GOAL or goal.goal_value is None:
        return None
    days = days_left(goal, week, timezone)
    if days == DAYS_IN_WEEK:
        return goal.goal_value
    return shortened(goal.type, goal.goal_value, days)


def days_left(goal: Goal, week: date, timezone: str) -> int:
    """Days the goal covers in that week: 7, unless it was set during that same week."""
    if goal.effective_at != week:
        return DAYS_IN_WEEK
    created = _utc(goal.created_at).astimezone(ZoneInfo(timezone)).date()
    offset = (created - week).days
    if not 0 <= offset < DAYS_IN_WEEK:
        return DAYS_IN_WEEK
    return DAYS_IN_WEEK - offset


def shortened(goal_type: GoalType, goal_value: int, days: int) -> int:
    """goal_value × days ÷ 7, rounded half up to the type's step, at least one step."""
    step = STEP[goal_type]
    # Whole numbers only, so a half rounds up exactly: steps = floor(x / step + 1/2).
    steps = (2 * goal_value * days + step * DAYS_IN_WEEK) // (2 * step * DAYS_IN_WEEK)
    return max(step, steps * step)


def _utc(moment: datetime) -> datetime:
    # SQLite hands back naive datetimes; they are UTC.
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)
