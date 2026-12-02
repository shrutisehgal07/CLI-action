"""Stage 3 tests for the ``done`` module (DON-001..DON-027), red first.

One function per row of ``test cases/done/Test.md``. Everything is driven
through the CLI (``env``) and read back with SQLite; "today" is injected.
"""

from __future__ import annotations

import datetime
import hashlib
import sqlite3
import types

from actiontrack import clock
from helpers.env import Env
from helpers.notes import make_note

# --------------------------------------------------------------------------
# module-local helpers
# --------------------------------------------------------------------------

COLUMNS = ["ID", "Owner", "Task", "Due", "Status", "Source"]
NO_DB_MSG = "no database found; run 'actiontrack ingest <folder>' first"


def parse_list(stdout: str) -> list[dict]:
    """Rows of the ``list`` table as dicts keyed by header name (cells sliced by
    the header offsets); an empty list for ``No items match.``."""
    lines = stdout.splitlines()
    if not lines or lines[0].strip() == "No items match.":
        return []
    header = lines[0]
    offsets = [header.index(c) for c in COLUMNS]
    rows = []
    for line in lines[1:]:
        if not line.strip():
            break
        if set(line.strip()) <= set("-+| "):
            continue
        cells = {}
        for i, col in enumerate(COLUMNS):
            end = offsets[i + 1] if i + 1 < len(COLUMNS) else len(line)
            cells[col] = line[offsets[i]:end].strip()
        rows.append(cells)
    return rows


def row_for(stdout: str, item_id: int) -> dict:
    found = [r for r in parse_list(stdout) if r["ID"] == str(item_id)]
    assert len(found) == 1, f"expected one row for ID {item_id}, got {len(found)}:\n{stdout}"
    return found[0]


def item_snapshot(env: Env) -> dict[int, tuple]:
    return {r["id"]: (r["status"], r["done_origin"], r["done_at"])
            for r in env.rows("SELECT id, status, done_origin, done_at FROM items")}


def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def a3(env: Env) -> int:
    return env.item_id(owner="Karan Joshi", task="send the final contract to legal")


def q4(env: Env) -> int:
    return env.item_id(owner="Sam Okafor", task="confirm cloud budget with finance")


def q5(env: Env) -> int:
    return env.item_id(owner="Rahul Mehta", task="finish login screen")


def q1(env: Env) -> int:
    return env.item_id(owner="Priya Nair")


def done_msg(item_id: int, task: str, owner: str) -> str:
    return f"Marked #{item_id} done: {task} ({owner})"


def already_msg(item_id: int) -> str:
    return f"#{item_id} is already done."


def second_env(env: Env, name: str) -> Env:
    """A second independent workspace (own root and database)."""
    root = env.root / name
    root.mkdir(parents=True, exist_ok=True)
    return Env(root)


# --------------------------------------------------------------------------
# DON-001 .. DON-007
# --------------------------------------------------------------------------

def test_DON_001_done_sets_status(env):
    """TC-DON-001-01: done on an open item sets status done and exits 0."""
    env.ingest_set("AR")
    item_id = a3(env)
    assert env.item(owner="Karan Joshi", task="send the final contract to legal")["status"] == "open"
    res = env.done(item_id)
    assert res.code == 0, res.stderr
    assert f"#{item_id}" in res.stdout
    assert env.rows("SELECT status FROM items WHERE id = ?", item_id)[0]["status"] == "done"


def test_DON_002_origin_cli_done_at_today(env):
    """TC-DON-002-01: done records done_origin=cli and done_at = injected today."""
    env.ingest_set("AR")
    item_id = a3(env)
    before = env.rows("SELECT done_origin, done_at FROM items WHERE id = ?", item_id)[0]
    assert before["done_origin"] is None and before["done_at"] is None
    res = env.done(item_id, today="2026-10-15")
    assert res.code == 0, res.stderr
    after = env.rows("SELECT done_origin, done_at FROM items WHERE id = ?", item_id)[0]
    assert after["done_origin"] == "cli"
    assert after["done_at"] == "2026-10-15"


def test_DON_003_only_target_changes(env):
    """TC-DON-003-01: done changes only the targeted item."""
    env.ingest_set("AR")
    item_id = a3(env)
    before = item_snapshot(env)
    assert len(before) > 1
    res = env.done(item_id)
    assert res.code == 0, res.stderr
    after = item_snapshot(env)
    assert set(after) == set(before)
    assert after[item_id][0] == "done"
    for other, values in before.items():
        if other != item_id:
            assert after[other] == values, f"item {other} changed"


def test_DON_004_multi_note_item_done_whole(env):
    """TC-DON-004-01: done on a multi-note item marks the one item done in list."""
    env.ingest_set("AR")
    item_id = env.item_id(owner="Priya Nair")
    res = env.done(item_id)
    assert res.code == 0, res.stderr
    listing = env.list("--today", "2026-10-15", "--owner", "Priya Nair", today=None)
    assert listing.code == 0, listing.stderr
    matching = [r for r in parse_list(listing.stdout) if r["ID"] == str(item_id)]
    assert len(matching) == 1
    assert matching[0]["Status"] == "done"
    assert matching[0]["Source"] == "2026-10-14-acme-renewal-wrapup.md +1"


def test_DON_005_notes_occurrences_unchanged(env):
    """TC-DON-005-01: done leaves note files and occurrences untouched."""
    folder = env.ingest_set("AR")
    files = sorted(folder.iterdir())
    assert len(files) == 3
    hashes = {p.name: sha(p) for p in files}
    occ_sql = "SELECT * FROM occurrences ORDER BY id"
    before = [tuple(r) for r in env.rows(occ_sql)]
    assert before
    res = env.done(a3(env))
    assert res.code == 0, res.stderr
    assert {p.name: sha(p) for p in sorted(folder.iterdir())} == hashes
    assert [tuple(r) for r in env.rows(occ_sql)] == before


def test_DON_006_done_sticky_after_ingest(env):
    """TC-DON-006-01: a done item stays done (origin cli) after a re-ingest with a new unticked line."""
    folder = env.ingest_set("AR")
    item_id = a3(env)
    assert env.done(item_id).code == 0
    make_note(
        folder, "2026-10-20-acme-contract-chase.md", title="Acme contract chase",
        date="2026-10-20", attendees="Karan Joshi",
        items=["- [ ] Karan to send the final contract to legal by Friday"],
    )
    res = env.ingest(folder)
    assert res.code == 0, res.stderr
    found = env.items(owner="Karan Joshi", task="send the final contract to legal")
    assert len(found) == 1
    assert found[0]["id"] == item_id
    assert found[0]["status"] == "done"
    assert found[0]["done_origin"] == "cli"
    listing = env.list("--today", "2026-10-26", today=None)
    assert listing.code == 0, listing.stderr
    assert row_for(listing.stdout, item_id)["Status"] == "done"


def test_DON_007_already_done_noop(env):
    """TC-DON-007-01: done on an already-done CLI item changes nothing and exits 0."""
    env.ingest_set("AR")
    item_id = a3(env)
    assert env.done(item_id, today="2026-10-15").code == 0
    before = env.dump()
    res = env.done(item_id, today="2026-10-20")
    assert res.code == 0, res.stderr
    assert str(item_id) in res.stdout
    assert res.out_lines == [already_msg(item_id)]
    row = env.rows("SELECT done_origin, done_at FROM items WHERE id = ?", item_id)[0]
    assert row["done_origin"] == "cli"
    assert row["done_at"] == "2026-10-15"
    assert env.dump() == before


# --------------------------------------------------------------------------
# DON-008 .. DON-009
# --------------------------------------------------------------------------

def test_DON_008_unknown_id_exit_1(env):
    """TC-DON-008-01: done with an unknown ID is a runtime error."""
    env.ingest_set("QP")
    assert env.count("items") == 8
    before = env.dump()
    res = env.done(9999)
    assert res.code == 1
    assert "9999" in res.stderr
    assert env.dump() == before


def test_DON_008_id_zero_exit_1(env):
    """TC-DON-008-02: done 0 is an unknown-ID runtime error, not a usage error."""
    env.ingest_set("QP")
    before = env.dump()
    res = env.done(0)
    assert res.code == 1
    assert "0" in res.stderr
    assert env.dump() == before


def test_DON_009_non_integer_exit_2(env):
    """TC-DON-009-01: a non-integer or missing argument is a usage error."""
    env.ingest_set("QP")
    before = env.dump()
    for argv in (("done", "abc"), ("done", "3.5"), ("done",)):
        res = env.cli(*argv)
        assert res.code == 2, argv
        assert res.stderr.strip(), argv
        assert env.dump() == before, argv


# --------------------------------------------------------------------------
# DON-010 .. DON-014
# --------------------------------------------------------------------------

def test_DON_010_orphaned_item(env):
    """TC-DON-010-01: done works on an orphaned item and keeps it orphaned."""
    folder = env.build_set("OR")
    assert env.ingest(folder).code == 0
    from helpers.notes import remove_line
    remove_line(folder / "2026-10-07-standup.md", "Anita to update the style guide")
    res = env.ingest(folder)
    assert res.code == 0, res.stderr
    listing = env.list("--include-orphaned")
    assert listing.code == 0, listing.stderr
    s2_rows = [r for r in parse_list(listing.stdout) if r["Task"] == "update the style guide"]
    assert len(s2_rows) == 1
    item_id = int(s2_rows[0]["ID"])
    assert item_id == env.item_id(owner="Anita Desai", task="update the style guide")
    res = env.done(item_id)
    assert res.code == 0, res.stderr
    row = env.rows("SELECT status, done_origin, orphaned FROM items WHERE id = ?", item_id)[0]
    assert (row["status"], row["done_origin"], row["orphaned"]) == ("done", "cli", 1)
    listing = env.list("--today", "2026-10-15", "--include-orphaned", "--status", "done", today=None)
    assert listing.code == 0, listing.stderr
    shown = row_for(listing.stdout, item_id)
    assert shown["Status"] == "done (orphaned)"
    assert shown["Source"] == "-"


def test_DON_011_ambiguous_owner_item(env):
    """TC-DON-011-01: done on an ambiguous-owner item keeps the owner ambiguous."""
    env.ingest_set("BM")
    item_id = env.items(state="ambiguous", task="sign off the cutover checklist")[0]["id"]
    res = env.done(item_id)
    assert res.code == 0, res.stderr
    row = env.rows("SELECT status, owner_state FROM items WHERE id = ?", item_id)[0]
    assert (row["status"], row["owner_state"]) == ("done", "ambiguous")
    assert env.candidates(item_id) == ["Priya Nair", "Priya Shah"]
    listing = env.list("--today", "2026-10-15", today=None)
    shown = row_for(listing.stdout, item_id)
    assert shown["Owner"] == "Priya? (Priya Nair | Priya Shah)"
    assert shown["Status"] == "done"


def test_DON_012_unassigned_item(env):
    """TC-DON-012-01: done on an unassigned item keeps it unassigned."""
    env.ingest_set("AR")
    item_id = env.items(state="unassigned", task="update the CRM notes")[0]["id"]
    res = env.done(item_id)
    assert res.code == 0, res.stderr
    row = env.rows("SELECT status, owner_state FROM items WHERE id = ?", item_id)[0]
    assert (row["status"], row["owner_state"]) == ("done", "unassigned")
    listing = env.list("--today", "2026-10-15", today=None)
    shown = row_for(listing.stdout, item_id)
    assert shown["Owner"] == "(unassigned)"
    assert shown["Status"] == "done"


def test_DON_013_list_after_done(env):
    """TC-DON-013-01: a done overdue item lists as done and leaves open/overdue filters."""
    env.ingest_set("QP")
    item_id = q4(env)
    pre = env.list("--today", "2026-10-15", "--status", "overdue", today=None)
    assert row_for(pre.stdout, item_id)["Status"] == "overdue"
    res = env.done(item_id)
    assert res.code == 0, res.stderr

    def ids(*extra):
        r = env.list("--today", "2026-10-15", *extra, today=None)
        assert r.code == 0, r.stderr
        return {x["ID"]: x for x in parse_list(r.stdout)}

    full = ids()
    assert full[str(item_id)]["Status"] == "done"
    assert str(item_id) in ids("--status", "done")
    assert str(item_id) not in ids("--status", "overdue")
    assert str(item_id) not in ids("--status", "open")


def test_DON_014_done_excluded_from_followup(env, gateway):
    """TC-DON-014-01: a done item is excluded from a later followup draft."""
    env.ingest_set("AR")
    item_id = a3(env)
    assert env.done(item_id).code == 0
    flow = gateway.run_followup("Karan", today="2026-10-15")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert gateway.call_count == 1
    body = gateway.calls[0].body
    assert "confirm discount ceiling with the CFO" in body
    assert "send Acme the revised pricing sheet" in body
    assert "send the final contract to legal" not in body
    assert all(r.code == 0 for r in flow.records), [r.stderr for r in flow.records]
    drafts = env.rows(
        "SELECT d.id, p.full_name FROM drafts d JOIN people p ON p.id = d.person_id")
    assert [r["full_name"] for r in drafts] == ["Karan Joshi"]
    assert env.rows("SELECT * FROM draft_items WHERE item_id = ?", item_id) == []


# --------------------------------------------------------------------------
# DON-015 .. DON-016
# --------------------------------------------------------------------------

def test_DON_015_system_date_default(env, monkeypatch):
    """TC-DON-015-01: done without --today stores the stubbed system date."""
    env.ingest_set("AR")
    item_id = a3(env)

    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 1)

    monkeypatch.setattr(
        clock, "_dt", types.SimpleNamespace(date=FakeDate, datetime=datetime.datetime))
    res = env.done(item_id, today=None)
    assert res.code == 0, res.stderr
    assert env.rows("SELECT done_at FROM items WHERE id = ?", item_id)[0]["done_at"] == "2026-12-01"


def test_DON_016_first_closure_wins(env):
    """TC-DON-016-01: a later ticked occurrence does not change CLI done_origin or done_at."""
    folder = env.ingest_set("AR")
    item_id = a3(env)
    assert env.done(item_id, today="2026-10-15").code == 0
    make_note(
        folder, "2026-10-21-acme-contract-signed.md", title="Acme contract signed",
        date="2026-10-21", attendees="Karan Joshi, Meera Iyer",
        items=["- [x] Karan to send the final contract to legal"],
    )
    res = env.ingest(folder)
    assert res.code == 0, res.stderr
    found = env.items(owner="Karan Joshi", task="send the final contract to legal")
    assert len(found) == 1
    row = found[0]
    assert row["id"] == item_id
    assert (row["status"], row["done_origin"], row["done_at"]) == ("done", "cli", "2026-10-15")


# --------------------------------------------------------------------------
# DON-017 .. DON-022
# --------------------------------------------------------------------------

def test_DON_017_confirmation_text(env):
    """TC-DON-017-01: done prints the exact confirmation on stdout and nothing on stderr."""
    env.ingest_set("AR")
    item_id = a3(env)
    res = env.done(item_id)
    assert res.out_lines == [done_msg(item_id, "send the final contract to legal", "Karan Joshi")]
    assert res.stderr == ""
    assert res.code == 0


def test_DON_018_already_done_message(env):
    """TC-DON-018-01: done on a note-closed item prints the exact already-done message."""
    env.ingest_set("QP")
    item_id = q1(env)
    row = env.rows("SELECT status, done_origin, done_at FROM items WHERE id = ?", item_id)[0]
    assert (row["status"], row["done_origin"], row["done_at"]) == ("done", "note", "2026-09-15")
    before = env.dump()
    res = env.done(item_id, today="2026-10-15")
    assert res.out_lines == [already_msg(item_id)]
    assert res.code == 0
    assert env.dump() == before
    row = env.rows("SELECT done_origin, done_at FROM items WHERE id = ?", item_id)[0]
    assert (row["done_origin"], row["done_at"]) == ("note", "2026-09-15")


def test_DON_018_open_done_done(env):
    """TC-DON-018-02: done run twice (open -> done -> done) is a no-op the second time."""
    env.ingest_set("AR")
    item_id = a3(env)
    first = env.done(item_id)
    assert first.out_lines == [done_msg(item_id, "send the final contract to legal", "Karan Joshi")]
    snapshot = env.dump()
    second = env.done(item_id)
    assert second.out_lines == [already_msg(item_id)]
    assert second.code == 0
    assert env.dump() == snapshot


def test_DON_019_leading_zeros(env):
    """TC-DON-019-01: an ID with leading zeros is accepted as the same integer."""
    env.ingest_set("QP")
    item_id = q4(env)
    res = env.cli("done", "00" + str(item_id))
    assert res.code == 0, res.stderr
    assert res.out_lines == [done_msg(item_id, "confirm cloud budget with finance", "Sam Okafor")]
    assert env.rows("SELECT status FROM items WHERE id = ?", item_id)[0]["status"] == "done"
    res = env.cli("done", "0009999")
    assert res.code == 1
    assert "9999" in res.stderr


def test_DON_020_negative_id_exit_2(env):
    """TC-DON-020-01: a negative ID is a usage error with empty stdout."""
    env.ingest_set("QP")
    before = env.dump()
    res = env.done(-1)
    assert res.code == 2
    assert res.stderr.strip()
    assert res.stdout == ""
    assert env.dump() == before


def test_DON_021_two_ids_exit_2(env):
    """TC-DON-021-01: two IDs in one call is a usage error and changes nothing."""
    env.ingest_set("QP")
    id4, id5 = q4(env), q5(env)
    res = env.cli("done", str(id4), str(id5))
    assert res.code == 2
    assert res.stderr.strip()
    assert res.stdout == ""
    for item_id in (id4, id5):
        assert env.rows("SELECT status FROM items WHERE id = ?", item_id)[0]["status"] == "open"


def test_DON_022_errors_on_stderr(env):
    """TC-DON-022-01: errors go only to stderr with empty stdout."""
    env.ingest_set("QP")
    res = env.done(9999)
    assert "9999" in res.stderr
    assert res.stdout == ""
    res = env.cli("done", "abc")
    assert res.stderr.strip()
    assert res.stdout == ""


# --------------------------------------------------------------------------
# DON-023 .. DON-027
# --------------------------------------------------------------------------

def test_DON_023_db_option_isolation(env):
    """TC-DON-023-01: --db makes done touch only the given database."""
    env.ingest_set("AR")
    other = second_env(env, "qp-env")
    other.ingest_set("QP")
    assert env.db != other.db
    qp_hash = sha(other.db)
    item_id = a3(env)
    res = env.done(item_id, today="2026-10-15")
    assert res.code == 0, res.stderr
    row = env.rows("SELECT status, done_at FROM items WHERE id = ?", item_id)[0]
    assert (row["status"], row["done_at"]) == ("done", "2026-10-15")
    assert sha(other.db) == qp_hash


def test_DON_024_default_db(env, monkeypatch):
    """TC-DON-024-01: done without --db uses actiontrack.db in the cwd."""
    cwd = env.root / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    folder = env.build_set("AR")
    res = env.cli("ingest", str(folder), db=False)
    assert res.code == 0, res.stderr
    default_db = cwd / "actiontrack.db"
    assert default_db.exists()
    conn = sqlite3.connect(str(default_db))
    try:
        item_id = conn.execute(
            "SELECT i.id FROM items i JOIN people p ON p.id = i.owner_person_id"
            " WHERE p.full_name = ? AND i.task = ?",
            ("Karan Joshi", "send the final contract to legal")).fetchone()[0]
    finally:
        conn.close()
    res = env.cli("done", str(item_id), db=False)
    assert res.code == 0, res.stderr
    conn = sqlite3.connect(str(default_db))
    try:
        status = conn.execute("SELECT status FROM items WHERE id = ?", (item_id,)).fetchone()[0]
    finally:
        conn.close()
    assert status == "done"


def test_DON_025_missing_db(env, monkeypatch):
    """TC-DON-025-01: done with a missing database errors and creates no file."""
    cwd = env.root / "empty-cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    res = env.cli("done", "1", db=False)
    assert res.code == 1
    assert NO_DB_MSG in res.stderr
    assert res.stdout == ""
    assert not (cwd / "actiontrack.db").exists()
    missing = env.root / "missing.db"
    res = env.cli("--db", str(missing), "done", "1", db=False)
    assert res.code == 1
    assert NO_DB_MSG in res.stderr
    assert res.stdout == ""
    assert not missing.exists()
    assert not (cwd / "actiontrack.db").exists()


def test_DON_026_no_reopen_undo(env):
    """TC-DON-026-01: reopen and undo are usage errors that change nothing."""
    env.ingest_set("QP")
    item_id = q1(env)
    before = env.dump()
    for command in ("reopen", "undo"):
        res = env.cli(command, str(item_id))
        assert res.code == 2, command
        assert res.stderr.strip(), command
    row = env.rows("SELECT status, done_origin FROM items WHERE id = ?", item_id)[0]
    assert (row["status"], row["done_origin"]) == ("done", "note")
    assert env.dump() == before


def test_DON_027_usage_before_missing_db(env):
    """TC-DON-027-01: a usage error takes precedence over a missing database."""
    assert not env.db.exists()
    res = env.done("abc")
    assert res.code == 2
    assert res.stderr.strip()
    assert "no database found" not in res.stderr
    assert res.stdout == ""


def test_DON_027_owner_display_and_rerun(env):
    """TC-DON-027-02: ambiguous and unassigned owners print in list Owner display; re-run goes to stdout."""
    env.ingest_set("BM")
    other = second_env(env, "ar-env")
    other.ingest_set("AR")
    b1 = env.items(state="ambiguous", task="sign off the cutover checklist")[0]["id"]
    a2 = other.items(state="unassigned", task="update the CRM notes")[0]["id"]

    r1 = env.done(b1)
    assert r1.code == 0, r1.stderr
    assert r1.out_lines == [
        done_msg(b1, "sign off the cutover checklist", "Priya? (Priya Nair | Priya Shah)")]
    r2 = other.done(a2)
    assert r2.code == 0, r2.stderr
    assert r2.out_lines == [done_msg(a2, "update the CRM notes", "(unassigned)")]

    for runner, item_id in ((env, b1), (other, a2)):
        again = runner.done(item_id)
        assert again.code == 0
        assert again.out_lines == [already_msg(item_id)]
        assert again.stderr == ""
