"""Response shapes for the public catalog routes.

These are not tables. The scraper keeps writing `Pool` and `PoolPublic`; the API
builds these from the rows. Field names match docs/contract/api-contract.md.
"""

from datetime import date, datetime, time
from enum import StrEnum

from pydantic import BaseModel

from app.models.pool.pool import Access, ClosureSource
from app.models.pool.pool_note import NoteKind
from app.models.pool.swim_slot import DayOfWeek, SlotSource


class WireAudience(StrEnum):
    """Audiences on the wire. Lane swimming is `lanes`, not an audience."""

    EVERYONE = "everyone"
    ADULTS = "adults"
    FAMILIES = "families"
    CHILDREN = "children"
    SENIORS = "seniors"
    OTHER = "other"


class Lanes(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class SessionState(StrEnum):
    ON = "on"
    CANCELLED = "cancelled"
    POOL_CLOSED = "pool_closed"
    PARTIAL_CLOSURE = "partial_closure"
    CHANGED = "changed"


class RegionOut(BaseModel):
    id: int
    code: str
    name: str


class PoolTypeOut(BaseModel):
    code: str
    name: str


class ClosureOut(BaseModel):
    notice: str
    source: ClosureSource


class SessionOut(BaseModel):
    slot_id: int
    start_time: time
    end_time: time
    audience: WireAudience
    lanes: Lanes
    audience_label: str
    min_age: int | None
    max_age: int | None
    lane_count: int | None
    state: SessionState
    notice: str | None
    original_start_time: time | None
    original_end_time: time | None
    source: SlotSource


class PoolDayOut(BaseModel):
    date: date
    weekday: DayOfWeek
    closed: bool
    notice: str | None
    sessions: list[SessionOut]


class OpeningHoursOut(BaseModel):
    weekday: DayOfWeek | None
    opens: time
    closes: time
    valid_from: date | None
    valid_until: date | None
    is_closed: bool


class SwimSlotOut(BaseModel):
    id: int
    weekday: DayOfWeek
    start_time: time
    end_time: time
    audience: WireAudience
    lanes: Lanes
    audience_label: str
    min_age: int | None
    max_age: int | None
    lane_count: int | None


class SwimPeriodOut(BaseModel):
    id: int
    activity: str
    label: str
    valid_from: date
    valid_until: date | None
    slots: list[SwimSlotOut]


class PoolNoteOut(BaseModel):
    id: int
    kind: NoteKind
    text: str
    language: str
    possibly_stale: bool
    needs_review: bool


class UpcomingOut(BaseModel):
    date: date
    state: SessionState
    notice: str


class PoolOut(BaseModel):
    id: int
    source_id: str
    name: str
    source_url: str
    region: RegionOut
    pool_type: PoolTypeOut
    street_address: str
    postal_code: str | None
    latitude: float
    longitude: float
    phone: str | None
    access: Access
    fees_note: str | None
    external_schedule_url: str | None
    closure: ClosureOut | None
    last_verified_at: datetime
    days: list[PoolDayOut]


class PoolDetailOut(PoolOut):
    opening_hours: list[OpeningHoursOut]
    periods: list[SwimPeriodOut]
    notes: list[PoolNoteOut]
    upcoming: list[UpcomingOut]
