"""The user-owned tables added on 2026-11-23: buddies, planned swims, logged swims, goals
and C.Flo. Reasoning: docs/model-changes.md."""

from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlmodel import Session, select

from app.models._columns import utc_now
from app.models.user import (
    BuddyStatus,
    CFlo,
    Goal,
    GoalType,
    InviteStatus,
    Profile,
    ScheduledSwim,
    ScheduledSwimInvite,
    ScheduledSwimSeries,
    ScheduledSwimStatus,
    Stroke,
    SwimBuddy,
    SwimExercise,
    SwimSession,
    SwimSet,
    SwimSetRest,
)

ADA = UUID("00000000-0000-0000-0000-000000000001")
BEN = UUID("00000000-0000-0000-0000-000000000002")
MONDAY = date(2026, 11, 23)


def add_profiles(session: Session) -> None:
    session.add(Profile(id=ADA, username="ada", timezone="America/Toronto"))
    session.add(Profile(id=BEN, username="ben", timezone="America/Toronto"))
    session.commit()


def foreign_key(model: type, column: str) -> sa.ForeignKey:
    (key,) = model.__table__.c[column].foreign_keys  # type: ignore[attr-defined]
    return key


def constraint_names(model: type) -> set[str]:
    return {c.name for c in model.__table__.constraints if c.name}  # type: ignore[attr-defined]


# --- Swim Buddies -----------------------------------------------------------------------


def test_new_buddy_request_is_pending_with_no_declines(session: Session):
    add_profiles(session)
    buddy = SwimBuddy(requester_id=ADA, addressee_id=BEN)
    session.add(buddy)
    session.commit()

    assert buddy.status is BuddyStatus.PENDING
    assert buddy.declined_count == 0
    assert buddy.requested_at.tzinfo is not None
    assert buddy.responded_at is None


def test_a_profile_cannot_be_its_own_buddy(session: Session):
    add_profiles(session)
    session.add(SwimBuddy(requester_id=ADA, addressee_id=ADA))

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_buddies_go_with_either_profile():
    assert foreign_key(SwimBuddy, "requester_id").ondelete == "CASCADE"
    assert foreign_key(SwimBuddy, "addressee_id").ondelete == "CASCADE"


# --- Planned swims ----------------------------------------------------------------------


def test_planned_swims_point_at_a_slot_that_cannot_be_deleted_under_them():
    for model in (ScheduledSwim, ScheduledSwimSeries):
        assert foreign_key(model, "slot_id").target_fullname == "swim_slot.id"
        assert foreign_key(model, "slot_id").ondelete == "RESTRICT"
        assert foreign_key(model, "profile_id").ondelete == "CASCADE"


def test_planned_swim_links_to_its_series_and_group():
    assert foreign_key(ScheduledSwim, "series_id").ondelete == "SET NULL"
    assert foreign_key(ScheduledSwim, "invited_from_id").target_fullname == "scheduled_swim.id"
    assert foreign_key(ScheduledSwim, "group_root_id").target_fullname == "scheduled_swim.id"
    assert {"ck_scheduled_swim_ends_after_start", "ck_scheduled_swim_reminder_positive"} <= (
        constraint_names(ScheduledSwim)
    )


def test_new_planned_swim_is_planned_with_no_reminder():
    start = utc_now()
    swim = ScheduledSwim(
        profile_id=ADA, slot_id=1, starts_at=start, ends_at=start + timedelta(hours=1)
    )

    assert swim.status is ScheduledSwimStatus.PLANNED
    assert swim.reminder_minutes_before is None
    assert swim.series_id is None and swim.group_root_id is None


def test_an_invite_goes_from_a_swim_to_a_buddy_connection_once():
    assert foreign_key(ScheduledSwimInvite, "scheduled_swim_id").ondelete == "CASCADE"
    assert foreign_key(ScheduledSwimInvite, "swim_buddy_id").target_fullname == "swim_buddy.id"
    assert "uq_scheduled_swim_invite_swim_buddy" in constraint_names(ScheduledSwimInvite)
    invite = ScheduledSwimInvite(scheduled_swim_id=1, swim_buddy_id=1)
    assert invite.status is InviteStatus.INVITED


# --- Logged swims -----------------------------------------------------------------------


def make_session(**fields: object) -> SwimSession:
    return SwimSession(id=uuid4(), profile_id=ADA, started_at=utc_now(), **fields)


def test_logged_swim_id_is_a_uuid_and_defaults_match_the_app():
    swim = make_session()

    assert type(SwimSession.__table__.c.id.type) is sa.Uuid  # type: ignore[attr-defined]
    assert swim.pool_length_meters == 25
    assert swim.is_health_kit is False
    assert foreign_key(SwimSession, "pool_id").ondelete == "RESTRICT"
    assert foreign_key(SwimSession, "scheduled_swim_id").ondelete == "SET NULL"
    assert SwimSession.__table__.c.scheduled_swim_id.unique is True  # type: ignore[attr-defined]


def test_logged_swim_has_a_catalog_pool_or_another_pool_or_neither(session: Session):
    add_profiles(session)
    session.add(make_session())
    session.add(make_session(other_pool_name="Hotel pool"))
    session.commit()

    # Both at once is refused (a catalog pool would need the whole catalog chain here).
    assert "ck_swim_session_one_pool" in constraint_names(SwimSession)


def add_workout(session: Session) -> SwimSession:
    add_profiles(session)
    swim = make_session()
    session.add(swim)
    session.flush()
    session.add(
        SwimExercise(session_id=swim.id, position=0, distance_meters=400, rest_after_seconds=60)
    )
    swim_set = SwimSet(session_id=swim.id, position=1, rounds=3)
    session.add(swim_set)
    session.flush()
    session.add(
        SwimExercise(
            session_id=swim.id,
            set_id=swim_set.id,
            position=0,
            stroke=Stroke.KICK,
            duration_seconds=70,
        )
    )
    session.add(SwimSetRest(set_id=swim_set.id, position=1, seconds=20))
    session.commit()
    return swim


def test_workout_is_deleted_with_its_swim(session: Session):
    swim = add_workout(session)

    session.delete(swim)
    session.commit()

    assert session.exec(select(SwimExercise)).all() == []
    assert session.exec(select(SwimSet)).all() == []
    assert session.exec(select(SwimSetRest)).all() == []


def test_new_exercise_is_mixed_and_swum_once():
    exercise = SwimExercise(session_id=uuid4(), position=0, distance_meters=100)

    assert exercise.stroke is Stroke.MIXED
    assert exercise.repeat_count == 1


@pytest.mark.parametrize(
    "fields",
    [
        {},  # neither a distance nor a time
        {"distance_meters": 100, "repeat_count": 0},
        {"distance_meters": 100, "repeat_count": 51},
    ],
)
def test_exercise_needs_a_distance_or_time_and_1_to_50_repeats(session: Session, fields: dict):
    add_profiles(session)
    swim = make_session()
    session.add(swim)
    session.commit()
    session.add(SwimExercise(session_id=swim.id, position=0, **fields))

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_exercise_inside_a_set_has_no_rest_of_its_own(session: Session):
    swim = add_workout(session)
    (swim_set,) = session.exec(select(SwimSet)).all()
    session.add(
        SwimExercise(
            session_id=swim.id,
            set_id=swim_set.id,
            position=2,
            distance_meters=50,
            rest_after_seconds=10,
        )
    )

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


@pytest.mark.parametrize("rounds", [0, 51])
def test_set_has_1_to_50_rounds(session: Session, rounds: int):
    add_profiles(session)
    swim = make_session()
    session.add(swim)
    session.commit()
    session.add(SwimSet(session_id=swim.id, position=0, rounds=rounds))

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


# --- Goals and C.Flo --------------------------------------------------------------------


def test_one_goal_row_per_profile_per_week(session: Session):
    add_profiles(session)
    goal = Goal(profile_id=ADA, week_start=MONDAY, type=GoalType.FREQUENCY, goal_value=3)
    session.add(goal)
    session.commit()

    assert goal.value_achieved is None
    session.add(Goal(profile_id=ADA, week_start=MONDAY, type=GoalType.TIME_MINS, goal_value=90))
    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_goal_types_are_the_agreed_names():
    assert [t.value for t in GoalType] == ["frequency", "distance_meters", "time_mins"]


def test_one_cflo_score_per_profile_per_week(session: Session):
    add_profiles(session)
    session.add(CFlo(profile_id=ADA, week_start=MONDAY, score=1012))
    session.add(CFlo(profile_id=ADA, week_start=MONDAY + timedelta(days=7), score=1020))
    session.commit()

    session.add(CFlo(profile_id=ADA, week_start=MONDAY, score=990))
    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_goals_and_scores_go_with_their_profile():
    assert foreign_key(Goal, "profile_id").ondelete == "CASCADE"
    assert foreign_key(CFlo, "profile_id").ondelete == "CASCADE"
