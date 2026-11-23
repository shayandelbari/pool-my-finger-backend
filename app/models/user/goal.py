from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class GoalType(StrEnum):
    FREQUENCY = "frequency"  # swims per week
    DISTANCE_METERS = "distance_meters"  # metres per week
    TIME_MINS = "time_mins"  # minutes per week


class GoalBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # The first day of the week this row is for.
    week_start: date
    type: GoalType = Field(sa_type=string_enum(GoalType))
    goal_value: int
    # What the swimmer did that week, in the goal's unit. Set when the week ends, and
    # updated if a swim from that week is logged, edited or deleted later. None until then.
    value_achieved: int | None = None


class Goal(GoalBase, table=True):
    """A swimmer's weekly goal, one row per week.

    The app has one goal at a time that carries over: when a new week starts, the API
    copies the current goal into a row for that week (and sets last week's
    `value_achieved`). Saving a new goal replaces the current week's row, whatever its
    type. A week with no row had no goal.
    """

    __tablename__ = "goal"
    __table_args__ = (
        sa.UniqueConstraint("profile_id", "week_start", name="uq_goal_profile_week"),
        sa.CheckConstraint("goal_value > 0", name="ck_goal_value_positive"),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    updated_at: datetime = Field(default_factory=utc_now)


class GoalPublic(GoalBase):
    id: int
    updated_at: datetime
