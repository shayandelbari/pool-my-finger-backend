"""Goal and C.Flo shapes."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, model_validator

from app.core.limits import GOAL_VALUE_MAX
from app.models.user.goal import GoalType


class GoalIn(BaseModel):
    id: UUID
    type: GoalType
    goal_value: int | None = None

    @model_validator(mode="after")
    def value_matches_type(self) -> GoalIn:
        if self.type is GoalType.NO_GOAL:
            if self.goal_value is not None:
                raise ValueError("no_goal has no value.")
            return self
        if self.goal_value is None or not 0 < self.goal_value <= GOAL_VALUE_MAX:
            raise ValueError("A goal needs a value above 0.")
        return self


class GoalOut(BaseModel):
    id: UUID
    type: GoalType
    goal_value: int | None
    effective_at: date
    created_at: datetime


class CurrentGoal(BaseModel):
    goal: GoalOut | None
    next_goal: GoalOut | None
    week_start: date
    value_achieved: int
    # This week's target, in the goal's unit: the goal, shortened in the week a goal set
    # mid-week starts (app/goals/target.py). Null with no goal.
    week_target: int | None


class GoalWeek(BaseModel):
    week_start: date
    goal: GoalOut | None
    value_achieved: int | None
    # That week's target; the week is met when value_achieved reaches it. Null with no goal.
    week_target: int | None


class CFloWeek(BaseModel):
    week_start: date
    score: int | None
