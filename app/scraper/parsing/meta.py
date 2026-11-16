"""The analytics script on every page: the pool's type code and its borough."""

import json
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

_SECTIONS = re.compile(r"var sections = (\[.*?\]);", re.DOTALL)
_EMITTER = re.compile(r"var emitter = (\{.*?\});", re.DOTALL)
_TYPE_CODE = re.compile(r"lieux\.type\.code=([A-Z0-9]+)")


@dataclass(frozen=True)
class PageMeta:
    pool_type_code: str | None = None  # "PISI" (indoor) or "PIEX" (outdoor)
    pool_type_name: str | None = None
    region_code: str | None = None  # e.g. "RDPPAT"
    region_name: str | None = None


def parse_meta(soup: BeautifulSoup, warnings: list[str]) -> PageMeta:
    script = next(
        (s.string for s in soup.find_all("script") if "var emitter" in (s.string or "")), None
    )
    if script is None:
        warnings.append("analytics script not found: no pool type or borough")
        return PageMeta()
    type_code = type_name = region_code = region_name = None
    try:
        if match := _SECTIONS.search(script):
            for section in json.loads(match[1]):  # breadcrumb: Home > Places > <type>
                if code := _TYPE_CODE.search(section.get("url", "")):
                    type_code, type_name = code[1], section.get("title")
        if match := _EMITTER.search(script):
            emitter = json.loads(match[1])
            region_code, region_name = emitter.get("code"), emitter.get("name")
    except (json.JSONDecodeError, AttributeError) as error:
        warnings.append(f"analytics script not understood: {type(error).__name__}")
    if type_code is None:
        warnings.append("pool type code not found")
    if region_code is None:
        warnings.append("borough code not found")
    return PageMeta(type_code, type_name, region_code or None, region_name or None)
