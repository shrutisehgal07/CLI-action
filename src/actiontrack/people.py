"""People: attendee names become ``people`` rows (one per distinct full name);
the optional ``--people`` CSV (T-ING-07) adds emails.
"""

from __future__ import annotations

import re
import sqlite3

from actiontrack import db


def clean_name(name: str) -> str:
    """Trim and collapse inner whitespace (``Priya   Nair `` -> ``Priya Nair``)."""
    return re.sub(r"\s+", " ", name).strip()


def first_name(full_name: str) -> str:
    return full_name.split(" ", 1)[0]


def find_person(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    """The person with this full name, matched case-insensitively."""
    return conn.execute(db.query("select_person_by_name"), {"name": name}).fetchone()


def ensure_person(conn: sqlite3.Connection, name: str, source: str, email: str | None = None) -> tuple[int, bool]:
    """Return (person id, created). Existing people are left as they are."""
    name = clean_name(name)
    row = find_person(conn, name)
    if row is not None:
        return row["id"], False
    cur = conn.execute(
        db.query("insert_person"),
        {"full_name": name, "first_name": first_name(name), "email": email, "source": source},
    )
    return cur.lastrowid, True
