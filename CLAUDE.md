# actiontrack

A Python + SQL CLI that ingests markdown meeting notes, tracks the action items in a database, and drafts (never sends) follow-up emails as Gmail drafts.

Source of truth for scope: [requirements.md](requirements.md). It is the user's verbatim paste and **must not be edited**. It is truncated in places (see "Known gaps"), so gaps are resolved in `specs/` with the user, not guessed.

## Non-negotiable rules

1. **`followup` only creates Gmail drafts. It never sends.**
   - Use only the Gmail MCP `create_draft` tool. Never call `send_message`, `reply`, `forward`, or `update_draft` followed by a send, from code, tests, scripts or this session.
   - No code path, flag, config option or "--send" switch may exist. A test must assert the send path is absent (see FUP requirements).
2. **Never `git push`** (or add/alter a remote) unless the user explicitly asks in that turn. Prior approval does not carry over.
3. **Commit after each finished task** (one task from `tasks.md` = one commit), only when that task's tests pass. Tick the task in `tasks.md` in the same commit. The folder is not yet a git repo: the first step is `git init` (local only).
4. **Spec-first.** Do not write code for behaviour that has no spec, and no spec without a requirement ID.
5. If the spec is ambiguous or the sample data contradicts it, stop and ask the user. Record the answer in the spec.

## Workflow (strict order)

`specs/` → `plan.md` → tests → `tasks.md` → code

Specs say **what** the tool must do (behaviour, requirement IDs, acceptance criteria). The plan says **how** it will be built to satisfy those specs. The spec is written first, and the plan is derived from it.

| Stage | Output | Done when |
|---|---|---|
| 1. Specs | `specs/*.md` | every requirement has an ID, acceptance criteria and sample-data examples; behavioural gaps from requirements.md answered by the user; user has reviewed |
| 2. Plan | `plan.md` | architecture, module layout, data model, Gmail integration approach and dependencies chosen to satisfy the specs; each requirement ID maps to the part of the design that covers it; open questions answered |
| 3. Tests | `test cases/<module>/Test.md` (generated with the `test-case-generator` skill) and pytest files in `tests/` | every requirement ID has at least one test case; tests run and fail for the right reason (red) |
| 4. Tasks | `tasks.md` | small ordered tasks, each referencing requirement IDs and the tests it turns green |
| 5. Code | `src/`, `sql/` | tasks completed one by one, each committed |

Do not skip ahead or batch stages. Ask the user to confirm before moving to the next stage.

## Requirement IDs

`requirements.md` has no IDs; they are assigned in `specs/`. Scheme: `<AREA>-<NNN>`.

| Area | Covers |
|---|---|
| `ING` | ingest: parsing notes, dates, owners, storing |
| `LST` | list and its filters, overdue computation |
| `DON` | done |
| `FUP` | followup, Gmail drafts |
| `EDG` | cross-cutting edge cases (duplicates, missing owner/date, same first name, malformed notes) |
| `NFR` | non-functional (idempotency, determinism, encoding, never-send) |
| `DM` | shared data model (entities, fields, derived status, duplicate key, merge rules) |

One requirement states one testable behaviour. IDs are never reused or renumbered; retire them in the spec instead.

## Tests

- Python, `pytest`. Test functions are named after the requirement ID: `test_ING_003_owner_resolved_from_attendees`. One test file per module (`tests/ingest/test_ingest.py`, ...).
- **All test cases go in a `Test.md` file, one per module**: `test cases/<module>/Test.md`, a separate folder from the pytest code (modules: `ingest`, `list`, `done`, `followup`, `data-model`, plus `edge-cases` and `nfr` for the cross-cutting `EDG` / `NFR` requirements). Test cases are never kept in other documents. Every pytest test has a row in its module's `Test.md`, using exactly this format (one table per module, one row per test case):

| Test case Id | Test summary | Precondition | Test steps | Test data | Expected outcome | Actual outcome | Status |
|---|---|---|---|---|---|---|---|

- Test case Id: `TC-<REQ-ID>-<nn>`, e.g. `TC-ING-003-02`. The pytest function name or docstring carries the same ID.
- Test data names the exact sample file or inline fixture used.
- Actual outcome and Status are filled in after a run. Status is one of `Not run`, `Pass`, `Fail`, `Blocked`. Never mark `Pass` without running the test.
- Tests must be deterministic: "today" is injected (e.g. `--today` option / clock parameter), never read from the system clock inside logic. Gmail is faked in tests; no test ever touches a real mailbox.
- Fixtures: copy the sample notes into `tests/fixtures/notes/` (original source: `C:\Users\shruti.sehgal_codita\Downloads\notes (1)\notes\`). Treat them as read-only; add new fixtures for new cases rather than editing existing ones.

## Stack and layout

- Python 3 (standard library first), SQLite via `sqlite3`, `pytest`. Any extra dependency needs a reason in `plan.md`.
- SQL lives in `sql/` (`schema.sql`, named query files), not scattered as inline strings. Always use parameterised queries.
- Read files as UTF-8 with explicit error handling; Windows is the primary platform, so use `pathlib` and never assume `/` or a POSIX shell.

```
requirements.md   source brief (do not edit)
CLAUDE.md         this file
specs/            stage 1: ingest.md, list.md, done.md, followup.md, edge-cases.md, nfr.md, data-model.md (shared)
plan.md           stage 2
test cases/       stage 3: <module>/Test.md (test case documents, test-case-generator skill), README.md (traceability index)
tests/            stage 3: <module>/test_*.py, fixtures/notes/
tasks.md          stage 4
sql/              schema + queries
src/actiontrack/  stage 5: CLI + parsing + storage + gmail
```

## What the sample notes show (36 files, reviewed)

These drive the specs and test data. Each is a behaviour the parser must handle deliberately.

**Note structure**
- Normal: `# Meeting: <title>`, `Date:`, `Attendees:` (comma separated), `## Discussion`, `## Action items`.
- YAML front matter instead of a header: `2026-09-16-standup.md`, `2026-09-30-standup.md` (`attendees: [A, B]`).
- No attendees: `2026-09-23-standup.md`, `2026-10-03-sales-pipeline.md`. No header/date/attendees at all: `untitled.md`.
- Items appear outside `## Action items` too: `2026-09-30-q4-offsite.md` has them under "Morning"/"Afternoon" headings.

**Date formats in the `Date:` line**: `2026-09-01`, `9 September 2026`, `Monday, 14 September 2026`, and unparseable `sometime last week` (`2026-10-03-sales-pipeline.md`). The filename also starts with an ISO date and is a possible fallback (spec decision).

**Checkbox line variants**: `- [ ]`, `- [x]`, `- [X]` (done), `* [ ]`, `+ [ ]`, nested/indented sub-items (`  - [ ]` in the offsite note). Non-checkbox action forms in the offsite note: an `ACTION: Karan to ...` line and a markdown table row (`| Anita | Refresh the brand kit | 2026-10-09 |`). Whether these count is a spec decision.

**Lines that look like items but must NOT be ingested** (traps)
- Blockquote: `> - [ ] Karan to refund affected customers by Friday` in `2026-09-21-incident-review.md` (the real, agreed refund item is lower in the same file, so ignoring the quote must not lose it).
- Fenced code block with `- [ ] Owner to remediate finding by <date>` and an HTML comment `<!-- - [ ] Sam to buy hardware tokens ... -->` in `2026-10-09-security-review.md`.

**Malformed or non-note files (skip, report, don't crash)**
- `2026-09-09-notes-final-v2.md` empty.
- `scratch.md` binary/corrupt (PNG bytes, not valid UTF-8).
- `2026-09-19-offsite-draft.txt` not `.md` (and not a meeting note); ingest only reads `.md`.
- Candidates the spec must rule on: `untitled.md` (no header/date/attendees), `2026-10-03-sales-pipeline.md` (unparseable date).

**Owner forms**: bare first name (`Priya`, `Rahul`), name + initial (`Priya N.`, `Priya S.`), `@anita`, multiple owners (`Anita & Rahul`), owner with helper (`Lena (with Priya)`), group/unassigned (`Everyone`, `Team`, `Someone`, `TBD`), and the non-person `Owner`.

**Same first name**: Priya Nair / Priya Shah and Rahul Mehta / Rahul Verma. Resolve a bare first name using that meeting's attendee list. If exactly one attendee matches, use that person. If two match (e.g. `2026-09-17`, `09-29`, `10-08` have both Priyas; `2026-10-07` has both Rahuls; the offsite has all four) the owner is **ambiguous**: store it as ambiguous and flag it, never guess. `followup` never assigns an ambiguous item to one person: it lists it in each candidate's "Please confirm if this is yours" section (decision D-13 in `specs/README.md`); the user fixes the note (`Priya N.`) and re-ingests to resolve it.

**Due-date phrases** (resolve against the meeting date): ISO `2026-09-08`; `10 Sep`, `Oct 3rd`, `15 October`, `Wed 16 Sep`; weekdays `by Friday`, `by Wed`, `by Mon`, `next Tuesday`; relative `by tomorrow`, `by EOD`, `by EOD tomorrow`, `end of next week`, `end of month`, `mid-October`; none at all (`Rahul to estimate the SSO work`). Traps: `from 9 Oct` (a start date, not a due date), `Saturday 10 Oct` (a scheduled event). Year is taken from the meeting date. Rule for a weekday equal to the meeting's own weekday is a spec decision.

**Duplicates across meetings** (same task, reworded, status changing): `Priya to send revised quote to Acme` (09-01 `Priya`, 09-08 `Priya N.` with different wording, 09-15 ticked done); `Sam to confirm cloud budget`; `Rahul to set up staging`; `Karan to export last quarter invoices`; `Karan to freeze invoice edits from 9 Oct` (09-29 and 10-08, identical); `Karan to approve the Q4 cloud spend`; `Meera to book the renewal call` (09-10, 09-28, 10-14 ticked). A later ticked occurrence closes the earlier open ones. Dedup key and how differing due dates merge are spec decisions. The same wording by two different people (two Priyas) is **not** a duplicate.

**Status**: `done` from `[x]`/`[X]`; `overdue` is computed (open and due date before today), never stored. With the real date (2026-12-01) almost everything open in the samples is overdue, so tests inject today.

## Known gaps in requirements.md (resolve in specs, with the user)

- `--due-before` date format, `--status` combined with other filters, `list` output format and sort order.
- What exactly is stored beyond owner, task, due date, source file, status (the text is cut off); item `id` scheme must be stable across re-ingest (re-running ingest must not duplicate items or reset `done`).
- `followup <owner>` argument form: name vs first name, how same-first-name is addressed, how "all owners" is done if at all.
- **Recipient email addresses**: the notes contain none. Need an owner → email source (config/CSV/table) or leave `To` blank in drafts.
- **Gmail integration approach** (a `plan.md` decision, after the specs): the Gmail MCP connector is available to Claude, not natively to a Python process. Options: (a) Python acts as an MCP client, (b) the CLI emits draft payloads (JSON) and the session creates the drafts via `create_draft`. Decide with the user; either way no send capability.
- Reporting of skipped/malformed files (stdout vs stderr, exit code) and what happens to items with no owner or no date in `list` and `followup`.
- Whether `ingest` replaces or merges existing data when a note is edited and re-ingested.

## Commands

Python 3.11+ is required (3.12 installed with `winget install Python.Python.3.12`). Run these from the repo root in PowerShell.

```powershell
python -m venv .venv                      # once
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"   # once, and after pyproject.toml changes
.\.venv\Scripts\python.exe -m pytest      # whole suite
.\.venv\Scripts\python.exe -m pytest -k "ING_074"   # tests for one requirement ID
.\.venv\Scripts\python.exe -m actiontrack --help    # run the CLI (also: .\.venv\Scripts\actiontrack.exe)
```

pytest settings live in `pyproject.toml` (`testpaths = tests`, `pythonpath = src`, `--import-mode=importlib` so `tests/data-model/` needs no package file). The CLI commands are `ingest`, `list`, `done` and `followup`, with global `--db PATH` and `--today YYYY-MM-DD`.
