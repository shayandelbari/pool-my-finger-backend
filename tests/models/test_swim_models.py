"""The user-owned tables for buddies, planned swims, logged swims, goals and C.Flo."""

from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlmodel import Session

from app.models._columns import utc_now
from app.models.user import (
    BuddyStatus,
    CalendarState,
    CFlo,
    Goal,
    GoalType,
    InviteStatus,
    Profile,
    ScheduledSwim,
    ScheduledSwimInvite,
    ScheduledSwimSeries,
    SwimBuddy,
    SwimGroup,
    SwimSession,
)
from tests.models.test_user_models import add_auth_user

ADA = UUID("00000000-0000-0000-0000-000000000001")
BEN = UUID("00000000-0000-0000-0000-000000000002")
MONDAY = date(2026, 11, 23)


def add_profiles(session: Session) -> None:
    add_auth_user(session, ADA)
    add_auth_user(session, BEN)
    session.add(Profile(id=ADA, username="ada", timezone="America/Toronto"))
    session.add(Profile(id=BEN, username="ben", timezone="America/Toronto"))
    session.commit()


def foreign_key(model: type, column: str, target: str | None = None) -> sa.ForeignKey:
    keys = model.__table__.c[column].foreign_keys  # type: ignore[attr-defined]
    if target is None:
        (key,) = keys
        return key
    return next(key for key in keys if key.target_fullname == target)


def constraint_names(model: type) -> set[str]:
    return {c.name for c in model.__table__.constraints if c.name}  # type: ignore[attr-defined]


def test_a_buddy_pair_is_stored_in_order(session: Session):
    add_profiles(session)
    buddy = SwimBuddy(id=uuid4(), user_low_id=ADA, user_high_id=BEN, requested_by=BEN)
    session.add(buddy)
    session.commit()

    assert buddy.status is BuddyStatus.PENDING
    assert buddy.declined_count == 0
    assert buddy.blocked_by is None
    assert buddy.requested_at.tzinfo is not None


def test_a_buddy_pair_out_of_order_is_refused(session: Session):
    add_profiles(session)
    session.add(SwimBuddy(id=uuid4(), user_low_id=BEN, user_high_id=ADA, requested_by=ADA))

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_a_profile_cannot_be_buddies_with_itself(session: Session):
    add_profiles(session)
    session.add(SwimBuddy(id=uuid4(), user_low_id=ADA, user_high_id=ADA, requested_by=ADA))

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_buddies_go_with_either_profile():
    assert foreign_key(SwimBuddy, "user_low_id").ondelete == "CASCADE"
    assert foreign_key(SwimBuddy, "user_high_id").ondelete == "CASCADE"


def test_planned_swims_point_at_a_slot_that_cannot_be_deleted_under_them():
    for model in (ScheduledSwim, ScheduledSwimSeries, SwimGroup):
        assert foreign_key(model, "slot_id").target_fullname == "swim_slot.id"
        assert foreign_key(model, "slot_id").ondelete == "RESTRICT"
    assert foreign_key(ScheduledSwim, "profile_id", "profile.id").ondelete == "CASCADE"
    assert "uq_scheduled_swim_profile_slot_date" in constraint_names(ScheduledSwim)
    assert "uq_swim_group_slot_date" in constraint_names(SwimGroup)


def test_a_series_belongs_to_the_same_user_as_its_swims():
    assert "fk_scheduled_swim_series_same_user" in constraint_names(ScheduledSwim)
    assert "uq_scheduled_swim_series_profile" in constraint_names(ScheduledSwimSeries)
    assert foreign_key(ScheduledSwim, "invited_from_id").ondelete == "SET NULL"
    assert foreign_key(ScheduledSwim, "group_id").target_fullname == "swim_group.id"


def test_new_planned_swim_has_no_calendar_event():
    start = utc_now()
    swim = ScheduledSwim(
        id=uuid4(),
        profile_id=ADA,
        slot_id=1,
        on_date=MONDAY,
        starts_at=start,
        ends_at=start + timedelta(hours=1),
    )

    assert swim.calendar_state is CalendarState.NONE
    assert swim.series_id is None and swim.group_id is None
    assert "status" not in ScheduledSwim.__table__.c  # type: ignore[attr-defined]
    assert "reminder_minutes_before" not in ScheduledSwim.__table__.c  # type: ignore[attr-defined]


def test_an_invite_goes_from_a_swim_to_a_buddy_connection_once():
    assert foreign_key(ScheduledSwimInvite, "scheduled_swim_id").ondelete == "CASCADE"
    assert foreign_key(ScheduledSwimInvite, "swim_buddy_id").target_fullname == "swim_buddy.id"
    assert "uq_scheduled_swim_invite_swim_buddy" in constraint_names(ScheduledSwimInvite)
    invite = ScheduledSwimInvite(id=uuid4(), scheduled_swim_id=uuid4(), swim_buddy_id=uuid4())
    assert invite.status is InviteStatus.INVITED
    assert type(ScheduledSwimInvite.__table__.c.id.type) is sa.Uuid  # type: ignore[attr-defined]


def make_session(**fields: object) -> SwimSession:
    return SwimSession(id=uuid4(), profile_id=ADA, started_at=utc_now(), **fields)


def test_logged_swim_keeps_totals_and_an_empty_workout():
    swim = make_session()

    assert swim.pool_length_meters == 25
    assert swim.is_health_kit is False
    assert swim.total_meters == 0 and swim.total_seconds == 0
    assert swim.workout == {"version": 1, "items": []}
    assert foreign_key(SwimSession, "pool_id").ondelete == "RESTRICT"
    assert "fk_swim_session_scheduled_swim_same_user" in constraint_names(SwimSession)
    assert "uq_swim_session_scheduled_swim" in constraint_names(SwimSession)


def test_logged_swim_has_a_catalog_pool_or_another_pool_or_neither(session: Session):
    add_profiles(session)
    session.add(make_session())
    session.add(make_session(other_pool_name="Hotel pool"))
    session.commit()

    assert "ck_swim_session_one_pool" in constraint_names(SwimSession)


def test_a_goal_is_a_new_row_and_no_goal_has_no_value(session: Session):
    add_profiles(session)
    goal = Goal(
        id=uuid4(), profile_id=ADA, type=GoalType.FREQUENCY, goal_value=3, effective_at=MONDAY
    )
    session.add(goal)
    session.commit()

    assert goal.created_at.tzinfo is not None
    session.add(Goal(id=uuid4(), profile_id=ADA, type=GoalType.NO_GOAL, effective_at=MONDAY))
    session.commit()


def test_a_goal_value_must_match_its_type(session: Session):
    add_profiles(session)
    session.add(
        Goal(id=uuid4(), profile_id=ADA, type=GoalType.NO_GOAL, goal_value=3, effective_at=MONDAY)
    )

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_goal_types_are_the_agreed_names():
    assert [goal_type.value for goal_type in GoalType] == [
        "frequency",
        "distance_meters",
        "time_mins",
        "no_goal",
    ]


def test_one_cflo_row_per_profile_per_week(session: Session):
    add_profiles(session)
    session.add(CFlo(id=uuid4(), profile_id=ADA, week_start=MONDAY, score=None))
    session.add(CFlo(id=uuid4(), profile_id=ADA, week_start=MONDAY + timedelta(days=7), score=4))
    session.commit()

    session.add(CFlo(id=uuid4(), profile_id=ADA, week_start=MONDAY, score=1))
    with pytest.raises(sa.exc.IntegrityError):
        session.commit()


def test_goals_and_scores_go_with_their_profile():
    assert foreign_key(Goal, "profile_id").ondelete == "CASCADE"
    assert foreign_key(CFlo, "profile_id").ondelete == "CASCADE"
    assert foreign_key(CFlo, "goal_id").ondelete == "RESTRICT"
