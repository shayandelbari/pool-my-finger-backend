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

    assert workout_totals(workout) == (400 + 4 * 100, 480 + 30 + 120 + 4 * 20)


def test_an_empty_workout_is_zero():
    assert workout_totals(Workout(version=1, items=[])) == (0, 0)
