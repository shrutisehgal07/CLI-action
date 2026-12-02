"""Stage 3 pytest file for the ``ingest`` module (task T-SET-00, RED first).

One function per row of ``test cases/ingest/Test.md`` (95 rows).  Black box: every
test drives the CLI through the ``env`` fixture and reads results with SQLite
(table and column names from ``specs/data-model.md``).  "Today" is always injected
(``--today 2026-10-15`` by default); Gmail is never involved.

Conventions in this file
------------------------
* ``N`` is the read-only sample folder ``tests/fixtures/notes`` (never edited; a
  writable copy is made with ``env.samples()`` when a test changes a file).
* ``at(env, path, line)`` returns every stored occurrence at a note line joined
  with its item and owner; ``expect(...)`` asserts fields of the single one.
* Occurrence-level facts (due date of a line) are read from ``occurrences``;
  item-level facts (task, owner) from ``items``.  For a line whose family has
  reworded siblings the display task would come from the newest note (DM-036),
  so those lines are checked by ingesting the file on its own (``task_alone``).
* Warning and skip wording is not fixed by the spec; tests assert that the
  stderr line names the file (and the line / value where the spec says so).
* The summary counts are parsed tolerantly (``95 new items`` or ``items new: 95``).
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import sqlite3
from pathlib import Path

from helpers.env import TABLES, Env
from helpers.notes import SAMPLES, copy_samples, edit_note, make_note, remove_line, write_note

EM = "—"

# --- sample file names ------------------------------------------------------
KICKOFF = "2026-09-01-quote-portal-kickoff.md"
SU_0902 = "2026-09-02-standup.md"
BMS_0903 = "2026-09-03-billing-migration-sync.md"
QPW_0908 = "2026-09-08-quote-portal-weekly.md"
EMPTY = "2026-09-09-notes-final-v2.md"
QA_0909 = "2026-09-09-qa-standup.md"
ACME_PREP = "2026-09-10-acme-renewal-prep.md"
OFD_0914 = "2026-09-14-onboarding-flow-design.md"
QPW_0915 = "2026-09-15-quote-portal-weekly.md"
SU_0916 = "2026-09-16-standup.md"
BMS_0917 = "2026-09-17-billing-migration-sync.md"
DESIGN = "2026-09-18-design-review.md"
TXT = "2026-09-19-offsite-draft.txt"
INCIDENT = "2026-09-21-incident-review.md"
QPW_0922 = "2026-09-22-quote-portal-weekly.md"
SU_0923 = "2026-09-23-standup.md"
CUTOVER = "2026-09-29-billing-cutover-planning.md"
OFFSITE = "2026-09-30-q4-offsite.md"
SU_0930 = "2026-09-30-standup.md"
QPW_1001 = "2026-10-01-quote-portal-weekly.md"
FINANCE = "2026-10-02-finance-sync.md"
SALES = "2026-10-03-sales-pipeline.md"
RETRO = "2026-10-05-onboarding-retro.md"
QPW_1006 = "2026-10-06-quote-portal-weekly.md"
SU_1007 = "2026-10-07-standup.md"
GONOGO = "2026-10-08-billing-go-no-go.md"
SECURITY = "2026-10-09-security-review.md"
SALES_WEEKLY = "2026-10-10-sales-weekly.md"
QPW_1013 = "2026-10-13-quote-portal-weekly.md"
WRAPUP = "2026-10-14-acme-renewal-wrapup.md"
SCRATCH = "scratch.md"
UNTITLED = "untitled.md"

# skipped sample files and the reason pattern their skip line must carry
MALFORMED = {
    EMPTY: r"empty",
    SCRATCH: r"utf-?8|corrupt",
    UNTITLED: r"no meeting date",
}

NINE_PEOPLE = sorted([
    "Priya Nair", "Rahul Mehta", "Anita Desai", "Sam Okafor", "Karan Joshi",
    "Rahul Verma", "Priya Shah", "Meera Iyer", "Lena Fischer",
])

_ANY = object()

LINE_SQL = """
SELECT o.id AS occ_id, o.item_id, o.line_no, o.raw_text, o.form, o.checked, o.due_raw,
       o.due_date AS occ_due, o.helper_note, n.path AS note_path,
       i.owner_state, i.owner_person_id, i.owner_raw, i.task, i.task_key,
       i.due_date AS item_due, i.status, i.done_origin, i.orphaned, p.full_name AS owner
FROM occurrences o
JOIN notes n ON n.id = o.note_id
JOIN items i ON i.id = o.item_id
LEFT JOIN people p ON p.id = i.owner_person_id
"""


# --- helpers ----------------------------------------------------------------
def sibling(env: Env, name: str) -> Env:
    """A second, independent workspace (own database) under the same temp root."""
    root = env.root / name
    root.mkdir(parents=True, exist_ok=True)
    return Env(root)


def ok(result, code: int = 0):
    assert result.code == code, f"exit {result.code} (wanted {code}); stderr:\n{result.stderr}"
    return result


def ingest_ok(env: Env, folder, *extra: str, today=...):
    return ok(env.ingest(folder, *extra, today=today))


def lineno(path: Path, text: str) -> int:
    """1-based line number of the first line of ``path`` containing ``text``."""
    for n, line in enumerate(path.read_bytes().decode("utf-8").splitlines(), 1):
        if text in line:
            return n
    raise AssertionError(f"{text!r} not found in {path.name}")


def append_line(path: Path, text: str) -> None:
    data = path.read_bytes().decode("utf-8")
    if not data.endswith("\n"):
        data += "\n"
    path.write_bytes((data + text + "\n").encode("utf-8"))


def at(env: Env, path: str, line: int):
    """All occurrences stored for a note line (joined with item and owner)."""
    return env.rows(LINE_SQL + " WHERE n.path = ? AND o.line_no = ? ORDER BY p.full_name, o.id",
                    path, line)


def one(env: Env, path: str, line: int):
    rows = at(env, path, line)
    assert len(rows) == 1, f"{path}:{line}: expected exactly one occurrence, found {len(rows)}"
    return rows[0]


def note_occurrences(env: Env, path: str):
    return env.rows(LINE_SQL + " WHERE n.path = ? ORDER BY o.line_no, p.full_name", path)


def expect(env: Env, path: str, line: int, *, owner=_ANY, state=_ANY, raw=_ANY, task=_ANY,
           due=_ANY, item_due=_ANY, form=_ANY, checked=_ANY, status=_ANY, helper=_ANY,
           due_raw=_ANY, cands=_ANY, orphaned=_ANY):
    """Assert fields of the single occurrence at ``path:line``; returns the row."""
    r = one(env, path, line)
    where = f"{path}:{line}"

    def eq(label, actual, wanted):
        if wanted is not _ANY:
            assert actual == wanted, f"{where} {label}: {actual!r} != {wanted!r}"

    eq("owner", r["owner"], owner)
    eq("owner_state", r["owner_state"], state)
    eq("owner_raw", r["owner_raw"], raw)
    eq("task", r["task"], task)
    eq("occurrence due", r["occ_due"], due)
    eq("item due", r["item_due"], item_due)
    eq("form", r["form"], form)
    eq("checked", r["checked"], checked)
    eq("status", r["status"], status)
    eq("helper_note", r["helper_note"], helper)
    eq("due_raw", r["due_raw"], due_raw)
    eq("orphaned", r["orphaned"], orphaned)
    if cands is not _ANY:
        assert env.candidates(r["item_id"]) == sorted(cands), f"{where} candidates"
    return r


def note_row(env: Env, path: str):
    rows = env.rows("SELECT * FROM notes WHERE path = ?", path)
    assert len(rows) == 1, f"expected one note row for {path}, found {len(rows)}"
    return rows[0]


def note_paths(env: Env) -> list[str]:
    return sorted(r["path"] for r in env.rows("SELECT path FROM notes"))


def attendees(env: Env, path: str) -> list[str]:
    return [r["full_name"] for r in env.rows(
        "SELECT p.full_name FROM note_attendees a JOIN notes n ON n.id = a.note_id"
        " JOIN people p ON p.id = a.person_id WHERE n.path = ? ORDER BY p.full_name", path)]


def nothing_stored(e: Env) -> bool:
    if not e.db.exists():
        return True
    try:
        return all(e.count(t) == 0 for t in ("notes", "items", "occurrences", "people"))
    except sqlite3.Error:
        return True


def assert_no_cr(env: Env) -> None:
    for table, rows in env.dump().items():
        for row in rows:
            for value in row:
                if isinstance(value, str):
                    assert "\r" not in value, f"carriage return stored in {table}: {value!r}"


def task_alone(env: Env, name: str, fname: str, line: int) -> str:
    """Ingest one sample file on its own (own database) and return the task at ``line``."""
    e = sibling(env, name)
    folder = e.samples("src", names=[fname])
    ingest_ok(e, folder)
    return one(e, fname, line)["task"]


def put(folder: Path, fname: str, text: str, *, date: str = "2026-10-01",
        attendees: str | list[str] | None = "Sam Okafor", title: str = "T") -> int:
    """Write a one-item note in the standard header format; return the item's line number."""
    path = make_note(folder, fname, title=title, date=date, attendees=attendees, items=[text])
    return lineno(path, text)


# --- stderr / stdout helpers ------------------------------------------------
def skipped_with_reason(res, name: str, reason_re: str | None = None) -> None:
    hits = [ln for ln in res.err_lines if name in ln]
    assert hits, f"{name} is not listed on stderr:\n{res.stderr}"
    if reason_re is None:
        assert any(len(ln.replace(name, "").strip(" :-\t[]()")) > 0 for ln in hits), \
            f"no reason given for {name}: {hits}"
    else:
        assert any(re.search(reason_re, ln, re.I) for ln in hits), \
            f"reason /{reason_re}/ missing for {name}: {hits}"


def warns(env: Env, res, fname: str, line: int) -> list[str]:
    """stderr lines naming ``fname`` and the line number ``line``."""
    out = []
    for ln in res.err_lines:
        if fname not in ln:
            continue
        clean = ln.replace(str(env.root), "").replace(fname, "")
        if re.search(rf"(?<!\d){line}(?!\d)", clean):
            out.append(ln)
    return out


_LABELS = {
    "read": r"files?\s+read",
    "new": r"new\s+items?|items?\s+new|new",
    "updated": r"updated\s+items?|items?\s+updated|updated",
    "merged": r"duplicates?\s+merged|merged\s+duplicates?|merged",
    "unchanged": r"unchanged\s+files?|files?\s+unchanged|unchanged",
}


def _count(text: str, label: str):
    pat = _LABELS[label]
    m = re.search(rf"(\d+)[ \t]+(?:{pat})\b", text, re.I)
    if m:
        return int(m.group(1))
    m = re.search(rf"(?:{pat})[:= \t]{{0,3}}(\d+)", text, re.I)
    return int(m.group(1)) if m else None


def counts(res) -> dict:
    """The five summary counts from stdout (None when a count is not found)."""
    return {k: _count(res.stdout, k) for k in _LABELS}


def item_sig(e: Env, *, display: bool = True):
    """Order-independent signature of all items (owner, candidates, key, due, status, #occ)."""
    out = []
    for r in e.items():
        cands = tuple(e.candidates(r["id"])) if r["owner_state"] == "ambiguous" else ()
        n = e.rows("SELECT COUNT(*) AS n FROM occurrences WHERE item_id = ?", r["id"])[0]["n"]
        row = [r["owner_name"], r["owner_state"], cands, r["task_key"], r["due_date"], r["status"], n]
        if display:
            row += [r["task"], r["owner_raw"]]
        out.append(tuple(row))
    return sorted(out, key=repr)


# ============================================================================
# 1. Command and file discovery
# ============================================================================
def test_ING_001_one_folder_argument(env):
    """TC-ING-001-01: ingest takes one folder argument and rejects a missing one."""
    ok(env.ingest(SAMPLES))
    assert env.count("items") > 0
    two = sibling(env, "two")
    res = two.cli("ingest")
    assert res.code == 2
    assert res.stderr.strip() != ""
    assert nothing_stored(two)


def test_ING_002_recursive_case_insensitive(env):
    """TC-ING-002-01: .md files are read at any depth and case-insensitively."""
    res = ingest_ok(env, SAMPLES)
    assert counts(res)["read"] == 32
    for name in MALFORMED:
        assert any(name in ln for ln in res.err_lines), f"{name} not reported as skipped"
    assert len([n for n in MALFORMED if any(n in ln for ln in res.err_lines)]) == 3

    a = sibling(env, "a")
    dir_a = a.folder("dirA")
    copy_samples(dir_a, [SU_0902])
    copy_samples(dir_a / "archive", [BMS_0903])
    ingest_ok(a, dir_a)
    assert a.item(owner="Sam Okafor", task="share the VPN guide")
    karan = a.item(owner="Karan Joshi", task="export last quarter invoices")
    assert karan["due_date"] == "2026-09-10"

    b = sibling(env, "b")
    dir_b = b.folder("dirB")
    shutil.copyfile(SAMPLES / SU_0902, dir_b / "2026-09-02-standup.MD")
    ingest_ok(b, dir_b)
    assert sorted(r["task"] for r in b.items()) == ["open the repo access request",
                                                    "share the VPN guide"]


def test_ING_003_non_md_ignored(env):
    """TC-ING-003-01: non-.md files are ignored and not reported as malformed."""
    res = ingest_ok(env, SAMPLES)
    assert env.rows("SELECT id FROM items WHERE task LIKE ?", "%Book the venue%") == []
    assert TXT not in res.stderr
    assert "offsite-draft" not in res.stderr
    assert TXT not in note_paths(env)


def test_ING_004_relative_note_path(env):
    """TC-ING-004-01: notes are identified by their path relative to the folder."""
    dir_a = env.folder("dirA")
    copy_samples(dir_a, [SU_0902])
    copy_samples(dir_a / "archive", [BMS_0903])
    ingest_ok(env, dir_a)
    assert note_paths(env) == sorted([SU_0902, "archive/" + BMS_0903])


# ============================================================================
# 2. Reading files and malformed notes
# ============================================================================
def test_ING_005_crlf_no_cr_stored(env):
    """TC-ING-005-01: CRLF files parse like LF and no carriage return is stored."""
    assert b"\r\n" in (SAMPLES / FINANCE).read_bytes()  # precondition: the sample is CRLF
    ingest_ok(env, SAMPLES)
    assert sorted(r["line_no"] for r in note_occurrences(env, FINANCE)) == [9, 10, 11, 12]
    expect(env, FINANCE, 12, owner="Karan Joshi", task="prepare the board finance slide",
           due="2026-10-12")
    assert attendees(env, FINANCE) == ["Karan Joshi", "Meera Iyer", "Sam Okafor"]
    assert_no_cr(env)


def test_ING_006_non_ascii_preserved(env):
    """TC-ING-006-01: non-ASCII text (em dash) is preserved and the note is not skipped."""
    res = ingest_ok(env, SAMPLES)
    assert FINANCE not in " ".join(ln for ln in res.err_lines if "skip" in ln.lower())
    note_row(env, FINANCE)  # stored, i.e. not skipped
    expect(env, FINANCE, 10, owner="Sam Okafor", task=f"cut cloud costs by 10% {EM} proposal")


def test_ING_007_binary_file_skipped(env):
    """TC-ING-007-01: a binary / non-UTF-8 .md is skipped with a reason, nothing stored."""
    res = ingest_ok(env, SAMPLES)
    skipped_with_reason(res, SCRATCH, MALFORMED[SCRATCH])
    assert SCRATCH not in note_paths(env)
    assert env.rows("SELECT o.id FROM occurrences o JOIN notes n ON n.id = o.note_id"
                    " WHERE n.path = ?", SCRATCH) == []


def test_ING_007_invalid_utf8_and_nul_skipped(env):
    """TC-ING-007-02: a truncated multi-byte sequence or a NUL byte makes the file malformed."""
    d = env.folder("mixed")
    make_note(d, "ok.md", date="2026-10-01", items=["- [ ] Sam to ship it"])
    write_note(d, "bad1.md", b"# Meeting: X\nDate: 2026-10-01\n\xE2\x82")
    write_note(d, "bad2.md", b"# Meeting: X\nDate: 2026-10-01\nAttendees: Sam Okafor\n\n"
                             b"- [ ] Sam to hide\x00 it\n")
    res = ingest_ok(env, d)
    skipped_with_reason(res, "bad1.md")
    skipped_with_reason(res, "bad2.md")
    assert note_paths(env) == ["ok.md"]
    assert [r["task"] for r in env.items()] == ["ship it"]


def test_ING_008_empty_files_skipped(env):
    """TC-ING-008-01: empty and whitespace-only .md files are skipped as empty."""
    res = ingest_ok(env, SAMPLES)
    skipped_with_reason(res, EMPTY, "empty")
    assert EMPTY not in note_paths(env)

    e2 = sibling(env, "blank")
    d = e2.folder("d")
    write_note(d, "2026-09-30-blank.md", "\n  \n\n   \n")
    res2 = e2.ingest(d)
    skipped_with_reason(res2, "2026-09-30-blank.md", "empty")
    assert nothing_stored(e2)


def test_ING_009_no_date_skipped(env):
    """TC-ING-009-01: a note with no determinable meeting date is skipped."""
    res = ingest_ok(env, SAMPLES)
    skipped_with_reason(res, UNTITLED, MALFORMED[UNTITLED])
    assert UNTITLED not in note_paths(env)
    assert env.rows("SELECT id FROM items WHERE task LIKE ? OR task LIKE ?",
                    "%chase the vendor%", "%send the slides%") == []


def test_ING_010_run_continues_after_skip(env):
    """TC-ING-010-01: malformed files do not abort the run (32 notes stored)."""
    ok(env.ingest(SAMPLES))
    assert env.count("notes") == 32


def test_ING_011_note_without_items(env):
    """TC-ING-011-01: a valid note with no items is stored with zero occurrences."""
    d = env.folder("d")
    write_note(d, "2026-10-16-retro.md",
               "# Meeting: Retro\nDate: 2026-10-16\nAttendees: Sam Okafor\n\n"
               "## Discussion\nWe looked back at the sprint. Nothing to act on.\n")
    res = ingest_ok(env, d)
    note_row(env, "2026-10-16-retro.md")
    assert note_occurrences(env, "2026-10-16-retro.md") == []
    assert "2026-10-16-retro.md" not in res.stderr


# ============================================================================
# 3. Note header
# ============================================================================
def test_ING_012_header_format(env):
    """TC-ING-012-01: the header-line format gives title, date and attendees."""
    ingest_ok(env, SAMPLES)
    n = note_row(env, KICKOFF)
    assert n["title"] == "Quote portal kickoff"
    assert n["meeting_date"] == "2026-09-01"
    assert n["date_source"] == "header"
    assert attendees(env, KICKOFF) == sorted(["Priya Nair", "Rahul Mehta", "Anita Desai", "Sam Okafor"])
    assert note_row(env, INCIDENT)["title"] == "Incident review: billing double-charge"


def test_ING_013_front_matter(env):
    """TC-ING-013-01: YAML front matter (bracket and block list) is read, never items."""
    ingest_ok(env, SAMPLES)
    n = note_row(env, SU_0916)
    assert n["title"] == "Team standup"
    assert n["meeting_date"] == "2026-09-16"
    assert n["date_source"] == "front_matter"
    assert attendees(env, SU_0916) == ["Anita Desai", "Lena Fischer", "Meera Iyer"]
    assert [r["line_no"] for r in note_occurrences(env, SU_0916)] == [11, 12]
    expect(env, SU_0916, 11, owner="Lena Fischer", task="draft the case study outline",
           due="2026-09-21")
    expect(env, SU_0916, 12, owner="Meera Iyer", task="update the pipeline sheet", due="2026-09-18")
    assert attendees(env, SU_0930) == ["Karan Joshi", "Priya Nair", "Sam Okafor"]
    expect(env, SU_0930, 12, owner="Priya Nair", due="2026-10-02")

    e2 = sibling(env, "blocklist")
    d = e2.folder("d")
    write_note(d, "2026-10-20-bl.md",
               "---\ntitle: T\ndate: 2026-10-20\nattendees:\n  - Sam Okafor\n  - Meera Iyer\n---\n\n"
               "## Action items\n- [ ] Sam to ship it by 2026-10-22\n")
    ingest_ok(e2, d)
    assert attendees(e2, "2026-10-20-bl.md") == ["Meera Iyer", "Sam Okafor"]
    assert [r["line_no"] for r in note_occurrences(e2, "2026-10-20-bl.md")] == [10]


def test_ING_014_date_forms(env):
    """TC-ING-014-01: ISO, D Month YYYY, Weekday D Month YYYY and front matter dates parse."""
    ingest_ok(env, SAMPLES)
    for path, date, source in [
        (KICKOFF, "2026-09-01", "header"),
        (QA_0909, "2026-09-09", "header"),
        (OFD_0914, "2026-09-14", "header"),
        (SU_0930, "2026-09-30", "front_matter"),
    ]:
        n = note_row(env, path)
        assert (n["meeting_date"], n["date_source"]) == (date, source), path


def test_ING_015_filename_fallback(env):
    """TC-ING-015-01: an unparseable or missing date falls back to the file name with a warning."""
    res = ingest_ok(env, SAMPLES)
    n = note_row(env, SALES)
    assert (n["meeting_date"], n["date_source"]) == ("2026-10-03", "filename")
    expect(env, SALES, 6, owner="Meera Iyer", task="chase Orbit Labs", due="2026-10-09")
    expect(env, SALES, 7, owner="Lena Fischer", task="clean up duplicate leads", due=None)
    hits = [ln for ln in res.err_lines if SALES in ln and "sometime last week" in ln]
    assert hits, f"no fallback warning for {SALES}:\n{res.stderr}"
    assert any("2026-10-03" in ln.replace(SALES, "") for ln in hits)

    e2 = sibling(env, "nodate")
    d = e2.folder("d")
    write_note(d, "2026-10-20-sync.md",
               "# Meeting: Sync\nAttendees: Sam Okafor\n\n- [ ] Sam to send the notes by Friday\n")
    res2 = ingest_ok(e2, d)
    n2 = note_row(e2, "2026-10-20-sync.md")
    assert (n2["meeting_date"], n2["date_source"]) == ("2026-10-20", "filename")
    ln = lineno(d / "2026-10-20-sync.md", "Sam to send the notes")
    expect(e2, "2026-10-20-sync.md", ln, owner="Sam Okafor", due="2026-10-23")
    assert any("2026-10-20-sync.md" in x for x in res2.err_lines), "no fallback warning"


def test_ING_016_date_beats_filename(env):
    """TC-ING-016-01: a parseable Date wins over the file-name date, with no warning."""
    d = env.folder("d")
    make_note(d, "2026-10-20-moved.md", date="2026-10-21", items=["- [ ] Sam to ship it"])
    res = ingest_ok(env, d)
    n = note_row(env, "2026-10-20-moved.md")
    assert (n["meeting_date"], n["date_source"]) == ("2026-10-21", "header")
    assert not any("2026-10-20-moved.md" in ln for ln in res.err_lines)


def test_ING_017_known_people(env):
    """TC-ING-017-01: attendees become the known people, one per distinct full name."""
    ingest_ok(env, SAMPLES)
    names = sorted(r["full_name"] for r in env.rows("SELECT full_name FROM people"))
    assert names == NINE_PEOPLE
    assert attendees(env, OFFSITE) == NINE_PEOPLE


def test_ING_018_no_attendees(env):
    """TC-ING-018-01: a note without an attendee list is ingested with none."""
    ingest_ok(env, SAMPLES)
    note_row(env, SU_0923)
    assert attendees(env, SU_0923) == []
    assert sorted(r["line_no"] for r in note_occurrences(env, SU_0923)) == [8, 9]


# ============================================================================
# 4. What is an action item
# ============================================================================
def test_ING_019_checkbox_forms(env):
    """TC-ING-019-01: -, *, + with [ ]/[x]/[X] are items; [-] and [~] are not."""
    ingest_ok(env, SAMPLES)
    for line in (9, 10, 11, 12):
        one(env, FINANCE, line)
    expect(env, OFFSITE, 11, owner="Lena Fischer", due="2026-10-15")
    expect(env, OFFSITE, 12, owner="Sam Okafor", due="2026-10-15")

    e2 = sibling(env, "marks")
    d = e2.folder("d")
    make_note(d, "2026-10-19-marks.md", date="2026-10-19",
              items=["- [-] Sam to skip a", "- [~] Sam to skip b", "- [ ] Sam to keep c"])
    ingest_ok(e2, d)
    assert [r["task"] for r in e2.items()] == ["keep c"]
    assert len(note_occurrences(e2, "2026-10-19-marks.md")) == 1


def test_ING_020_nested_item(env):
    """TC-ING-020-01: an indented checkbox is an item in its own right."""
    ingest_ok(env, SAMPLES)
    nested = expect(env, OFFSITE, 10, owner="Karan Joshi",
                    task="validate targets against the budget", due="2026-10-05")
    parent = expect(env, OFFSITE, 9, owner="Meera Iyer")
    assert nested["item_id"] != parent["item_id"]


def test_ING_021_items_under_any_heading(env):
    """TC-ING-021-01: items are found under any heading (Morning and Afternoon)."""
    ingest_ok(env, SAMPLES)
    lines = sorted(r["line_no"] for r in note_occurrences(env, OFFSITE))
    assert lines == [9, 10, 11, 12, 16, 17, 18, 22, 24]


def test_ING_022_action_line(env):
    """TC-ING-022-01: an ACTION: line (any letter case) is an open item."""
    ingest_ok(env, SAMPLES)
    expect(env, OFFSITE, 24, owner="Karan Joshi", task="circulate the offsite summary",
           due="2026-10-01", status="open", form="action_line", checked=0)

    e2 = sibling(env, "action")
    d = e2.folder("d")
    ln = put(d, "2026-10-19-action.md", "action: Sam to ship it", date="2026-10-19")
    ingest_ok(e2, d)
    expect(e2, "2026-10-19-action.md", ln, owner="Sam Okafor", task="ship it", status="open",
           form="action_line", checked=0)


def test_ING_023_table_rows(env):
    """TC-ING-023-01: an Owner/Action/Due table yields one item per data row, any header case/order."""
    ingest_ok(env, SAMPLES)
    table_rows = [r for r in note_occurrences(env, OFFSITE) if r["form"] == "table_row"]
    assert [r["line_no"] for r in table_rows] == [22]
    expect(env, OFFSITE, 22, owner="Anita Desai", task="Refresh the brand kit", due="2026-10-09",
           status="open", form="table_row", checked=0)
    assert env.rows("SELECT id FROM items WHERE owner_raw = 'Owner' OR task = 'Action'") == []

    e2 = sibling(env, "table")
    d = e2.folder("d")
    path = make_note(d, "2026-10-19-table.md", date="2026-10-19", items=[
        "| due | ACTION | Owner |", "|---|---|---|", "| 2026-10-20 | Ship it | Sam |"])
    ingest_ok(e2, d)
    ln = lineno(path, "| Ship it |")
    expect(e2, "2026-10-19-table.md", ln, owner="Sam Okafor", task="Ship it", due="2026-10-20",
           status="open", form="table_row")
    assert len(note_occurrences(e2, "2026-10-19-table.md")) == 1


def test_ING_024_blockquote_ignored(env):
    """TC-ING-024-01: blockquote lines are never items and do not hide the real item."""
    ingest_ok(env, SAMPLES)
    assert at(env, INCIDENT, 9) == []
    karan = expect(env, INCIDENT, 17, owner="Karan Joshi", task="refund affected customers",
                   due=None, item_due=None)
    assert [(r["note_path"], r["line_no"]) for r in env.occurrences(karan["item_id"])] == [(INCIDENT, 17)]
    assert len(env.items(owner="Karan Joshi", task="refund affected customers")) == 1
    assert sorted(r["line_no"] for r in note_occurrences(env, INCIDENT)) == [14, 15, 16, 17]


def test_ING_025_code_fence_ignored(env):
    """TC-ING-025-01: lines inside a backtick code fence are never items."""
    ingest_ok(env, SAMPLES)
    assert at(env, SECURITY, 10) == []
    assert env.rows("SELECT id FROM items WHERE owner_raw = 'Owner' OR task LIKE ?",
                    "%remediate finding%") == []


def test_ING_025_tilde_and_unclosed_fence(env):
    """TC-ING-025-02: ~~~ fences are excluded; an unclosed fence excludes the rest, one warning."""
    d = env.folder("d")
    fname = "2026-10-21-f.md"
    make_note(d, fname, date="2026-10-21", attendees="Sam Okafor, Rahul Mehta", items=[
        "- [ ] Sam to keep a", "~~~", "- [ ] Rahul to skip b", "~~~", "- [ ] Sam to keep c",
        "~~~", "- [ ] Rahul to skip d"])
    res = ingest_ok(env, d)
    assert sorted(r["task"] for r in env.items()) == ["keep a", "keep c"]
    assert len([ln for ln in res.err_lines if fname in ln]) == 1, res.stderr


def test_ING_026_html_comment_ignored(env):
    """TC-ING-026-01: HTML comments (single-line, multi-line, unclosed) hide items."""
    ingest_ok(env, SAMPLES)
    assert at(env, SECURITY, 13) == []
    assert sorted(r["line_no"] for r in note_occurrences(env, SECURITY)) == [18, 19, 20, 21]

    e2 = sibling(env, "comments")
    d = e2.folder("d")
    fname = "2026-10-21-sync.md"
    make_note(d, fname, date="2026-10-21", items=[
        "<!--", "- [ ] Sam to order laptops", "-->", "- [ ] Sam to order chairs",
        "<!--", "- [ ] Sam to order desks"])
    res = ingest_ok(e2, d)
    assert [r["task"] for r in e2.items()] == ["order chairs"]
    assert len([ln for ln in res.err_lines if fname in ln]) == 1, res.stderr


def test_ING_027_prose_not_item(env):
    """TC-ING-027-01: checkbox text mid-line and plain prose are not items."""
    d = env.folder("d")
    make_note(d, "2026-10-22-sync.md", date="2026-10-22",
              body="We said - [ ] Sam to fix it, but nobody agreed.")
    ingest_ok(env, d)
    assert note_occurrences(env, "2026-10-22-sync.md") == []
    assert env.items() == []

    ingest_ok(env, SAMPLES)
    assert at(env, OFFSITE, 6) == []
    assert env.rows("SELECT id FROM items WHERE task LIKE ?", "%fix it%") == []


def test_ING_028_checked_marks(env):
    """TC-ING-028-01: [x] and [X] mark done, [ ] open."""
    ingest_ok(env, SAMPLES)
    expect(env, QPW_0908, 12, checked=1)
    expect(env, FINANCE, 9, checked=1)
    for line in (9, 10, 11):
        expect(env, QPW_0908, line, checked=0)
    for line in (10, 11, 12):
        expect(env, FINANCE, line, checked=0)
    expect(env, SECURITY, 21, owner="Karan Joshi", task="revoke access for the two ex-contractors",
           checked=1, status="done")
    expect(env, SECURITY, 18, checked=0)


# ============================================================================
# 5. Owner parsing
# ============================================================================
def test_ING_029_owner_before_first_to(env):
    """TC-ING-029-01: owner text is the text before the first ' to '."""
    ingest_ok(env, SAMPLES)
    expect(env, KICKOFF, 9, raw="Priya", task="send the revised quote to Acme")


def test_ING_030_at_name_owner(env):
    """TC-ING-030-01: the @name: form gives the owner."""
    ingest_ok(env, SAMPLES)
    expect(env, DESIGN, 11, owner="Anita Desai", raw="@anita",
           task="audit colour contrast on the dashboard", due="2026-09-21")


def test_ING_031_ampersand_owners(env):
    """TC-ING-031-01: 'A & B' creates one item per owner."""
    ingest_ok(env, SAMPLES)
    rows = at(env, DESIGN, 12)
    assert len(rows) == 2
    assert sorted(r["owner"] for r in rows) == ["Anita Desai", "Rahul Mehta"]
    assert len({r["item_id"] for r in rows}) == 2
    for r in rows:
        assert r["task"] == "agree on the component API"
        assert r["occ_due"] == "2026-09-23"


def test_ING_032_helper_not_owner(env):
    """TC-ING-032-01: 'Name (with Helper)' keeps only Name as owner."""
    ingest_ok(env, SAMPLES)
    r = expect(env, DESIGN, 13, owner="Lena Fischer", task="collect user feedback on the prototype",
               due="2026-09-25", helper="with Priya", state="resolved", cands=[])
    assert len(env.items(task="collect user feedback on the prototype")) == 1
    assert r["owner"] == "Lena Fischer"


GROUP_ROWS = [
    (ACME_PREP, 12, "Someone", "update the CRM notes", None),
    (DESIGN, 14, "Everyone", "review the prototype before the next review", None),
    (DESIGN, 15, "TBD", "write the design-system changelog", None),
    (OFFSITE, 18, "Everyone", "submit their Q4 goals", "2026-10-07"),
    (QPW_1001, 12, "Team", "decide on the launch date", None),
]


def test_ING_033_group_words_unassigned(env):
    """TC-ING-033-01: Everyone/Team/Someone/TBD/Owner make the item unassigned, raw text kept."""
    ingest_ok(env, SAMPLES)
    for path, line, raw, task, due in GROUP_ROWS:
        expect(env, path, line, state="unassigned", owner=None, raw=raw, task=task, due=due)

    d = env.folder("audit")
    ln = put(d, "2026-10-23-audit.md", "- [ ] Owner to remediate finding by 2026-10-30",
             date="2026-10-23")
    ingest_ok(env, d)
    expect(env, "2026-10-23-audit.md", ln, state="unassigned", owner=None, raw="Owner",
           task="remediate finding", due="2026-10-30")


def test_ING_034_unique_attendee_first_name(env):
    """TC-ING-034-01: a bare first name resolves to the single matching attendee."""
    ingest_ok(env, SAMPLES)
    for path, line, who in [
        (KICKOFF, 9, "Priya Nair"),
        (BMS_0903, 11, "Priya Shah"),
        (SU_0902, 9, "Rahul Mehta"),
        (OFD_0914, 11, "Rahul Verma"),
        (BMS_0917, 12, "Rahul Verma"),
    ]:
        expect(env, path, line, state="resolved", owner=who)


AMBIGUOUS_ROWS = [
    (BMS_0917, 9, "Priya", ["Priya Nair", "Priya Shah"]),
    (OFFSITE, 16, "Priya", ["Priya Nair", "Priya Shah"]),
    (OFFSITE, 17, "Rahul", ["Rahul Mehta", "Rahul Verma"]),
    (SU_1007, 9, "Rahul", ["Rahul Mehta", "Rahul Verma"]),
    (GONOGO, 9, "Priya", ["Priya Nair", "Priya Shah"]),
]


def test_ING_035_ambiguous_owner(env):
    """TC-ING-035-01: a shared first name among attendees is ambiguous with all candidates."""
    ingest_ok(env, SAMPLES)
    for path, line, raw, cands in AMBIGUOUS_ROWS:
        expect(env, path, line, state="ambiguous", owner=None, raw=raw, cands=cands)
        assert one(env, path, line)["owner_person_id"] is None
    expect(env, SU_1007, 9, task="review Anita's PR", due="2026-10-08")


def test_ING_036_known_people_fallback(env):
    """TC-ING-036-01: with no attendee match the name resolves against all known people."""
    ingest_ok(env, SAMPLES)
    expect(env, SU_0923, 9, owner="Sam Okafor", state="resolved")
    expect(env, SU_0923, 8, state="ambiguous", owner=None, cands=["Rahul Mehta", "Rahul Verma"],
           due="2026-09-24")

    e3 = sibling(env, "dir3")
    d3 = e3.samples("dir3", names=[SU_0902, BMS_0903])
    ln = put(d3, "2026-10-24-sync.md", "- [ ] Karan to send the invoice", date="2026-10-24",
             attendees="Meera Iyer")
    ingest_ok(e3, d3)
    expect(e3, "2026-10-24-sync.md", ln, owner="Karan Joshi", state="resolved")


def test_ING_037_unknown_owner(env):
    """TC-ING-037-01: a name matching nobody gives an unassigned item and a warning."""
    d = env.folder("d")
    fname = "2026-10-25-sync.md"
    ln = put(d, fname, "- [ ] Jordan to book the room by Friday", date="2026-10-25")
    res = ingest_ok(env, d)
    expect(env, fname, ln, state="unassigned", owner=None, raw="Jordan", task="book the room",
           due="2026-10-30")
    assert warns(env, res, fname, ln), f"no unknown-owner warning naming file and line:\n{res.stderr}"


def test_ING_038_first_plus_initial(env):
    """TC-ING-038-01: 'First I.' resolves only to people with that surname initial."""
    ingest_ok(env, SAMPLES)
    expect(env, CUTOVER, 9, owner="Priya Shah", task="run the invoice rounding tests",
           due="2026-10-01")
    expect(env, CUTOVER, 10, owner="Priya Nair", task="notify customers about the maintenance window",
           due="2026-10-05")
    expect(env, QPW_0908, 9, owner="Priya Nair")


def test_ING_039_order_independent_fallback(env):
    """TC-ING-039-01: owner resolution does not depend on file read order."""
    d = env.samples("two", names=[SU_0923, SU_1007])
    ingest_ok(env, d)
    expect(env, SU_0923, 8, state="ambiguous", owner=None, cands=["Rahul Mehta", "Rahul Verma"])


# ============================================================================
# 6. Due dates
# ============================================================================
def test_ING_040_markers_need_date(env):
    """TC-ING-040-01: only by/due/on followed by a parseable date sets a due date."""
    ingest_ok(env, SAMPLES)
    expect(env, QPW_1006, 10, due="2026-10-14", task="demo the portal to Acme")
    expect(env, QPW_1013, 12, due=None, task="follow up on the demo")
    expect(env, FINANCE, 10, due="2026-10-09")
    expect(env, OFFSITE, 11, due="2026-10-15")


def test_ING_041_trailing_bare_phrase(env):
    """TC-ING-041-01: a trailing bare 'tomorrow' is a due phrase without a marker."""
    ingest_ok(env, SAMPLES)
    expect(env, OFFSITE, 24, due="2026-10-01")


def test_ING_042_not_markers(env):
    """TC-ING-042-01: from / for / before never introduce a due date."""
    ingest_ok(env, SAMPLES)
    for path, line, task in [
        (CUTOVER, 12, "freeze invoice edits from 9 Oct"),
        (CUTOVER, 11, "schedule cutover for Saturday 10 Oct"),
        (WRAPUP, 10, "schedule the quarterly business review for November"),
        (BMS_0903, 12, "snapshot the production DB before cutover"),
    ]:
        expect(env, path, line, due=None, due_raw=None, task=task)


def test_ING_043_explicit_dates(env):
    """TC-ING-043-01: explicit date forms resolve using the meeting year."""
    ingest_ok(env, SAMPLES)
    for path, line, due in [
        (KICKOFF, 10, "2026-09-08"),
        (BMS_0903, 9, "2026-09-10"),
        (OFFSITE, 9, "2026-10-03"),
        (OFFSITE, 10, "2026-10-05"),
        (OFFSITE, 11, "2026-10-15"),
        (OFD_0914, 9, "2026-09-16"),
    ]:
        expect(env, path, line, due=due)
    assert task_alone(env, "welcome", OFD_0914, 9) == "finalise the welcome-email copy"

    d = env.folder("explicit")
    ln = put(d, "2026-09-14-explicit.md", "- [ ] Sam to send the report by Wed 23 Sep",
             date="2026-09-14")
    ingest_ok(env, d)
    expect(env, "2026-09-14-explicit.md", ln, due="2026-09-23")


def test_ING_043_nonexistent_day(env):
    """TC-ING-043-02: a nonexistent day (31 Sep) does not parse."""
    d = env.folder("d")
    ln = put(d, "2026-10-26-sync.md", "- [ ] Sam to file the report by 31 Sep", date="2026-10-26")
    ingest_ok(env, d)
    expect(env, "2026-10-26-sync.md", ln, due=None, task="file the report by 31 Sep")


def test_ING_044_weekday_next_occurrence(env):
    """TC-ING-044-01: a weekday resolves to the next such weekday after the meeting."""
    ingest_ok(env, SAMPLES)
    expect(env, KICKOFF, 9, due="2026-09-04")
    expect(env, KICKOFF, 11, due="2026-09-03")
    expect(env, BMS_0903, 10, due="2026-09-07")
    expect(env, SALES_WEEKLY, 9, due="2026-10-13")


def test_ING_044_same_weekday_plus_seven(env):
    """TC-ING-044-02: a weekday equal to the meeting weekday gives meeting date + 7."""
    d = env.folder("d")
    ln = put(d, "2026-09-01-same-day.md", "- [ ] Sam to send the report by Tuesday",
             date="2026-09-01")
    ingest_ok(env, d)
    expect(env, "2026-09-01-same-day.md", ln, due="2026-09-08")


def test_ING_045_next_weekday(env):
    """TC-ING-045-01: next <weekday> is in the following Monday-Sunday week."""
    ingest_ok(env, SAMPLES)
    expect(env, RETRO, 9, owner="Rahul Verma", task="start SSO spike", due="2026-10-13")


def test_ING_045_next_friday_from_tuesday(env):
    """TC-ING-045-02: 'next Friday' from a Tuesday is the Friday of next week."""
    d = env.folder("d")
    ln = put(d, "2026-09-01-next.md", "- [ ] Sam to send the report by next Friday",
             date="2026-09-01")
    ingest_ok(env, d)
    expect(env, "2026-09-01-next.md", ln, due="2026-09-11")


def test_ING_046_relative_days(env):
    """TC-ING-046-01: today/EOD resolve to the meeting date, tomorrow/EOD tomorrow to +1."""
    ingest_ok(env, SAMPLES)
    expect(env, GONOGO, 9, due="2026-10-08")
    expect(env, INCIDENT, 14, due="2026-09-22", task="write the postmortem")
    expect(env, SU_0902, 9, due="2026-09-03")

    d = env.folder("today")
    ln = put(d, "2026-09-01-today.md", "- [ ] Sam to send the agenda today", date="2026-09-01")
    ingest_ok(env, d)
    expect(env, "2026-09-01-today.md", ln, due="2026-09-01", task="send the agenda")


def test_ING_047_end_of_week(env):
    """TC-ING-047-01: end of week / end of next week resolve to Fridays, incl. weekend meetings."""
    ingest_ok(env, SAMPLES)
    expect(env, BMS_0903, 11, owner="Priya Shah", task="draft the test plan for invoice rounding",
           due="2026-09-11")

    d = env.folder("eow")
    ln_tue = put(d, "2026-09-01-eow.md", "- [ ] Sam to send the report by end of week",
                 date="2026-09-01")
    ln_sat = put(d, "2026-09-05-eow.md", "- [ ] Sam to send the report by end of week",
                 date="2026-09-05")
    ingest_ok(env, d)
    expect(env, "2026-09-01-eow.md", ln_tue, due="2026-09-04")
    expect(env, "2026-09-05-eow.md", ln_sat, due="2026-09-11")


def test_ING_048_end_of_month(env):
    """TC-ING-048-01: end of month resolves to the last day of the meeting month."""
    ingest_ok(env, SAMPLES)
    expect(env, OFD_0914, 12, owner="Lena Fischer", task="collect 5 customer quotes for the landing page",
           due="2026-09-30")
    d = env.folder("eom")
    ln = put(d, "2026-10-06-eom.md", "- [ ] Sam to close the books by end of the month",
             date="2026-10-06")
    ingest_ok(env, d)
    expect(env, "2026-10-06-eom.md", ln, due="2026-10-31")


def test_ING_049_mid_month(env):
    """TC-ING-049-01: mid-<Month> and mid-month resolve to the 15th."""
    ingest_ok(env, SAMPLES)
    expect(env, OFFSITE, 12, owner="Sam Okafor", task="propose the on-call rotation",
           due="2026-10-15")
    d = env.folder("mid")
    ln = put(d, "2026-09-01-mid.md", "- [ ] Sam to send the report by mid-month", date="2026-09-01")
    ingest_ok(env, d)
    expect(env, "2026-09-01-mid.md", ln, due="2026-09-15")


def test_ING_050_no_due_phrase(env):
    """TC-ING-050-01: an item with no due phrase has no due date."""
    ingest_ok(env, SAMPLES)
    expect(env, OFD_0914, 11, due=None)
    expect(env, OFFSITE, 16, due=None)


def test_ING_051_filename_date_base(env):
    """TC-ING-051-01: phrases resolve against a meeting date taken from the file name."""
    ingest_ok(env, SAMPLES)
    assert note_row(env, SALES)["date_source"] == "filename"
    expect(env, SALES, 6, due="2026-10-09")


def test_ING_052_table_due_cell(env):
    """TC-ING-052-01: a table Due cell uses the date rules; an empty cell gives no date."""
    ingest_ok(env, SAMPLES)
    expect(env, OFFSITE, 22, due="2026-10-09")

    e2 = sibling(env, "table")
    d = e2.folder("d")
    path = make_note(d, "2026-10-01-table.md", date="2026-10-01", items=[
        "| Owner | Action | Due |", "|---|---|---|", "| Sam | Order badges |  |"])
    ingest_ok(e2, d)
    ln = lineno(path, "| Order badges |")
    expect(e2, "2026-10-01-table.md", ln, owner="Sam Okafor", task="Order badges", due=None,
           form="table_row")


WORKED_DUE = [
    ("2026-09-01-quote-portal-kickoff.md", 9, "2026-09-04"),
    ("2026-09-01-quote-portal-kickoff.md", 10, "2026-09-08"),
    ("2026-09-01-quote-portal-kickoff.md", 11, "2026-09-03"),
    ("2026-09-02-standup.md", 9, "2026-09-03"),
    ("2026-09-03-billing-migration-sync.md", 9, "2026-09-10"),
    ("2026-09-03-billing-migration-sync.md", 10, "2026-09-07"),
    ("2026-09-03-billing-migration-sync.md", 11, "2026-09-11"),
    ("2026-09-03-billing-migration-sync.md", 12, None),
    ("2026-09-08-quote-portal-weekly.md", 9, "2026-09-11"),
    ("2026-09-08-quote-portal-weekly.md", 10, "2026-09-09"),
    ("2026-09-09-qa-standup.md", 9, "2026-09-11"),
    ("2026-09-10-acme-renewal-prep.md", 9, "2026-09-11"),
    ("2026-09-10-acme-renewal-prep.md", 10, "2026-09-14"),
    ("2026-09-14-onboarding-flow-design.md", 9, "2026-09-16"),
    ("2026-09-14-onboarding-flow-design.md", 10, "2026-09-18"),
    ("2026-09-14-onboarding-flow-design.md", 12, "2026-09-30"),
    ("2026-09-15-quote-portal-weekly.md", 10, "2026-09-17"),
    ("2026-09-15-quote-portal-weekly.md", 11, "2026-09-18"),
    ("2026-09-16-standup.md", 11, "2026-09-21"),
    ("2026-09-16-standup.md", 12, "2026-09-18"),
    ("2026-09-17-billing-migration-sync.md", 9, "2026-09-21"),
    ("2026-09-17-billing-migration-sync.md", 10, "2026-09-22"),
    ("2026-09-18-design-review.md", 11, "2026-09-21"),
    ("2026-09-18-design-review.md", 12, "2026-09-23"),
    ("2026-09-18-design-review.md", 13, "2026-09-25"),
    ("2026-09-18-design-review.md", 14, None),
    ("2026-09-21-incident-review.md", 14, "2026-09-22"),
    ("2026-09-21-incident-review.md", 15, "2026-09-25"),
    ("2026-09-21-incident-review.md", 16, "2026-09-25"),
    ("2026-09-22-quote-portal-weekly.md", 9, "2026-09-24"),
    ("2026-09-22-quote-portal-weekly.md", 11, "2026-09-25"),
    ("2026-09-22-quote-portal-weekly.md", 12, "2026-09-23"),
    ("2026-09-23-standup.md", 8, "2026-09-24"),
    ("2026-09-24-onboarding-flow-design.md", 9, "2026-09-25"),
    ("2026-09-24-onboarding-flow-design.md", 11, "2026-10-02"),
    ("2026-09-24-onboarding-flow-design.md", 12, "2026-09-28"),
    ("2026-09-25-qa-sync.md", 9, "2026-09-28"),
    ("2026-09-25-qa-sync.md", 10, "2026-10-02"),
    ("2026-09-28-acme-renewal-checkin.md", 9, "2026-09-30"),
    ("2026-09-28-acme-renewal-checkin.md", 10, "2026-10-01"),
    ("2026-09-28-acme-renewal-checkin.md", 12, "2026-10-02"),
    ("2026-09-29-billing-cutover-planning.md", 9, "2026-10-01"),
    ("2026-09-29-billing-cutover-planning.md", 10, "2026-10-05"),
    ("2026-09-29-billing-cutover-planning.md", 11, None),
    ("2026-09-29-billing-cutover-planning.md", 12, None),
    ("2026-09-30-q4-offsite.md", 9, "2026-10-03"),
    ("2026-09-30-q4-offsite.md", 10, "2026-10-05"),
    ("2026-09-30-q4-offsite.md", 11, "2026-10-15"),
    ("2026-09-30-q4-offsite.md", 12, "2026-10-15"),
    ("2026-09-30-q4-offsite.md", 17, "2026-10-02"),
    ("2026-09-30-q4-offsite.md", 18, "2026-10-07"),
    ("2026-09-30-q4-offsite.md", 22, "2026-10-09"),
    ("2026-09-30-q4-offsite.md", 24, "2026-10-01"),
    ("2026-09-30-standup.md", 11, "2026-10-02"),
    ("2026-09-30-standup.md", 12, "2026-10-02"),
    ("2026-10-01-quote-portal-weekly.md", 10, "2026-10-02"),
    ("2026-10-01-quote-portal-weekly.md", 11, "2026-10-06"),
    ("2026-10-02-finance-sync.md", 10, "2026-10-09"),
    ("2026-10-02-finance-sync.md", 11, "2026-10-07"),
    ("2026-10-02-finance-sync.md", 12, "2026-10-12"),
    ("2026-10-03-sales-pipeline.md", 6, "2026-10-09"),
    ("2026-10-05-onboarding-retro.md", 9, "2026-10-13"),
    ("2026-10-05-onboarding-retro.md", 10, "2026-10-09"),
    ("2026-10-06-quote-portal-weekly.md", 9, "2026-10-07"),
    ("2026-10-06-quote-portal-weekly.md", 10, "2026-10-14"),
    ("2026-10-06-quote-portal-weekly.md", 12, "2026-10-08"),
    ("2026-10-07-standup.md", 9, "2026-10-08"),
    ("2026-10-08-billing-go-no-go.md", 9, "2026-10-08"),
    ("2026-10-08-billing-go-no-go.md", 10, "2026-10-09"),
    ("2026-10-08-billing-go-no-go.md", 11, None),
    ("2026-10-09-security-review.md", 18, "2026-10-16"),
    ("2026-10-09-security-review.md", 19, "2026-10-12"),
    ("2026-10-09-security-review.md", 20, "2026-10-23"),
    ("2026-10-10-sales-weekly.md", 9, "2026-10-13"),
    ("2026-10-10-sales-weekly.md", 10, "2026-10-10"),
    ("2026-10-12-billing-post-cutover.md", 9, "2026-10-30"),
    ("2026-10-12-billing-post-cutover.md", 10, "2026-10-14"),
    ("2026-10-12-billing-post-cutover.md", 11, "2026-10-15"),
    ("2026-10-13-quote-portal-weekly.md", 10, "2026-10-16"),
    ("2026-10-13-quote-portal-weekly.md", 11, "2026-10-20"),
    ("2026-10-14-acme-renewal-wrapup.md", 9, "2026-10-15"),
    ("2026-10-14-acme-renewal-wrapup.md", 10, None),
]


def test_ING_053_worked_due_table(env):
    """TC-ING-053-01: every row of the worked due-date table resolves as shown; all others none."""
    ingest_ok(env, SAMPLES)
    expected = {(f, ln): due for f, ln, due in WORKED_DUE}
    assert len(expected) == len(WORKED_DUE)
    problems = []
    for (fname, line), due in expected.items():
        rows = at(env, fname, line)
        if not rows:
            problems.append(f"{fname}:{line}: no occurrence stored")
        for r in rows:
            if r["occ_due"] != due:
                problems.append(f"{fname}:{line}: due {r['occ_due']!r}, expected {due!r}")
    for r in env.rows("SELECT n.path AS path, o.line_no AS line_no, o.due_date AS due"
                      " FROM occurrences o JOIN notes n ON n.id = o.note_id"):
        if (r["path"], r["line_no"]) not in expected and r["due"] is not None:
            problems.append(f"{r['path']}:{r['line_no']}: unexpected due {r['due']!r}")
    assert not problems, "\n".join(problems)


# ============================================================================
# 7. Task text
# ============================================================================
def test_ING_054_task_text(env):
    """TC-ING-054-01: the stored task drops owner, 'to', due phrase and separator; no words lost."""
    ingest_ok(env, SAMPLES)
    # lines whose family has identical wording: read the item task from the full ingest
    for path, line, task in [
        (FINANCE, 10, f"cut cloud costs by 10% {EM} proposal"),
        (QPW_1006, 10, "demo the portal to Acme"),
        (OFFSITE, 24, "circulate the offsite summary"),
        (CUTOVER, 12, "freeze invoice edits from 9 Oct"),
        (OFFSITE, 11, "run the customer survey, results"),
    ]:
        expect(env, path, line, task=task)
    # lines whose siblings are reworded: ingest the file on its own
    assert task_alone(env, "k", KICKOFF, 9) == "send the revised quote to Acme"
    assert task_alone(env, "w", QPW_0908, 9) == "send revised quote to Acme"

    e2 = sibling(env, "survey")
    d = e2.folder("d")
    ln = put(d, "2026-09-30-survey.md",
             "- [ ] Lena to run the customer survey, results due 15 October",
             date="2026-09-30", attendees="Lena Fischer")
    ingest_ok(e2, d)
    expect(e2, "2026-09-30-survey.md", ln, owner="Lena Fischer",
           task="run the customer survey, results", due="2026-10-15")


def test_ING_055_occurrence_fields(env):
    """TC-ING-055-01: an occurrence keeps raw line, line number, form, checked flag and due phrase."""
    ingest_ok(env, SAMPLES)
    r = expect(env, QPW_0908, 9, form="checkbox", checked=0, due_raw="by Friday", due="2026-09-11")
    assert r["line_no"] == 9
    assert r["raw_text"] == f"- [ ] Priya N. to send revised quote to Acme {EM} by Friday"


# ============================================================================
# 8. Storing items and merging duplicates
# ============================================================================
def test_ING_056_duplicates_merge(env):
    """TC-ING-056-01: occurrences with the same duplicate key attach to one item."""
    ingest_ok(env, SAMPLES)
    acme = one(env, KICKOFF, 9)
    assert acme["owner"] == "Priya Nair"
    assert len(env.items(owner="Priya Nair", task_key="send revised quote to acme")) == 1
    assert sorted((r["note_path"], r["line_no"]) for r in env.occurrences(acme["item_id"])) == [
        (KICKOFF, 9), (QPW_0908, 9), (QPW_0915, 9)]
    assert one(env, QPW_0908, 9)["item_id"] == acme["item_id"]
    assert one(env, QPW_0915, 9)["item_id"] == acme["item_id"]

    sso = one(env, OFD_0914, 11)
    assert sso["owner"] == "Rahul Verma"
    assert sorted((r["note_path"], r["line_no"]) for r in env.occurrences(sso["item_id"])) == [
        (OFD_0914, 11), ("2026-09-24-onboarding-flow-design.md", 12)]
    assert sso["item_due"] == "2026-09-28"


def test_ING_057_different_owners_not_merged(env):
    """TC-ING-057-01: different owners never merge despite identical task text."""
    ingest_ok(env, SAMPLES)
    rows = at(env, DESIGN, 12)
    assert len(rows) == 2
    assert rows[0]["item_id"] != rows[1]["item_id"]
    assert {r["task"] for r in rows} == {"agree on the component API"}


def test_ING_058_done_if_any_checked(env):
    """TC-ING-058-01: an item is done when any occurrence is checked (13 done items)."""
    ingest_ok(env, SAMPLES)
    done = sorted((r["owner_name"], r["task"]) for r in env.items() if r["status"] == "done")
    assert done == sorted([
        ("Priya Nair", "send the revised quote to Acme"),
        ("Rahul Mehta", "set up the staging environment"),
        ("Sam Okafor", "confirm cloud budget with finance"),
        ("Karan Joshi", "export last quarter invoices"),
        ("Meera Iyer", "book the renewal call with Acme's CTO"),
        ("Meera Iyer", "send Acme the procurement form"),
        ("Anita Desai", "finalise the welcome-email copy"),
        ("Priya Shah", "write acceptance tests for the signup flow"),
        ("Karan Joshi", "approve the Q4 cloud spend"),
        ("Rahul Mehta", "deploy the beta to staging"),
        ("Priya Nair", "notify customers about the maintenance window"),
        ("Karan Joshi", "revoke access for the two ex-contractors"),
        ("Lena Fischer", "update the Acme account notes"),
    ])
    assert len(done) == 13
    assert all(r["status"] in ("open", "done") for r in env.items())


def test_ING_059_earliest_due(env):
    """TC-ING-059-01: a merged item takes the earliest due date; a missing date does not clear it."""
    ingest_ok(env, SAMPLES)
    for owner, task, due in [
        ("Priya Nair", "send the revised quote to Acme", "2026-09-04"),
        ("Meera Iyer", "book the renewal call with Acme's CTO", "2026-09-30"),
        ("Lena Fischer", "collect 5 customer quotes for the landing page", "2026-09-30"),
        ("Rahul Mehta", "deploy the beta to staging", "2026-10-02"),
        ("Karan Joshi", "freeze invoice edits from 9 Oct", None),
    ]:
        assert env.item(owner=owner, task=task)["due_date"] == due, (owner, task)


def test_ING_060_stable_id(env):
    """TC-ING-060-01: an item keeps its ID on re-ingest."""
    ingest_ok(env, SAMPLES)
    before = env.item_id(owner="Priya Nair", task="send the revised quote to Acme")
    ingest_ok(env, SAMPLES)
    assert env.item_id(owner="Priya Nair", task="send the revised quote to Acme") == before


def test_ING_061_note_fields(env):
    """TC-ING-061-01: the note row stores path, content hash, title, meeting date and source."""
    ingest_ok(env, SAMPLES)
    n = note_row(env, SALES)
    assert n["path"] == SALES
    assert n["title"] == "Sales pipeline"
    assert n["meeting_date"] == "2026-10-03"
    assert n["date_source"] == "filename"
    assert n["content_hash"]


# ============================================================================
# 9. Re-ingest and re-sync
# ============================================================================
def test_ING_062_unchanged_skipped(env):
    """TC-ING-062-01: an unchanged file is not re-parsed, except when the known people change."""
    ingest_ok(env, SAMPLES)
    res = ingest_ok(env, SAMPLES)
    c = counts(res)
    assert c["unchanged"] == 32
    assert c["new"] == 0

    e = sibling(env, "peopleRun")
    dir_p = e.samples("dirP")
    fname = "2026-10-25-sync.md"
    make_note(dir_p, fname, date="2026-10-25", attendees="Sam Okafor",
              items=["- [ ] Jordan to book the room"])
    ln = lineno(dir_p / fname, "Jordan to book the room")
    ingest_ok(e, dir_p)
    expect(e, fname, ln, state="unassigned", owner=None, raw="Jordan")
    csv = e.root / "people.csv"
    csv.write_bytes(b"name,email\nJordan Lee,j@x.com\n")
    ingest_ok(e, dir_p, "--people", str(csv))
    expect(e, fname, ln, state="resolved", owner="Jordan Lee")


def test_ING_063_resync_changed_file(env):
    """TC-ING-063-01: a changed file is re-synced; an edited item keeps its ID, a new line adds one."""
    folder = env.samples()
    ingest_ok(env, folder)
    sam_id = env.item_id(owner="Sam Okafor", task="share the VPN guide")
    path = folder / SU_0902
    edit_note(path, "Sam to share the VPN guide", "Sam to share the VPN guide by Friday")
    ingest_ok(env, folder)
    sam = env.item(owner="Sam Okafor", task="share the VPN guide")
    assert sam["id"] == sam_id
    assert len(env.occurrences(sam_id)) == 1
    assert sam["due_date"] == "2026-09-04"

    append_line(path, "- [ ] Anita to book the demo room")
    res = ingest_ok(env, folder)
    anita = env.item(owner="Anita Desai", task="book the demo room")
    assert anita["id"] != sam_id
    assert counts(res)["new"] == 1


def test_ING_064_orphan_kept(env):
    """TC-ING-064-01: an item losing all occurrences is kept and marked orphaned."""
    folder = env.samples()
    ingest_ok(env, folder)
    before = env.item(owner="Anita Desai", task="share first wireframes")
    remove_line(folder / KICKOFF, "Anita to share first wireframes by Thursday")
    ingest_ok(env, folder)
    rows = env.rows("SELECT * FROM items WHERE id = ?", before["id"])
    assert len(rows) == 1
    after = rows[0]
    assert before["due_date"] == "2026-09-03"
    assert (after["task"], after["owner_person_id"], after["due_date"]) == (
        before["task"], before["owner_person_id"], before["due_date"])
    assert after["orphaned"] == 1
    assert env.occurrences(before["id"]) == []


def test_ING_065_done_sticky(env):
    """TC-ING-065-01: done is sticky across an unchecked re-sync and `done <id>`."""
    folder = env.samples()
    ingest_ok(env, folder)
    acme = env.item(owner="Priya Nair", task="send the revised quote to Acme")
    assert acme["status"] == "done"
    edit_note(folder / QPW_0915, "- [x] Priya to send", "- [ ] Priya to send")
    ingest_ok(env, folder)
    after = env.item(owner="Priya Nair", task="send the revised quote to Acme")
    assert (after["id"], after["status"]) == (acme["id"], "done")

    karan = env.item(owner="Karan Joshi", task="freeze invoice edits from 9 Oct")
    ok(env.done(karan["id"]))
    append_line(folder / GONOGO, "Added after the meeting.")
    ingest_ok(env, folder)
    again = env.item(owner="Karan Joshi", task="freeze invoice edits from 9 Oct")
    assert (again["id"], again["status"], again["done_origin"]) == (karan["id"], "done", "cli")


def test_ING_066_removed_file_ignored(env):
    """TC-ING-066-01: a file removed from the folder leaves its data unchanged."""
    folder = env.samples()
    ingest_ok(env, folder)
    (folder / QPW_0922).unlink()
    res = ingest_ok(env, folder)
    sam = expect(env, QPW_0922, 10, owner="Sam Okafor", task="confirm cloud budget with finance",
                 status="done")
    assert sam["note_path"] == QPW_0922
    assert env.item(owner="Rahul Mehta", task="fix the pagination bug")["due_date"] == "2026-09-23"
    assert QPW_0922 not in res.stderr


def test_ING_067_now_malformed_kept(env):
    """TC-ING-067-01: a file that becomes malformed is reported and its old data kept."""
    folder = env.samples()
    ingest_ok(env, folder)
    (folder / SU_0902).write_bytes(b"")
    res = ingest_ok(env, folder)
    skipped_with_reason(res, SU_0902, "empty")
    expect(env, SU_0902, 9, owner="Rahul Mehta", task="open the repo access request",
           due="2026-09-03", item_due="2026-09-03", orphaned=0)


# ============================================================================
# 10. People file
# ============================================================================
def test_ING_068_people_file(env):
    """TC-ING-068-01: --people adds people, fills empty emails and joins the fallback."""
    p1 = env.root / "p1.csv"
    p1.write_bytes(b"name,email\nSam Okafor,sam@x.com\n")
    ingest_ok(env, SAMPLES, "--people", str(p1))
    sams = env.rows("SELECT email FROM people WHERE full_name = ?", "Sam Okafor")
    assert [r["email"] for r in sams] == ["sam@x.com"]

    e2 = sibling(env, "smith")
    p2 = e2.root / "p2.csv"
    p2.write_bytes(b"name,email\nSam Smith,ss@x.com\n")
    ingest_ok(e2, SAMPLES, "--people", str(p2))
    expect(e2, SU_0923, 9, state="ambiguous", owner=None, cands=["Sam Okafor", "Sam Smith"])

    e3 = sibling(env, "kickoffonly")
    d3 = e3.samples("src", names=[KICKOFF])
    p3 = e3.root / "p2.csv"
    p3.write_bytes(b"name,email\nSam Smith,ss@x.com\n")
    ingest_ok(e3, d3, "--people", str(p3))
    expect(e3, KICKOFF, 12, state="resolved", owner="Sam Okafor")


def test_ING_069_no_email_without_people_file(env):
    """TC-ING-069-01: without --people, people have no email."""
    ingest_ok(env, SAMPLES)
    rows = env.rows("SELECT full_name, email FROM people")
    assert len(rows) == 9
    assert all(r["email"] is None for r in rows)


# ============================================================================
# 11. Report and exit codes
# ============================================================================
def test_ING_070_summary_counts(env):
    """TC-ING-070-01: the stdout summary shows the five counts, incl. on a re-run."""
    first = ingest_ok(env, SAMPLES)
    assert counts(first) == {"read": 32, "new": 95, "updated": 0, "merged": 23, "unchanged": 0}
    second = ingest_ok(env, SAMPLES)
    c2 = counts(second)
    assert (c2["read"], c2["new"], c2["updated"], c2["unchanged"]) == (32, 0, 0, 32)


def test_ING_071_skipped_list_stderr(env):
    """TC-ING-071-01: skipped files are listed on stderr with reasons."""
    res = ingest_ok(env, SAMPLES)
    for name, reason in MALFORMED.items():
        skipped_with_reason(res, name, reason)
    assert TXT not in res.stderr
    names = set()
    for ln in res.err_lines:
        if "skip" in ln.lower():
            names.update(re.findall(r"[\w.\-]+\.(?:md|txt)\b", ln, re.I))
    assert names <= set(MALFORMED), names


def test_ING_072_warnings_stderr(env):
    """TC-ING-072-01: ambiguous-owner and date-fallback warnings are on stderr."""
    res = ingest_ok(env, SAMPLES)
    for path, line, _raw, cands in AMBIGUOUS_ROWS + [(SU_0923, 8, "Rahul", ["Rahul Mehta", "Rahul Verma"])]:
        hits = [ln for ln in warns(env, res, path, line) if all(c in ln for c in cands)]
        assert len(hits) == 1, f"{path}:{line}: expected one ambiguous-owner warning, got {hits}"
    fallback = [ln for ln in res.err_lines if SALES in ln and "sometime last week" in ln]
    assert len(fallback) == 1, res.stderr
    assert "2026-10-03" in fallback[0].replace(SALES, "")
    assert [r["path"] for r in env.rows(
        "SELECT path FROM notes WHERE date_source = 'filename'")] == [SALES]
    assert len([ln for ln in res.err_lines if "sometime last week" in ln]) == 1


def test_ING_073_exit_zero(env):
    """TC-ING-073-01: exit code is 0 when files were skipped or all are unchanged."""
    assert env.ingest(SAMPLES).code == 0
    assert env.ingest(SAMPLES).code == 0


def test_ING_074_bad_folder_exit_2(env):
    """TC-ING-074-01: a missing folder or a file path gives exit 2 and no database change."""
    missing = SAMPLES / "nope"
    res = env.ingest(missing)
    assert res.code == 2
    assert "nope" in res.stderr
    assert not env.db.exists()

    res2 = env.ingest(SAMPLES / SU_0902)
    assert res2.code == 2
    assert SU_0902 in res2.stderr
    assert not env.db.exists()


def _deny_listing(monkeypatch, target: Path) -> None:
    """Make listing ``target`` raise PermissionError (every common listing API)."""
    tgt = os.path.normcase(os.path.abspath(str(target)))

    def hit(p) -> bool:
        try:
            return os.path.normcase(os.path.abspath(os.fspath(p))) == tgt
        except TypeError:
            return False

    def denied(p) -> PermissionError:
        return PermissionError(13, "Permission denied", str(p))

    real_scandir, real_listdir, real_walk = os.scandir, os.listdir, os.walk

    def scandir(path=None):
        if path is not None and hit(path):
            raise denied(path)
        return real_scandir() if path is None else real_scandir(path)

    def listdir(path=None):
        if path is not None and hit(path):
            raise denied(path)
        return real_listdir() if path is None else real_listdir(path)

    def walk(top, topdown=True, onerror=None, followlinks=False):
        if hit(top):
            if onerror is not None:
                onerror(denied(top))
            return iter(())
        return real_walk(top, topdown, onerror, followlinks)

    monkeypatch.setattr(os, "scandir", scandir)
    monkeypatch.setattr(os, "listdir", listdir)
    monkeypatch.setattr(os, "walk", walk)

    for name in ("iterdir", "glob", "rglob"):
        def make(real):
            def patched(self, *a, **k):
                if hit(self):
                    raise denied(self)
                yield from real(self, *a, **k)
            return patched
        monkeypatch.setattr(pathlib.Path, name, make(getattr(pathlib.Path, name)))

    if hasattr(pathlib.Path, "walk"):
        real_path_walk = pathlib.Path.walk

        def path_walk(self, top_down=True, on_error=None, follow_symlinks=False):
            if hit(self):
                if on_error is not None:
                    on_error(denied(self))
                return
            yield from real_path_walk(self, top_down, on_error, follow_symlinks)

        monkeypatch.setattr(pathlib.Path, "walk", path_walk)


def test_ING_074_unreadable_folder_exit_2(env, monkeypatch):
    """TC-ING-074-02: a folder that exists but cannot be read gives exit 2 and no database."""
    folder = env.folder("locked")
    _deny_listing(monkeypatch, folder)
    res = env.ingest(folder)
    assert res.code == 2
    assert "locked" in res.stderr
    assert not env.db.exists()


def test_ING_075_nothing_ingested_exit_1(env):
    """TC-ING-075-01: exit 1 when no file is a valid note, but 0 for unchanged valid notes."""
    bad = sibling(env, "bad")
    folder = bad.samples("dirBad", names=[SCRATCH, EMPTY, UNTITLED])
    res = bad.ingest(folder)
    assert res.code == 1
    for name, reason in MALFORMED.items():
        skipped_with_reason(res, name, reason)

    ok(env.ingest(SAMPLES))
    assert env.ingest(SAMPLES).code == 0


# ============================================================================
# 12. Idempotency and whole-folder results
# ============================================================================
def test_ING_076_idempotent(env):
    """TC-ING-076-01: two runs leave identical items, IDs and occurrences."""
    def snapshot():
        return (
            [tuple(r) for r in env.rows("SELECT * FROM items ORDER BY id")],
            [tuple(r) for r in env.rows("SELECT * FROM occurrences ORDER BY id")],
            [tuple(r) for r in env.rows("SELECT * FROM item_candidates ORDER BY item_id, person_id")],
        )

    ingest_ok(env, SAMPLES)
    first = snapshot()
    ingest_ok(env, SAMPLES)
    assert snapshot() == first


def test_ING_077_sample_totals(env):
    """TC-ING-077-01: the sample folder gives 32 notes, 3 skipped, 1 non-md ignored (+ provisional totals)."""
    res = ingest_ok(env, SAMPLES)
    assert env.count("notes") == 32
    for name, reason in MALFORMED.items():
        skipped_with_reason(res, name, reason)
    assert TXT not in res.stderr and TXT not in note_paths(env)
    # provisional totals, asserted as written (confirmed on the first green run)
    assert env.count("people") == 9
    assert env.count("occurrences") == 118
    assert env.count("items") == 95
    assert len([r for r in env.items() if r["status"] == "done"]) == 13
    assert len(env.items(state="ambiguous")) == 6
    assert len(env.items(state="unassigned")) == 5
    multi = env.rows("SELECT item_id FROM occurrences GROUP BY item_id HAVING COUNT(*) > 1")
    assert len(multi) == 18
    assert env.count("occurrences") - env.count("items") == 23


def test_ING_078_order_independent(env):
    """TC-ING-078-01: results do not depend on file discovery order."""
    ingest_ok(env, SAMPLES)
    rev = sibling(env, "rev")
    root = rev.folder("root")
    (root / "a").mkdir()
    (root / "b").mkdir()
    for p in sorted(SAMPLES.iterdir()):
        sub = "a" if p.name.startswith("2026-10") else "b"
        shutil.copyfile(p, root / sub / p.name)
    ingest_ok(rev, root)
    assert item_sig(env, display=False) == item_sig(rev, display=False)


def test_ING_079_today_independent(env):
    """TC-ING-079-01: results do not depend on --today."""
    ok(env.ingest(SAMPLES, today="2026-09-02"))
    other = sibling(env, "dec")
    ok(other.ingest(SAMPLES, today="2026-12-01"))
    assert item_sig(env) == item_sig(other)


# ============================================================================
# 13. Requirements from resolved questions
# ============================================================================
def test_ING_080_no_owner_and_no_space(env):
    """TC-ING-080-01: an owner-less line is unassigned with the whole text as task; ']Priya' is an item."""
    d = env.folder("d")
    path = make_note(d, "2026-10-19-noowner.md", date="2026-10-19", attendees="Priya Nair",
                     items=["- [ ] Book the venue", "- [ ]Priya to send the quote"])
    ingest_ok(env, d)
    assert env.item(state="unassigned")["task"] == "Book the venue"
    assert env.item(owner="Priya Nair")["task"] == "send the quote"
    expect(env, "2026-10-19-noowner.md", lineno(path, "Book the venue"), state="unassigned",
           task="Book the venue")


def test_ING_082_last_due_phrase_wins(env):
    """TC-ING-082-01: the last due phrase on a line wins."""
    d = env.folder("d")
    ln = put(d, "2026-09-01-last.md", "- [ ] Priya to send the quote by Friday, latest by 12 Oct",
             date="2026-09-01", attendees="Priya Nair")
    ingest_ok(env, d)
    expect(env, "2026-09-01-last.md", ln, owner="Priya Nair", due="2026-10-12")


def test_ING_084_year_rollover(env):
    """TC-ING-084-01: a yearless date more than 6 months back rolls to the next year."""
    d = env.folder("d")
    ln_travel = put(d, "2026-12-28-travel.md", "- [ ] Priya to book travel by 3 Jan",
                    date="2026-12-28", attendees="Priya Nair")
    ln_pay = put(d, "2026-09-12-pay.md", "- [ ] Sam to pay by 10 Sep", date="2026-09-12")
    ingest_ok(env, d)
    expect(env, "2026-12-28-travel.md", ln_travel, due="2027-01-03")
    expect(env, "2026-09-12-pay.md", ln_pay, due="2026-09-10")


def test_ING_084_six_month_boundary(env):
    """TC-ING-084-02: exactly 6 months before stays in the year; 6 months + 1 day rolls over."""
    d = env.folder("d")
    path = make_note(d, "2026-09-12-boundary.md", date="2026-09-12",
                     items=["- [ ] Sam to do a by 12 Mar", "- [ ] Sam to do b by 11 Mar"])
    ingest_ok(env, d)
    expect(env, "2026-09-12-boundary.md", lineno(path, "do a by 12 Mar"), due="2026-03-12")
    expect(env, "2026-09-12-boundary.md", lineno(path, "do b by 11 Mar"), due="2027-03-11")


def test_ING_085_name_forms(env):
    """TC-ING-085-01: names match as first name, full name or 'First L'; a surname alone is unassigned."""
    d = env.folder("d")
    fname = "2026-10-19-names.md"
    path = make_note(d, fname, date="2026-10-19", attendees="Priya Nair, Priya Shah",
                     items=["- [ ] priya nair to a", "- [ ] Priya N to b", "- [ ] Nair to c"])
    res = ingest_ok(env, d)
    expect(env, fname, lineno(path, "priya nair to a"), owner="Priya Nair", state="resolved")
    expect(env, fname, lineno(path, "Priya N to b"), owner="Priya Nair", state="resolved")
    ln_c = lineno(path, "Nair to c")
    expect(env, fname, ln_c, state="unassigned", owner=None, raw="Nair")
    assert warns(env, res, fname, ln_c), f"no warning for the surname-only owner:\n{res.stderr}"


def test_ING_086_warning_triggers(env):
    """TC-ING-086-01: warn for by/due + non-date with no date found, and for an unknown owner only."""
    d = env.folder("d")
    fname = "2026-10-19-warn.md"
    path = make_note(d, fname, date="2026-10-19", attendees="Karan Joshi",
                     items=["- [ ] Karan to send invoices by the next release",
                            "- [ ] Karan to send invoices by 2026-09-08"])
    res = ingest_ok(env, d)
    ln1 = lineno(path, "by the next release")
    ln2 = lineno(path, "by 2026-09-08")
    expect(env, fname, ln1, due=None)
    expect(env, fname, ln2, due="2026-09-08")
    assert len([ln for ln in res.err_lines if fname in ln]) == 1, res.stderr
    assert warns(env, res, fname, ln1)
    assert not warns(env, res, fname, ln2)


def test_ING_087_empty_folder_and_bad_people(env):
    """TC-ING-087-01: an empty folder gives exit 1; a bad --people path gives exit 2."""
    empty = env.folder("emptydir")
    res = env.ingest(empty)
    assert res.code == 1
    assert f"no .md files found in {empty}" in res.stderr

    existed = env.db.exists()
    before = env.dump() if existed else None
    res2 = env.ingest(SAMPLES, "--people", str(env.root / "missing.csv"))
    assert res2.code == 2
    assert env.db.exists() == existed
    if existed:
        assert env.dump() == before


def test_ING_088_people_csv_bad_row(env):
    """TC-ING-088-01: the people CSV loads good rows and warns on a bad row."""
    p = env.root / "p.csv"
    p.write_bytes(b"name,email\nPriya Nair,p@x.com\nBroken\n")
    res = ingest_ok(env, SAMPLES, "--people", str(p))
    assert env.rows("SELECT email FROM people WHERE full_name = ?", "Priya Nair")[0]["email"] == "p@x.com"
    assert any("Broken" in ln or ("p.csv" in ln and re.search(r"(?<!\d)3(?!\d)", ln.replace(str(env.root), "")))
               for ln in res.err_lines), f"no warning naming the bad row:\n{res.stderr}"


def test_ING_090_bom_stripped(env):
    """TC-ING-090-01: a leading UTF-8 BOM is stripped before parsing."""
    d = env.folder("d")
    write_note(d, "2026-10-19-bom.md",
               b"\xef\xbb\xbf" + b"# Meeting: Sync\nDate: 2026-10-19\nAttendees: Sam Okafor\n\n"
                                 b"- [ ] Sam to ship it\n")
    res = ingest_ok(env, d)
    assert note_row(env, "2026-10-19-bom.md")["title"] == "Sync"
    assert [r["task"] for r in env.items()] == ["ship it"]
    assert "2026-10-19-bom.md" not in res.stderr


def test_ING_092_default_db_and_streams(env, monkeypatch):
    """TC-ING-092-01: the DB defaults to ./actiontrack.db; summary on stdout, skips on stderr."""
    work = env.folder("work")
    monkeypatch.chdir(work)
    res = env.cli("ingest", str(SAMPLES), db=False)
    ok(res)
    assert (work / "actiontrack.db").exists()
    assert not env.db.exists()
    assert counts(res)["read"] == 32
    assert SCRATCH in res.stderr
    assert SCRATCH not in res.stdout
