"""One week of C.Flo: the constants and the rating update. Pure: no database or network.

C.Flo ("Consistency Focused eLO") is Home's weekly score. Its purpose is to help people
build and keep a swimming habit, so it rewards showing up week after week more than big
one-off efforts. Rules decided by Brett between 24 Nov and 1 Dec 2026 ("C.Flo planning"
chat; summary and open items in the project doc `claude/pmf-cflo-decisions.md`).

Why Elo: classic Elo already handles partial results (a draw scores 0.5), and it adapts
to the person: an outcome that beats what was expected moves the rating up, one that
falls short moves it down. Here each week is one "match" between the swimmer and their
goal:

1. The goal gets a rating from its target, so a harder goal is a stronger opponent.
2. The expected score compares the swimmer's rating with the goal's (Elo, scale 400).
3. The week's score comes from p = done ÷ target: 0 for nothing, partial credit on a
   curve, and up to 1.10 for beating the goal.
4. The rating moves by K × (score − expected): fully when above expectation, half when
   below. New swimmers and swimmers back from a pause take bigger steps.

Where the rating settles: with a fixed goal, the rating levels off where the expected
score equals the swimmer's usual weekly score. So the number means "how hard is your goal,
and how reliably do you meet it", and there are only two ways to keep climbing: be more
consistent, or raise the goal.

Ratings are kept exact (floats); only `displayed` rounds them. Which weeks are scored,
missed, flexed or paused is decided by the replay, not here.
"""

import math
from dataclasses import dataclass

# --- Rating ----------------------------------------------------------------------------
# Everyone starts at 1000, the same as a 1-swim goal, so a new swimmer starts as an even
# match for the easiest goal. The floor of 800 keeps anyone from sinking into a range that
# feels hopeless ("nobody should fall into a discouraging zone"); someone coming back
# after a bad stretch is never far from where a beginner starts.
START_RATING = 1000.0
FLOOR_RATING = 800.0
# The rating gap that means 10:1 odds, as in chess. A moderate scale: new swimmers (close
# to their goal's rating) move freely, and missing a week costs an established swimmer
# (well above the goal, so more is expected of them) more than it costs a beginner.
SCALE = 400.0

# --- Goal rating -----------------------------------------------------------------------
# A goal's rating rises by a fixed step each time its target doubles. The step is kept
# low (120, where a first draft used 200) so that being consistent at your current goal
# is worth more than chasing a bigger number. Units make the three goal types comparable:
# 2 swims, 2 km and 1 hour a week all rate 1120 (30 minutes was chosen as the Time unit
# so that 1 hour equals 2 swims). The floor of 900 is for tiny goals (100 m, 15 minutes):
# without it they would rate around 600, and a new swimmer at 1000 would count as
# "established" from day one, getting only the minimum gains and none of the early boost.
GOAL_BASE = 1000.0
GOAL_STEP = 120.0
GOAL_FLOOR = 900.0
UNITS = {"frequency": 1, "distance_meters": 1000, "time_mins": 30}

# --- Week score ------------------------------------------------------------------------
# Shaped like the rising half of a parabola: something beats nothing, every bit counts
# more the closer it gets to the goal, and going past the goal earns more again.
# - Any swimming at all scores at least 0.15, so a real attempt is never worth zero.
# - Between that floor and the goal the curve is p^1.4 (an exponent above 1), so the last
#   steps toward the goal are worth the most. That rewards finishing, not just starting.
# - Beating the goal (5 swims on a 4-swim goal) adds up to 0.10, reached at 150% of the
#   goal and capped there. The cap keeps C.Flo about consistency, not cramming: a huge week
#   can't bank points to make up for missed ones, and it avoids rewarding sudden jumps in
#   training load, a common cause of overuse injuries in recreational athletes.
PARTIAL_FLOOR = 0.15
PARTIAL_CURVE = 1.4
BEAT_BONUS = 0.10
BEAT_FULL_AT = 0.5

# --- Step size (K) ---------------------------------------------------------------------
# K is how far one week can move the rating, and it sets how long the rating "remembers".
# It's medium-low (20) so the score reflects long-term habits rather than last week; a
# chess-like small K would feel frozen in a weekly app, a big one would swing with every
# week. New swimmers get K doubled in their first week, tapering back to 20 over their
# first 8 scored weeks, so they get visible feedback quickly and reach their real level
# sooner. After a pause K is 1.5× for 4 weeks so a returning swimmer recovers quickly
# instead of facing a slow climb (a "fresh start").
K_BASE = 20.0
NEW_WEEKS = 8
RETURN_WEEKS = 4
RETURN_BOOST = 0.5
# Losses move half as far as gains. Forgiving on purpose: the app's principle is "no
# streak resets, no red", and research on habits finds a single slip doesn't undo a habit
# while harsh penalties lead to people giving up after one bad week (the "what-the-hell"
# effect). The trade-off is that ratings drift slowly upward over time, which is fine for
# a personal score but matters if C.Flo is ever compared between people.
LOSS_SHARE = 0.5

# --- Small wins ------------------------------------------------------------------------
# Established swimmers are expected to meet their goal, so plain Elo would give them only
# a fraction of a point for doing it. Meeting the goal therefore always earns at least +2:
# showing up keeps paying, and the number keeps moving. (The app shows whole numbers, so
# anything under +1 would look like nothing happened.)
MIN_GAIN_MET = 2.0
# Any swimming earns at least +1 while someone is still building toward their goal, so a
# partial week never feels wasted early on. Once established, a partial week holds at 0
# instead: it doesn't cost them, but it doesn't reward under-doing a goal they can meet.
MIN_GAIN_PROGRESS = 1.0
# "Established" means expected to score at least 0.75 against the current goal.
ESTABLISHED = 0.75

# --- Comeback --------------------------------------------------------------------------
# Brett asked for the reward to depend on the swimmer's consistency: someone who has been
# struggling gets a bigger reward for meeting their goal, while someone consistent still
# gets regular, smaller gains. Elo already does part of this (a low rating means a low
# expected score, so success earns more). On top of that, meeting the goal right after a
# missed week multiplies the gain by up to 1.5: fully while the swimmer is an underdog
# (expected 0.5 or less), sliding down to no bonus at the established line. Getting back on
# track is the moment that matters most for a habit.
COMEBACK_MAX = 1.5
COMEBACK_FROM = 0.5

# --- Missed weeks, pause and return (used by the replay) ---------------------------------
# Missed weeks in a row (decided 2026-11-30):
# - 1st: a flex week, if one is free, costs nothing. One every 8 weeks. Habit research
#   finds missing a single opportunity doesn't hurt habit forming, and a planned "reserve"
#   helps people keep going after a slip.
# - 2nd and 3rd: normal misses, which cost something in most cases.
# - After the 3rd the rating pauses: someone who has stopped swimming isn't marked down
#   week after week, which would leave them far below where they were and make coming back
#   discouraging. (A −5 step on the 3rd miss was dropped on 2026-11-30.)
MISSES_BEFORE_PAUSE = 3
FLEX_EVERY = 8
# Coming back costs −1 per 4 weeks away, at most −10: enough that time away isn't free,
# far less than the weekly misses it replaces (about −170 over 6 months without a pause).
RETURN_DIP_EVERY = 4
RETURN_DIP_MAX = 10


def goal_rating(goal_type: str, target: int) -> float:
    """The goal's rating. 2 swims, 2 km and 1 hour all rate 1120."""
    units = target / UNITS[goal_type]
    return max(GOAL_FLOOR, GOAL_BASE + GOAL_STEP * math.log2(units))


def expected(rating: float, goal: float) -> float:
    """The score the swimmer is expected to reach, between 0 and 1 (the Elo formula).

    Equal ratings give 0.5. Above the goal's rating more is expected, so a good week earns
    less and a missed week costs more; below it, the reverse.
    """
    return 1 / (1 + 10 ** ((goal - rating) / SCALE))


def week_score(done: float, target: int) -> float:
    """0 for nothing, partial credit up to 1 at the goal, at most 1.10 beyond it."""
    p = done / target
    if p <= 0:
        return 0.0
    if p < 1:
        return PARTIAL_FLOOR + (1 - PARTIAL_FLOOR) * p**PARTIAL_CURVE
    return 1 + BEAT_BONUS * math.sqrt(min(p - 1, BEAT_FULL_AT) / BEAT_FULL_AT)


def step_size(scored_weeks: int, *, returning: bool) -> float:
    """K: doubled in the first week, back to K_BASE after NEW_WEEKS, × 1.5 after a pause."""
    k = K_BASE * (1 + max(0.0, 1 - scored_weeks / NEW_WEEKS))
    return k * (1 + RETURN_BOOST) if returning else k


def comeback(expected_score: float) -> float:
    """1.5 while expected ≤ 0.5, sliding to 1.0 at the established line."""
    if expected_score <= COMEBACK_FROM:
        return COMEBACK_MAX
    if expected_score >= ESTABLISHED:
        return 1.0
    share = (expected_score - COMEBACK_FROM) / (ESTABLISHED - COMEBACK_FROM)
    return COMEBACK_MAX - (COMEBACK_MAX - 1) * share


@dataclass(frozen=True)
class Week:
    """What one scored week did, kept for tests and for explaining a change."""

    rating: float  # after the week
    change: float
    score: float
    expected: float
    k: float


def score_week(
    rating: float,
    *,
    goal_type: str,
    target: int,
    done: float,
    scored_weeks: int,
    returning: bool,
    after_miss: bool,
) -> Week:
    """One scored week. A week with nothing done is a normal miss.

    `done` is in the goal's unit (swims, metres, or minutes; minutes may be fractional, so
    59.5 minutes doesn't score as 59). `scored_weeks` counts the weeks scored before this
    one. `after_miss` is true when the week before was missed, flex week included: the
    swimmer didn't swim that week, so getting back to the goal is still a comeback.
    """
    goal = goal_rating(goal_type, target)
    e = expected(rating, goal)
    s = week_score(done, target)
    k = step_size(scored_weeks, returning=returning)
    met = done >= target
    if s >= e:
        change = k * (s - e)
        if met and after_miss:
            change *= comeback(e)
    else:
        change = LOSS_SHARE * k * (s - e)
    if met:
        change = max(change, MIN_GAIN_MET)
    elif done > 0:
        # Any swimming: +1 while still building, never a loss once established.
        change = max(change, MIN_GAIN_PROGRESS if e < ESTABLISHED else 0.0)
    new = max(FLOOR_RATING, rating + change)
    return Week(rating=new, change=new - rating, score=s, expected=e, k=k)


def return_dip(weeks_away: int) -> float:
    """The cost of coming back after a pause: −1 per 4 weeks away, at most −10."""
    return float(min(RETURN_DIP_MAX, weeks_away // RETURN_DIP_EVERY))


def displayed(rating: float) -> int:
    """The whole number the app shows. Halves round up.

    A whole number (1154, not 1.154) because people judge a change by how many units it
    spans: a good week for a consistent swimmer is +3 to +6, which would read as +0.003
    as a decimal. It's shown with no digit grouping, since "1.000", "1,000" and "1 000"
    mean different things in Canadian French and English. The exact value is kept; the
    weekly change the app shows is the difference between two displayed numbers, so it
    never reads "1154 → 1154 (+1)".
    """
    return math.floor(rating + 0.5)
