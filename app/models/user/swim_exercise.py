from enum import StrEnum
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum


class Stroke(StrEnum):
    FRONT_CRAWL = "front_crawl"
    BACKSTROKE = "backstroke"
    BREASTSTROKE = "breaststroke"
    BUTTERFLY = "butterfly"
    KICK = "kick"
    PULL = "pull"
    DRILL = "drill"
    MIXED = "mixed"


class SwimExerciseBase(SQLModel):
    # Always set, also for an exercise inside a set, so a session's exercises are one query
    # and are deleted with it.
    session_id: UUID = Field(
        foreign_key="swim_session.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="CASCADE",
        index=True,
    )
    # Set when the exercise is inside a set.
    set_id: int | None = Field(
        default=None,
        foreign_key="swim_set.id",
        sa_type=sa.BigInteger,
        ondelete="CASCADE",
        index=True,
    )
    # Place in the session's workout, or in the set when `set_id` is set.
    position: int = Field(sa_type=sa.SmallInteger)
    stroke: Stroke = Field(default=Stroke.MIXED, sa_type=string_enum(Stroke))
    distance_meters: int | None = None
    duration_seconds: int | None = None
    # Rest after each repeat. Only for an exercise outside a set; rests inside a set are
    # `swim_set_rest` rows.
    rest_after_seconds: int | None = None
    repeat_count: int = Field(default=1, sa_type=sa.SmallInteger)


class SwimExercise(SwimExerciseBase, table=True):
    """One exercise: a stroke over a distance and/or a time, repeated `repeat_count` times.

    Positions are unique per parent in practice, but not by constraint: a session's
    exercises and sets share one numbering, and a set's exercises and rests another,
    across two tables. The API writes a whole workout at once.
    """

    __tablename__ = "swim_exercise"
    __table_args__ = (
        sa.CheckConstraint(
            "COALESCE(distance_meters, 0) > 0 OR COALESCE(duration_seconds, 0) > 0",
            name="ck_swim_exercise_distance_or_time",
        ),
        sa.CheckConstraint("repeat_count BETWEEN 1 AND 50", name="ck_swim_exercise_repeat_count"),
        sa.CheckConstraint(
            "set_id IS NULL OR rest_after_seconds IS NULL", name="ck_swim_exercise_no_rest_in_set"
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)


class SwimExercisePublic(SwimExerciseBase):
    id: int
