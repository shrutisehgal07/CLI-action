"""People: attendee names become ``people`` rows (one per distinct full name);
the optional ``--people`` CSV (T-ING-07) adds emails.
"""

from __future__ import annotations

import csv
import io
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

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


# --------------------------------------------------------------------------
# The --people CSV (ING-068, ING-088, DM-042, D-41)
# --------------------------------------------------------------------------
class PeopleFileError(Exception):
    """The people file is missing, unreadable or has the wrong header (abort, exit 2)."""


@dataclass
class PeopleRows:
    rows: list[tuple[str, str | None]] = field(default_factory=list)  # (full name, email or None)
    warnings: list[str] = field(default_factory=list)


def read_people_file(path: Path) -> PeopleRows:
    """Read ``name,email`` rows; a bad row is skipped with a warning, a bad file aborts."""
    try:
        text = Path(path).read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise PeopleFileError(f"cannot read people file {path}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise PeopleFileError(f"people file {path} is not valid UTF-8 text") from None
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if header is None or [c.strip().lower() for c in header] != ["name", "email"]:
        raise PeopleFileError(f"people file {path} must start with the header name,email")
    result = PeopleRows()
    for row in reader:
        line_no = reader.line_num
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != 2:
            result.warnings.append(f"people file {path.name} row {line_no}: expected name,email, skipped ({','.join(row)!r})")
            continue
        name, email = clean_name(row[0]), row[1].strip()
        if not name:
            result.warnings.append(f"people file {path.name} row {line_no}: empty name, skipped")
            continue
        result.rows.append((name, email or None))
    return result


def apply_people(conn: sqlite3.Connection, loaded: PeopleRows) -> bool:
    """Add listed people and fill empty emails; True when a person row was created."""
    created_any = False
    for name, email in loaded.rows:
        person = find_person(conn, name)
        if person is None:
            conn.execute(db.query("insert_person"), {
                "full_name": name, "first_name": first_name(name), "email": email, "source": "people_file"})
            created_any = True
        else:
            conn.execute(db.query("apply_people_file_row"), {"id": person["id"], "email": email})
    return created_any
