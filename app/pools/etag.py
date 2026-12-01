"""ETag for a catalog response.

The tag is a hash of the canonical JSON, so it changes when the body changes:
an import, or a new Montréal day entering the window. Each URL has its own tag
because each URL has its own body.
"""

import hashlib
import json
from typing import Any


def entity_tag(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return f'"{hashlib.sha256(raw.encode()).hexdigest()}"'


def matches(header: str | None, tag: str) -> bool:
    if header is None or header.strip() == "":
        return False
    if header.strip() == "*":
        return True
    wanted = _normalize(tag)
    return any(_normalize(part) == wanted for part in header.split(","))


def _normalize(value: str) -> str:
    text = value.strip()
    if text.startswith("W/"):
        text = text[2:].strip()
    return text
