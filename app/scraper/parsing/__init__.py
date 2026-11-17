"""Turning a montreal.ca pool page into structured data. Pure code: HTML in, ParsedPool out.

Each module reads one part of the page (see ARCHITECTURE.md, "Anatomy of a pool page"):
    jsonld.py     the schema.org block: details and building hours
    meta.py       the analytics script: pool type and borough
    schedules.py  the swim timetable cards
    text.py       alerts and free-text sections
    times.py, audience.py   small text rules used by the above
"""

from bs4 import BeautifulSoup

from app.scraper.parsing.jsonld import find_business, parse_hours
from app.scraper.parsing.meta import parse_meta
from app.scraper.parsing.model import (
    PARSER_VERSION,
    ParsedAlert,
    ParsedHours,
    ParsedPeriod,
    ParsedPool,
    ParsedSlot,
    ParseError,
)
from app.scraper.parsing.schedules import parse_periods
from app.scraper.parsing.text import parse_alerts, parse_free_text

__all__ = [
    "PARSER_VERSION",
    "ParseError",
    "ParsedAlert",
    "ParsedHours",
    "ParsedPeriod",
    "ParsedPool",
    "ParsedSlot",
    "parse_pool_page",
]

KNOWN_TYPES = {"PISI", "PIEX"}
_NOT_A_NUMBER = (TypeError, ValueError)


def parse_pool_page(html: str, source_id: str, source_url: str) -> ParsedPool:
    """Parse one pool page. Raises ParseError if it isn't a pool page at all.

    Anything smaller (an unreadable row, an unknown heading) is skipped and listed in
    `warnings`, so one odd cell never costs us the rest of the page.
    """
    # html.parser is Python's own parser: slower than lxml, but nothing to compile.
    soup = BeautifulSoup(html, "html.parser")
    warnings: list[str] = []
    business = find_business(soup)
    name = (business.get("name") or "").strip()
    if not name:
        raise ParseError("the page's schema.org block has no name")
    page_url = (business.get("url") or "").rstrip("/")
    if page_url and page_url != source_url.rstrip("/"):
        warnings.append(f"the page says its address is {page_url}")
    address = business.get("address") or {}
    geo = business.get("geo") or {}
    meta = parse_meta(soup, warnings)
    if meta.pool_type_code and meta.pool_type_code not in KNOWN_TYPES:
        warnings.append(f"unexpected place type {meta.pool_type_code}")
    return ParsedPool(
        source_id=source_id,
        source_url=source_url,
        name=name,
        pool_type_code=meta.pool_type_code,
        pool_type_name=meta.pool_type_name,
        region_code=meta.region_code,
        region_name=meta.region_name,
        street_address=_clean(address.get("streetAddress")),
        postal_code=_clean(address.get("postalCode")),
        latitude=_number(geo.get("latitude")),
        longitude=_number(geo.get("longitude")),
        phone=_clean(business.get("telephone")),
        image_url=_clean(business.get("image")),
        opening_hours=parse_hours(business, warnings),
        periods=parse_periods(soup, warnings),
        alerts=parse_alerts(soup),
        free_text=parse_free_text(soup),
        warnings=warnings,
    )


def _clean(value: object) -> str | None:
    text = " ".join(str(value).split()) if value is not None else ""
    return text or None


def _number(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except _NOT_A_NUMBER:
        return None
