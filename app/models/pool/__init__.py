"""Pool catalog the API serves read-only.

The scraper imports these from montreal.ca. The API does not create, update, or delete them.
"""

from app.models.pool.opening_hours import OpeningHours, OpeningHoursImport, OpeningHoursPublic
from app.models.pool.pool import Access, ClosureSource, Pool, PoolImport, PoolPublic
from app.models.pool.pool_note import NoteKind, PoolNote, PoolNoteImport, PoolNotePublic
from app.models.pool.pool_type import PoolType, PoolTypeImport, PoolTypePublic
from app.models.pool.region import Region, RegionImport, RegionPublic
from app.models.pool.swim_period import SwimPeriod, SwimPeriodImport, SwimPeriodPublic
from app.models.pool.swim_slot import (
    Audience,
    DayOfWeek,
    Lanes,
    SlotSource,
    SwimSlot,
    SwimSlotImport,
    SwimSlotPublic,
)

__all__ = [
    "Access",
    "Audience",
    "ClosureSource",
    "DayOfWeek",
    "Lanes",
    "NoteKind",
    "OpeningHours",
    "OpeningHoursImport",
    "OpeningHoursPublic",
    "Pool",
    "PoolImport",
    "PoolNote",
    "PoolNoteImport",
    "PoolNotePublic",
    "PoolPublic",
    "PoolType",
    "PoolTypeImport",
    "PoolTypePublic",
    "Region",
    "RegionImport",
    "RegionPublic",
    "SlotSource",
    "SwimPeriod",
    "SwimPeriodImport",
    "SwimPeriodPublic",
    "SwimSlot",
    "SwimSlotImport",
    "SwimSlotPublic",
]
