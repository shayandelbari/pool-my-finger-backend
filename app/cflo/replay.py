"""Replay a swimmer's finished weeks into C.Flo ratings. Pure: no database or network.

C.Flo is worked out each time it's read, not stored (decided 2026-11-30; whether to store
it instead is a TBD with Shayan). Reading means replaying every finished week from the
first week with a goal, in order. That's what makes a swim logged late, edited or deleted
correct every week after it, and it finds missed weeks from the goal history rather than
from `cflo` rows (the weekly job that would write a row for an empty week doesn't exist).

The service builds one `WeekInput` per finished week, from the first week with a goal to
last week: the goal in effect, that week's target (shortened in the week a goal starts
mid-week, `app/goals/target.py`) and what the swims that count added up to
(`app/swims/counting.py`). The current week isn't over, so it is never replayed: Home
shows last week's rating until Monday (decided 2026-12-01).

Each week is one of:
- **scored**: the swimmer swam. The rating moves with `rules.score_week`.
- **flex**: the 1st missed week in a row while a flex week is free (one every 8 weeks).
  Nothing changes.
- **missed**: a normal miss (the 2nd or 3rd in a row, or a 1st with no flex week free).
  After the 3rd in a row, the rating pauses.
- **paused**: no swimming while paused. Nothing changes.
- **no_goal**: no goal that week (removed, or "No goal right now"). Works like a pause
  (decided 2026-12-01): nothing changes, and it counts as neither met nor missed.

A pause ends in the first week the swimmer swims again with a goal. That week first takes
the return dip (−1 per 4 weeks away, at most −10), then is scored with the return window's
bigger step, which lasts 4 weeks. Setting a goal again after no goal without swimming yet
keeps the pause going, so it can't turn into missed weeks.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from app.cflo import rules


class WeekState(StrEnum):
    SCORED = "scored"
    FLEX = "flex"
    MISSED = "missed"
    PAUSED = "paused"
    NO_GOAL = "no_goal"


@dataclass(frozen=True)
class WeekInput:
    week_start: date
    # None when no goal was in effect that week (no row, or no_goal).
    goal_type: str | None
    # That week's target in the goal's unit (shortened in a mid-week start week).
    target: int | None
    # What the swims that count added up to, in the goal's unit (minutes may be fractional).
    done: float


@dataclass(frozen=True)
class WeekResult:
    week_start: date
    state: WeekState
    rating: float  # exact, after the week
    change: float  # this week's change, return dip included
    returning: bool  # scored with the return window's bigger step


@dataclass
class _State:
    rating: float = rules.START_RATING
    scored_weeks: int = 0
    misses: int = 0  # missed weeks in a row, flex weeks included
    last_flex: date | None = None
    paused: bool = False
    weeks_away: int = 0  # weeks paused, for the return dip
    return_left: int = 0  # weeks left in the return window
    previous_missed: bool = False  # last week was missed or flexed


def replay(weeks: list[WeekInput]) -> list[WeekResult]:
    """Ratings week by week, in the order given (oldest first). Weeks before the first one
    with a goal are left out: C.Flo starts with the first goal."""
    state = _State()
    started = False
    results: list[WeekResult] = []
    for week in weeks:
        has_goal = week.goal_type is not None and week.target is not None
        if not started and not has_goal:
            continue
        started = True
        if not has_goal:
            results.append(_pause_week(state, week, WeekState.NO_GOAL))
        elif week.done > 0:
            results.append(_swim_week(state, week))
        elif state.paused:
            results.append(_pause_week(state, week, WeekState.PAUSED))
        else:
            results.append(_missed_week(state, week))
    return results


def _pause_week(state: _State, week: WeekInput, kind: WeekState) -> WeekResult:
    # No goal works like a pause, even when the swimmer wasn't paused before.
    state.paused = True
    state.weeks_away += 1
    state.misses = 0
    state.previous_missed = False
    return WeekResult(week.week_start, kind, state.rating, 0.0, returning=False)


def _swim_week(state: _State, week: WeekInput) -> WeekResult:
    assert week.goal_type is not None and week.target is not None
    before = state.rating
    if state.paused:
        state.rating = max(rules.FLOOR_RATING, state.rating - rules.return_dip(state.weeks_away))
        state.paused = False
        state.weeks_away = 0
        state.return_left = rules.RETURN_WEEKS
    returning = state.return_left > 0
    scored = rules.score_week(
        state.rating,
        goal_type=week.goal_type,
        target=week.target,
        done=week.done,
        scored_weeks=state.scored_weeks,
        returning=returning,
        after_miss=state.previous_missed,
    )
    state.rating = scored.rating
    state.scored_weeks += 1
    state.misses = 0
    state.previous_missed = False
    _spend_return_week(state)
    return WeekResult(
        week.week_start, WeekState.SCORED, state.rating, state.rating - before, returning
    )


def _missed_week(state: _State, week: WeekInput) -> WeekResult:
    assert week.goal_type is not None and week.target is not None
    state.misses += 1
    state.previous_missed = True
    if state.misses == 1 and _flex_free(state, week.week_start):
        state.last_flex = week.week_start
        _spend_return_week(state)
        return WeekResult(week.week_start, WeekState.FLEX, state.rating, 0.0, returning=False)
    before = state.rating
    returning = state.return_left > 0
    missed = rules.score_week(
        state.rating,
        goal_type=week.goal_type,
        target=week.target,
        done=0,
        scored_weeks=state.scored_weeks,
        returning=returning,
        after_miss=False,
    )
    state.rating = missed.rating
    state.scored_weeks += 1
    _spend_return_week(state)
    if state.misses >= rules.MISSES_BEFORE_PAUSE:
        # The rating pauses from next week; the weeks away start counting then.
        state.paused = True
        state.weeks_away = 0
        state.misses = 0
        state.return_left = 0
    return WeekResult(
        week.week_start, WeekState.MISSED, state.rating, state.rating - before, returning
    )


def _flex_free(state: _State, week_start: date) -> bool:
    """One flex week every 8 weeks: free at first, then 8 weeks after the last one."""
    if state.last_flex is None:
        return True
    return week_start - state.last_flex >= timedelta(weeks=rules.FLEX_EVERY)


def _spend_return_week(state: _State) -> None:
    if state.return_left > 0:
        state.return_left -= 1
