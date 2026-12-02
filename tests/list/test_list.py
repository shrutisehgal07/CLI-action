"""Stage 3 tests for the ``list`` module (specs/list.md, test cases/list/Test.md).

One function per TC row, named ``test_<REQ>_<slug>``; the docstring starts with
the TC id.  Black box: everything goes through the CLI (``env``); the database
is only read with SQLite to find item IDs (items are identified by owner + task).
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from helpers.notes import LT_TASK, remove_line

# --------------------------------------------------------------------------
# Item labels of specs/list.md: label -> (owner, task substring).
# owner is a person's full name, "@ambiguous" or "@unassigned".
# --------------------------------------------------------------------------
LABELS: dict[str, tuple[str, str]] = {
    "Q1": ("Priya Nair", "revised quote"),
    "Q2": ("Rahul Mehta", "staging environment"),
    "Q3": ("Anita Desai", "first wireframes"),
    "Q4": ("Sam Okafor", "cloud budget"),
    "Q5": ("Rahul Mehta", "login screen"),
    "Q6": ("Meera Iyer", "procurement contact"),
    "Q7": ("Anita Desai", "updated wireframes"),
    "Q8": ("Rahul Mehta", "pagination"),
    "B1": ("@ambiguous", "cutover checklist"),
    "B2": ("Sam Okafor", "dry-run"),
    "B3": ("Karan Joshi", "export last quarter"),
    "B4": ("Rahul Verma", "schema mapping"),
    "S1": ("@ambiguous", "Anita's PR"),
    "S2": ("Anita Desai", "style guide"),
    "A1": ("Meera Iyer", "renewal call"),
    "A2": ("@unassigned", "CRM notes"),
    "A3": ("Karan Joshi", "final contract"),
    "A4": ("Priya Nair", "one-pager"),
    "T1": ("Karan Joshi", "Q4 cloud spend"),
    "T2": ("Priya Nair", "Q4 roadmap"),
    "L1": ("Lena Fischer", "twelve customer interviews"),
}

QP_ALL = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"]
BM_ALL = ["B1", "B2", "B3", "B4"]
COLUMNS = ["ID", "Owner", "Task", "Due", "Status", "Source"]
NO_DB_MSG = "no database found; run 'actiontrack ingest <folder>' first"


def lid(db: Path | str, label: str) -> int:
    """Item ID of a labelled item in the database at ``db``."""
    owner, sub = LABELS[label]
    conn = sqlite3.connect(str(db))
    try:
        if owner == "@ambiguous":
            rows = conn.execute("SELECT i.id, i.task FROM items i WHERE i.owner_state = 'ambiguous'").fetchall()
        elif owner == "@unassigned":
            rows = conn.execute("SELECT i.id, i.task FROM items i WHERE i.owner_state = 'unassigned'").fetchall()
        else:
            rows = conn.execute(
                "SELECT i.id, i.task FROM items i JOIN people p ON p.id = i.owner_person_id"
                " WHERE p.full_name = ?", (owner,)).fetchall()
    finally:
        conn.close()
    found = [r[0] for r in rows if sub.lower() in r[1].lower()]
    assert len(found) == 1, f"{label}: expected one item for {owner!r}/{sub!r}, found {found}"
    return found[0]


# --------------------------------------------------------------------------
# Output parsing
# --------------------------------------------------------------------------
class Table:
    def __init__(self, stdout: str):
        lines = stdout.splitlines()
        assert len(lines) >= 4, f"expected header, rows, blank line, count line; got {lines!r}"
        self.header = lines[0]
        self.offsets: list[int] = []
        pos = 0
        for col in COLUMNS:
            at = self.header.find(col, pos)
            assert at >= 0, f"header {self.header!r} lacks {col!r} (in order)"
            self.offsets.append(at)
            pos = at + len(col)
        self.count_line = lines[-1]
        assert lines[-2] == "", f"count line must be preceded by one empty line: {lines!r}"
        self.raw_rows = lines[1:-2]
        assert self.raw_rows, "table has no item rows"
        self.rows: list[dict[str, str]] = []
        for raw in self.raw_rows:
            assert raw.strip(), f"empty line inside the table: {lines!r}"
            cells = {}
            for i, col in enumerate(COLUMNS):
                off = self.offsets[i]
                assert len(raw) > off and raw[off] != " ", f"{col} value does not start at offset {off}: {raw!r}"
                assert off == 0 or raw[off - 1] == " ", f"{col} value overlaps previous column: {raw!r}"
                end = self.offsets[i + 1] if i + 1 < len(COLUMNS) else len(raw)
                cells[col] = raw[off:end].strip()
            self.rows.append(cells)
        n = len(self.rows)
        expected = "1 item" if n == 1 else f"{n} items"
        assert self.count_line == expected, f"count line {self.count_line!r}, expected {expected!r}"

    @property
    def ids(self) -> list[int]:
        return [int(r["ID"]) for r in self.rows]

    def row(self, item_id: int) -> dict[str, str]:
        found = [r for r in self.rows if int(r["ID"]) == item_id]
        assert len(found) == 1, f"item {item_id} shown {len(found)} times; ids={self.ids}"
        return found[0]


def run_ok(env, *args: str, today: str | None = ...) -> Table:
    """``list`` that must succeed and show at least one item; returns the parsed table."""
    res = env.list(*args, today=today)
    assert res.code == 0, f"exit {res.code}: {res.stderr}"
    assert res.stderr == ""
    return Table(res.stdout)


def assert_shown(env, table: Table, labels: list[str], *, ordered: bool = False, db=None) -> None:
    db = db or env.db
    expected = [lid(db, lb) for lb in labels]
    if ordered:
        assert table.ids == expected, f"rows {table.ids} != {expected} ({labels})"
    else:
        assert sorted(table.ids) == sorted(expected), f"rows {sorted(table.ids)} != {sorted(expected)} ({labels})"


def assert_error(res, code: int, *needles: str) -> None:
    assert res.code == code, f"exit {res.code}, expected {code}; stderr={res.stderr!r}"
    assert res.stdout == "", f"stdout must be empty, got {res.stdout!r}"
    assert res.stderr.strip() != ""
    for needle in needles:
        assert needle in res.stderr, f"{needle!r} not in stderr {res.stderr!r}"


def ingest_or(env):
    """Set OR: SU ingested, then re-ingested without the Anita line (S2 orphaned)."""
    folder = env.ingest_set("SU")
    remove_line(folder / "2026-10-07-standup.md", "- [ ] Anita to update the style guide")
    assert env.ingest(folder).code == 0
    return folder


def ingest_ox(env):
    """Set OX: AR ingested, then re-ingested without the Karan contract line (A3 orphaned)."""
    folder = env.ingest_set("AR")
    remove_line(folder / "2026-10-14-acme-renewal-wrapup.md",
                "- [ ] Karan to send the final contract to legal by tomorrow")
    assert env.ingest(folder).code == 0
    return folder


# --------------------------------------------------------------------------
# Default listing and computed status (LST-001 .. LST-008)
# --------------------------------------------------------------------------
def test_LST_001_default_lists_all(env):
    """TC-LST-001-01: default list shows all non-orphaned items incl. done"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    assert_shown(env, t, QP_ALL)
    assert t.row(lid(env.db, "Q1"))["Status"] == "done"
    assert t.row(lid(env.db, "Q2"))["Status"] == "done"


def test_LST_002_done_never_overdue(env):
    """TC-LST-002-01: a done item stays done long after its due date"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-12-01")
    q1 = t.row(lid(env.db, "Q1"))
    assert q1["Due"] == "2026-09-04"
    assert q1["Status"] == "done"


def test_LST_003_due_before_today_overdue(env):
    """TC-LST-003-01: an open item due before today is overdue"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    assert t.row(lid(env.db, "Q3"))["Status"] == "overdue"
    assert t.row(lid(env.db, "Q5"))["Status"] == "overdue"


def test_LST_004_due_today_open(env):
    """TC-LST-004-01: an open item due today is open"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-09")
    q5 = t.row(lid(env.db, "Q5"))
    assert q5["Due"] == "2026-09-09"
    assert q5["Status"] == "open"


def test_LST_004_day_after_due_overdue(env):
    """TC-LST-004-02: the same item becomes overdue the day after its due date"""
    env.ingest_set("AR")
    a3 = lid(env.db, "A3")
    t1 = run_ok(env, today="2026-10-15")
    assert t1.row(a3)["Due"] == "2026-10-15"
    assert t1.row(a3)["Status"] == "open"
    t2 = run_ok(env, today="2026-10-16")
    assert t2.row(a3)["Status"] == "overdue"


def test_LST_005_no_due_date_open(env):
    """TC-LST-005-01: an open item without due date is never overdue"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-12-01")
    for label in ("Q6", "Q8"):
        row = t.row(lid(env.db, label))
        assert row["Due"] == "-"
        assert row["Status"] == "open"


def test_LST_005_unassigned_no_due_open(env):
    """TC-LST-005-02: an unassigned item without due date is open"""
    env.ingest_set("AR")
    t = run_ok(env, today="2026-12-01")
    assert t.row(lid(env.db, "A2"))["Status"] == "open"


def test_LST_006_exactly_one_status(env):
    """TC-LST-006-01: every row has exactly one of done/overdue/open"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    expected = {"Q1": "done", "Q2": "done", "Q3": "overdue", "Q4": "open",
                "Q5": "overdue", "Q6": "open", "Q7": "open", "Q8": "open"}
    for row in t.rows:
        assert row["Status"] in ("done", "overdue", "open")
    for label, status in expected.items():
        assert t.row(lid(env.db, label))["Status"] == status, label
    assert len(t.rows) == 8


def test_LST_007_status_computed_db_unchanged(env):
    """TC-LST-007-01: status follows the injected today; list leaves the DB unchanged"""
    env.ingest_set("QP")
    before = env.dump()
    q3 = lid(env.db, "Q3")
    r1 = env.list(today="2026-09-02")
    r2 = env.list(today="2026-09-10")
    r3 = env.list(today="2026-09-10")
    for r in (r1, r2, r3):
        assert r.code == 0, r.stderr
    assert Table(r1.stdout).row(q3)["Status"] == "open"
    assert Table(r2.stdout).row(q3)["Status"] == "overdue"
    assert r2.stdout == r3.stdout
    assert env.dump() == before
    assert all(row["status"] in ("open", "done") for row in env.rows("SELECT status FROM items"))


def test_LST_008_bad_today_month(env):
    """TC-LST-008-01: a non-existent month in --today is a usage error"""
    env.ingest_set("QP")
    assert_error(env.list(today="2026-13-01"), 2, "2026-13-01")


def test_LST_008_bad_today_format(env):
    """TC-LST-008-02: a wrong-format --today is a usage error"""
    env.ingest_set("QP")
    assert_error(env.list(today="15/10/2026"), 2, "15/10/2026")


# --------------------------------------------------------------------------
# --status filter (LST-009 .. LST-012)
# --------------------------------------------------------------------------
def test_LST_009_status_open(env):
    """TC-LST-009-01: --status open shows only open items"""
    env.ingest_set("QP")
    t = run_ok(env, "--status", "open", today="2026-09-10")
    assert_shown(env, t, ["Q4", "Q6", "Q7", "Q8"])


def test_LST_010_status_done(env):
    """TC-LST-010-01: --status done shows only done items"""
    env.ingest_set("QP")
    t = run_ok(env, "--status", "done", today="2026-09-10")
    assert_shown(env, t, ["Q1", "Q2"])


def test_LST_011_status_overdue(env):
    """TC-LST-011-01: --status overdue shows only overdue items"""
    env.ingest_set("QP")
    t = run_ok(env, "--status", "overdue", today="2026-09-10")
    assert_shown(env, t, ["Q3", "Q5"])


def test_LST_012_bad_status(env):
    """TC-LST-012-01: an invalid --status value is a usage error"""
    env.ingest_set("QP")
    assert_error(env.list("--status", "closed"), 2, "open", "done", "overdue")


# --------------------------------------------------------------------------
# --due-before filter (LST-013 .. LST-015)
# --------------------------------------------------------------------------
def test_LST_013_due_before_strict(env):
    """TC-LST-013-01: --due-before excludes an item due exactly on D"""
    env.ingest_set("QP")
    t = run_ok(env, "--due-before", "2026-09-09", today="2026-09-10")
    assert_shown(env, t, ["Q3", "Q1", "Q2"])
    assert lid(env.db, "Q5") not in t.ids


def test_LST_013_due_before_earliest_equal(env):
    """TC-LST-013-02: --due-before equal to the earliest due date matches nothing"""
    env.ingest_set("QP")
    res = env.list("--due-before", "2026-09-03", today="2026-09-10")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "No items match."
    assert res.stderr == ""


def test_LST_014_excludes_no_due(env):
    """TC-LST-014-01: --due-before excludes items with no due date"""
    env.ingest_set("QP")
    t = run_ok(env, "--due-before", "2099-12-31", today="2026-09-10")
    assert_shown(env, t, ["Q1", "Q2", "Q3", "Q4", "Q5", "Q7"])
    assert lid(env.db, "Q6") not in t.ids
    assert lid(env.db, "Q8") not in t.ids


def test_LST_015_bad_due_before_text(env):
    """TC-LST-015-01: a non-date --due-before is a usage error"""
    env.ingest_set("QP")
    assert_error(env.list("--due-before", "next friday"), 2, "next friday")


def test_LST_015_bad_due_before_calendar(env):
    """TC-LST-015-02: an impossible calendar date in --due-before is a usage error"""
    env.ingest_set("QP")
    assert_error(env.list("--due-before", "2026-02-30"), 2, "2026-02-30")


# --------------------------------------------------------------------------
# --owner filter (LST-016 .. LST-020)
# --------------------------------------------------------------------------
def test_LST_016_owner_full_name(env):
    """TC-LST-016-01: --owner full name shows that person's items"""
    env.ingest_set("QP")
    t = run_ok(env, "--owner", "Rahul Mehta", today="2026-09-10")
    assert_shown(env, t, ["Q2", "Q5", "Q8"])


def test_LST_017_unique_first_name(env):
    """TC-LST-017-01: a unique first name acts as the full name"""
    env.ingest_set("QP")
    t = run_ok(env, "--owner", "Anita", today="2026-09-10")
    assert_shown(env, t, ["Q3", "Q7"])
    assert all(r["Owner"] == "Anita Desai" for r in t.rows)


def test_LST_018_ambiguous_first_name(env):
    """TC-LST-018-01: an ambiguous first name in --owner is a runtime error"""
    env.ingest_set("BM")
    assert_error(env.list("--owner", "Priya"), 1, "Priya Nair", "Priya Shah")


def test_LST_019_candidate_match(env):
    """TC-LST-019-01: --owner also returns ambiguous items where the person is a candidate"""
    env.ingest_set("BM")
    t = run_ok(env, "--owner", "Priya Shah", today="2026-10-15")
    assert_shown(env, t, ["B1"])
    assert t.row(lid(env.db, "B1"))["Owner"] == "Priya? (Priya Nair | Priya Shah)"


def test_LST_020_unassigned_not_matched(env):
    """TC-LST-020-01: unassigned items never match --owner"""
    env.ingest_set("AR")
    t = run_ok(env, "--owner", "Meera Iyer", today="2026-10-15")
    assert lid(env.db, "A1") in t.ids
    assert lid(env.db, "A2") not in t.ids


# --------------------------------------------------------------------------
# Combining filters (LST-021)
# --------------------------------------------------------------------------
def test_LST_021_filters_and(env):
    """TC-LST-021-01: combined filters are ANDed"""
    env.ingest_set("QP")
    t1 = run_ok(env, "--owner", "Rahul Mehta", "--status", "overdue", today="2026-09-10")
    assert_shown(env, t1, ["Q5"])
    t2 = run_ok(env, "--status", "open", "--due-before", "2026-09-18", today="2026-09-10")
    assert_shown(env, t2, ["Q7"])
    assert lid(env.db, "Q4") not in t2.ids


# --------------------------------------------------------------------------
# Orphaned items (LST-022, LST-023)
# --------------------------------------------------------------------------
def test_LST_022_orphaned_hidden(env):
    """TC-LST-022-01: orphaned items are hidden by default"""
    ingest_or(env)
    s2 = lid(env.db, "S2")
    assert env.rows("SELECT orphaned FROM items WHERE id = ?", s2)[0]["orphaned"] == 1
    t = run_ok(env, today="2026-10-15")
    assert_shown(env, t, ["S1"])
    assert lid(env.db, "S2") not in t.ids


def test_LST_023_include_orphaned(env):
    """TC-LST-023-01: --include-orphaned shows orphaned items, marked only on those rows"""
    ingest_or(env)
    t = run_ok(env, "--include-orphaned", today="2026-10-15")
    assert_shown(env, t, ["S1", "S2"])
    assert t.row(lid(env.db, "S2"))["Status"] == "open (orphaned)"
    assert t.row(lid(env.db, "S1"))["Status"] == "overdue"


# --------------------------------------------------------------------------
# Output format (LST-024 .. LST-033)
# --------------------------------------------------------------------------
def test_LST_024_table_headers_aligned(env):
    """TC-LST-024-01: aligned table with the 6 headers in order"""
    env.ingest_set("QP")
    res = env.list(today="2026-09-10")
    assert res.code == 0, res.stderr
    header = res.out_lines[0]
    positions = [header.index(c) for c in COLUMNS]
    assert positions == sorted(positions) and len(set(positions)) == 6
    t = Table(res.stdout)  # checks every column of every row starts at its header offset
    due_off = header.index("Due")
    for raw in t.raw_rows:
        assert raw[due_off] != " " and raw[due_off - 1] == " "


def test_LST_025_stable_ids(env):
    """TC-LST-025-01: item IDs are stable across a re-ingest"""
    folder = env.ingest_set("QP")
    before = {lb: lid(env.db, lb) for lb in QP_ALL}
    t1 = run_ok(env, today="2026-09-10")
    assert env.ingest(folder).code == 0
    t2 = run_ok(env, today="2026-09-10")
    for label, item_id in before.items():
        assert t1.row(item_id)["Task"] == t2.row(item_id)["Task"], label
        assert t1.row(item_id)["Owner"] == t2.row(item_id)["Owner"], label
    assert sorted(t1.ids) == sorted(t2.ids) == sorted(before.values())
    assert {lb: lid(env.db, lb) for lb in QP_ALL} == before


def test_LST_026_due_format(env):
    """TC-LST-026-01: Due shows YYYY-MM-DD or -"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    assert t.row(lid(env.db, "Q1"))["Due"] == "2026-09-04"
    assert t.row(lid(env.db, "Q5"))["Due"] == "2026-09-09"
    assert t.row(lid(env.db, "Q6"))["Due"] == "-"
    assert t.row(lid(env.db, "Q8"))["Due"] == "-"
    for row in t.rows:
        assert row["Due"] == "-" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["Due"])


def test_LST_027_owner_full_name(env):
    """TC-LST-027-01: a resolved owner shows the full name"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    assert t.row(lid(env.db, "Q1"))["Owner"] == "Priya Nair"


def test_LST_028_ambiguous_owner_display(env):
    """TC-LST-028-01: an ambiguous owner shows First? (A | B)"""
    env.ingest_set("SU")
    t = run_ok(env, today="2026-10-15")
    assert t.row(lid(env.db, "S1"))["Owner"] == "Rahul? (Rahul Mehta | Rahul Verma)"


def test_LST_029_unassigned_display(env):
    """TC-LST-029-01: an unassigned item shows (unassigned)"""
    env.ingest_set("AR")
    row = run_ok(env, today="2026-10-15").row(lid(env.db, "A2"))
    assert row["Owner"] == "(unassigned)"
    assert row["Due"] == "-"
    assert row["Status"] == "open"


def test_LST_030_source_newest_plus_n(env):
    """TC-LST-030-01: Source is the newest note file plus ' +N' for other notes"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    assert t.row(lid(env.db, "Q1"))["Source"] == "2026-09-15-quote-portal-weekly.md +2"
    assert t.row(lid(env.db, "Q2"))["Source"] == "2026-09-08-quote-portal-weekly.md +1"
    assert t.row(lid(env.db, "Q3"))["Source"] == "2026-09-01-quote-portal-kickoff.md"


def test_LST_031_sort_order(env):
    """TC-LST-031-01: rows sort by due date, no-due last, ties by ID"""
    env.ingest_set("QP")
    t = run_ok(env, today="2026-09-10")
    assert_shown(env, t, ["Q3", "Q1", "Q2", "Q5", "Q7", "Q4", "Q6", "Q8"], ordered=True)
    assert t.ids[-2] < t.ids[-1]


def test_LST_032_no_items_match(env):
    """TC-LST-032-01: an empty result prints No items match. with exit 0"""
    env.ingest_set("QP")
    res = env.list("--owner", "Meera", "--status", "done", today="2026-09-10")
    assert res.code == 0, res.stderr
    assert res.stdout.strip() == "No items match."
    assert len(res.out_lines) == 1
    assert "items" not in res.stdout and "ID" not in res.stdout


def test_LST_033_count_line(env):
    """TC-LST-033-01: count line is 'N items' / '1 item' after a blank line"""
    env.ingest_set("QP")
    r1 = env.list(today="2026-09-10")
    assert r1.code == 0, r1.stderr
    lines = r1.out_lines
    assert lines[-1] == "8 items"
    assert lines[-2] == ""
    assert lines[-3].strip() != ""
    r2 = env.list("--owner", "Rahul Mehta", "--status", "overdue", today="2026-09-10")
    assert r2.code == 0, r2.stderr
    lines = r2.out_lines
    assert lines[-1] == "1 item"
    assert lines[-2] == ""
    assert lines[-3].strip() != ""


# --------------------------------------------------------------------------
# Orphaned details, Source details, owner display, no truncation (LST-034 .. LST-038)
# --------------------------------------------------------------------------
def test_LST_034_orphaned_marker_status(env):
    """TC-LST-034-01: orphaned marker follows the computed status; --status ignores it"""
    ingest_ox(env)
    a3 = lid(env.db, "A3")
    assert env.rows("SELECT orphaned, due_date FROM items WHERE id = ?", a3)[0]["orphaned"] == 1
    t1 = run_ok(env, "--include-orphaned", today="2026-10-15")
    assert t1.row(a3)["Status"] == "open (orphaned)"
    t2 = run_ok(env, "--include-orphaned", "--status", "overdue", today="2026-10-20")
    assert t2.row(a3)["Status"] == "overdue (orphaned)"
    res = env.list("--include-orphaned", "--status", "open", today="2026-10-20")
    assert res.code == 0, res.stderr
    if res.stdout.strip() != "No items match.":
        assert a3 not in Table(res.stdout).ids


def test_LST_035_orphaned_source_dash(env):
    """TC-LST-035-01: an orphaned item's Source is -"""
    ingest_or(env)
    t = run_ok(env, "--include-orphaned", today="2026-10-15")
    assert t.row(lid(env.db, "S2"))["Source"] == "-"
    assert t.row(lid(env.db, "S1"))["Source"] == "2026-10-07-standup.md"


def test_LST_036_source_tie_filename(env):
    """TC-LST-036-01: a same-date Source tie is broken by filename ascending"""
    env.ingest_set("TB")
    t = run_ok(env, today="2026-10-01")
    assert t.row(lid(env.db, "T1"))["Source"] == "2026-09-30-finance-huddle.md +1"
    assert t.row(lid(env.db, "T2"))["Source"] == "2026-09-30-standup.md"


def test_LST_037_candidates_alphabetical(env):
    """TC-LST-037-01: ambiguous candidates sorted alphabetically, not by attendee order"""
    env.ingest_set("BM")
    # precondition from the fixture: the attendee line lists Priya Shah before Priya Nair
    attendees = env.rows(
        "SELECT p.full_name FROM note_attendees a JOIN people p ON p.id = a.person_id"
        " ORDER BY a.rowid")
    names = [r["full_name"] for r in attendees]
    assert names.index("Priya Shah") < names.index("Priya Nair")
    t = run_ok(env, today="2026-10-15")
    assert t.row(lid(env.db, "B1"))["Owner"] == "Priya? (Priya Nair | Priya Shah)"


def test_LST_038_no_truncation(env, monkeypatch):
    """TC-LST-038-01: long Task text is never truncated or wrapped"""
    env.ingest_set("LT")
    monkeypatch.setenv("COLUMNS", "40")
    res = env.list(today="2026-10-22")
    assert res.code == 0, res.stderr
    assert len(LT_TASK) == 156
    assert "..." not in res.stdout and "…" not in res.stdout
    assert len(res.out_lines) == 4  # header, one row, blank line, count line
    t = Table(res.stdout)  # also checks each value starts at its header offset
    row = t.row(lid(env.db, "L1"))
    assert row["Task"] == LT_TASK
    assert row["Due"] == "2026-10-30"
    assert t.raw_rows[0][t.offsets[3]:].startswith("2026-10-30")
    assert LT_TASK in res.out_lines[1]


# --------------------------------------------------------------------------
# --owner name matching (LST-039 .. LST-042)
# --------------------------------------------------------------------------
def test_LST_039_owner_case_insensitive(env):
    """TC-LST-039-01: --owner is case-insensitive"""
    env.ingest_set("QP")
    t1 = run_ok(env, "--owner", "anita", today="2026-09-10")
    assert_shown(env, t1, ["Q3", "Q7"])
    t2 = run_ok(env, "--owner", "RAHUL MEHTA", today="2026-09-10")
    assert_shown(env, t2, ["Q2", "Q5", "Q8"])


def test_LST_040_first_initial_form(env):
    """TC-LST-040-01: --owner 'First L.' resolves the person; unknown initials error"""
    env.ingest_set("QP")
    t = run_ok(env, "--owner", "rahul m.", today="2026-09-10")
    assert_shown(env, t, ["Q2", "Q5", "Q8"])
    assert_error(env.list("--owner", "Anita X."), 1, "unknown person: Anita X.")


def test_LST_041_surname_unknown(env):
    """TC-LST-041-01: a surname alone is an unknown person"""
    env.ingest_set("QP")
    assert_error(env.list("--owner", "Mehta"), 1, "unknown person: Mehta")


def test_LST_042_unknown_person(env):
    """TC-LST-042-01: an unknown name or placeholder word is 'unknown person: <name>'"""
    env.ingest_set("AR")
    for name in ("Zoe", "Someone"):
        res = env.list("--owner", name)
        assert_error(res, 1, f"unknown person: {name}")
        assert "No items match." not in res.stdout


# --------------------------------------------------------------------------
# Exit codes, streams and database (LST-043 .. LST-048)
# --------------------------------------------------------------------------
def test_LST_043_unknown_option_missing_value(env):
    """TC-LST-043-01: an unknown option or a missing value is a usage error"""
    env.ingest_set("QP")
    assert_error(env.list("--sort", "owner"), 2)
    assert_error(env.list("--status"), 2)


def test_LST_044_streams(env):
    """TC-LST-044-01: a successful list writes only to stdout"""
    env.ingest_set("QP")
    res = env.list(today="2026-09-10")
    assert res.code == 0
    assert res.stderr == ""
    lines = res.out_lines
    assert len(lines) == 11  # header + 8 rows + blank + count line
    assert lines[-1] == "8 items"
    t = Table(res.stdout)
    assert len(t.rows) == 8


def test_LST_045_db_option(env):
    """TC-LST-045-01: --db selects the database to read"""
    qp_db = env.root / "qp.db"
    bm_db = env.root / "bm.db"
    for set_name, db in (("QP", qp_db), ("BM", bm_db)):
        folder = env.build_set(set_name)
        res = env.cli("--db", str(db), "ingest", str(folder))
        assert res.code == 0, res.stderr
    res = env.cli("--db", str(bm_db), "list", today="2026-10-15")
    assert res.code == 0, res.stderr
    assert_shown(env, Table(res.stdout), BM_ALL, db=bm_db)
    res = env.cli("--db", str(qp_db), "list", today="2026-09-10")
    assert res.code == 0, res.stderr
    assert_shown(env, Table(res.stdout), QP_ALL, db=qp_db)


def test_LST_046_default_db(env, monkeypatch):
    """TC-LST-046-01: without --db the cwd actiontrack.db is read"""
    cwd = env.folder("cwd")
    folder = env.build_set("QP")
    monkeypatch.chdir(cwd)
    res = env.cli("ingest", str(folder), db=False)
    assert res.code == 0, res.stderr
    default_db = cwd / "actiontrack.db"
    assert default_db.exists()
    res = env.cli("list", db=False, today="2026-09-10")
    assert res.code == 0, res.stderr
    assert_shown(env, Table(res.stdout), QP_ALL, db=default_db)


def test_LST_047_missing_db(env, monkeypatch):
    """TC-LST-047-01: a missing database gives an error and is not created"""
    cwd = env.folder("cwd")
    monkeypatch.chdir(cwd)
    res = env.cli("list", db=False)
    assert_error(res, 1, NO_DB_MSG)
    assert not (cwd / "actiontrack.db").exists()
    missing = env.root / "missing.db"
    res = env.cli("--db", str(missing), "list")
    assert_error(res, 1, NO_DB_MSG)
    assert not missing.exists()


def test_LST_048_usage_error_beats_missing_db(env, monkeypatch):
    """TC-LST-048-01: a usage error wins over a missing database"""
    cwd = env.folder("cwd")
    monkeypatch.chdir(cwd)
    res = env.cli("list", "--status", "closed", db=False)
    assert res.code == 2, f"exit {res.code}; stderr={res.stderr!r}"
    assert res.stdout == ""
    assert res.stderr.strip() != ""
    assert "no database found" not in res.stderr
    assert not (cwd / "actiontrack.db").exists()


def test_LST_048_no_match_stdout(env):
    """TC-LST-048-02: No items match. goes to stdout with empty stderr"""
    env.ingest_set("QP")
    res = env.list("--owner", "Meera", "--status", "done", today="2026-09-10")
    assert res.code == 0
    assert res.stdout.strip() == "No items match."
    assert res.stderr == ""
