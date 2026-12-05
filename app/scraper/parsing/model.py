"""What the parser produces from one pool page. Plain data: no database, no network."""

import hashlib
import json
from datetime import date, time

from pydantic import BaseModel

from app.models.pool import Audience, DayOfWeek, Lanes

# Bump when parsing rules change, so snapshots parsed by older rules can be found and
# parsed again from their stored HTML.
PARSER_VERSION = 3  # 2: seniors audience; 3: lane swimming is `lanes`, not an audience


class ParseError(Exception):
    """The page doesn't look like a pool page at all (layout change, error page...)."""


class ParsedHours(BaseModel):
    """When the building is open, from the page's JSON-LD."""

    weekday: DayOfWeek | None  # None: applies to every day of the range
    opens: time
    closes: time
    valid_from: date | None = None
    valid_until: date | None = None
    is_closed: bool = False  # schema.org's "closed" marker: opens and closes at 00:00


class ParsedSlot(BaseModel):
    weekday: DayOfWeek
    start_time: time
    end_time: time
    audience: Audience
    audience_label: str  # as written on the page, e.g. "For adults (Ages 16 and over)"
    lanes: Lanes = Lanes.UNKNOWN  # yes under a "For lane swimming" heading
    min_age: int | None = None
    max_age: int | None = None
    is_cancelled: bool = False


class ParsedPeriod(BaseModel):
    activity: str  # the section's heading, e.g. "Open swim"
    label: str  # e.g. "Regular schedule"
    valid_from: date
    valid_until: date | None
    slots: list[ParsedSlot]


class ParsedAlert(BaseModel):
    heading: str
    text: str

    @property
    def is_closure(self) -> bool:
        heading = self.heading.casefold()
        return any(word in heading for word in ("closed", "closure", "fermé", "fermeture"))

    @property
    def sentence(self) -> str:
        return f"{self.heading}: {self.text}" if self.text else self.heading


class ParsedPool(BaseModel):
    source_id: str
    source_url: str
    name: str
    pool_type_code: str | None
    pool_type_name: str | None
    region_code: str | None
    region_name: str | None
    street_address: str | None
    postal_code: str | None
    latitude: float | None
    longitude: float | None
    phone: str | None
    image_url: str | None
    opening_hours: list[ParsedHours]
    periods: list[ParsedPeriod]
    alerts: list[ParsedAlert]
    # Sections a person has to read (description, fees, rules, notes above a timetable),
    # by name. This is what the model is asked about later.
    free_text: dict[str, str]
    # Things the parser skipped or couldn't classify. Never part of a fingerprint.
    warnings: list[str] = []

    @property
    def data_hash(self) -> str:
        """Fingerprint of the structured data. A change means: import again."""
        return _fingerprint(self.model_dump(mode="json", exclude={"free_text", "warnings"}))

    @property
    def notes_hash(self) -> str:
        """Fingerprint of the text a model has to read. A change means: ask the model again."""
        return _fingerprint(self.model_dump(mode="json", include={"free_text", "alerts"}))

    @property
    def content_hash(self) -> str:
        """Identifies this version of the page as a whole."""
        return _fingerprint([self.data_hash, self.notes_hash])

    @property
    def notes_text(self) -> str:
        """The free text as one readable block."""
        parts = [f"[alert] {alert.sentence}" for alert in self.alerts]
        parts += [f"[{name}]\n{text}" for name, text in self.free_text.items()]
        return "\n\n".join(parts)

    @property
    def slot_count(self) -> int:
        return sum(len(period.slots) for period in self.periods)


def _fingerprint(value: object) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
