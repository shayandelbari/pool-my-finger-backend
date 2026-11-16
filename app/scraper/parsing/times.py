"""Clock times as montreal.ca writes them: "7:30 pm", "12:00 pm", "10 a.m.", "noon"."""

import re
from datetime import time

_CLOCK = re.compile(r"^(\d{1,2})(?:[:h](\d{2}))?\s*([ap])\.?\s*m\.?$", re.IGNORECASE)


def parse_clock(text: str) -> time:
    cleaned = " ".join(text.split()).strip().lower()
    if cleaned == "noon":
        return time(12, 0)
    if cleaned == "midnight":
        return time(0, 0)
    match = _CLOCK.match(cleaned)
    if match is None:
        raise ValueError(f"not a clock time: {text!r}")
    hour, minute, half = int(match[1]), int(match[2] or 0), match[3].lower()
    if not (1 <= hour <= 12 and minute < 60):
        raise ValueError(f"not a clock time: {text!r}")
    if half == "a":
        hour = 0 if hour == 12 else hour  # 12:15 am is 00:15
    else:
        hour = 12 if hour == 12 else hour + 12  # 12:15 pm is 12:15
    return time(hour, minute)
