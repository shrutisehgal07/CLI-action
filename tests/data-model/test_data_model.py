"""Data-model module tests (RED first): one function per row of
``test cases/data-model/Test.md`` (DM-001 .. DM-045).

Black box: everything runs through the CLI (``env`` / ``gateway`` fixtures);
SQLite is used only to inspect rows and to probe constraints.
"""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from helpers.env import ITEM_SELECT
from helpers.notes import SAMPLES, copy_samples, make_note, remove_line, write_note

KICKOFF = "2026-09-01-quote-portal-kickoff.md"
WEEKLY_0908 = "2026-09-08-quote-portal-weekly.md"
WEEKLY_0915 = "2026-09-15-quote-portal-weekly.md"
WEEKLY_0922 = "2026-09-22-quote-portal-weekly.md"
BILLING_0903 = "2026-09-03-billing-migration-sync.md"
BILLING_0917 = "2026-09-17-billing-migration-sync.md"
CUTOVER = "2026-09-29-billing-cutover-planning.md"
GO_NO_GO = "2026-10-08-billing-go-no-go.md"
STANDUP_0923 = "2026-09-23-standup.md"
DESIGN_REVIEW = "2026-09-18-design-review.md"
FINANCE_SYNC = "2026-10-02-finance-sync.md"
OFFSITE = "2026-09-30-q4-offsite.md"

ACME_KEY = "send revised quote to acme"
FREEZE_KEY = "freeze invoice edits from 9 oct"
ROTATE_KEY = "rotate staging credentials"
EXPORT_KEY = "export last quarter invoices"

# ---------------------------------------------------------------------------
# Expected schema (specs/data-model.md entity tables + amendment A-2)
# ---------------------------------------------------------------------------

SCHEMA: dict[str, tuple[list[str], set[str]]] = {
    "people": (["id", "full_name", "first_name", "email", "source"], {"email"}),
    "notes": (["id", "path", "content_hash", "title", "meeting_date", "date_source",
               "last_ingested_at"], {"title"}),
    "note_attendees": (["note_id", "person_id"], set()),
    "items": (["id", "owner_state", "owner_person_id", "owner_raw", "task", "task_key",
               "due_date", "status", "done_origin", "done_at", "orphaned"],
              {"owner_person_id", "due_date", "done_origin", "done_at"}),
    "item_candidates": (["item_id", "person_id"], set()),
    "occurrences": (["id", "item_id", "note_id", "line_no", "raw_text", "form", "checked",
                     "due_raw", "due_date", "helper_note"],
                    {"due_raw", "due_date", "helper_note"}),
    "drafts": (["id", "person_id", "gmail_draft_id", "created_at", "to_address"],
               {"to_address"}),
    "draft_items": (["draft_id", "item_id", "section"], set()),
    "draft_requests": (["id", "person_id", "to_address", "subject", "body", "status",
                        "created_at", "gmail_draft_id", "failure_reason"],
                       {"to_address", "gmail_draft_id", "failure_reason"}),
    "draft_request_items": (["request_id", "item_id", "section"], set()),
}

# Unique keys the spec requires (each must be covered by a UNIQUE index or the PK).
UNIQUE_KEYS: dict[str, list[tuple[str, ...]]] = {
    "people": [("id",), ("full_name",)],
    "notes": [("id",), ("path",)],
    "note_attendees": [("note_id", "person_id")],
    "items": [("id",)],
    "item_candidates": [("item_id", "person_id")],
    "occurrences": [("id",), ("item_id", "note_id", "line_no")],
    "drafts": [("id",)],
    "draft_items": [("draft_id", "item_id")],
    "draft_requests": [("id",)],
    "draft_request_items": [("request_id", "item_id")],
}


# ---------------------------------------------------------------------------
# Module-local helpers
# ---------------------------------------------------------------------------

def _ingest(env, folder, *extra, today=...):
    result = env.ingest(folder, *extra, today=today)
    assert result.code == 0, f"ingest failed ({result.code}): {result.stderr}"
    return result


def _note_row(env, path: str):
    rows = env.rows("SELECT * FROM notes WHERE path = ?", path)
    assert len(rows) == 1, f"expected exactly one notes row for {path}, found {len(rows)}"
    return rows[0]


def _by_key(env, key: str, *, owner: str | None = None):
    """The single item with ``task_key``; ``owner`` (full name) narrows when given."""
    found = env.items(task_key=key, owner=owner)
    assert len(found) == 1, f"expected one item with task_key {key!r} (owner {owner}), found {len(found)}"
    return found[0]


def _item_row(env, item_id: int):
    rows = env.rows(ITEM_SELECT + " WHERE i.id = ?", item_id)
    assert len(rows) == 1, f"no item {item_id}"
    return rows[0]


def _task_like(env, prefix: str):
    rows = env.rows(ITEM_SELECT + " WHERE i.task LIKE ? ORDER BY i.id", prefix + "%")
    return rows


def _one_task_like(env, prefix: str):
    rows = _task_like(env, prefix)
    assert len(rows) == 1, f"expected one item whose task starts with {prefix!r}, found {len(rows)}"
    return rows[0]


def _occ_paths(env, item_id: int) -> set[str]:
    return {o["note_path"] for o in env.occurrences(item_id)}


def _occ_at(env, note_path: str, line_no: int):
    return env.rows(
        "SELECT o.* FROM occurrences o JOIN notes n ON n.id = o.note_id"
        " WHERE n.path = ? AND o.line_no = ? ORDER BY o.id", note_path, line_no)


def _items_snapshot(env) -> list[tuple]:
    return [tuple(r) for r in env.rows("SELECT * FROM items ORDER BY id")]


def _all_item_ids(env) -> set[int]:
    return {r["id"] for r in env.rows("SELECT id FROM items")}


def _table_names(env) -> set[str]:
    return {r["name"] for r in env.rows(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}


def _assert_nothing_written(env) -> None:
    """No database at all, or a database whose tables hold no rows."""
    if not env.db.exists():
        return
    for table in _table_names(env):
        assert env.count(table) == 0, f"table {table} has rows after an aborted ingest"


def _write_people(env, text: str, name: str = "people.csv") -> Path:
    return write_note(env.root, name, text)


def _list_status(out: str, needle: str) -> str:
    """Status cell (first word) of the single list row containing ``needle``."""
    lines = out.splitlines()
    header = next((ln for ln in lines if ln.split() and ln.split()[0] == "ID"
                   and "Status" in ln and "Source" in ln), None)
    assert header is not None, f"no table header in list output:\n{out}"
    start, end = header.index("Status"), header.index("Source")
    rows = [ln for ln in lines if needle in ln and ln is not header]
    assert len(rows) == 1, f"expected one list row containing {needle!r}, found {len(rows)}:\n{out}"
    cell = rows[0][start:end].strip()
    assert cell, f"empty Status cell in row: {rows[0]!r}"
    return cell.split()[0]


def _list_for(env, owner: str, today: str):
    result = env.list("--owner", owner, today=today)
    assert result.code == 0, result.stderr
    return result.stdout


def _prepare(env, owner_arg: str, today: str = "2026-10-15"):
    """Phase 1 of followup: store a pending draft request (no Gmail call)."""
    prepared = env.followup(owner_arg, today=today)
    assert prepared.code == 0, prepared.stderr
    return prepared


def _rows_at(db: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(str(db))
    try:
        return [tuple(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def _standup_orphaned_state(env):
    """w/ holds only the 09-23 standup; the Sam item line is then removed and
    re-ingested. Returns (folder, item id S, item row before removal)."""
    folder = env.samples("w", names=[STANDUP_0923])
    _ingest(env, folder)
    before = _by_key(env, ROTATE_KEY)
    remove_line(folder / STANDUP_0923, "Sam to rotate the staging credentials")
    _ingest(env, folder)
    return folder, before["id"], before


# ---------------------------------------------------------------------------
# Structure (DM-001 .. DM-003)
# ---------------------------------------------------------------------------

def test_DM_001_ten_entities_and_fields(env):
    """TC-DM-001-01: a new database has exactly the ten entities with the specified fields"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-01-a.md", date="2026-09-01")
    _ingest(env, inl)

    assert _table_names(env) == set(SCHEMA), "tables differ from the ten specified entities"

    conn = env.connect()
    try:
        for table, (columns, nullable) in SCHEMA.items():
            info = conn.execute(f"PRAGMA table_info({table})").fetchall()
            actual = [r["name"] for r in info]
            assert sorted(actual) == sorted(columns), f"{table}: columns {actual} != {columns}"
            for r in info:
                if r["name"] == "id":
                    assert r["pk"] == 1, f"{table}.id is not the primary key"
                    continue
                expected_notnull = 0 if r["name"] in nullable else 1
                assert r["notnull"] == expected_notnull, (
                    f"{table}.{r['name']}: notnull={r['notnull']}, expected {expected_notnull}")

            unique_sets: set[tuple[str, ...]] = set()
            pk_cols = tuple(r["name"] for r in sorted(info, key=lambda r: r["pk"]) if r["pk"] > 0)
            if pk_cols:
                unique_sets.add(pk_cols)
            for idx in conn.execute(f"PRAGMA index_list({table})").fetchall():
                if idx["unique"]:
                    cols = tuple(c["name"] for c in conn.execute(
                        f"PRAGMA index_info({idx['name']})").fetchall() if c["name"] is not None)
                    if cols:
                        unique_sets.add(cols)
            for key in UNIQUE_KEYS[table]:
                assert any(set(key) == set(u) for u in unique_sets), (
                    f"{table}: no UNIQUE constraint on {key}; found {unique_sets}")
    finally:
        conn.close()


def test_DM_001_overdue_status_rejected(env):
    """TC-DM-001-02: writing items.status = overdue is rejected"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-01-a.md", date="2026-09-01")
    _ingest(env, inl)

    insert = ("INSERT INTO items (owner_state, owner_person_id, owner_raw, task, task_key,"
              " due_date, status, done_origin, done_at, orphaned)"
              " VALUES ('unassigned', NULL, '', 'probe', 'probe', NULL, ?, NULL, NULL, 0)")
    env.execute(insert, "open")                      # the probe row itself is valid
    before = env.count("items")
    with pytest.raises(sqlite3.IntegrityError):
        env.execute(insert, "overdue")
    assert env.count("items") == before


def test_DM_001_unique_constraints(env):
    """TC-DM-001-03: a duplicate unique key is rejected"""
    env.ingest_samples()
    people_before = env.count("people")
    notes_before = env.count("notes")
    occ_before = env.count("occurrences")

    with pytest.raises(sqlite3.IntegrityError):
        env.execute("INSERT INTO people (full_name, first_name, email, source)"
                    " VALUES ('Priya Nair', 'Priya', NULL, 'attendee')")
    with pytest.raises(sqlite3.IntegrityError):
        env.execute("INSERT INTO notes (path, content_hash, title, meeting_date, date_source,"
                    " last_ingested_at) VALUES (?, 'h', NULL, '2026-09-01', 'header',"
                    " '2026-10-15T00:00:00')", KICKOFF)
    existing = env.rows("SELECT item_id, note_id, line_no FROM occurrences LIMIT 1")[0]
    with pytest.raises(sqlite3.IntegrityError):
        env.execute("INSERT INTO occurrences (item_id, note_id, line_no, raw_text, form, checked)"
                    " VALUES (?, ?, ?, 'dup', 'checkbox', 0)",
                    existing["item_id"], existing["note_id"], existing["line_no"])

    assert env.count("people") == people_before
    assert env.count("notes") == notes_before
    assert env.count("occurrences") == occ_before


def test_DM_002_meeting_date_iso(env):
    """TC-DM-002-01: meeting_date is stored as ISO for a long-form date"""
    env.ingest_samples()
    assert _note_row(env, "2026-09-09-qa-standup.md")["meeting_date"] == "2026-09-09"


def test_DM_002_last_ingested_at_iso(env):
    """TC-DM-002-02: last_ingested_at is an ISO 8601 date-time"""
    env.ingest_samples()
    value = _note_row(env, "2026-10-03-sales-pipeline.md")["last_ingested_at"]
    assert isinstance(value, str) and "T" in value, f"not a date-time: {value!r}"
    datetime.fromisoformat(value)  # raises ValueError when not ISO 8601


def test_DM_003_references_resolve(env, gateway):
    """TC-DM-003-01: every reference field resolves to an existing row"""
    env.ingest_samples()
    flow = gateway.run_followup("Lena", today="2026-10-15")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert len(flow.records) == 1 and flow.records[0].code == 0, "draft was not recorded"
    assert env.count("drafts") == 1 and env.count("draft_items") >= 1

    conn = env.connect()
    try:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()

    dangling = {
        "note_attendees.note": "SELECT COUNT(*) AS n FROM note_attendees a LEFT JOIN notes n ON n.id = a.note_id WHERE n.id IS NULL",
        "note_attendees.person": "SELECT COUNT(*) AS n FROM note_attendees a LEFT JOIN people p ON p.id = a.person_id WHERE p.id IS NULL",
        "occurrences.item": "SELECT COUNT(*) AS n FROM occurrences o LEFT JOIN items i ON i.id = o.item_id WHERE i.id IS NULL",
        "occurrences.note": "SELECT COUNT(*) AS n FROM occurrences o LEFT JOIN notes n ON n.id = o.note_id WHERE n.id IS NULL",
        "item_candidates.item": "SELECT COUNT(*) AS n FROM item_candidates c LEFT JOIN items i ON i.id = c.item_id WHERE i.id IS NULL",
        "item_candidates.person": "SELECT COUNT(*) AS n FROM item_candidates c LEFT JOIN people p ON p.id = c.person_id WHERE p.id IS NULL",
        "items.owner_person_id": "SELECT COUNT(*) AS n FROM items i LEFT JOIN people p ON p.id = i.owner_person_id WHERE i.owner_person_id IS NOT NULL AND p.id IS NULL",
        "drafts.person": "SELECT COUNT(*) AS n FROM drafts d LEFT JOIN people p ON p.id = d.person_id WHERE p.id IS NULL",
        "draft_items.draft": "SELECT COUNT(*) AS n FROM draft_items di LEFT JOIN drafts d ON d.id = di.draft_id WHERE d.id IS NULL",
        "draft_items.item": "SELECT COUNT(*) AS n FROM draft_items di LEFT JOIN items i ON i.id = di.item_id WHERE i.id IS NULL",
    }
    for name, sql in dangling.items():
        assert env.rows(sql)[0]["n"] == 0, f"dangling reference: {name}"
    for table in ("note_attendees", "occurrences", "item_candidates"):
        assert env.count(table) > 0, f"{table} is empty, the check would be vacuous"


# ---------------------------------------------------------------------------
# People (DM-004 .. DM-006)
# ---------------------------------------------------------------------------

def test_DM_004_one_row_per_full_name(env):
    """TC-DM-004-01: Priya Nair is stored once with first_name Priya"""
    env.ingest_samples()
    rows = env.rows("SELECT * FROM people WHERE full_name = 'Priya Nair'")
    assert len(rows) == 1
    assert rows[0]["first_name"] == "Priya"


def test_DM_004_same_first_name_two_rows(env):
    """TC-DM-004-02: same-first-name people are separate rows"""
    env.ingest_samples()
    rows = env.rows("SELECT full_name, first_name FROM people"
                    " WHERE first_name IN ('Priya', 'Rahul') ORDER BY full_name")
    assert [(r["full_name"], r["first_name"]) for r in rows] == [
        ("Priya Nair", "Priya"), ("Priya Shah", "Priya"),
        ("Rahul Mehta", "Rahul"), ("Rahul Verma", "Rahul")]


def test_DM_005_attendee_person_no_email(env):
    """TC-DM-005-01: an attendee-only person has source attendee and null email"""
    env.ingest_samples()
    rows = env.rows("SELECT * FROM people WHERE full_name = 'Sam Okafor'")
    assert len(rows) == 1
    assert rows[0]["source"] == "attendee"
    assert rows[0]["email"] is None


def test_DM_006_people_file_sets_email(env):
    """TC-DM-006-01: a people file sets the email on the existing person"""
    env.ingest_samples()
    csv = _write_people(env, "name,email\nSam Okafor,sam@example.com\n")
    _ingest(env, SAMPLES, "--people", str(csv))
    rows = env.rows("SELECT * FROM people WHERE full_name = 'Sam Okafor'")
    assert len(rows) == 1
    assert rows[0]["email"] == "sam@example.com"
    assert rows[0]["source"] == "people_file"


def test_DM_006_people_file_creates_person(env):
    """TC-DM-006-02: a people-file person who attends no note is created"""
    env.ingest_samples()
    csv = _write_people(env, "name,email\nZoe Newman,zoe@example.com\n")
    _ingest(env, SAMPLES, "--people", str(csv))
    rows = env.rows("SELECT * FROM people WHERE full_name = 'Zoe Newman'")
    assert len(rows) == 1
    assert rows[0]["first_name"] == "Zoe"
    assert rows[0]["email"] == "zoe@example.com"
    attended = env.rows("SELECT COUNT(*) AS n FROM note_attendees WHERE person_id = ?", rows[0]["id"])
    assert attended[0]["n"] == 0


def test_DM_006_name_match_case_insensitive(env):
    """TC-DM-006-03: people-file names match attendees case-insensitively"""
    env.ingest_samples()
    csv = _write_people(env, "name,email\nsam okafor,sam@example.com\n")
    _ingest(env, SAMPLES, "--people", str(csv))
    rows = env.rows("SELECT * FROM people WHERE lower(full_name) = 'sam okafor'")
    assert len(rows) == 1
    assert rows[0]["full_name"] == "Sam Okafor"
    assert rows[0]["email"] == "sam@example.com"


# ---------------------------------------------------------------------------
# Notes and attendees (DM-007 .. DM-009)
# ---------------------------------------------------------------------------

def test_DM_007_notes_rows_and_skipped(env):
    """TC-DM-007-01: valid notes have one row and skipped files have none"""
    env.ingest_samples()
    paths = [r["path"] for r in env.rows("SELECT path FROM notes")]
    assert paths.count(KICKOFF) == 1
    for skipped in ("scratch.md", "2026-09-09-notes-final-v2.md", "untitled.md",
                    "2026-09-19-offsite-draft.txt"):
        assert skipped not in paths, f"{skipped} must have no notes row"
        occ = env.rows("SELECT COUNT(*) AS n FROM occurrences o JOIN notes n ON n.id = o.note_id"
                       " WHERE n.path = ?", skipped)
        assert occ[0]["n"] == 0
    assert env.count("occurrences") > 0


def test_DM_007_reingest_same_count(env):
    """TC-DM-007-02: re-ingesting an unchanged folder keeps the notes count"""
    env.ingest_samples()
    first = env.count("notes")
    assert first > 0
    _ingest(env, SAMPLES)
    assert env.count("notes") == first
    distinct = env.rows("SELECT COUNT(DISTINCT path) AS n FROM notes")[0]["n"]
    assert distinct == first


def test_DM_008_header_source(env):
    """TC-DM-008-01: a Date: header gives header source"""
    env.ingest_samples()
    row = _note_row(env, KICKOFF)
    assert (row["meeting_date"], row["date_source"]) == ("2026-09-01", "header")


def test_DM_008_front_matter_source(env):
    """TC-DM-008-02: a YAML date: gives front_matter source"""
    env.ingest_samples()
    row = _note_row(env, "2026-09-16-standup.md")
    assert (row["meeting_date"], row["date_source"]) == ("2026-09-16", "front_matter")


def test_DM_008_filename_fallback(env):
    """TC-DM-008-03: an unparseable header date falls back to the filename"""
    env.ingest_samples()
    row = _note_row(env, "2026-10-03-sales-pipeline.md")
    assert (row["meeting_date"], row["date_source"]) == ("2026-10-03", "filename")


def test_DM_008_weekday_prefixed_header(env):
    """TC-DM-008-04: a weekday-prefixed header date is read as header"""
    env.ingest_samples()
    row = _note_row(env, "2026-09-14-onboarding-flow-design.md")
    assert (row["meeting_date"], row["date_source"]) == ("2026-09-14", "header")


def test_DM_009_attendee_rows(env):
    """TC-DM-009-01: attendee rows match the listed attendees"""
    env.ingest_samples()
    rows = env.rows(
        "SELECT p.full_name FROM note_attendees a JOIN notes n ON n.id = a.note_id"
        " JOIN people p ON p.id = a.person_id WHERE n.path = ? ORDER BY p.full_name",
        "2026-09-16-standup.md")
    assert [r["full_name"] for r in rows] == ["Anita Desai", "Lena Fischer", "Meera Iyer"]


def test_DM_009_no_attendees_no_rows(env):
    """TC-DM-009-02: a note without attendees has no attendee rows"""
    env.ingest_samples()
    note = _note_row(env, STANDUP_0923)
    rows = env.rows("SELECT COUNT(*) AS n FROM note_attendees WHERE note_id = ?", note["id"])
    assert rows[0]["n"] == 0


# ---------------------------------------------------------------------------
# Status (DM-010, DM-011)
# ---------------------------------------------------------------------------

def test_DM_010_only_open_or_done(env):
    """TC-DM-010-01: stored status is only open or done"""
    _ingest(env, SAMPLES, today="2026-12-01")
    statuses = {r["status"] for r in env.rows("SELECT DISTINCT status FROM items")}
    assert statuses, "no items stored"
    assert statuses <= {"open", "done"}


def test_DM_010_list_does_not_write(env):
    """TC-DM-010-02: list at different dates does not change items rows"""
    env.ingest_samples()
    snapshot = _items_snapshot(env)
    assert snapshot
    for day in ("2026-09-02", "2026-12-01"):
        result = env.list(today=day)
        assert result.code == 0, result.stderr
        assert _items_snapshot(env) == snapshot


def test_DM_011_before_due_open(env):
    """TC-DM-011-01: an item due tomorrow is open the day before its due date"""
    env.ingest_samples()
    out = _list_for(env, "Lena Fischer", "2026-09-10")
    assert _list_status(out, "usage report for the last 6 months") == "open"


def test_DM_011_due_today_open(env):
    """TC-DM-011-02: an item whose due date equals today is open"""
    env.ingest_samples()
    out = _list_for(env, "Lena Fischer", "2026-09-11")
    assert _list_status(out, "usage report for the last 6 months") == "open"


def test_DM_011_day_after_due_overdue(env):
    """TC-DM-011-03: an item one day past due is overdue (stored status stays open)"""
    env.ingest_samples()
    out = _list_for(env, "Lena Fischer", "2026-09-12")
    assert _list_status(out, "usage report for the last 6 months") == "overdue"
    stored = _one_task_like(env, "pull Acme")
    assert stored["status"] == "open"
    assert stored["due_date"] == "2026-09-11"


def test_DM_011_no_due_date_open(env):
    """TC-DM-011-04: an item without due date is open far in the future"""
    env.ingest_samples()
    out = _list_for(env, "Sam Okafor", "2026-12-01")
    assert _list_status(out, "rotate the staging credentials") == "open"


def test_DM_011_done_not_overdue(env):
    """TC-DM-011-05: a done item past its due date is done, not overdue"""
    env.ingest_samples()
    out = _list_for(env, "Priya Nair", "2026-12-01")
    assert _list_status(out, "send the revised quote to Acme") == "done"


# ---------------------------------------------------------------------------
# Duplicate key and task normalisation (DM-012 .. DM-016)
# ---------------------------------------------------------------------------

def test_DM_012_reworded_same_item(env):
    """TC-DM-012-01: reworded lines of the same task and owner form one item"""
    env.ingest_samples()
    item = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert item["owner_name"] == "Priya Nair"
    paths = _occ_paths(env, item["id"])
    assert {KICKOFF, WEEKLY_0908} <= paths


def test_DM_012_identical_lines_merge(env):
    """TC-DM-012-02: identical lines across two notes merge"""
    env.ingest_samples()
    item = _by_key(env, FREEZE_KEY)
    assert item["owner_name"] == "Karan Joshi"
    assert len(env.occurrences(item["id"])) == 2


def _assert_family(env, key: str, owner: str | None, paths: list[str]) -> None:
    item = _by_key(env, key, owner=owner)
    assert _occ_paths(env, item["id"]) >= set(paths), f"{key}: occurrences {_occ_paths(env, item['id'])}"


def test_DM_013_task_key_examples_a(env):
    """TC-DM-013-01: task_key matches the worked examples (quote, cloud budget, staging, export invoices)"""
    env.ingest_samples()
    _assert_family(env, "send revised quote to acme", "Priya Nair", [KICKOFF, WEEKLY_0908, WEEKLY_0915])
    _assert_family(env, "confirm cloud budget with finance", "Sam Okafor",
                   [KICKOFF, WEEKLY_0915, WEEKLY_0922])
    _assert_family(env, "set up staging environment", "Rahul Mehta", [KICKOFF, WEEKLY_0908])
    _assert_family(env, "export last quarter invoices", "Karan Joshi", [BILLING_0903, BILLING_0917])


def test_DM_013_task_key_examples_b(env):
    """TC-DM-013-02: task_key matches the worked examples (freeze, Q4 spend, renewal, go/no-go, welcome email)"""
    env.ingest_samples()
    _assert_family(env, "freeze invoice edits from 9 oct", "Karan Joshi", [CUTOVER, GO_NO_GO])
    _assert_family(env, "approve q4 cloud spend", "Karan Joshi",
                   ["2026-09-30-standup.md", FINANCE_SYNC])
    _assert_family(env, "book renewal call with acme s cto", "Meera Iyer",
                   ["2026-09-10-acme-renewal-prep.md", "2026-09-28-acme-renewal-checkin.md",
                    "2026-10-14-acme-renewal-wrapup.md"])
    _assert_family(env, "circulate go no go summary", None, [GO_NO_GO])
    _assert_family(env, "finalise welcome email copy", "Anita Desai",
                   ["2026-09-14-onboarding-flow-design.md"])


def test_DM_013_filler_the_dropped(env):
    """TC-DM-013-03: a filler word is dropped so wordings share a key"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-01-a.md", date="2026-09-01", attendees="Priya Nair",
              items=["- [ ] Priya to send the revised quote to Acme"])
    make_note(inl, "2026-09-08-b.md", date="2026-09-08", attendees="Priya Nair",
              items=["- [ ] Priya to send revised quote to Acme"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 1
    assert items[0]["task_key"] == "send revised quote to acme"


def test_DM_013_whole_word_only(env):
    """TC-DM-013-04: filler removal is whole-word only"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-01-a.md", date="2026-09-01",
              items=["- [ ] Sam to review the plan then ask another team"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 1
    assert items[0]["task_key"] == "review plan then ask another team"


def test_DM_013_from_stays_in_key(env):
    """TC-DM-013-05: from does not introduce a due phrase"""
    env.ingest_samples()
    item = _by_key(env, FREEZE_KEY, owner="Karan Joshi")
    assert item["task"] == "freeze invoice edits from 9 Oct"
    assert "from 9 oct" in item["task_key"]
    assert item["due_date"] is None


def test_DM_013_whitespace_unicode(env):
    """TC-DM-013-06: case, punctuation, tabs, NBSP and Unicode letters are normalised"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-01-a.md", date="2026-09-01",
              items=["- [ ] Sam to Check CAFÉ\tmenu!  (Q4)"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 1
    assert items[0]["task_key"] == "check café menu q4"


def test_DM_014_acme_three_occurrences(env):
    """TC-DM-014-01: three Acme lines merge into one item linked to own note and line"""
    env.ingest_samples()
    item = _by_key(env, ACME_KEY, owner="Priya Nair")
    pairs = {(o["note_path"], o["line_no"]) for o in env.occurrences(item["id"])}
    assert pairs == {(KICKOFF, 9), (WEEKLY_0908, 9), (WEEKLY_0915, 9)}
    assert len(env.occurrences(item["id"])) == 3


def test_DM_014_meera_renewal_merge(env):
    """TC-DM-014-02: three Meera renewal lines merge into one item"""
    env.ingest_samples()
    item = _by_key(env, "book renewal call with acme s cto")
    assert item["owner_name"] == "Meera Iyer"
    assert len(env.occurrences(item["id"])) == 3


def test_DM_015_different_owners_not_merged(env):
    """TC-DM-015-01: different resolved owners with identical wording are not merged"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-29-x.md", date="2026-09-29", attendees="Priya Nair, Priya Shah",
              items=["- [ ] Priya N. to update the runbook", "- [ ] Priya S. to update the runbook"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 2
    assert {i["task_key"] for i in items} == {"update runbook"}
    assert {i["owner_name"] for i in items} == {"Priya Nair", "Priya Shah"}


def test_DM_016_ambiguous_not_merged_with_resolved(env):
    """TC-DM-016-01: an ambiguous item is not merged with a resolved item"""
    inl = env.folder("inl")
    make_note(inl, "2026-10-08-x.md", date="2026-10-08", attendees="Priya Nair, Priya Shah",
              items=["- [ ] Priya to circulate the summary", "- [ ] Priya N. to circulate the summary"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 2
    ambiguous = [i for i in items if i["owner_state"] == "ambiguous"]
    resolved = [i for i in items if i["owner_state"] == "resolved"]
    assert len(ambiguous) == 1 and len(resolved) == 1
    assert env.candidates(ambiguous[0]["id"]) == ["Priya Nair", "Priya Shah"]
    assert resolved[0]["owner_name"] == "Priya Nair"


# ---------------------------------------------------------------------------
# Merge rules (DM-017 .. DM-021)
# ---------------------------------------------------------------------------

def test_DM_017_later_tick_closes(env):
    """TC-DM-017-01: a later ticked line closes an item opened earlier"""
    env.ingest_samples()
    item = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert item["status"] == "done"
    assert item["done_origin"] == "note"


def test_DM_017_uppercase_x_closes(env):
    """TC-DM-017-02: an uppercase [X] closes the item"""
    env.ingest_samples()
    assert _by_key(env, "approve q4 cloud spend", owner="Karan Joshi")["status"] == "done"


def test_DM_017_all_unticked_open(env):
    """TC-DM-017-03: an item with only unticked lines stays open"""
    env.ingest_samples()
    assert _by_key(env, FREEZE_KEY, owner="Karan Joshi")["status"] == "open"


def test_DM_017_order_independent(env):
    """TC-DM-017-04: a tick in an earlier note still closes the item when a later note is unticked"""
    inl = env.folder("inl")
    make_note(inl, "2026-09-01-a.md", date="2026-09-01", items=["- [x] Sam to ship it"])
    make_note(inl, "2026-09-08-b.md", date="2026-09-08", items=["- [ ] Sam to ship it"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 1
    assert items[0]["status"] == "done"
    assert items[0]["done_origin"] == "note"
    assert items[0]["done_at"] == "2026-09-01"


def test_DM_018_earliest_due_wins(env):
    """TC-DM-018-01: the earliest occurrence due date wins"""
    env.ingest_samples()
    assert _by_key(env, ACME_KEY, owner="Priya Nair")["due_date"] == "2026-09-04"


def test_DM_018_null_does_not_clear(env):
    """TC-DM-018-02: null occurrence dates do not clear a due date"""
    env.ingest_samples()
    item = _by_key(env, "confirm cloud budget with finance", owner="Sam Okafor")
    assert item["due_date"] == "2026-09-18"


def test_DM_018_rahul_beta_deploy(env):
    """TC-DM-018-03: the earliest of three differing dates is chosen"""
    env.ingest_samples()
    item = _by_key(env, "deploy beta to staging", owner="Rahul Mehta")
    assert item["due_date"] == "2026-10-02"


def test_DM_018_earlier_note_added(env):
    """TC-DM-018-04: adding an earlier-dated note lowers due_date and keeps the ID"""
    folder = env.samples("w", names=[WEEKLY_0908])
    _ingest(env, folder)
    before = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert before["due_date"] == "2026-09-11"

    copy_samples(folder, [KICKOFF])
    _ingest(env, folder)
    after = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert after["id"] == before["id"]
    assert after["due_date"] == "2026-09-04"


def test_DM_018_undated_note_added(env):
    """TC-DM-018-05: adding an undated note keeps the existing due_date"""
    folder = env.samples("w", names=[WEEKLY_0915])
    _ingest(env, folder)
    before = _by_key(env, "confirm cloud budget with finance", owner="Sam Okafor")
    assert before["due_date"] == "2026-09-18"

    copy_samples(folder, [KICKOFF])
    _ingest(env, folder)
    after = _by_key(env, "confirm cloud budget with finance", owner="Sam Okafor")
    assert after["due_date"] == "2026-09-18"


def test_DM_019_occurrence_own_due_date(env):
    """TC-DM-019-01: each occurrence keeps its own due_date"""
    env.ingest_samples()
    item = _by_key(env, ACME_KEY, owner="Priya Nair")
    occs = {o["note_path"]: o for o in env.occurrences(item["id"])}
    assert occs[KICKOFF]["due_date"] == "2026-09-04"
    assert occs[WEEKLY_0908]["due_date"] == "2026-09-11"
    assert occs[WEEKLY_0915]["due_date"] is None
    assert occs[KICKOFF]["due_raw"] is not None
    assert occs[WEEKLY_0908]["due_raw"] is not None
    assert occs[WEEKLY_0915]["due_raw"] is None
    assert item["due_date"] == "2026-09-04"


def test_DM_020_unticked_does_not_reopen(env):
    """TC-DM-020-01: an unticked later occurrence does not reopen a done item"""
    folder = env.samples("w")
    _ingest(env, folder)
    make_note(folder, "2026-10-20-inl.md", date="2026-10-20", attendees="Priya Nair",
              items=["- [ ] Priya to send the revised quote to Acme"])
    _ingest(env, folder)
    item = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert item["status"] == "done"
    assert item["done_origin"] == "note"
    assert item["done_at"] == "2026-09-15"


def test_DM_020_cli_done_survives_reingest(env):
    """TC-DM-020-02: a CLI-done item stays done after re-ingest"""
    env.ingest_samples()
    item_id = _by_key(env, ROTATE_KEY, owner="Sam Okafor")["id"]
    marked = env.done(item_id, today="2026-10-15")
    assert marked.code == 0, marked.stderr
    _ingest(env, SAMPLES)
    item = _item_row(env, item_id)
    assert item["status"] == "done"
    assert item["done_origin"] == "cli"


def test_DM_020_removed_tick_note(env):
    """TC-DM-020-03: removing the ticking note does not reopen the item"""
    folder = env.samples("w")
    _ingest(env, folder)
    assert _by_key(env, EXPORT_KEY, owner="Karan Joshi")["status"] == "done"
    (folder / BILLING_0917).unlink()
    _ingest(env, folder)
    assert _by_key(env, EXPORT_KEY, owner="Karan Joshi")["status"] == "done"


def test_DM_021_open_null_done_fields(env):
    """TC-DM-021-01: an open item has null done_origin and done_at"""
    env.ingest_samples()
    item = _by_key(env, FREEZE_KEY, owner="Karan Joshi")
    assert item["done_origin"] is None
    assert item["done_at"] is None


def test_DM_021_cli_done_fields(env):
    """TC-DM-021-02: done <id> sets cli origin and the --today date"""
    env.ingest_samples()
    item_id = _by_key(env, FREEZE_KEY, owner="Karan Joshi")["id"]
    result = env.done(item_id, today="2026-10-15")
    assert result.code == 0, result.stderr
    item = _item_row(env, item_id)
    assert (item["status"], item["done_origin"], item["done_at"]) == ("done", "cli", "2026-10-15")


def test_DM_021_note_done_origin(env):
    """TC-DM-021-03: a ticked occurrence gives origin note and the tick meeting date"""
    env.ingest_samples()
    item = _by_key(env, "book renewal call with acme s cto", owner="Meera Iyer")
    assert item["done_origin"] == "note"
    assert item["done_at"] == "2026-10-14"


# ---------------------------------------------------------------------------
# Item IDs (DM-022, DM-023)
# ---------------------------------------------------------------------------

def test_DM_022_ids_stable_reingest(env):
    """TC-DM-022-01: item IDs and item count are unchanged by re-ingest"""
    env.ingest_samples()
    acme_id = _by_key(env, ACME_KEY, owner="Priya Nair")["id"]
    count = env.count("items")
    _ingest(env, SAMPLES)
    assert _by_key(env, ACME_KEY, owner="Priya Nair")["id"] == acme_id
    assert env.count("items") == count


def test_DM_022_id_kept_on_merge(env):
    """TC-DM-022-02: the merged item keeps its ID when a second occurrence arrives"""
    folder = env.samples("w", names=[CUTOVER])
    _ingest(env, folder)
    first = _by_key(env, FREEZE_KEY, owner="Karan Joshi")
    copy_samples(folder, [GO_NO_GO])
    _ingest(env, folder)
    merged = _by_key(env, FREEZE_KEY, owner="Karan Joshi")
    assert merged["id"] == first["id"]
    assert len(env.occurrences(merged["id"])) == 2


def test_DM_023_new_id_above_max(env):
    """TC-DM-023-01: a new item gets an ID above the previous maximum"""
    folder = env.samples("w")
    _ingest(env, folder)
    before = _all_item_ids(env)
    highest = max(before)
    make_note(folder, "2026-10-22-unicorn.md", date="2026-10-22", attendees="Sam Okafor",
              items=["- [ ] Sam to buy a unicorn"])
    _ingest(env, folder)
    after = _all_item_ids(env)
    assert before <= after, "existing ids changed"
    new = after - before
    assert len(new) == 1
    assert min(new) > highest


def test_DM_023_orphan_id_not_reused(env):
    """TC-DM-023-02: an orphaned item keeps its row and ID and the ID is not reused"""
    folder, sam_id, _ = _standup_orphaned_state(env)
    assert _item_row(env, sam_id)["orphaned"] == 1
    earlier = _all_item_ids(env)
    make_note(folder, "2026-10-22-unicorn.md", date="2026-10-22", attendees=None,
              items=["- [ ] Sam to buy a unicorn"])
    _ingest(env, folder)
    assert _item_row(env, sam_id)["orphaned"] == 1
    new = _all_item_ids(env) - earlier
    assert len(new) == 1
    new_id = next(iter(new))
    assert new_id != sam_id
    assert new_id > max(earlier)


# ---------------------------------------------------------------------------
# Owner state (DM-024 .. DM-027)
# ---------------------------------------------------------------------------

def test_DM_024_initial_resolved(env):
    """TC-DM-024-01: Priya N. resolves to Priya Nair with no candidates"""
    env.ingest_samples()
    occs = _occ_at(env, WEEKLY_0908, 9)
    assert len(occs) == 1
    assert "Priya N. to send revised quote" in occs[0]["raw_text"]
    item = _item_row(env, occs[0]["item_id"])
    assert item["owner_state"] == "resolved"
    assert item["owner_name"] == "Priya Nair"
    assert env.candidates(item["id"]) == []


def test_DM_024_at_handle_resolved(env):
    """TC-DM-024-02: @anita resolves to Anita Desai"""
    env.ingest_samples()
    item = _one_task_like(env, "audit colour contrast on the dashboard")
    assert item["owner_state"] == "resolved"
    assert item["owner_name"] == "Anita Desai"
    assert item["owner_raw"] == "@anita"
    assert env.candidates(item["id"]) == []


def test_DM_025_ambiguous_priya(env):
    """TC-DM-025-01: a bare Priya in a two-Priya meeting is ambiguous"""
    env.ingest_samples()
    item = _by_key(env, "circulate go no go summary")
    assert item["owner_state"] == "ambiguous"
    assert item["owner_person_id"] is None
    assert env.candidates(item["id"]) == ["Priya Nair", "Priya Shah"]
    assert item["owner_raw"] == "Priya"
    assert item["due_date"] == "2026-10-08"


def test_DM_025_ambiguous_rahul_no_attendees(env):
    """TC-DM-025-02: a no-attendee note with two known Rahuls is ambiguous"""
    env.ingest_samples()
    item = _by_key(env, "rebase feature branch")
    assert item["owner_state"] == "ambiguous"
    assert env.candidates(item["id"]) == ["Rahul Mehta", "Rahul Verma"]


def test_DM_026_someone_unassigned(env):
    """TC-DM-026-01: Someone gives an unassigned item"""
    env.ingest_samples()
    item = _by_key(env, "update crm notes")
    assert item["owner_state"] == "unassigned"
    assert item["owner_person_id"] is None
    assert env.candidates(item["id"]) == []
    assert item["owner_raw"] == "Someone"


def test_DM_026_group_and_tbd_unassigned(env):
    """TC-DM-026-02: Everyone and TBD give unassigned items with raw text kept"""
    env.ingest_samples()
    everyone = _by_key(env, "review prototype before next review")
    tbd = _by_key(env, "write design system changelog")
    for item, raw in ((everyone, "Everyone"), (tbd, "TBD")):
        assert item["owner_state"] == "unassigned"
        assert item["owner_person_id"] is None
        assert item["owner_raw"] == raw


def test_DM_027_two_owners_two_items(env):
    """TC-DM-027-01: Anita & Rahul produces two items sharing note and line"""
    env.ingest_samples()
    occs = _occ_at(env, DESIGN_REVIEW, 12)
    assert len(occs) == 2
    items = [_item_row(env, o["item_id"]) for o in occs]
    assert len({i["id"] for i in items}) == 2
    for item in items:
        assert item["task"] == "agree on the component API"
        assert item["due_date"] == "2026-09-23"
        assert item["owner_state"] == "resolved"
    assert {i["owner_name"] for i in items} == {"Anita Desai", "Rahul Mehta"}
    assert len(_task_like(env, "agree on the component API")) == 2


def test_DM_027_helper_note_only(env):
    """TC-DM-027-02: a parenthesised helper is stored only as helper_note"""
    env.ingest_samples()
    item = _one_task_like(env, "collect user feedback on the prototype")
    assert item["owner_state"] == "resolved"
    assert item["owner_name"] == "Lena Fischer"
    assert env.candidates(item["id"]) == []
    occs = _occ_at(env, DESIGN_REVIEW, 13)
    assert len(occs) == 1, "the line must produce exactly one occurrence (no item for Priya)"
    assert occs[0]["item_id"] == item["id"]
    assert occs[0]["helper_note"] == "with Priya"


# ---------------------------------------------------------------------------
# Occurrences (DM-028)
# ---------------------------------------------------------------------------

def test_DM_028_action_and_table_forms(env):
    """TC-DM-028-01: ACTION line and table row forms are recorded unchecked"""
    env.ingest_samples()
    action = env.rows(
        "SELECT o.* FROM occurrences o JOIN notes n ON n.id = o.note_id"
        " WHERE n.path = ? AND o.raw_text LIKE ?",
        OFFSITE, "%ACTION: Karan to circulate the offsite summary tomorrow%")
    assert len(action) == 1
    assert (action[0]["form"], action[0]["checked"]) == ("action_line", 0)

    table = env.rows(
        "SELECT o.* FROM occurrences o JOIN notes n ON n.id = o.note_id"
        " WHERE n.path = ? AND o.raw_text LIKE ?", OFFSITE, "%Refresh the brand kit%")
    assert len(table) == 1
    assert "| Anita |" in table[0]["raw_text"]
    assert (table[0]["form"], table[0]["checked"]) == ("table_row", 0)


def test_DM_028_checkbox_checked(env):
    """TC-DM-028-02: [X] gives form checkbox and checked 1"""
    env.ingest_samples()
    occs = _occ_at(env, FINANCE_SYNC, 9)
    assert len(occs) == 1
    assert "[X] Karan to approve the Q4 cloud spend" in occs[0]["raw_text"]
    assert (occs[0]["form"], occs[0]["checked"]) == ("checkbox", 1)


# ---------------------------------------------------------------------------
# Orphaning and re-sync (DM-029, DM-030)
# ---------------------------------------------------------------------------

def test_DM_029_orphaned_when_line_removed(env):
    """TC-DM-029-01: an item whose only line is removed becomes orphaned and is kept"""
    _, sam_id, before = _standup_orphaned_state(env)
    after = _item_row(env, sam_id)
    assert after["orphaned"] == 1
    for column in ("task", "task_key", "owner_state", "owner_person_id", "owner_raw", "status"):
        assert after[column] == before[column], f"{column} changed on orphaning"
    assert env.occurrences(sam_id) == []


def test_DM_029_restored_unorphans(env):
    """TC-DM-029-02: restoring the line un-orphans the same item"""
    folder, sam_id, _ = _standup_orphaned_state(env)
    count = env.count("items")
    shutil.copyfile(SAMPLES / STANDUP_0923, folder / STANDUP_0923)
    _ingest(env, folder)
    item = _item_row(env, sam_id)
    assert item["orphaned"] == 0
    assert len(env.occurrences(sam_id)) == 1
    assert env.count("items") == count


_OCC_COLUMNS = ("item_id, note_id, line_no, raw_text, form, checked, due_raw, due_date,"
                " helper_note")


def test_DM_030_changed_note_replaced(env):
    """TC-DM-030-01: a changed note's occurrences are replaced and other notes' are untouched"""
    folder = env.samples("w")
    _ingest(env, folder)
    others_sql = (f"SELECT {_OCC_COLUMNS} FROM occurrences WHERE note_id != ? ORDER BY id")
    note_id = _note_row(env, WEEKLY_0908)["id"]
    others_before = [tuple(r) for r in env.rows(others_sql, note_id)]

    remove_line(folder / WEEKLY_0908, "Meera to ask Acme for their procurement contact")
    _ingest(env, folder)

    in_note = env.rows("SELECT raw_text FROM occurrences WHERE note_id = ?", note_id)
    assert in_note, "the modified note must still have occurrences"
    assert not any("procurement contact" in r["raw_text"] for r in in_note)
    acme = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert _occ_paths(env, acme["id"]) == {KICKOFF, WEEKLY_0908, WEEKLY_0915}
    others_after = [tuple(r) for r in env.rows(others_sql, note_id)]
    assert others_after == others_before


def test_DM_030_unchanged_hash_untouched(env):
    """TC-DM-030-02: an unchanged note's occurrences and last_ingested_at are untouched"""
    env.ingest_samples()
    occ_before = [tuple(r) for r in env.rows("SELECT * FROM occurrences ORDER BY id")]
    stamps_before = [tuple(r) for r in env.rows("SELECT path, last_ingested_at FROM notes ORDER BY path")]
    assert occ_before and stamps_before
    _ingest(env, SAMPLES)
    assert [tuple(r) for r in env.rows("SELECT * FROM occurrences ORDER BY id")] == occ_before
    assert [tuple(r) for r in env.rows(
        "SELECT path, last_ingested_at FROM notes ORDER BY path")] == stamps_before


# ---------------------------------------------------------------------------
# Drafts (DM-031, DM-032)
# ---------------------------------------------------------------------------

def test_DM_031_drafts_row_written(env):
    """TC-DM-031-01: a recorded draft writes one drafts row with null To when no email"""
    env.ingest_samples()
    _prepare(env, "Lena")
    recorded = env.followup("--record", "1", "r-lena1")
    assert recorded.code == 0, recorded.stderr
    rows = env.rows("SELECT d.*, p.full_name FROM drafts d JOIN people p ON p.id = d.person_id")
    assert len(rows) == 1
    assert rows[0]["full_name"] == "Lena Fischer"
    assert rows[0]["gmail_draft_id"] == "r-lena1"
    assert rows[0]["created_at"]
    assert rows[0]["to_address"] is None


def test_DM_031_rerun_adds_row(env):
    """TC-DM-031-02: repeating followup adds a new drafts row and leaves the first unchanged"""
    env.ingest_samples()
    _prepare(env, "Lena")
    assert env.followup("--record", "1", "r-lena1").code == 0
    first = tuple(env.rows("SELECT * FROM drafts WHERE gmail_draft_id = 'r-lena1'")[0])

    _prepare(env, "Lena")
    recorded = env.followup("--record", "2", "r-lena2")
    assert recorded.code == 0, recorded.stderr
    rows = env.rows("SELECT d.*, p.full_name FROM drafts d JOIN people p ON p.id = d.person_id"
                    " ORDER BY d.id")
    assert [r["gmail_draft_id"] for r in rows] == ["r-lena1", "r-lena2"]
    assert {r["full_name"] for r in rows} == {"Lena Fischer"}
    assert tuple(env.rows("SELECT * FROM drafts WHERE gmail_draft_id = 'r-lena1'")[0]) == first


def test_DM_032_overdue_section(env, gateway):
    """TC-DM-032-01: an overdue item is recorded with section overdue"""
    env.ingest_samples()
    flow = gateway.run_followup("Lena", today="2026-10-15")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert len(flow.records) == 1 and flow.records[0].code == 0
    rows = env.rows("SELECT di.section, i.due_date FROM draft_items di"
                    " JOIN items i ON i.id = di.item_id WHERE i.task LIKE ?", "pull Acme%usage report%")
    assert len(rows) == 1
    assert rows[0]["due_date"] == "2026-09-11"
    assert rows[0]["section"] == "overdue"


def test_DM_032_open_and_confirm_sections(env, gateway):
    """TC-DM-032-02: open and ambiguous items get sections open and confirm"""
    env.ingest_samples()
    flow = gateway.run_followup("Priya Nair", today="2026-10-15")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert len(flow.records) == 1 and flow.records[0].code == 0
    sections = {r["task"]: r["section"] for r in env.rows(
        "SELECT i.task, di.section FROM draft_items di JOIN items i ON i.id = di.item_id")}
    beta = [s for t, s in sections.items() if t.startswith("collect beta feedback from Acme")]
    assert beta == ["open"]
    summary = [s for t, s in sections.items() if t.startswith("circulate the go/no-go summary")]
    assert summary == ["confirm"]


# ---------------------------------------------------------------------------
# Requirements from resolved questions (DM-033 .. DM-043)
# ---------------------------------------------------------------------------

def test_DM_033_done_at_uses_today(env):
    """TC-DM-033-01: done_at uses the injected --today, not the system clock"""
    env.ingest_samples()
    item_id = _by_key(env, FREEZE_KEY, owner="Karan Joshi")["id"]
    result = env.done(item_id, today="2026-10-15")
    assert result.code == 0, result.stderr
    assert _item_row(env, item_id)["done_at"] == "2026-10-15"


def test_DM_034_same_candidates_merge(env):
    """TC-DM-034-01: identical tasks with the same ambiguous candidate set merge

    The sample notes hold no identical ambiguous task (ING-077: six ambiguous
    items, all with different task keys), so an inline fixture with the same
    two-Priya attendee list is used instead (reported as a Test.md mismatch).
    """
    inl = env.folder("inl")
    make_note(inl, "2026-09-17-a.md", date="2026-09-17", attendees="Priya Nair, Priya Shah",
              items=["- [ ] Priya to review the roadmap"])
    make_note(inl, "2026-10-08-b.md", date="2026-10-08", attendees="Priya Nair, Priya Shah",
              items=["- [ ] Priya to review the roadmap"])
    _ingest(env, inl)
    items = env.items()
    assert len(items) == 1
    item = items[0]
    assert item["owner_state"] == "ambiguous"
    assert env.candidates(item["id"]) == ["Priya Nair", "Priya Shah"]
    assert len(env.occurrences(item["id"])) == 2


def test_DM_035_unassigned_merge(env):
    """TC-DM-035-01: unassigned items with the same task merge whatever the owner word"""
    folder = env.samples("w")
    make_note(folder, "2026-10-21-crm.md", date="2026-10-21", attendees="Sam Okafor",
              items=["- [ ] TBD to update the CRM notes"])
    _ingest(env, folder)
    item = _by_key(env, "update crm notes")
    assert item["owner_state"] == "unassigned"
    assert len(env.occurrences(item["id"])) == 2


def test_DM_036_display_from_newest_note(env):
    """TC-DM-036-01: task and owner_raw come from the newest note"""
    env.ingest_samples()
    item = _by_key(env, ACME_KEY, owner="Priya Nair")
    assert item["owner_raw"] == "Priya"
    assert item["task"] == "send the revised quote to Acme"


def test_DM_037_due_recomputed_on_removal(env):
    """TC-DM-037-01: removing the earliest-dated note recomputes due_date upward

    Note: ING-066 says a note missing from the folder is ignored (its items
    stay unchanged), which contradicts this expected outcome; the Test.md row
    and AC-DM-037.1 are followed (reported).
    """
    folder = env.samples("w")
    _ingest(env, folder)
    assert _by_key(env, ACME_KEY, owner="Priya Nair")["due_date"] == "2026-09-04"
    (folder / KICKOFF).unlink()
    _ingest(env, folder)
    assert _by_key(env, ACME_KEY, owner="Priya Nair")["due_date"] == "2026-09-11"


def test_DM_037_orphan_keeps_values(env):
    """TC-DM-037-02: an orphaned item keeps its last due_date

    Test.md: delete the only file and re-ingest. An empty folder exits 1 (ING-087)
    and ING-066 leaves items unchanged, so this row conflicts with those specs
    (reported); the row is followed and the exit code is not asserted.
    """
    folder = env.samples("w", names=[BILLING_0903])
    _ingest(env, folder)
    before = _by_key(env, EXPORT_KEY, owner="Karan Joshi")
    assert before["due_date"] == "2026-09-10"
    (folder / BILLING_0903).unlink()
    env.ingest(folder)
    after = _item_row(env, before["id"])
    assert after["orphaned"] == 1
    assert after["due_date"] == "2026-09-10"
    assert after["task"] == before["task"]


def test_DM_038_cli_done_after_tick_noop(env):
    """TC-DM-038-01: done after a tick keeps origin note and the first tick date"""
    env.ingest_samples()
    item_id = _by_key(env, ACME_KEY, owner="Priya Nair")["id"]
    result = env.done(item_id, today="2026-10-15")
    assert result.code == 0, result.stderr
    item = _item_row(env, item_id)
    assert item["done_origin"] == "note"
    assert item["done_at"] == "2026-09-15"


def test_DM_038_later_tick_keeps_cli(env):
    """TC-DM-038-02: a later tick does not change done_origin or done_at set by done"""
    folder = env.samples("w", names=[KICKOFF, WEEKLY_0908])
    _ingest(env, folder)
    item_id = _by_key(env, ACME_KEY, owner="Priya Nair")["id"]
    assert env.done(item_id, today="2026-09-10").code == 0
    copy_samples(folder, [WEEKLY_0915])
    _ingest(env, folder)
    item = _item_row(env, item_id)
    assert item["status"] == "done"
    assert item["done_origin"] == "cli"
    assert item["done_at"] == "2026-09-10"


def test_DM_039_deterministic_ids(env):
    """TC-DM-039-01: two fresh databases from the same folder get identical IDs"""
    db_a, db_b = env.root / "a.db", env.root / "b.db"
    for db in (db_a, db_b):
        result = env.cli("--db", str(db), "ingest", str(SAMPLES), db=False)
        assert result.code == 0, result.stderr
    sql = ("SELECT i.id, i.task_key, COALESCE(p.full_name, '') FROM items i"
           " LEFT JOIN people p ON p.id = i.owner_person_id ORDER BY i.id")
    rows_a, rows_b = _rows_at(db_a, sql), _rows_at(db_b, sql)
    assert rows_a, "no items ingested"
    assert rows_a == rows_b


def test_DM_040_path_forward_slash(env):
    """TC-DM-040-01: notes.path uses / for a subfolder file"""
    inl = env.folder("inl")
    make_note(inl / "sub", "2026-09-01-x.md", date="2026-09-01")
    _ingest(env, inl)
    assert [r["path"] for r in env.rows("SELECT path FROM notes")] == ["sub/2026-09-01-x.md"]


def test_DM_041_people_never_deleted(env):
    """TC-DM-041-01: a person stays after their only note is removed"""
    folder = env.samples("w")
    _ingest(env, folder)
    assert env.rows("SELECT id FROM people WHERE full_name = 'Lena Fischer'")
    (folder / "2026-09-16-standup.md").unlink()
    _ingest(env, folder)
    assert len(env.rows("SELECT id FROM people WHERE full_name = 'Lena Fischer'")) == 1


def test_DM_042_csv_loads_email(env):
    """TC-DM-042-01: a name,email CSV loads the email"""
    env.ingest_samples()
    csv = _write_people(env, "name,email\nSam Okafor,sam@example.com\n")
    result = env.ingest(SAMPLES, "--people", str(csv))
    assert result.code == 0, result.stderr
    rows = env.rows("SELECT email FROM people WHERE full_name = 'Sam Okafor'")
    assert [r["email"] for r in rows] == ["sam@example.com"]


def test_DM_042_wrong_header_aborts(env):
    """TC-DM-042-02: a wrong header aborts ingest with no changes"""
    csv = _write_people(env, "full_name,email\nSam Okafor,sam@example.com\n")
    result = env.ingest(SAMPLES, "--people", str(csv))
    assert result.code == 2, (result.code, result.stderr)
    _assert_nothing_written(env)


def test_DM_042_missing_file_aborts(env):
    """TC-DM-042-03: a missing people file aborts ingest"""
    result = env.ingest(SAMPLES, "--people", str(env.root / "nope.csv"))
    assert result.code == 2, (result.code, result.stderr)
    _assert_nothing_written(env)


def test_DM_043_people_change_reparses(env):
    """TC-DM-043-01: a new same-first-name person makes an unchanged note's item ambiguous"""
    folder = env.samples("w", names=[STANDUP_0923])
    csv = _write_people(env, "name,email\nRahul Mehta,rahul.mehta@example.com\n")
    _ingest(env, folder, "--people", str(csv))
    old = _by_key(env, "rebase feature branch")
    assert old["owner_state"] == "resolved"
    assert old["owner_name"] == "Rahul Mehta"

    make_note(folder, "2026-10-01-verma.md", date="2026-10-01", attendees="Rahul Verma",
              items=["- [ ] Rahul to check the logs"])
    _ingest(env, folder)

    items = env.items(task_key="rebase feature branch")
    assert len(items) == 2
    old_after = _item_row(env, old["id"])
    assert old_after["orphaned"] == 1
    ambiguous = [i for i in items if i["id"] != old["id"]]
    assert len(ambiguous) == 1
    assert ambiguous[0]["owner_state"] == "ambiguous"
    assert env.candidates(ambiguous[0]["id"]) == ["Rahul Mehta", "Rahul Verma"]


# ---------------------------------------------------------------------------
# Draft request lifecycle (DM-044, DM-045; amendment A-2)
# ---------------------------------------------------------------------------

def _request_status(env, request_id: int):
    rows = env.rows("SELECT * FROM draft_requests WHERE id = ?", request_id)
    assert len(rows) == 1, f"no draft request {request_id}"
    return rows[0]


def test_DM_044_failed_is_final(env):
    """TC-DM-044-01: a failed request cannot be recorded"""
    env.ingest_samples()
    _prepare(env, "Lena")
    failed = env.followup("--failed", "1", "connector unavailable")
    assert failed.code == 1
    assert _request_status(env, 1)["status"] == "failed"

    result = env.followup("--record", "1", "r-x")
    assert result.code == 1
    assert "draft request 1 is already failed" in result.stderr
    assert _request_status(env, 1)["status"] == "failed"
    assert env.count("drafts") == 0


def test_DM_044_pending_to_created_once(env):
    """TC-DM-044-02: a pending request moves to created exactly once"""
    env.ingest_samples()
    _prepare(env, "Lena")
    assert _request_status(env, 1)["status"] == "pending"

    first = env.followup("--record", "1", "r-a")
    assert first.code == 0, first.stderr
    assert _request_status(env, 1)["status"] == "created"

    second = env.followup("--record", "1", "r-b")
    assert second.code == 1
    assert "draft request 1 is already created" in second.stderr
    assert _request_status(env, 1)["status"] == "created"
    drafts = env.rows("SELECT gmail_draft_id FROM drafts")
    assert [r["gmail_draft_id"] for r in drafts] == ["r-a"]


def test_DM_044_pending_to_failed(env):
    """TC-DM-044-03: a pending request moves to failed and cannot then be created"""
    env.ingest_samples()
    _prepare(env, "Lena")
    failed = env.followup("--failed", "1", "x")
    assert failed.code == 1
    row = _request_status(env, 1)
    assert row["status"] == "failed"
    assert row["failure_reason"] == "x"

    result = env.followup("--record", "1", "r-a")
    assert result.code == 1
    assert _request_status(env, 1)["status"] == "failed"
    assert env.count("drafts") == 0


def test_DM_045_record_copies_request(env):
    """TC-DM-045-01: the recorded draft copies person, To and the request's items and sections"""
    env.ingest_samples()
    _prepare(env, "Priya Nair")
    request_items = env.rows(
        "SELECT item_id, section FROM draft_request_items WHERE request_id = 1 ORDER BY item_id")
    assert len(request_items) == 7
    counts = {s: sum(1 for r in request_items if r["section"] == s)
              for s in ("overdue", "open", "confirm")}
    assert counts == {"overdue": 3, "open": 1, "confirm": 3}
    request = _request_status(env, 1)

    result = env.followup("--record", "1", "r-abc123")
    assert result.code == 0, result.stderr

    drafts = env.rows("SELECT d.*, p.full_name FROM drafts d JOIN people p ON p.id = d.person_id")
    assert len(drafts) == 1
    draft = drafts[0]
    assert draft["full_name"] == "Priya Nair"
    assert draft["person_id"] == request["person_id"]
    assert draft["to_address"] == request["to_address"]
    assert draft["to_address"] is None
    assert draft["gmail_draft_id"] == "r-abc123"
    draft_items = env.rows(
        "SELECT item_id, section FROM draft_items WHERE draft_id = ? ORDER BY item_id", draft["id"])
    assert [tuple(r) for r in draft_items] == [tuple(r) for r in request_items]
