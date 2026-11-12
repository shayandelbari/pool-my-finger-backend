from datetime import date, time

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum
from app.models.pool.swim_slot import DayOfWeek


class OpeningHoursBase(SQLModel):
    pool_id: int = Field(
        foreign_key="pool.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    weekday: DayOfWeek | None = Field(default=None, sa_type=string_enum(DayOfWeek))
    opens: time
    closes: time
    valid_from: date | None = None
    valid_until: date | None = None
    is_closed: bool = False


class OpeningHours(OpeningHoursBase, table=True):
    """When the building is open, including ranges where it is closed.

    These come from the page's structured hours, not from the swim timetable.
    """

    __tablename__ = "opening_hours"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # Integer, not bigint: page_snapshot.id is an integer.
    source_snapshot_id: int = Field(
        foreign_key="page_snapshot.id", sa_type=sa.Integer, ondelete="RESTRICT", index=True
    )


class OpeningHoursPublic(OpeningHoursBase):
    id: int


class OpeningHoursImport(OpeningHoursBase):
    """What the scraper writes for one opening-hours row."""

    source_snapshot_id: int
