"""Column helpers shared by the table models."""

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
    those later needs a hand-written migration. A VARCHAR needs no migration, and
    validate_strings rejects values outside the enum before they reach the database.
    """
    return sa.Enum(
        enum_class,
        native_enum=False,
        length=length,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )
