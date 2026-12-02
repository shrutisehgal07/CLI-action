"""The only module that reads the system clock (plan P-06).

Logic never calls ``date.today()`` or ``datetime.now()`` itself: "today" is
injected through ``--today`` and audit timestamps go through ``now()``, which
tests stub.
"""

from __future__ import annotations

import datetime as _dt


def parse_iso_date(text: str) -> _dt.date:
    """Parse a strict ``YYYY-MM-DD`` date; raise ``ValueError`` otherwise."""
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        raise ValueError(text)
    return _dt.date.fromisoformat(text)


def today(value: str | None) -> _dt.date:
    """Return the injected ``--today`` date, or the system date when absent."""
    if value is not None:
        return parse_iso_date(value)
    return _dt.date.today()


def now() -> str:
    """Audit timestamp, ISO 8601 to the second (``YYYY-MM-DDTHH:MM:SS``)."""
    return _dt.datetime.now().replace(microsecond=0).isoformat()
