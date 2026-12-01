"""The workout document stored on a logged swim.

The shape is the contract's Workout. Unknown keys are refused: dropping one would
lose a step. Read-only fields on the swim itself are a different model and are ignored.
"""

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.limits import (
    WORKOUT_DISTANCE_MAX,
    WORKOUT_DURATION_MAX,
    WORKOUT_ITEMS_MAX,
    WORKOUT_REPEAT_MAX,
    WORKOUT_REST_MAX,
    WORKOUT_ROUNDS_MAX,
    WORKOUT_SET_ITEMS_MAX,
)


class Stroke(StrEnum):
    FRONT_CRAWL = "front_crawl"
    BACKSTROKE = "backstroke"
    BREASTSTROKE = "breaststroke"
    BUTTERFLY = "butterfly"
    KICK = "kick"
    PULL = "pull"
    DRILL = "drill"
    MIXED = "mixed"


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rest(_Item):
    type: Literal["rest"]
    id: UUID
    seconds: int = Field(ge=1, le=WORKOUT_REST_MAX)


class _ExerciseBase(_Item):
    type: Literal["exercise"]
    id: UUID
    stroke: Stroke
    distance_meters: int | None = Field(default=None, ge=1, le=WORKOUT_DISTANCE_MAX)
    duration_seconds: int | None = Field(default=None, ge=1, le=WORKOUT_DURATION_MAX)
    repeat_count: int = Field(default=1, ge=1, le=WORKOUT_REPEAT_MAX)

    @model_validator(mode="after")
    def needs_distance_or_duration(self) -> _ExerciseBase:
        if self.distance_meters is None and self.duration_seconds is None:
            raise ValueError("An exercise needs a distance or a duration.")
        return self


class SetExercise(_ExerciseBase):
    """An exercise inside a set. Rest after it belongs to the set, not the exercise."""


class Exercise(_ExerciseBase):
    rest_after_seconds: int | None = Field(default=None, ge=1, le=WORKOUT_REST_MAX)


class RestInSet(Rest):
    """A rest inside a set. Same shape as a top-level rest."""


SetItem = Annotated[SetExercise | RestInSet, Field(discriminator="type")]


class SetBlock(_Item):
    type: Literal["set"]
    id: UUID
    rounds: int = Field(default=1, ge=1, le=WORKOUT_ROUNDS_MAX)
    items: list[SetItem] = Field(min_length=1, max_length=WORKOUT_SET_ITEMS_MAX)

    @model_validator(mode="after")
    def needs_an_exercise(self) -> SetBlock:
        if not any(item.type == "exercise" for item in self.items):
            raise ValueError("A set needs an exercise.")
        return self


WorkoutItem = Annotated[Exercise | Rest | SetBlock, Field(discriminator="type")]


class Workout(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    items: list[WorkoutItem] = Field(default_factory=list, max_length=WORKOUT_ITEMS_MAX)

    @field_validator("version")
    @classmethod
    def version_one(cls, version: int) -> int:
        if version != 1:
            raise ValueError("Only workout version 1 is accepted.")
        return version

    @model_validator(mode="after")
    def item_ids_are_unique(self) -> Workout:
        seen: set[UUID] = set()
        for item_id in _item_ids(self.items):
            if item_id in seen:
                raise ValueError("Each workout step needs its own id.")
            seen.add(item_id)
        return self


def _item_ids(items: list[WorkoutItem] | list[SetItem]) -> list[UUID]:
    found: list[UUID] = []
    for item in items:
        found.append(item.id)
        if item.type == "set":
            found.extend(child.id for child in item.items)
    return found


def empty_workout() -> Workout:
    return Workout(version=1, items=[])
