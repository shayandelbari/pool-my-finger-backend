"""Workout totals, with rest counted toward the time."""

from uuid import UUID

from app.models.user.workout import Workout
from app.swims.totals import workout_totals

STEP = UUID("10000000-0000-0000-0000-000000000001")
REST = UUID("10000000-0000-0000-0000-000000000002")
SET = UUID("10000000-0000-0000-0000-000000000003")
KICK = UUID("10000000-0000-0000-0000-000000000004")
SET_REST = UUID("10000000-0000-0000-0000-000000000005")


def test_the_contract_example_counts_rest_toward_time():
    workout = Workout.model_validate(
        {
            "version": 1,
            "items": [
                {
                    "type": "exercise",
                    "id": str(STEP),
                    "stroke": "front_crawl",
                    "distance_meters": 400,
                    "duration_seconds": 480,
                    "repeat_count": 1,
                    "rest_after_seconds": 30,
                },
                {"type": "rest", "id": str(REST), "seconds": 120},
                {
                    "type": "set",
                    "id": str(SET),
                    "rounds": 4,
                    "items": [
                        {
                            "type": "exercise",
                            "id": str(KICK),
                            "stroke": "kick",
                            "distance_meters": 50,
                            "repeat_count": 2,
                        },
                        {"type": "rest", "id": str(SET_REST), "seconds": 20},
                    ],
                },
            ],
        }
    )

    # The set's rest after its last round ends the swim, so it counts 3 times, not 4.
    assert workout_totals(workout) == (400 + 4 * 100, 480 + 30 + 120 + 3 * 20)


def _exercise(rest_after: int | None = None, repeats: int = 1) -> dict[str, object]:
    return {
        "type": "exercise",
        "id": str(STEP),
        "stroke": "front_crawl",
        "distance_meters": 100,
        "duration_seconds": 100,
        "repeat_count": repeats,
        "rest_after_seconds": rest_after,
    }


def _set_exercise() -> dict[str, object]:
    exercise = {**_exercise(), "id": str(KICK)}
    del exercise["rest_after_seconds"]  # an exercise inside a set has no rest of its own
    return exercise


def test_rest_after_the_last_repeat_counts_only_when_something_follows():
    alone = Workout.model_validate({"version": 1, "items": [_exercise(rest_after=20, repeats=4)]})
    followed = Workout.model_validate(
        {
            "version": 1,
            "items": [
                _exercise(rest_after=20, repeats=4),
                {"type": "rest", "id": str(REST), "seconds": 60},
                {
                    "type": "set",
                    "id": str(SET),
                    "items": [_set_exercise()],
                },
            ],
        }
    )

    # 4 x 100 m with 20 s rest: the rest after the 4th repeat ends the swim.
    assert workout_totals(alone) == (400, 400 + 3 * 20)
    assert workout_totals(followed) == (500, 400 + 4 * 20 + 60 + 100)


def test_rest_at_the_very_end_of_a_swim_does_not_count():
    workout = Workout.model_validate(
        {
            "version": 1,
            "items": [_exercise(rest_after=20), {"type": "rest", "id": str(REST), "seconds": 60}],
        }
    )

    assert workout_totals(workout) == (100, 100)


def test_an_empty_workout_is_zero():
    assert workout_totals(Workout(version=1, items=[])) == (0, 0)
