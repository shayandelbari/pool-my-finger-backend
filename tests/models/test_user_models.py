from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlmodel import Session

from app.models.user import user_schedule as schedule_module
from app.models.user.profile import Profile, ProfileCreate, ProfileUpdate
from app.models.user.user_schedule import UserSchedule

PROFILE_ID = UUID("00000000-0000-0000-0000-000000000001")


def make_profile() -> Profile:
    return Profile(
        id=PROFILE_ID,
        username="ada",
        display_name="Ada",
        timezone="America/Toronto",
    )


def foreign_key(model: type, column: str) -> sa.ForeignKey:
    (key,) = model.__table__.c[column].foreign_keys  # type: ignore[attr-defined]
    return key


def test_profile_id_is_a_uuid_with_no_foreign_key():
    column = Profile.__table__.c.id  # type: ignore[attr-defined]

    assert type(column.type) is sa.Uuid
    assert column.foreign_keys == set()


def test_home_region_is_optional_and_is_not_deleted_with_a_profile():
    column = Profile.__table__.c.home_region_id  # type: ignore[attr-defined]
    key = foreign_key(Profile, "home_region_id")

    assert column.nullable is True
    assert key.target_fullname == "region.id"
    assert key.ondelete == "RESTRICT"


def test_user_schedule_is_deleted_with_its_profile():
    column = UserSchedule.__table__.c.profile_id  # type: ignore[attr-defined]
    key = foreign_key(UserSchedule, "profile_id")

    assert column.unique is True
    assert type(UserSchedule.__table__.c.id.type) is sa.BigInteger  # type: ignore[attr-defined]
    assert key.target_fullname == "profile.id"
    assert key.ondelete == "CASCADE"


def test_new_profile_timestamp_is_timezone_aware():
    profile = make_profile()

    assert profile.created_at.tzinfo is not None
    assert profile.home_region_id is None


def test_profile_create_is_what_the_client_sends():
    assert set(ProfileCreate.model_fields) == {
        "username",
        "display_name",
        "home_region_id",
        "timezone",
    }


def test_profile_update_fields_are_all_optional():
    assert ProfileUpdate.model_fields
    assert all(not field.is_required() for field in ProfileUpdate.model_fields.values())


def test_user_schedule_has_no_create_or_update_model():
    assert not hasattr(schedule_module, "UserScheduleCreate")
    assert not hasattr(schedule_module, "UserScheduleUpdate")


def test_profile_has_no_avatar_and_display_name_is_optional():
    columns = Profile.__table__.c  # type: ignore[attr-defined]

    assert "avatar_url" not in columns
    assert columns.display_name.nullable is True
    assert "avatar_url" not in ProfileUpdate.model_fields


def test_usernames_are_unique_ignoring_case(session: Session):
    session.add(make_profile())
    session.commit()
    session.add(
        Profile(
            id=UUID("00000000-0000-0000-0000-000000000002"),
            username="ADA",
            timezone="America/Toronto",
        )
    )

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()
