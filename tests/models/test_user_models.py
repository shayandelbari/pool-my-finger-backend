from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlmodel import Session

from app.models.user.profile import Profile, ProfileCreate, ProfileUpdate

PROFILE_ID = UUID("00000000-0000-0000-0000-000000000001")


def add_auth_user(session: Session, user_id: UUID) -> None:
    session.execute(sa.text("INSERT INTO auth.users (id) VALUES (:id)"), {"id": user_id.hex})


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


def test_profile_id_is_the_auth_user():
    column = Profile.__table__.c.id  # type: ignore[attr-defined]
    key = next(iter(column.foreign_keys))

    assert type(column.type) is sa.Uuid
    assert key.target_fullname == "auth.users.id"
    assert key.ondelete == "CASCADE"
    assert key.name == "fk_profile_auth_user"


def test_home_region_is_optional_and_is_not_deleted_with_a_profile():
    column = Profile.__table__.c.home_region_id  # type: ignore[attr-defined]
    key = foreign_key(Profile, "home_region_id")

    assert column.nullable is True
    assert key.target_fullname == "region.id"
    assert key.ondelete == "RESTRICT"


def test_new_profile_timestamp_is_timezone_aware(session: Session):
    add_auth_user(session, PROFILE_ID)
    profile = make_profile()
    session.add(profile)
    session.commit()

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


def test_profile_has_no_avatar_and_display_name_is_optional():
    columns = Profile.__table__.c  # type: ignore[attr-defined]

    assert "avatar_url" not in columns
    assert columns.display_name.nullable is True
    assert "avatar_url" not in ProfileUpdate.model_fields


def test_usernames_are_unique_ignoring_case(session: Session):
    add_auth_user(session, PROFILE_ID)
    other = UUID("00000000-0000-0000-0000-000000000002")
    add_auth_user(session, other)
    session.add(make_profile())
    session.commit()
    session.add(Profile(id=other, username="ADA", timezone="America/Toronto"))

    with pytest.raises(sa.exc.IntegrityError):
        session.commit()
