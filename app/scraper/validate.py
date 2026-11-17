"""Does a parsed page make sense? Pure code.

The parser reports what it found; this decides whether that is safe to put in front of
users. Anything listed here holds the page back from import, so a parser bug or a
half-published page never replaces good data with bad.
"""

from app.scraper.parsing import ParsedPool

# Montreal island and its near surroundings.
LATITUDE = (45.3, 45.8)
LONGITUDE = (-74.1, -73.3)
# Below this many slots, "lost more than half" is just noise.
MIN_SLOTS_FOR_REGRESSION = 4

# What the app can't do without. The postal code isn't here: some pages publish none
# (docs/model-changes.md, 2026-11-17), and the coordinates are enough to find the pool.
_REQUIRED = {
    "street_address": "address",
    "latitude": "latitude",
    "longitude": "longitude",
    "region_code": "borough",
    "pool_type_code": "pool type",
}


def problems_for_import(parsed: ParsedPool, previous_slot_count: int | None = None) -> list[str]:
    """Reasons not to import this page. An empty list means it's fine.

    previous_slot_count is how many timetable slots the pool has in the catalog now
    (None for a pool that was never imported).
    """
    problems = [
        f"the page has no {label}"
        for field, label in _REQUIRED.items()
        if getattr(parsed, field) is None
    ]
    if parsed.latitude is not None and not LATITUDE[0] <= parsed.latitude <= LATITUDE[1]:
        problems.append(f"latitude {parsed.latitude} is not in Montreal")
    if parsed.longitude is not None and not LONGITUDE[0] <= parsed.longitude <= LONGITUDE[1]:
        problems.append(f"longitude {parsed.longitude} is not in Montreal")
    for period in parsed.periods:
        where = f"{period.activity} / {period.label or period.valid_from}"
        if period.valid_until is not None and period.valid_until < period.valid_from:
            problems.append(f"{where}: ends {period.valid_until}, before it starts")
        for slot in period.slots:
            if slot.end_time <= slot.start_time:
                problems.append(
                    f"{where}: {slot.weekday.value} slot ends at {slot.end_time:%H:%M}, "
                    f"not after its start {slot.start_time:%H:%M}"
                )
            if (
                slot.min_age is not None
                and slot.max_age is not None
                and slot.min_age > slot.max_age
            ):
                problems.append(f"{where}: ages {slot.min_age} to {slot.max_age}")
    closed = any(alert.is_closure for alert in parsed.alerts)
    if (
        previous_slot_count is not None
        and previous_slot_count >= MIN_SLOTS_FOR_REGRESSION
        and parsed.slot_count < previous_slot_count / 2
        and not closed  # a pool that announces a closure may well drop its timetable
    ):
        problems.append(
            f"timetable shrank from {previous_slot_count} slots to {parsed.slot_count}: "
            "parser problem or a half-published page?"
        )
    return problems
