"""The Google event for one planned swim. No database and no network."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

_PREFIX = {
    "cancelled": "⚠️ Cancelled by the City",
    "removed": "⚠️ No longer on the schedule",
    "pool_closed": "⚠️ Pool closed",
    "partial_closure": "⚠️ Partial closure",
    "changed": "⚠️ Hours changed",
    "shortened": "⚠️ Swim shortened",
}


@dataclass(frozen=True)
class SwimEvent:
    event_id: str
    swim_id: UUID
    title: str
    description: str | None
    location: str | None
    starts_at: datetime
    ends_at: datetime


def event_id_for(swim_id: UUID) -> str:
    """Google event ids allow 0-9 and a-v. A UUID's hex is inside that."""
    return swim_id.hex


def swim_event(
    swim_id: UUID,
    *,
    pool_name: str,
    state: str,
    message: str | None,
    location: str | None,
    starts_at: datetime,
    ends_at: datetime,
) -> SwimEvent:
    if state == "on":
        title = f"Swim · {pool_name}"
        description = None
    else:
        title = _PREFIX.get(state, "⚠️ Swim")
        description = message
    return SwimEvent(
        event_id=event_id_for(swim_id),
        swim_id=swim_id,
        title=title,
        description=description,
        location=location,
        starts_at=starts_at,
        ends_at=ends_at,
    )
