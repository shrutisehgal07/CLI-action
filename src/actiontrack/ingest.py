"""The ``ingest`` command: validate, read notes, sync the database, report."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

from actiontrack import clock, db, dates, note_parser, people
from actiontrack.discovery import NoteFile, discover
from actiontrack.report import Report

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2


def eprint(message: str) -> None:
    print(message, file=sys.stderr)


def validate_folder(folder: Path) -> str | None:
    """Return an error message when ``folder`` cannot be ingested, else None.

    Missing, not a folder, or unreadable: all usage errors (ING-074, D-74).
    Nothing is created or written here.
    """
    if not folder.exists():
        return f"error: folder not found: {folder}"
    if not folder.is_dir():
        return f"error: not a folder: {folder}"
    try:
        os.listdir(folder)
    except OSError as exc:
        return f"error: cannot read folder {folder}: {exc.strerror or exc}"
    return None


@dataclass
class ParsedNote:
    """A readable note with its resolved meeting date, ready to be synced."""

    file: NoteFile
    lines: list[str]
    header: note_parser.Header
    meeting_date: dt.date
    date_source: str  # header | front_matter | filename

    @property
    def rel(self) -> str:
        return self.file.rel

    @property
    def sort_key(self) -> tuple[str, str]:
        return (self.meeting_date.isoformat(), self.file.rel)


def parse_note(file: NoteFile, report: Report) -> ParsedNote | None:
    """Parse the header and date of one note; None (plus a skip) when it has no date."""
    lines = note_parser.split_lines(file.text)
    header = note_parser.parse_header(lines)
    meeting_date = None
    source = "front_matter" if header.date_in_front_matter else "header"
    if header.date_raw:
        meeting_date = dates.parse_meeting_date(header.date_raw)
    if meeting_date is None:
        meeting_date = dates.filename_date(Path(file.rel).name)
        if meeting_date is None:
            report.skipped.append((file.rel, "no meeting date found (no usable Date value or date in the file name)"))
            return None
        source = "filename"
        found = f"unparseable Date value '{header.date_raw}'" if header.date_raw else "no Date line"
        report.warn(
            f"{file.rel}: meeting date taken from the file name ({found}); using {meeting_date.isoformat()}"
        )
    return ParsedNote(file, lines, header, meeting_date, source)


def sync_note(conn: sqlite3.Connection, note: ParsedNote, now: str, report: Report) -> int:
    """Insert or update the ``notes`` row; return its id."""
    conn.execute(
        db.query("upsert_note"),
        {
            "path": note.rel,
            "content_hash": note.file.content_hash,
            "title": note.header.title,
            "meeting_date": note.meeting_date.isoformat(),
            "date_source": note.date_source,
            "now": now,
        },
    )
    note_id = conn.execute(db.query("select_note_id"), {"path": note.rel}).fetchone()["id"]
    conn.execute(db.query("delete_note_attendees"), {"note_id": note_id})
    for name in note.header.attendees:
        person = people.find_person(conn, people.clean_name(name))
        if person is not None:
            conn.execute(db.query("insert_attendee"), {"note_id": note_id, "person_id": person["id"]})
    conn.execute(db.query("delete_note_occurrences"), {"note_id": note_id})
    scan = note_parser.scan_items(note.lines, note.header.body_start)
    for line_no, message in scan.warnings:
        report.warn(f"{note.rel}:{line_no}: {message}")
    for raw in scan.items:
        store_item(conn, note, note_id, raw)
    return note_id


def store_item(conn: sqlite3.Connection, note: ParsedNote, note_id: int, raw: note_parser.RawItem) -> None:
    """Interim (T-ING-04): one unassigned item per occurrence; owners, due dates and
    merging arrive with T-ING-05, T-ING-06 and T-DM-01."""
    task = raw.action_cell if raw.form == "table_row" else raw.text
    done = raw.checked
    cur = conn.execute(db.query("insert_item"), {
        "owner_state": "unassigned", "owner_person_id": None, "owner_raw": "",
        "task": task, "task_key": task.lower(), "due_date": None,
        "status": "done" if done else "open",
        "done_origin": "note" if done else None,
        "done_at": note.meeting_date.isoformat() if done else None,
    })
    conn.execute(db.query("insert_occurrence"), {
        "item_id": cur.lastrowid, "note_id": note_id, "line_no": raw.line_no,
        "raw_text": raw.raw_text, "form": raw.form, "checked": 1 if raw.checked else 0,
        "due_raw": None, "due_date": None, "helper_note": None,
    })


def run(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    problem = validate_folder(folder)
    if problem:
        eprint(problem)
        return EXIT_USAGE

    found = discover(folder)
    if found.md_count == 0 and not found.skipped:
        eprint(f"no .md files found in {folder}")
        return EXIT_ERROR

    report = Report(skipped=[(s.rel, s.reason) for s in found.skipped])
    notes = [n for n in (parse_note(f, report) for f in found.notes) if n is not None]
    notes.sort(key=lambda n: n.sort_key)

    if not notes:  # .md files exist but none is a valid note: store nothing
        report.print()
        return EXIT_ERROR

    try:
        conn = db.connect(Path(args.db))
        db.init_schema(conn)
        now = clock.now()
        with db.transaction(conn):
            for note in notes:  # every attendee is known before any note is synced
                for name in note.header.attendees:
                    people.ensure_person(conn, name, "attendee")
            for note in notes:
                sync_note(conn, note, now, report)
        conn.close()
    except (sqlite3.Error, OSError) as exc:
        eprint(f"error: cannot write database {args.db}: {exc}")
        return EXIT_ERROR

    report.files_read = len(notes)
    report.print()
    return EXIT_OK
