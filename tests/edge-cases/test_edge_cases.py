"""Edge-case scenarios EDG-001..EDG-010 (specs/edge-cases.md), end to end.

Each test ingests the sample notes into the fresh per-test database, then runs
list / done / followup through the CLI (Gmail only through FakeGateway) with
``--today 2026-10-15`` (the ``env`` default).  The database is read directly
only to inspect results.
"""

from __future__ import annotations

import re

from helpers.notes import SAMPLES, edit_note

COLUMNS = ["ID", "Owner", "Task", "Due", "Status", "Source"]
OVERDUE, OPEN, CONFIRM = "Overdue", "Open", "Please confirm if this is yours"
HEADINGS = (OVERDUE, OPEN, CONFIRM)
UNASSIGNED = "(unassigned)"
# Words that make a stderr line a "skipped file" line (ING-007, ING-008, ING-009).
SKIP_REASON = re.compile(r"empty|utf-?8|corrupt|binary|no meeting date", re.IGNORECASE)


# --- module-local helpers -------------------------------------------------
def parse_table(stdout: str) -> list[dict[str, str]]:
    """Parse the aligned ``list`` table into dicts keyed by column header.

    Column values start at the header offsets (AC-LST-024.1); the table ends at
    the first blank line.  Returns ``[]`` when there is no table.
    """
    lines = stdout.splitlines()
    header_at = next(
        (i for i, ln in enumerate(lines) if [m.group() for m in re.finditer(r"\S+", ln)] == COLUMNS),
        None,
    )
    if header_at is None:
        return []
    offsets = [m.start() for m in re.finditer(r"\S+", lines[header_at])]
    rows = []
    for line in lines[header_at + 1:]:
        if not line.strip():
            break
        if set(line.strip()) <= {"-", " "} and len(line.strip()) > 3:
            continue  # separator line, if the table has one
        cells = [
            line[start: offsets[i + 1] if i + 1 < len(offsets) else None].strip()
            for i, start in enumerate(offsets)
        ]
        rows.append(dict(zip(COLUMNS, cells)))
    return rows


def rows_with(rows: list[dict[str, str]], text: str) -> list[dict[str, str]]:
    """Rows whose Task cell contains ``text`` (case-insensitive)."""
    return [r for r in rows if text.lower() in r["Task"].lower()]


def section_items(body: str, heading: str) -> list[str]:
    """Item lines (``- ...``) under ``heading`` in a draft body; ``[]`` if absent."""
    lines = body.splitlines()
    if heading not in lines:
        return []
    found = []
    for line in lines[lines.index(heading) + 1:]:
        if line in HEADINGS or line.strip() == "Thanks":
            break
        if line.startswith("- "):
            found.append(line)
    return found


def listed(env, *args: str) -> list[dict[str, str]]:
    result = env.list(*args)
    assert result.code == 0, f"list {args} failed ({result.code}): {result.stderr}"
    return parse_table(result.stdout)


# --- EDG-001 ---------------------------------------------------------------
def test_EDG_001_acme_quote_single_done_item(env, gateway):
    """TC-EDG-001-01: the Acme revised-quote task repeated across three meetings is one done item and is not emailed.

    Test.md step 2 says ``list --owner Priya``; with the full sample folder
    "Priya" is an ambiguous first name (LST-018: exit 1), so the resolved
    owner ``Priya Nair`` is used instead (the item is hers: only one Priya
    attends 09-01, 09-08 and 09-15).
    """
    env.ingest_samples()

    rows = rows_with(listed(env, "--owner", "Priya Nair"), "revised quote")
    acme = [r for r in rows if "acme" in r["Task"].lower()]
    assert len(acme) == 1, f"expected one Acme quote row, got {acme}"
    assert acme[0]["Status"] == "done"
    assert acme[0]["Owner"] == "Priya Nair"

    flow = gateway.run_followup("Priya Nair")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert len(flow.payloads) == 1
    assert "revised quote" not in flow.payloads[0]["body"].lower()


# --- EDG-002 ---------------------------------------------------------------
def test_EDG_002_earliest_due_kept_when_later_undated(env):
    """TC-EDG-002-01: a repeated task keeps the earlier due date when the later mention has none ([Inferred] Karan export-invoices fixture)."""
    env.ingest_samples()

    rows = rows_with(listed(env, "--owner", "Karan Joshi"), "export last quarter invoices")
    assert len(rows) == 1, f"expected one merged row, got {rows}"
    assert rows[0]["Due"] == "2026-09-10"
    assert rows[0]["Status"] == "done"


# --- EDG-003 ---------------------------------------------------------------
def test_EDG_003_unassigned_never_emailed(env, gateway):
    """TC-EDG-003-01: no-owner items list as unassigned and never appear in drafts, including ``followup --all``."""
    env.ingest_samples()
    phrases = [
        "update the CRM notes",           # Someone (2026-09-10-acme-renewal-prep.md)
        "review the prototype",           # Everyone (2026-09-18-design-review.md)
        "design-system changelog",        # TBD (2026-09-18-design-review.md)
        "decide on the launch date",      # Team (2026-10-01-quote-portal-weekly.md)
    ]

    table = listed(env)
    for phrase in phrases:
        matches = rows_with(table, phrase)
        assert matches, f"no list row for {phrase!r}"
        assert all(r["Owner"] == UNASSIGNED for r in matches), matches

    flow = gateway.run_followup("--all")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert flow.payloads, "followup --all produced no draft request at all"
    for payload in flow.payloads:
        for phrase in phrases:
            assert phrase.lower() not in payload["body"].lower(), (
                f"unassigned task {phrase!r} appears in the draft for {payload['owner']}"
            )


# --- EDG-004 ---------------------------------------------------------------
def test_EDG_004_undated_item_behaviour(env):
    """TC-EDG-004-01: an undated item has Due '-', is open, sorts after dated items and is excluded by --due-before and --status overdue ([Inferred] CRM-notes item)."""
    env.ingest_samples()
    phrase = "update the CRM notes"

    table = listed(env)
    idx = [i for i, r in enumerate(table) if phrase.lower() in r["Task"].lower()]
    assert len(idx) == 1, f"expected one CRM-notes row, got {len(idx)}"
    row = table[idx[0]]
    assert row["Due"] == "-"
    assert row["Status"] == "open"
    assert any(r["Due"] != "-" for r in table), "no dated rows to compare against"
    assert all(r["Due"] == "-" for r in table[idx[0]:]), "a dated row is listed after the undated item"

    before = listed(env, "--due-before", "2026-10-15")
    assert before, "expected dated items before 2026-10-15"
    assert not rows_with(before, phrase)

    overdue = listed(env, "--status", "overdue")
    assert overdue, "expected overdue items at 2026-10-15"
    assert not rows_with(overdue, phrase)


# --- EDG-005 ---------------------------------------------------------------
def test_EDG_005_filename_date_fallback(env):
    """TC-EDG-005-01: a note with an unparseable Date: falls back to the filename date for weekday resolution."""
    name = "2026-10-03-sales-pipeline.md"
    result = env.ingest(SAMPLES)
    assert result.code == 0, result.stderr
    skipped = [ln for ln in result.err_lines if name in ln and SKIP_REASON.search(ln)]
    assert not skipped, f"{name} was reported as skipped: {skipped}"

    rows = rows_with(listed(env, "--owner", "Meera"), "chase Orbit Labs")
    assert len(rows) == 1, rows
    assert rows[0]["Due"] == "2026-10-09"

    stored = env.rows("SELECT date_source, meeting_date FROM notes WHERE path = ?", name)
    assert len(stored) == 1, f"{name} was not stored"
    assert stored[0]["date_source"] == "filename"
    assert stored[0]["meeting_date"] == "2026-10-03"


# --- EDG-006 ---------------------------------------------------------------
def test_EDG_006_ambiguous_priya_both_drafts(env, gateway):
    """TC-EDG-006-01: an ambiguous first name stays ambiguous in list and lands in both candidates' 'Please confirm' section."""
    env.ingest_samples()
    phrase = "sign off the cutover checklist"

    rows = rows_with(listed(env), phrase)
    assert len(rows) == 1, rows
    assert rows[0]["Owner"] == "Priya? (Priya Nair | Priya Shah)"

    for person in ("Priya Nair", "Priya Shah"):
        flow = gateway.run_followup(person)
        assert flow.prepare.code == 0, flow.prepare.stderr
        assert len(flow.payloads) == 1, f"no draft payload for {person}"
        body = flow.payloads[0]["body"]
        assert any(phrase in ln for ln in section_items(body, CONFIRM)), (
            f"{phrase!r} not under {CONFIRM!r} for {person}:\n{body}"
        )
        assert not any(phrase in ln for ln in section_items(body, OVERDUE) + section_items(body, OPEN))


# --- EDG-007 ---------------------------------------------------------------
def test_EDG_007_ambiguous_arg_then_fix_by_edit(env, gateway):
    """TC-EDG-007-01: ``followup Priya`` fails listing both candidates; after editing the note to ``Priya N.`` the same ID is owned by Priya Nair."""
    folder = env.samples()
    note = folder / "2026-09-17-billing-migration-sync.md"
    phrase = "sign off the cutover checklist"
    first = env.ingest(folder)
    assert first.code == 0, first.stderr

    before = rows_with(listed(env), phrase)
    assert len(before) == 1
    item_id = before[0]["ID"]

    result = env.followup("Priya")
    assert result.code == 1
    assert result.stderr.strip() == "ambiguous name 'Priya': matches Priya Nair, Priya Shah"
    assert result.stdout == ""
    assert env.count("draft_requests") == 0
    assert env.count("drafts") == 0
    assert gateway.call_count == 0

    edit_note(note, f"Priya to {phrase}", f"Priya N. to {phrase}")
    again = env.ingest(folder)
    assert again.code == 0, again.stderr

    after = rows_with(listed(env), phrase)
    assert len(after) == 1
    assert after[0]["ID"] == item_id
    assert after[0]["Owner"] == "Priya Nair"


# --- EDG-008 ---------------------------------------------------------------
def test_EDG_008_malformed_files_skipped_reported(env):
    """TC-EDG-008-01: empty, binary and undated .md files are skipped with reasons, the .txt is ignored silently, and the rest is ingested."""
    result = env.ingest(SAMPLES)
    assert result.code == 0, result.stderr

    bad = ["2026-09-09-notes-final-v2.md", "scratch.md", "untitled.md"]
    all_md = sorted(p.name for p in SAMPLES.iterdir() if p.suffix.lower() == ".md")
    skipped = sorted(
        n for n in all_md
        if any(n in ln and SKIP_REASON.search(ln) for ln in result.err_lines)
    )
    assert skipped == sorted(bad), f"skipped list on stderr was {skipped}"
    for name in bad:
        assert any(name in ln for ln in result.err_lines), f"{name} not named on stderr"
    assert "2026-09-19-offsite-draft" not in result.stderr
    assert "2026-09-19-offsite-draft" not in result.stdout

    table = listed(env)
    assert rows_with(table, "write the postmortem"), "items from the valid notes are missing"
    assert not rows_with(table, "chase the vendor"), "item from the skipped untitled.md was stored"
    stored = {r["path"] for r in env.rows("SELECT path FROM notes")}
    assert not stored & set(bad)


# --- EDG-009 ---------------------------------------------------------------
def test_EDG_009_ignored_regions_no_items(env, gateway):
    """TC-EDG-009-01: blockquote, fenced and HTML-comment lines create no items and are never listed or emailed."""
    env.ingest_samples()

    result = env.list()
    assert result.code == 0, result.stderr
    table = parse_table(result.stdout)
    assert not rows_with(table, "buy hardware tokens")
    assert "hardware tokens" not in result.stdout
    assert not rows_with(table, "remediate finding")

    # The agreed refund item (unquoted, no due date) is kept; the quoted
    # "... by Friday" line must not have contributed a due date to it.
    refunds = rows_with(table, "refund affected customers")
    assert len(refunds) == 1, refunds
    assert refunds[0]["Due"] == "-", "the blockquoted line leaked a due date into the real item"

    flow = gateway.run_followup("--all")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert flow.payloads, "followup --all produced no draft request"
    for payload in flow.payloads:
        body = payload["body"].lower()
        assert "buy hardware tokens" not in body
        assert "remediate finding" not in body
        assert "refund affected customers by friday" not in body


# --- EDG-010 ---------------------------------------------------------------
def test_EDG_010_done_survives_empty_note_reingest(env, gateway):
    """TC-EDG-010-01: a CLI-done item stays done after its source note is overwritten with an empty file and re-ingested ([Inferred] Priya N. notify-customers item)."""
    folder = env.samples()
    note = folder / "2026-09-29-billing-cutover-planning.md"
    phrase = "notify customers about the maintenance window"
    first = env.ingest(folder)
    assert first.code == 0, first.stderr

    rows = rows_with(listed(env, "--owner", "Priya Nair"), phrase)
    assert len(rows) == 1, rows
    item_id = rows[0]["ID"]
    done = env.done(item_id)
    assert done.code == 0, done.stderr

    note.write_bytes(b"")
    again = env.ingest(folder)
    assert again.code == 0, again.stderr
    assert any(note.name in ln and SKIP_REASON.search(ln) for ln in again.err_lines), (
        f"empty {note.name} not reported as skipped:\n{again.stderr}"
    )

    done_rows = rows_with(listed(env, "--status", "done"), phrase)
    assert [r["ID"] for r in done_rows] == [item_id]
    assert done_rows[0]["Status"] == "done"

    flow = gateway.run_followup("Priya Nair")
    assert flow.prepare.code == 0, flow.prepare.stderr
    assert all(phrase not in p["body"] for p in flow.payloads)
