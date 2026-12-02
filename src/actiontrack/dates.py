"""Date parsing: meeting dates (ING-014/015) and, later, due phrases (ING-040..053).

Pure functions: values in, values out, no clock and no I/O.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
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


# --------------------------------------------------------------------------
# Due phrases (ING-040..053; D-04, D-21, D-46, D-47, D-48)
# --------------------------------------------------------------------------
_MONTH_WORD = "|".join(sorted(list(MONTHS) + list(MONTH_ABBR), key=len, reverse=True))
_WEEKDAY_WORD = "|".join(sorted(list(WEEKDAYS) + list(WEEKDAY_ABBR), key=len, reverse=True))
_END = r"(?![A-Za-z0-9])"
_MARKER = re.compile(r"\b(by|due|on)\b", re.I)
_TRAILING_BARE = re.compile(r"(?<![A-Za-z0-9])(EOD\s+tomorrow|EOD|today|tomorrow)[\s.!]*$", re.I)

_PHRASES: list[tuple[str, re.Pattern]] = [
    ("iso", re.compile(r"(\d{4})-(\d{2})-(\d{2})" + _END)),
    ("weekday_dmy", re.compile(
        rf"(?:{_WEEKDAY_WORD})\.?,?\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_WORD})(?:\s+(\d{{4}}))?{_END}", re.I)),
    ("weekday_mdy", re.compile(
        rf"(?:{_WEEKDAY_WORD})\.?,?\s+({_MONTH_WORD})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?{_END}", re.I)),
    ("dmy", re.compile(
        rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_WORD})(?:\s+(\d{{4}}))?{_END}", re.I)),
    ("mdy", re.compile(
        rf"({_MONTH_WORD})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?{_END}", re.I)),
    ("next_weekday", re.compile(rf"next\s+({_WEEKDAY_WORD}){_END}", re.I)),
    ("end_of", re.compile(r"end\s+of\s+(?:the\s+)?(next\s+week|week|month)" + _END, re.I)),
    ("mid", re.compile(rf"mid[-\s]+(month|{_MONTH_WORD}){_END}", re.I)),
    ("eod", re.compile(r"EOD(\s+tomorrow)?" + _END, re.I)),
    ("relative", re.compile(r"(today|tomorrow)" + _END, re.I)),
    ("weekday", re.compile(rf"({_WEEKDAY_WORD}){_END}", re.I)),
]


@dataclass(frozen=True)
class Due:
    raw: str          # the recognised phrase as written, marker word included (``by Friday``)
    date: dt.date
    start: int        # span of the phrase in the text it was found in
    end: int


def _month_number(word: str) -> int:
    word = word.lower()
    return MONTHS.get(word) or MONTH_ABBR[word]


def _weekday_number(word: str) -> int:
    word = word.lower()
    return WEEKDAYS[word] if word in WEEKDAYS else WEEKDAY_ABBR[word]


def add_months(day: dt.date, months: int) -> dt.date:
    """``day`` moved by whole months, clamped to the end of a short month."""
    index = day.year * 12 + (day.month - 1) + months
    year, month0 = divmod(index, 12)
    month = month0 + 1
    first_next = dt.date(year + (month == 12), month % 12 + 1, 1)
    last = (first_next - dt.timedelta(days=1)).day
    return dt.date(year, month, min(day.day, last))


def _explicit(day: int, month: int, year: int | None, meeting: dt.date) -> dt.date | None:
    """A written date; without a year it takes the meeting's year (D-48 rollover)."""
    if year is not None:
        return make_date(year, month, day)
    candidate = make_date(meeting.year, month, day)
    if candidate is None:
        return None
    if candidate < add_months(meeting, -6):
        return make_date(meeting.year + 1, month, day)
    return candidate


def _week_monday(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def _resolve(kind: str, m: re.Match, meeting: dt.date) -> dt.date | None:
    if kind == "iso":
        return make_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if kind in ("weekday_dmy", "dmy"):
        year = int(m.group(3)) if m.group(3) else None
        return _explicit(int(m.group(1)), _month_number(m.group(2)), year, meeting)
    if kind in ("weekday_mdy", "mdy"):
        year = int(m.group(3)) if m.group(3) else None
        return _explicit(int(m.group(2)), _month_number(m.group(1)), year, meeting)
    if kind == "next_weekday":
        return _week_monday(meeting) + dt.timedelta(days=7 + _weekday_number(m.group(1)))
    if kind == "weekday":
        delta = (_weekday_number(m.group(1)) - meeting.weekday()) % 7 or 7
        return meeting + dt.timedelta(days=delta)
    if kind == "end_of":
        what = re.sub(r"\s+", " ", m.group(1).lower())
        if what == "month":
            return add_months(meeting.replace(day=1), 1) - dt.timedelta(days=1)
        friday = _week_monday(meeting) + dt.timedelta(days=4)
        if what == "next week":
            return friday + dt.timedelta(days=7)
        return friday + dt.timedelta(days=7) if meeting.weekday() >= 5 else friday
    if kind == "mid":
        word = m.group(1).lower()
        return make_date(meeting.year, meeting.month if word == "month" else _month_number(word), 15)
    if kind == "eod":
        return meeting + dt.timedelta(days=1) if m.group(1) else meeting
    if kind == "relative":
        return meeting + dt.timedelta(days=1) if m.group(1).lower() == "tomorrow" else meeting
    raise AssertionError(kind)  # pragma: no cover


def parse_phrase(text: str, pos: int, meeting: dt.date) -> tuple[dt.date, int] | None:
    """Parse a date phrase starting exactly at ``text[pos]``: (date, end offset) or None."""
    for kind, pattern in _PHRASES:
        m = pattern.match(text, pos)
        if m:
            resolved = _resolve(kind, m, meeting)
            if resolved is not None:
                return resolved, m.end()
    return None


def find_due(text: str, meeting: dt.date) -> Due | None:
    """The due phrase of an item text; with several, the one ending last wins (ING-082).

    A phrase is a marker word (``by``, ``due``, ``on``) followed by a date phrase, or a
    trailing bare ``today`` / ``tomorrow`` / ``EOD`` / ``EOD tomorrow``. ``from``, ``for``
    and ``before`` never introduce one (ING-040..042).
    """
    found: list[Due] = []
    for marker in _MARKER.finditer(text):
        pos = marker.end()
        while pos < len(text) and text[pos] == " ":
            pos += 1
        if pos == marker.end():
            continue  # a marker must be followed by a space
        hit = parse_phrase(text, pos, meeting)
        if hit:
            found.append(Due(text[marker.start():hit[1]], hit[0], marker.start(), hit[1]))
    bare = _TRAILING_BARE.search(text)
    if bare:
        word = bare.group(1)
        hit = parse_phrase(text, bare.start(1), meeting)
        if hit:
            found.append(Due(word, hit[0], bare.start(1), bare.start(1) + len(word)))
    if not found:
        return None
    return max(found, key=lambda d: (d.end, -d.start))


def parse_due_cell(cell: str, meeting: dt.date) -> Due | None:
    """A table Due cell: a date phrase with or without a marker; empty gives None (ING-052)."""
    text = cell.strip()
    if not text:
        return None
    found = find_due(text, meeting)
    if found:
        return Due(text, found.date, 0, len(text))
    hit = parse_phrase(text, 0, meeting)
    if hit and hit[1] == len(text):
        return Due(text, hit[0], 0, len(text))
    return None


def has_unrecognised_due_text(text: str, meeting: dt.date) -> bool:
    """``by``/``due`` followed by text that is not a date, with no due date on the line (ING-086)."""
    if find_due(text, meeting) is not None:
        return False
    return re.search(r"\b(?:by|due)\s+\S", text, re.I) is not None


_SEPARATORS = " \t,-–—"


def clean_task(text: str) -> str:
    """Trim whitespace, then trailing commas and dashes (ING-054)."""
    return text.strip().rstrip(_SEPARATORS).strip()


def strip_due(text: str, due: Due | None) -> str:
    """The task text without the due phrase and the dash/space separator before it."""
    if due is None:
        return clean_task(text)
    before = text[: due.start].rstrip()
    if before and before[-1] in "-–—":
        before = before[:-1].rstrip()
    after = text[due.end:].strip()
    return clean_task(f"{before} {after}" if after else before)
