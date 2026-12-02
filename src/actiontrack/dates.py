"""Date parsing: meeting dates (ING-014/015) and, later, due phrases (ING-040..053).

Pure functions: values in, values out, no clock and no I/O.
"""

from __future__ import annotations

import datetime as dt
import re

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
MONTH_ABBR = {name[:3]: number for name, number in MONTHS.items()}
MONTH_ABBR["sept"] = 9
WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4,
    "saturday": 5, "sunday": 6,
}
WEEKDAY_ABBR = {name[:3]: number for name, number in WEEKDAYS.items()}
WEEKDAY_ABBR.update({"tues": 1, "thur": 3, "thurs": 3})

_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_DMY = re.compile(r"(?:[A-Za-z]+,?\s+)?(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})")


def make_date(year: int, month: int, day: int) -> dt.date | None:
    """A real calendar date, or None (``31 Sep`` does not exist)."""
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_meeting_date(value: str) -> dt.date | None:
    """Parse a ``Date:`` value: ``YYYY-MM-DD``, ``D Month YYYY`` or ``Weekday, D Month YYYY``."""
    text = value.strip()
    m = _ISO.fullmatch(text)
    if m:
        return make_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = _DMY.fullmatch(text)
    if m:
        month = MONTHS.get(m.group(2).lower())
        if month is not None:
            return make_date(int(m.group(3)), month, int(m.group(1)))
    return None


def filename_date(file_name: str) -> dt.date | None:
    """The ISO date at the start of a file name (``2026-10-03-sales.md``), if real."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?!\d)", file_name)
    if m:
        return make_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None
