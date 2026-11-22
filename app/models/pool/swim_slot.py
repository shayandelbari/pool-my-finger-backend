from datetime import datetime, time
from enum import StrEnum

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum


class DayOfWeek(StrEnum):
    SUNDAY = "sunday"
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"


class Audience(StrEnum):
    EVERYONE = "everyone"
    ADULTS = "adults"
    FAMILIES = "families"
    CHILDREN = "children"
    LANE_SWIMMING = "lane_swimming"
    SENIORS = "seniors"
    OTHER = "other"


class SlotSource(StrEnum):
    PAGE = "page"
    LLM = "llm"


class SwimSlotBase(SQLModel):
    period_id: int = Field(
        foreign_key="swim_period.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    weekday: DayOfWeek = Field(sa_type=string_enum(DayOfWeek))
    start_time: time
    end_time: time
    audience: Audience = Field(sa_type=string_enum(Audience))
    audience_label: str = Field(sa_type=sa.Text)
    min_age: int | None = Field(default=None, sa_type=sa.SmallInteger)
    max_age: int | None = Field(default=None, sa_type=sa.SmallInteger)
    is_cancelled: bool = False
    lane_count: int | None = Field(default=None, sa_type=sa.SmallInteger)
    source: SlotSource = Field(sa_type=string_enum(SlotSource))
    # The city's sentence about something that may stop this slot from running, such as
    # a partial closure that affects lane swimming. Shown as a small flag on the slot.
    notice: str | None = Field(default=None, sa_type=sa.Text)


class SwimSlot(SwimSlotBase, table=True):
    """A weekly swim window for one audience. It can be cancelled without being deleted.

    Its id stays the same across imports while the page lists the same window (matched on
    period, weekday, times, audience label and source), because planned swims point at it.
    """

    __tablename__ = "swim_slot"
    __table_args__ = (
        sa.UniqueConstraint(
            "period_id",
            "weekday",
            "start_time",
            "end_time",
            "audience_label",
            "source",
            name="uq_swim_slot_key",
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # When the page (or, for lane slots read by the model, its text) stopped listing this
    # window. Set instead of deleting; cleared if it comes back.
    removed_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))


class SwimSlotPublic(SwimSlotBase):
    id: int


class SwimSlotImport(SwimSlotBase):
    """What the scraper writes for one weekly swim window."""
