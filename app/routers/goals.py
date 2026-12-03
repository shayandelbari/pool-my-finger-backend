"""Goals and C.Flo reads."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.cflo.service import read_cflo
from app.core.auth import CurrentUserDep
from app.core.db import SessionDep
from app.core.limits import CFLO_WEEKS, GOAL_HISTORY_WEEKS
from app.goals.service import read_current, read_history, save_goal
from app.goals.wire import CFloWeek, CurrentGoal, GoalIn, GoalOut, GoalWeek

router = APIRouter(prefix="/me", tags=["goals"])


def goal_now() -> datetime:
    """The clock that decides which Monday a goal applies to. Tests override this."""
    return datetime.now(UTC)


@router.get("/goal", response_model=CurrentGoal)
def get_goal(
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(goal_now)],
) -> CurrentGoal:
    """The goal in effect this week, a change waiting for next Monday, and this week's progress."""
    return read_current(session, user, now=now)


@router.put("/goal", response_model=GoalOut)
def put_goal(
    body: GoalIn,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
    now: Annotated[datetime, Depends(goal_now)],
) -> GoalOut:
    """Save a goal change. The same id and body again changes nothing."""
    status, goal = save_goal(session, user, body, now=now)
    session.commit()
    response.status_code = status
    return goal


@router.get("/goals", response_model=list[GoalWeek])
def get_goals(
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(goal_now)],
    weeks: Annotated[int, Query(ge=1, le=52)] = GOAL_HISTORY_WEEKS,
) -> list[GoalWeek]:
    """Completed weeks that have a C.Flo row. The current week is not included."""
    return read_history(session, user, weeks=weeks, now=now)


@router.get("/cflo", response_model=list[CFloWeek])
def get_cflo(
    user: CurrentUserDep,
    session: SessionDep,
    now: Annotated[datetime, Depends(goal_now)],
    weeks: Annotated[int, Query(ge=1, le=52)] = CFLO_WEEKS,
) -> list[CFloWeek]:
    """C.Flo for the last finished weeks, oldest first. The current week isn't included."""
    return read_cflo(session, user, weeks=weeks, now=now)
