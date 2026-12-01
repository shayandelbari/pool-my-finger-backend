"""Column helpers shared by the table models."""

import re
from datetime import UTC, datetime
from enum import StrEnum

import sqlalchemy as sa


def utc_now() -> datetime:
    """The current time, timezone-aware in UTC.

    SQLModel stores `datetime` fields as timestamptz and rejects naive datetimes,
    so every default timestamp comes from here.
    """
    return datetime.now(UTC)


def string_enum(enum_class: type[StrEnum], length: int = 20) -> sa.Enum:
    """Store a StrEnum as a plain VARCHAR holding its values ("queued", not "QUEUED").

    SQLModel's default is a native Postgres ENUM type, and adding a value to one of
    those later needs a hand-written migration. validate_strings rejects values outside
    the enum before they reach the database, and a CHECK named `ck_<enum_name>` (e.g.
    `ck_buddy_status`) refuses them in the database too, for writes that skip Python.
    Adding a value means a migration that replaces that CHECK.
    """
    return sa.Enum(
        enum_class,
        native_enum=False,
        length=length,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
        create_constraint=True,
        name=check_name(enum_class),
    )


def check_name(enum_class: type[StrEnum]) -> str:
    """The CHECK name for an enum column: `BuddyStatus` -> `ck_buddy_status`."""
    return "ck_" + re.sub(r"(?<!^)(?=[A-Z])", "_", enum_class.__name__).lower()
