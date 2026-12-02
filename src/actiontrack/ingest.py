"""The ``ingest`` command: validate, read notes, sync the database, report."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

from actiontrack import clock, db, dates, merge, normalize, note_parser, owners, people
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


@dataclass
class ParsedOcc:
    """One (line, owner) pair of a note, fully interpreted but not yet stored."""

    raw: note_parser.RawItem
    task: str
    task_key: str
    due: dates.Due | None
    helper: str | None
    resolution: owners.Resolution
    identity: merge.OwnerIdentity


def extract_occurrences(note: ParsedNote, everyone: list[owners.Person]) -> tuple[list[ParsedOcc], list[str]]:
    """Interpret every item line of ``note`` (pure: no database access).

    Returns the occurrences in line order (owners of one line by name) and the
    warnings that syncing this note should report.
    """
    scan = note_parser.scan_items(note.lines, note.header.body_start)
    warnings = [f"{note.rel}:{line_no}: {message}" for line_no, message in scan.warnings]
    by_name = {p.full_name.casefold(): p for p in everyone}
    attendees = [by_name[k] for k in dict.fromkeys(
        people.clean_name(n).casefold() for n in note.header.attendees) if k in by_name]
    found: list[ParsedOcc] = []
    for raw in scan.items:
        if raw.form == "table_row":
            owner_text, task = raw.owner_cell, dates.clean_task(raw.action_cell)
            due = dates.parse_due_cell(raw.due_cell, note.meeting_date)
            unrecognised = False
        else:
            owner_text, task = owners.split_item_text(raw.text)
            due = dates.find_due(task, note.meeting_date)
            unrecognised = dates.has_unrecognised_due_text(task, note.meeting_date)
            task = dates.strip_due(task, due)
        if raw.form != "table_row" and unrecognised:
            warnings.append(f"{note.rel}:{raw.line_no}: 'by'/'due' is not followed by a date; no due date set")
        spec = owners.parse_owner_text(owner_text)
        resolutions = [owners.resolve(name, attendees, everyone) for name in spec.names]
        resolutions.sort(key=lambda r: r.candidates[0].full_name if r.state == "resolved" else r.raw)
        where = f"{note.rel}:{raw.line_no}"
        for res in resolutions:
            if res.state == "ambiguous":
                names = ", ".join(c.full_name for c in res.candidates)
                warnings.append(f"{where}: ambiguous owner '{res.raw}' (candidates: {names})")
            elif res.unknown:
                warnings.append(f"{where}: owner '{res.raw}' matches nobody known; item left unassigned")
            identity = merge.OwnerIdentity(
                res.state,
                res.candidates[0].id if res.state == "resolved" else None,
                tuple(sorted(c.id for c in res.candidates)) if res.state == "ambiguous" else (),
            )
            found.append(ParsedOcc(raw, task, normalize.task_key(task), due, spec.helper, res, identity))
    return found, warnings


class Sync:
    """One ingest run against an open transaction."""

    def __init__(self, conn: sqlite3.Connection, notes: list[ParsedNote], everyone: list[owners.Person],
                 report: Report, now: str):
        self.conn, self.report, self.now, self.everyone = conn, report, now, everyone
        self.notes_by_rel = {n.rel: n for n in notes}
        self._parsed: dict[str, tuple[list[ParsedOcc], list[str]]] = {}
        self.touched: set[int] = set()
        self.created: set[int] = set()
        self.attached: set[int] = set()
        self._before: dict[int, tuple] = {}   # occurrence signature of an item at its first touch

    def touch(self, item_id: int) -> None:
        if item_id not in self._before:
            self._before[item_id] = self._signature(item_id)
        self.touched.add(item_id)

    def _signature(self, item_id: int) -> tuple:
        rows = self.conn.execute(db.query("select_item_signature"), {"item_id": item_id}).fetchall()
        return tuple(tuple(r) for r in rows)

    def parsed(self, note: ParsedNote) -> tuple[list[ParsedOcc], list[str]]:
        if note.rel not in self._parsed:
            self._parsed[note.rel] = extract_occurrences(note, self.everyone)
        return self._parsed[note.rel]

    def lookup(self, rel: str, identity: merge.OwnerIdentity, task_key: str) -> tuple[str, str] | None:
        """Display text of an item as written in note ``rel`` (None when not in this run)."""
        note = self.notes_by_rel.get(rel)
        if note is None:
            return None
        for occ in self.parsed(note)[0]:
            if occ.identity == identity and occ.task_key == task_key:
                return occ.task, occ.resolution.raw
        return None

    def sync_note(self, note: ParsedNote) -> int:
        """Write the note row, its attendees and its occurrences; return the note id."""
        conn = self.conn
        conn.execute(db.query("upsert_note"), {
            "path": note.rel, "content_hash": note.file.content_hash, "title": note.header.title,
            "meeting_date": note.meeting_date.isoformat(), "date_source": note.date_source,
            "now": self.now,
        })
        note_id = conn.execute(db.query("select_note_id"), {"path": note.rel}).fetchone()["id"]
        conn.execute(db.query("delete_note_attendees"), {"note_id": note_id})
        for name in note.header.attendees:
            person = people.find_person(conn, people.clean_name(name))
            if person is not None:
                conn.execute(db.query("insert_attendee"), {"note_id": note_id, "person_id": person["id"]})
        for row in conn.execute(db.query("select_note_item_ids"), {"note_id": note_id}).fetchall():
            self.touch(row["item_id"])
        conn.execute(db.query("delete_note_occurrences"), {"note_id": note_id})
        occurrences, warnings = self.parsed(note)
        for message in warnings:
            self.report.warn(message)
        for occ in occurrences:
            due_date = occ.due.date.isoformat() if occ.due else None
            item_id, created = merge.find_or_create_item(
                conn, occ.identity, occ.resolution.raw, occ.task, occ.task_key, due_date)
            if created:
                self.created.add(item_id)
                self._before[item_id] = ()
            self.touch(item_id)
            self.attached.add(item_id)
            conn.execute(db.query("insert_occurrence"), {
                "item_id": item_id, "note_id": note_id, "line_no": occ.raw.line_no,
                "raw_text": occ.raw.raw_text, "form": occ.raw.form,
                "checked": 1 if occ.raw.checked else 0,
                "due_raw": occ.due.raw if occ.due else None, "due_date": due_date,
                "helper_note": occ.helper,
            })
        return note_id

    def recompute(self) -> None:
        """Settle every touched item and fill in the report counts (D-71)."""
        report = self.report
        for item_id in sorted(self.touched):
            changed = merge.recompute_item(self.conn, item_id, self.lookup)
            if item_id in self.created:
                report.items_new += 1
            elif changed or self._signature(item_id) != self._before[item_id]:
                report.items_updated += 1
        for item_id in self.attached:
            n = self.conn.execute(db.query("count_item_occurrences"), {"item_id": item_id}).fetchone()["n"]
            report.duplicates_merged += max(n - 1, 0)


def run(args: argparse.Namespace) -> int:
    folder = Path(args.folder)
    problem = validate_folder(folder)
    if problem:
        eprint(problem)
        return EXIT_USAGE

    loaded = None
    if args.people:
        try:
            loaded = people.read_people_file(Path(args.people))
        except people.PeopleFileError as exc:
            eprint(f"error: {exc}")
            return EXIT_USAGE

    found = discover(folder)
    if found.md_count == 0 and not found.skipped:
        eprint(f"no .md files found in {folder}")
        return EXIT_ERROR

    report = Report(skipped=[(s.rel, s.reason) for s in found.skipped])
    if loaded is not None:
        report.warnings.extend(loaded.warnings)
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
            people_changed = False
            if loaded is not None:  # people file first, so its emails and names count everywhere
                people_changed = people.apply_people(conn, loaded)
            for note in notes:  # every attendee is known before any note is synced
                for name in note.header.attendees:
                    people_changed |= people.ensure_person(conn, name, "attendee")[1]
            stored = {r["path"]: r["content_hash"] for r in conn.execute(db.query("select_note_hashes"))}
            everyone = [owners.Person(r["id"], r["full_name"])
                        for r in conn.execute(db.query("select_people"))]
            sync = Sync(conn, notes, everyone, report, now)
            for note in notes:
                # an unchanged note is skipped, unless the set of known people changed (D-42)
                if not people_changed and stored.get(note.rel) == note.file.content_hash:
                    report.unchanged_files += 1
                else:
                    sync.sync_note(note)
            sync.recompute()
        conn.close()
    except (sqlite3.Error, OSError) as exc:
        eprint(f"error: cannot write database {args.db}: {exc}")
        return EXIT_ERROR

    report.files_read = len(notes)
    report.print()
    return EXIT_OK
