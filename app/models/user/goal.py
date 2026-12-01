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
    NO_GOAL = "no_goal"


class GoalBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    type: GoalType = Field(sa_type=string_enum(GoalType))
    # Null only when type is no_goal. Greater than 0 otherwise.
    goal_value: int | None = None
    # The Monday this row applies from. The API sets it; a change is a new row.
    effective_at: date


class Goal(GoalBase, table=True):
    """One saved goal change. Rows are not updated or deleted except with the profile.

    The goal for a week is the row with the latest effective_at on or before that Monday.
    Two changes in one week: the latest created_at wins.
    """

    __tablename__ = "goal"
    __table_args__ = (
        sa.CheckConstraint(
            "(type = 'no_goal' AND goal_value IS NULL) OR (type <> 'no_goal' AND goal_value > 0)",
            name="ck_goal_value",
        ),
        sa.Index("ix_goal_profile_effective", "profile_id", "effective_at", "created_at"),
    )

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    created_at: datetime = Field(default_factory=utc_now)


class GoalPublic(GoalBase):
    id: UUID
    created_at: datetime
