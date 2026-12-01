"""Meters and seconds for a workout. Rest counts toward the time.

The saved columns and `POST /me/swims/totals` both use this, so the two can't disagree.
"""

from app.models.user.workout import Exercise, Rest, SetBlock, SetExercise, Workout, WorkoutItem


def workout_totals(workout: Workout) -> tuple[int, int]:
    meters = 0
    seconds = 0
    for item in workout.items:
        item_meters, item_seconds = _item_totals(item)
        meters += item_meters
        seconds += item_seconds
    return meters, seconds - _trailing_rest(workout.items)


def _trailing_rest(items: list[WorkoutItem]) -> int:
    """Rest with nothing after it in the swim: it doesn't count (decided 2026-11-21).

    Walks back from the end until the last length swum: top-level rests at the end, the
    rest after an exercise's last repeat, and the rests closing a set's last round.
    """
    trailing = 0
    for item in reversed(items):
        if isinstance(item, Rest):
            trailing += item.seconds
            continue
        if isinstance(item, SetBlock):
            for child in reversed(item.items):
                if isinstance(child, Rest):
                    trailing += child.seconds
                    continue
                break
            return trailing
        return trailing + (item.rest_after_seconds or 0)
    return trailing


def _item_totals(item: WorkoutItem | SetExercise | Rest) -> tuple[int, int]:
    if isinstance(item, Rest):
        return 0, item.seconds
    if isinstance(item, SetBlock):
        meters = 0
        seconds = 0
        for child in item.items:
            child_meters, child_seconds = _item_totals(child)
            meters += child_meters
            seconds += child_seconds
        return meters * item.rounds, seconds * item.rounds
    return _exercise_totals(item)


def _exercise_totals(item: Exercise | SetExercise) -> tuple[int, int]:
    repeat = item.repeat_count
    meters = (item.distance_meters or 0) * repeat
    seconds = (item.duration_seconds or 0) * repeat
    rest_after = item.rest_after_seconds if isinstance(item, Exercise) else None
    if rest_after is not None:
        seconds += rest_after * repeat
    return meters, seconds
