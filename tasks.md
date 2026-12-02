# actiontrack: tasks (stage 4)

Derived from `plan.md` (approved 2026-12-01, section 10) and `specs/` (decision log D-01..D-78). Stage 3 test cases are in `test cases/<module>/Test.md` (416 cases, all `Not run`).

## Rules for every task

1. **One task = one commit**, made only when that task's listed test cases pass. Setup tasks without test cases are finished when their done condition holds.
2. **Tick the task** (`- [ ]` to `- [x]`) in this file **in the same commit**. In the same commit, fill Actual outcome and Status for the task's TC rows in the module `Test.md` from the real run (never `Pass` without running it).
3. **Never `git push`** and never add or change a remote unless the user asks in that turn. Local commits only.
4. **Never send.** `followup` only prepares drafts, and Claude creates them with Gmail `create_draft`. No task may add a send, reply, forward, update or trash path, flag or setting (CLAUDE.md rule 1).
5. **Spec-first.** If a task needs behaviour the specs do not state, or a test contradicts a spec, stop and ask the user, record the answer in `specs/`, then continue. Do not guess.
6. Tests are deterministic: "today" is injected with `--today`, Gmail is faked, and sample notes in `tests/fixtures/notes/` are never edited.
7. **Sections are per module, execution order is global.** Each task lists `Needs`. Follow the execution order table below, not the section order. "Tests" are placed by requirement; if a listed case fails only because it uses a feature owned by a later task, move that case to the later task in this file (same commit) instead of forcing it green.
8. The Stage 3 pytest files (`tests/<module>/test_*.py`, one function per requirement ID, named `test_<REQ>_...`) are written red by T-SET-00 (D-81), after Python is installed and before the first code task (T-ING-01). `Run:` lines use `pytest -k` on the requirement IDs in the function names.

The repository is already a git repository (initial commit `bbf7b42`), so the `git init` step of CLAUDE.md is done.

## Execution order

| # | Task | Title | Needs |
|---|---|---|---|
| 1 | T-SET-01 | Install Python 3.11+ and verify it | - |
| 2 | T-SET-02 | pyproject, venv, pytest config, ignore files, Commands section | T-SET-01 |
| 3 | T-SET-03 | Package skeleton and CLI shell | T-SET-02 |
| 4 | T-SET-04 | Copy the 36 sample notes into the test fixtures | T-SET-02 |
| 5 | T-SET-05 | Schema, db layer and named-query loader | T-SET-03 |
| 6 | T-SET-06 | Test helpers: tmp database, CLI runner, injected clock, fixture builders | T-SET-03, T-SET-04 |
| 7 | T-SET-07 | FakeGateway: the test double that plays Claude's part | T-SET-06 |
| 8 | T-SET-00 | Write pytest files from Test.md (red) | T-SET-03, T-SET-04, T-SET-06, T-SET-07 |
| 9 | T-SET-08 | Traceability check script | T-SET-00 |
| 10 | T-ING-01 | ingest command shell and folder validation | T-SET-05, T-SET-06 |
| 11 | T-ING-02 | Discovery, decoding, malformed skipping and note dates | T-ING-01, T-SET-04 |
| 12 | T-ING-03 | Headers, front matter, attendees and people | T-ING-02 |
| 13 | T-ING-04 | Item extraction forms and ignored regions | T-ING-03 |
| 14 | T-ING-05 | Owner forms and resolution | T-ING-04 |
| 15 | T-ING-06 | Due-date detection and resolution | T-ING-05 |
| 16 | T-DM-01 | Task normalisation, duplicate key and merge on a single run | T-ING-06 |
| 17 | T-DM-02 | Derived item state: done, due date, display text, ID order | T-DM-01 |
| 18 | T-ING-07 | People file (`--people`) | T-ING-03 |
| 19 | T-DM-03 | Re-ingest: hash skip, re-sync, orphaning, sticky done, people change | T-DM-02, T-ING-07 |
| 20 | T-ING-08 | Ingest summary and warnings | T-DM-03, T-ING-07 |
| 21 | T-ING-09 | Whole-folder acceptance and global options | T-ING-08, T-SET-04 |
| 22 | T-LST-01 | list command: table, columns and database selection | T-ING-09 |
| 23 | T-LST-02 | Computed status and default listing | T-LST-01 |
| 24 | T-LST-03 | Sorting, count line, orphaned items and Source column | T-LST-02 |
| 25 | T-LST-04 | Filters --status and --due-before | T-LST-03 |
| 26 | T-LST-05 | Filter --owner and shared person lookup | T-LST-04 |
| 27 | T-LST-06 | list usage errors and error precedence | T-LST-05 |
| 28 | T-DON-01 | done command core and messages | T-LST-06 |
| 29 | T-DON-02 | Done is sticky across ingest | T-DON-01, T-DM-03 |
| 30 | T-DON-03 | done usage errors, --db and no reopen | T-DON-01 |
| 31 | T-EDG-01 | Edge cases through ingest, list and done | T-DON-03 |
| 32 | T-FUP-01 | followup shell: arguments, lookup errors, database and precedence | T-LST-05, T-DON-03 |
| 33 | T-FUP-02 | Item selection and sections | T-FUP-01, T-DON-01 |
| 34 | T-FUP-03 | Exact subject and body rendering | T-FUP-02 |
| 35 | T-FUP-04 | Prepare mode: pending requests, --json, --all | T-FUP-03, T-ING-07 |
| 36 | T-FUP-05 | followup --record | T-FUP-04 |
| 37 | T-FUP-06 | followup --failed and failure reporting | T-FUP-05 |
| 38 | T-FUP-07 | Mode exclusivity, output streams and exact wording | T-FUP-06 |
| 39 | T-FUP-08 | Never-send gateway | T-FUP-06 |
| 40 | T-FUP-09 | The /followup skill | T-FUP-08 |
| 41 | T-DM-04 | Schema conformance and referential integrity checks | T-FUP-06 |
| 42 | T-EDG-02 | Edge cases that involve followup and done | T-FUP-09, T-EDG-01 |
| 43 | T-NFR-01 | Determinism, stable IDs and idempotency | T-EDG-02 |
| 44 | T-NFR-02 | Never crash on input, encoding and Windows paths | T-NFR-01 |
| 45 | T-NFR-03 | Local-only, SQL in files, exit codes and streams | T-NFR-02 |
| 46 | T-NFR-04 | Never-send, whole codebase and Claude settings | T-FUP-09, T-NFR-03 |
| 47 | T-NFR-05 | Final regression run and traceability sign-off | T-NFR-04 |

Task count: 47 (setup 9, ING 9, DM 4, LST 6, DON 3, FUP 9, EDG 2, NFR 5).

---

## Setup (no requirement IDs; done conditions are commands)

These come first. They have no test cases of their own; each is finished when its done condition holds. Where a task changes nothing in the repo (T-SET-01), tick it in the next commit.

- [x] **T-SET-01** Install Python 3.11+ and verify it
  - Needs: -
  - Requirements: -
  - Test cases: none
  - Files: none (machine setup)
  - Done when: `py -3 --version` (or `python --version`) prints 3.11 or newer and is the real interpreter, not the Microsoft Store alias; `python -m venv --help` and `python -m pip --version` work. Recommended route (D-84): `winget install Python.Python.3.12`. Do not install anything until the user gives the go-ahead. Leave the Microsoft Store alias alone (the installer's PATH entry takes precedence). Nothing to commit: tick this task in the T-SET-02 commit.

- [x] **T-SET-02** pyproject, venv, pytest config, ignore files, Commands section
  - Needs: T-SET-01
  - Requirements: -
  - Test cases: none
  - Files: pyproject.toml, .gitignore (.venv, *.db, outbox/, __pycache__, .pytest_cache, *.egg-info), .gitattributes (`tests/fixtures/** -text`, so Windows autocrlf never rewrites sample notes), CLAUDE.md "Commands" section (venv, install, pytest, run the CLI)
  - Done when: `python -m venv .venv` then `pip install -e .[dev]` succeeds (P-02, P-07: requires-python >=3.11, console script `actiontrack = actiontrack.cli:main`, `pytest` as the only dev dependency); `pytest --collect-only -q` runs without a config error (pytest config: `testpaths = tests`, `pythonpath = src`, `--import-mode=importlib` so `tests/data-model/` works).

- [x] **T-SET-03** Package skeleton and CLI shell
  - Needs: T-SET-02
  - Requirements: -
  - Test cases: none
  - Files: src/actiontrack/__init__.py, __main__.py, cli.py (argparse, subcommands ingest/list/done/followup, global `--db` and `--today`, `main(argv) -> int`), clock.py (`today(args)`, `now()`, the only places the clock is read, P-06), stubs that raise NotImplementedError: discovery.py, note_parser.py, dates.py, owners.py, normalize.py, merge.py, people.py, ingest.py, report.py, listing.py, done.py, followup.py, gateway.py, db.py
  - Done when: `python -m actiontrack --help` lists the four subcommands and exits 0; importing every module works; the Stage 3 pytest files (if present) fail with NotImplementedError or assertion errors, never with import errors (red for the right reason).

- [x] **T-SET-04** Copy the 36 sample notes into the test fixtures
  - Needs: T-SET-02
  - Requirements: -
  - Test cases: none
  - Files: tests/fixtures/notes/ (copy of `C:\Users\shruti.sehgal_codita\Downloads\notes (1)\notes\`), tests/fixtures/extra/ (empty, for new fixture notes later)
  - Done when: 36 files present and byte-identical to the source (compare SHA-256; `scratch.md` PNG bytes and the 0-byte file included); files are read-only; `git ls-files --eol tests/fixtures/notes` shows no line-ending conversion.

- [x] **T-SET-05** Schema, db layer and named-query loader
  - Needs: T-SET-03
  - Requirements: -
  - Test cases: none
  - Files: sql/schema.sql (people, notes, note_attendees, items, item_candidates, occurrences, drafts, draft_items, plus draft_requests and draft_request_items per A-2; CHECK status IN (open, done), owner_state values, UNIQUE keys, foreign keys), sql/queries/*.sql (one named file per query, parameterised), src/actiontrack/db.py (connect with `PRAGMA foreign_keys=ON`, init schema and `PRAGMA user_version`, `query(name)` loader, transaction context manager)
  - Done when: `sqlite3 :memory: < sql/schema.sql` loads cleanly; inserting `items.status = 'overdue'` or a dangling foreign key fails; the schema columns match `specs/data-model.md` section 3 and the A-2 addition in plan.md section 3. The data-model test cases go green later (T-DM-04, and per feature below).

- [x] **T-SET-06** Test helpers: tmp database, CLI runner, injected clock, fixture builders
  - Needs: T-SET-03, T-SET-04
  - Requirements: -
  - Test cases: none
  - Files: tests/conftest.py (and tests/helpers/ if split): `tmp_db`, `run_cli(*argv)` calling `main(argv)` in process and returning stdout, stderr, exit code (always passing `--db` and `--today`), frozen `clock.now()` stub, `make_note()`/inline-note writer, builders for the named fixture sets used in Test.md (D0, P-FULL, P-EMPTY, QP, BM, AR, OX, TB, LT, CONFIRM-ONLY, SAME-DATE)
  - Done when: A throwaway check shows `run_cli("ingest", ...)` returns the three values and honours the injected today; no real clock is read in `src/` outside `clock.py` (grep). This is Stage 3 work (D-81) and is written here, before T-SET-00 uses it.

- [x] **T-SET-07** FakeGateway: the test double that plays Claude's part
  - Needs: T-SET-06
  - Requirements: -
  - Test cases: none
  - Files: tests/helpers/fake_gateway.py
  - Done when: FakeGateway can run `followup <owner>` / `--all --json`, then for each payload either "create" (returns a fake draft id and calls `followup --record`) or "fail" (calls `followup --failed`); it logs every call with its operation name and exposes no operation except `create_draft`. No test ever touches a real mailbox.

- [x] **T-SET-00** Write pytest files from Test.md (red)
  - Needs: T-SET-03, T-SET-04, T-SET-06, T-SET-07
  - Requirements: -
  - Test cases: none
  - Files: tests/<module>/test_*.py for ingest, list, done, followup, data-model, edge-cases and nfr (one function per requirement ID, named `test_<REQ>_<slug>`, TC IDs in the docstring, each following its Test.md row; Gmail only through FakeGateway), tests/fixtures/extra/ (new fixture notes the cases need)
  - Done when: `pytest` collects a test for every non-retired requirement and every TC row has a matching function; all of them fail red for the right reason (NotImplementedError from the stubs or a failed assertion), none with an import or collection error. Nothing is made green here. Stage 3 work (D-81), run after Python is installed and before the first code task.

- [x] **T-SET-08** Traceability check script
  - Needs: T-SET-00
  - Requirements: -
  - Test cases: none
  - Files: tests/tools/check_traceability.py
  - Done when: Running it reads `specs/` and every `test cases/<module>/Test.md` and prints each non-retired requirement ID with no TC row, and each TC row whose pytest function (`test_<REQ>_...`) does not exist; exit code 1 on any gap. At this point it must report zero requirements without a TC.

---

## Ingest (ING)

Implements `specs/ingest.md`. Retired and not tasked: ING-081, ING-083, ING-089, ING-091 (A-4, D-72). Tests live in `tests/ingest/`.

- [x] **T-ING-01** ingest command shell and folder validation
  - Needs: T-SET-05, T-SET-06
  - Requirements: ING-074
  - Test cases (2): TC-ING-074-01, TC-ING-074-02
  - Run: `pytest -k "ING_074"`
  - Files: src/actiontrack/cli.py (ingest parser, exit-code and stream conventions D-25/D-26, usage error exit 2), src/actiontrack/ingest.py (validate folder before any DB write)
  - Done when: A missing folder, a file path, and a folder that cannot be read all exit 2 with a stderr message and no database file or rows created.

- [x] **T-ING-02** Discovery, decoding, malformed skipping and note dates
  - Needs: T-ING-01, T-SET-04
  - Requirements: ING-002, ING-003, ING-004, ING-007, ING-008, ING-009, ING-010, ING-011, ING-014, ING-015, ING-016, ING-071, ING-073, ING-075, ING-090, DM-002, DM-007 (case 01), DM-008, DM-040
  - Test cases (19): TC-ING-003-01, TC-ING-004-01, TC-ING-007-01, TC-ING-008-01, TC-ING-009-01, TC-ING-010-01, TC-ING-011-01, TC-ING-014-01, TC-ING-016-01, TC-ING-071-01, TC-ING-073-01, TC-ING-075-01, TC-DM-002-01, TC-DM-002-02, TC-DM-008-01, TC-DM-008-02, TC-DM-008-03, TC-DM-008-04, TC-DM-040-01
  - Moved to T-ING-04 (rule 7, they assert on items or occurrences): TC-ING-002-01, TC-ING-007-02, TC-ING-015-01, TC-ING-090-01, TC-DM-007-01
  - Run: `pytest -k "ING_002 or ING_003 or ING_004 or ING_007 or ING_008 or ING_009 or ING_010 or ING_011 or ING_014 or ING_015 or ING_016 or ING_071 or ING_073 or ING_075 or ING_090 or DM_002 or DM_007 or DM_008 or DM_040"`
  - Files: src/actiontrack/discovery.py (recursive `.md` scan, case-insensitive, bytes to UTF-8 with BOM strip, empty/binary/NUL/unreadable classification), src/actiontrack/note_parser.py (`Date:` line and front-matter `date:` only), src/actiontrack/dates.py (meeting-date forms, filename fallback), src/actiontrack/ingest.py (store `notes` rows with relative `/` paths and `date_source`; skip list on stderr; exit 0/1 rules), sql/queries/insert_note.sql, upsert_note.sql
  - Done when: Valid notes are stored once each with ISO meeting dates and the right `date_source`; empty, binary and undated files are skipped and listed with reasons on stderr; other files still load; non-`.md` files are ignored silently; exit 0 when anything was ingested, 1 when `.md` files exist but none are valid.

- [x] **T-ING-03** Headers, front matter, attendees and people
  - Needs: T-ING-02
  - Requirements: ING-012, ING-013, ING-017, ING-018, ING-061, DM-004, DM-005, DM-009
  - Test cases (8): TC-ING-012-01, TC-ING-017-01, TC-ING-061-01, TC-DM-004-01, TC-DM-004-02, TC-DM-005-01, TC-DM-009-01, TC-DM-009-02
  - Moved to T-ING-04 (rule 7, they assert on items): TC-ING-013-01, TC-ING-018-01
  - Run: `pytest -k "ING_012 or ING_013 or ING_017 or ING_018 or ING_061 or DM_004 or DM_005 or DM_009"`
  - Files: src/actiontrack/note_parser.py (`# Meeting:` title, `Attendees:`, YAML subset parser per P-03/D-53: `key: value`, `key: [a, b]`, block lists), src/actiontrack/ingest.py (people upsert from attendees, `note_attendees`, content hash, title), sql/queries/upsert_person.sql, insert_attendee.sql
  - Done when: Each distinct attendee name is one `people` row (`source` attendee, null email, correct `first_name`); same-first-name people stay separate; a note without attendees has none; the note row holds path, hash, title (or null), date, source and ingest timestamp.

- [x] **T-ING-04** Item extraction forms and ignored regions
  - Needs: T-ING-03
  - Requirements: ING-005, ING-006, ING-019..028, ING-055, DM-028
  - Test cases (7): TC-ING-018-01, TC-ING-021-01, TC-ING-025-01, TC-ING-027-01, TC-DM-007-01, TC-DM-028-01, TC-DM-028-02
  - Moved by rule 7 (they assert owners, task text or due dates): to T-ING-05: TC-ING-002-01,TC-ING-007-02,TC-ING-024-01,TC-ING-025-02,TC-ING-026-01,TC-ING-028-01,TC-ING-090-01; to T-ING-06: TC-ING-005-01,TC-ING-006-01,TC-ING-013-01,TC-ING-015-01,TC-ING-019-01,TC-ING-020-01,TC-ING-022-01,TC-ING-023-01,TC-ING-055-01
  - Run: `pytest -k "ING_005 or ING_006 or ING_019 or ING_020 or ING_021 or ING_022 or ING_023 or ING_024 or ING_025 or ING_026 or ING_027 or ING_028 or ING_055 or DM_028"`
  - Files: src/actiontrack/note_parser.py (line scanner: fenced blocks ``` and ~~~ incl. unclosed, HTML comments incl. multi-line and unclosed, blockquotes; checkbox forms `-`/`*`/`+` with `[ ]`/`[x]`/`[X]`, nested items, `ACTION:` any case, Owner|Action|Due tables with reordered any-case headers; `[-]`/`[~]` are not items), src/actiontrack/ingest.py (occurrence per item line with raw line text, line number, form, `checked`; interim: one item per occurrence with owner stored as raw text and state `unassigned`, refined in T-ING-05 and T-DM-01), sql/queries/insert_item.sql, insert_occurrence.sql
  - Done when: All item forms in the samples are found anywhere in a note; blockquote, fenced and commented lines never create items (the agreed refund item in the incident note is kept); CRLF and non-ASCII text are stored correctly; occurrences keep the source line exactly as written.

- [x] **T-ING-05** Owner forms and resolution
  - Needs: T-ING-04
  - Requirements: ING-029..039, ING-080, ING-085, DM-024..027
  - Test cases (13): TC-ING-007-02, TC-ING-024-01, TC-ING-025-02, TC-ING-026-01, TC-ING-028-01, TC-ING-034-01, TC-ING-039-01, TC-ING-080-01, TC-ING-085-01, TC-ING-090-01, TC-DM-024-01, TC-DM-024-02, TC-DM-027-02
  - Moved by rule 7 (they need due phrases stripped from the task text or task_key): to T-ING-06: TC-ING-002-01,TC-ING-029-01,TC-ING-030-01,TC-ING-031-01,TC-ING-032-01,TC-ING-033-01,TC-ING-035-01,TC-ING-036-01,TC-ING-037-01,TC-ING-038-01,TC-DM-027-01; to T-DM-01: TC-DM-025-01,TC-DM-025-02,TC-DM-026-01,TC-DM-026-02
  - Run: `pytest -k "ING_029 or ING_030 or ING_031 or ING_032 or ING_033 or ING_034 or ING_035 or ING_036 or ING_037 or ING_038 or ING_039 or ING_080 or ING_085 or DM_024 or DM_025 or DM_026 or DM_027"`
  - Files: src/actiontrack/owners.py (owner text before the first ` to `, `@name:`, `A & B`, `(with X)`, group words, `First I.` with or without full stop, case-insensitive full/first/initial matching, resolution against attendees then all known people), src/actiontrack/ingest.py (resolve only after all note headers are parsed so results do not depend on file order; one item per owner for `A & B`; `owner_state` resolved/ambiguous/unassigned, `item_candidates`, `owner_raw`, `helper_note`)
  - Done when: Priya N. resolves to Priya Nair; bare Priya in a two-Priya meeting is ambiguous with two candidates; Someone/Everyone/TBD/Owner and unknown names are unassigned with the raw text kept; owner-less lines are unassigned with the whole text as task; resolution does not change when file read order changes.

- [x] **T-ING-06** Due-date detection and resolution
  - Needs: T-ING-05
  - Requirements: ING-040..053, ING-082, ING-084, DM-019
  - Test cases (40): TC-ING-002-01, TC-ING-005-01, TC-ING-006-01, TC-ING-013-01, TC-ING-015-01, TC-ING-019-01, TC-ING-020-01, TC-ING-022-01, TC-ING-023-01, TC-ING-029-01, TC-ING-030-01, TC-ING-031-01, TC-ING-032-01, TC-ING-033-01, TC-ING-035-01, TC-ING-036-01, TC-ING-037-01, TC-ING-038-01, TC-ING-040-01, TC-ING-041-01, TC-ING-042-01, TC-ING-043-01, TC-ING-043-02, TC-ING-044-01, TC-ING-044-02, TC-ING-045-01, TC-ING-045-02, TC-ING-046-01, TC-ING-047-01, TC-ING-048-01, TC-ING-049-01, TC-ING-050-01, TC-ING-051-01, TC-ING-052-01, TC-ING-053-01, TC-ING-055-01, TC-ING-082-01, TC-ING-084-01, TC-ING-084-02, TC-DM-027-01
  - Moved to T-DM-02 (rule 7, needs the merged item due date): TC-DM-019-01
  - Run: `pytest -k "ING_040 or ING_041 or ING_042 or ING_043 or ING_044 or ING_045 or ING_046 or ING_047 or ING_048 or ING_049 or ING_050 or ING_051 or ING_052 or ING_053 or ING_082 or ING_084 or DM_019"`
  - Files: src/actiontrack/dates.py (marker detection `by`/`due`/`on` + date phrase, trailing `today`/`tomorrow`/`EOD`/`EOD tomorrow`, `from`/`for`/`before` never mark a due date, last phrase on a line wins, explicit dates with year rollover D-48, weekdays strictly after the meeting date, `next <weekday>`, end of week/next week/month, `mid-<Month>`, table Due cell), src/actiontrack/note_parser.py (strip the due phrase from task text), src/actiontrack/ingest.py (`due_raw`, `due_date` per occurrence, resolved against the meeting date)
  - Done when: Every row of the worked due-date table in `specs/ingest.md` resolves as shown (table-driven); `from 9 Oct` and `Saturday 10 Oct` are not due dates; a line without a recognised phrase has no due date; each occurrence keeps its own due values.

- [x] **T-ING-07** People file (`--people`)
  - Needs: T-ING-03
  - Requirements: ING-068, ING-069, ING-087, ING-088, DM-006, DM-042
  - Test cases (10): TC-ING-068-01, TC-ING-069-01, TC-ING-087-01, TC-ING-088-01, TC-DM-006-01, TC-DM-006-02, TC-DM-006-03, TC-DM-042-01, TC-DM-042-02, TC-DM-042-03
  - Run: `pytest -k "ING_068 or ING_069 or ING_087 or ING_088 or DM_006 or DM_042"`
  - Files: src/actiontrack/people.py (CSV `name,email`, header check, per-row warnings), src/actiontrack/ingest.py (validate before the transaction: missing, unreadable or wrong-header file exits 2; empty folder exits 1 with `no .md files found in <folder>`; load emails onto existing people or create them), sql/queries/set_person_email.sql
  - Done when: A good file sets emails (case-insensitive name match) and creates people who attend nothing; a bad header or missing file aborts with exit 2 and changes nothing; a broken row warns and is skipped; without `--people` nobody has an email.

- [ ] **T-ING-08** Ingest summary and warnings
  - Needs: T-DM-03, T-ING-07
  - Requirements: ING-070, ING-072, ING-086
  - Test cases (4): TC-ING-070-01, TC-ING-072-01, TC-ING-086-01, TC-ING-063-01
  - Run: `pytest -k "ING_070 or ING_072 or ING_086"`
  - Files: src/actiontrack/report.py (five counts per D-71: files read, items new, items updated, duplicates merged, unchanged files; skip list; warnings for ambiguous owners, date fallbacks, `by`/`due` followed by non-date text, rows without emails), src/actiontrack/ingest.py, src/actiontrack/cli.py (stdout summary, stderr problems)
  - Done when: The summary prints the five counts on stdout; warnings appear on stderr after the skip list; no warning for `by 2026-09-08` on a known owner; counts are defined exactly as in AC-ING-070.1.

- [ ] **T-ING-09** Whole-folder acceptance and global options
  - Needs: T-ING-08, T-SET-04
  - Requirements: ING-001, ING-077, ING-078, ING-079, ING-092
  - Test cases (5): TC-ING-001-01, TC-ING-077-01, TC-ING-078-01, TC-ING-079-01, TC-ING-092-01
  - Run: `pytest -k "ING_001 or ING_077 or ING_078 or ING_079 or ING_092"`
  - Files: src/actiontrack/cli.py (single folder argument, `--db` default `./actiontrack.db`), src/actiontrack/ingest.py, specs/ingest.md (ING-077 provisional totals, only with the user's OK per D-75)
  - Done when: The 36-note sample folder gives 32 ingested, 3 malformed, 1 non-`.md` ignored; the other totals from the first green run are shown to the user and written into ING-077 only after they agree (D-75); results do not depend on discovery order or `--today`; with no `--db` the file `./actiontrack.db` is created in the working directory.

---

## Data model (DM)

Implements `specs/data-model.md`: the shared merge, identity and recompute rules, and the schema checks that need the other commands. Most DM cases run through the CLI, so tasks T-DM-01 to T-DM-03 sit between ingest tasks in the execution order; T-DM-04 runs after followup. Items of DM that are implemented inside another module are listed in that module's task (DM-002, 004-009, 019, 024-028, 040 in ingest; DM-006 and DM-042 in T-ING-07; DM-010 and DM-011 in T-LST-02; DM-021 and DM-033 in done; DM-031, 032, 044, 045 in followup).

- [x] **T-DM-01** Task normalisation, duplicate key and merge on a single run
  - Needs: T-ING-06
  - Requirements: ING-054, ING-056, ING-057, DM-012..016, DM-034, DM-035
  - Test cases (20): TC-ING-054-01, TC-ING-057-01, TC-DM-012-01, TC-DM-012-02, TC-DM-013-01, TC-DM-013-02, TC-DM-013-03, TC-DM-013-04, TC-DM-013-05, TC-DM-013-06, TC-DM-014-01, TC-DM-014-02, TC-DM-015-01, TC-DM-016-01, TC-DM-025-01, TC-DM-025-02, TC-DM-026-01, TC-DM-026-02, TC-DM-034-01, TC-DM-035-01
  - Moved to T-DM-02 (rule 7, needs the merged item due date): TC-ING-056-01
  - Run: `pytest -k "ING_054 or ING_056 or ING_057 or DM_012 or DM_013 or DM_014 or DM_015 or DM_016 or DM_034 or DM_035"`
  - Files: src/actiontrack/normalize.py (`task_key`: lower case, punctuation to space, due phrase and ` to ` removed, filler a/an/the as whole words, Unicode and NBSP safe), src/actiontrack/merge.py (duplicate key = `owner_key` (`p:<id>` / `a:<sorted candidate ids>` / `u`) + `task_key`; merge occurrences into one item), sql/schema.sql (unique index on items(owner_key, task_key)), sql/queries/find_item_by_key.sql
  - Done when: The worked task_key examples hold; reworded Acme quote lines merge into one item with one occurrence per line; same wording by two different resolved owners never merges; ambiguous items merge only with the same candidate set and never with resolved ones; all unassigned items share one identity.

- [x] **T-DM-02** Derived item state: done, due date, display text, ID order
  - Needs: T-DM-01
  - Requirements: ING-058, ING-059, DM-017, DM-018 (case 01, 02, 03), DM-021 (case 01, 03), DM-036, DM-039
  - Test cases (15): TC-ING-058-01, TC-ING-059-01, TC-DM-017-01, TC-DM-017-02, TC-DM-017-03, TC-DM-017-04, TC-DM-018-01, TC-DM-018-02, TC-DM-018-03, TC-DM-021-01, TC-DM-021-03, TC-DM-036-01, TC-DM-039-01, TC-DM-019-01, TC-ING-056-01
  - Run: `pytest -k "ING_058 or ING_059 or DM_017 or DM_018 or DM_021 or DM_036 or DM_039"`
  - Files: src/actiontrack/merge.py (recompute: done if any occurrence is ticked with `done_origin`=note and `done_at`=meeting date of the first tick, earliest non-null due date, display `task`/`owner_raw` from the newest note by meeting date then path, new IDs in meeting date, path, line, owner order), sql/queries/update_item_state.sql
  - Done when: A later ticked line closes an earlier open item (uppercase `[X]` too); only-unticked items stay open; the earliest due date wins and a null date never clears one; a fresh database built from the same folder twice gives identical IDs.

- [x] **T-DM-03** Re-ingest: hash skip, re-sync, orphaning, sticky done, people change
  - Needs: T-DM-02, T-ING-07
  - Requirements: ING-060, ING-062..067, ING-076, DM-007 (case 02), DM-018 (case 04, 05), DM-020 (case 01, 03), DM-022, DM-023, DM-029, DM-030, DM-037, DM-041, DM-043
  - Test cases (21): TC-ING-060-01, TC-ING-062-01, TC-ING-064-01, TC-ING-066-01, TC-ING-067-01, TC-ING-076-01, TC-DM-007-02, TC-DM-018-04, TC-DM-018-05, TC-DM-020-01, TC-DM-020-03, TC-DM-022-01, TC-DM-022-02, TC-DM-023-01, TC-DM-023-02, TC-DM-029-01, TC-DM-029-02, TC-DM-030-01, TC-DM-030-02, TC-DM-041-01, TC-DM-043-01
  - Moved by rule 7: TC-ING-063-01 to T-ING-08 (summary counts), TC-ING-065-01 to T-DON-02 (needs done); TC-DM-037-01/02 deferred to T-NFR-05, waiting for the DM-037 reword (user decision 2026-12-02: keep D-20/ING-066, see proposed session dm037-reword)
  - Run: `pytest -k "ING_060 or ING_062 or ING_063 or ING_064 or ING_065 or ING_066 or ING_067 or ING_076 or DM_007 or DM_018 or DM_020 or DM_022 or DM_023 or DM_029 or DM_030 or DM_037 or DM_041 or DM_043"`
  - Files: src/actiontrack/ingest.py (per-note sync in meeting date then path order; unchanged hash skipped; changed notes replace their occurrences; notes now malformed or missing left untouched, D-20; re-parse every note when the set of known people changes, D-42; one transaction per run, P-05), src/actiontrack/merge.py (orphaned flag, ID never reused, done never reopened, due date recomputed on every re-sync), sql/queries/delete_note_occurrences.sql, mark_orphaned.sql
  - Done when: Re-running on an unchanged folder changes nothing; an edited note updates its own occurrences only; an item that loses its last line is kept as orphaned with its ID and last due date; a new same-first-name person turns an unchanged note's resolved item into an ambiguous one; no person row is ever deleted.

- [ ] **T-DM-04** Schema conformance and referential integrity checks
  - Needs: T-FUP-06
  - Requirements: DM-001, DM-003
  - Test cases (4): TC-DM-001-01, TC-DM-001-02, TC-DM-001-03, TC-DM-003-01
  - Run: `pytest -k "DM_001 or DM_003"`
  - Files: sql/schema.sql (only fixes found by the cases: exact columns, NOT NULL, UNIQUE, CHECK, foreign keys for all ten tables, including draft_requests and draft_request_items)
  - Done when: The ten tables have exactly the specified columns and constraints; an `overdue` status, a duplicate person, note path or occurrence key is rejected; `PRAGMA foreign_key_check` is clean after a full ingest and one recorded draft. See open question 2 about "exactly eight entities".

---

## List (LST)

Implements `specs/list.md`. Tests live in `tests/list/`. Needs the whole ingest module (T-ING-09).

- [ ] **T-LST-01** list command: table, columns and database selection
  - Needs: T-ING-09
  - Requirements: LST-024..029, LST-037, LST-038, LST-044..047
  - Test cases (12): TC-LST-024-01, TC-LST-025-01, TC-LST-026-01, TC-LST-027-01, TC-LST-028-01, TC-LST-029-01, TC-LST-037-01, TC-LST-038-01, TC-LST-044-01, TC-LST-045-01, TC-LST-046-01, TC-LST-047-01
  - Run: `pytest -k "LST_024 or LST_025 or LST_026 or LST_027 or LST_028 or LST_029 or LST_037 or LST_038 or LST_044 or LST_045 or LST_046 or LST_047"`
  - Files: src/actiontrack/listing.py (aligned table: ID, Owner, Task, Due, Status, Source; owner display `Full Name`, `Priya? (Priya Nair | Priya Shah)` with sorted candidates, `(unassigned)`; Due `YYYY-MM-DD` or `-`; no truncation), src/actiontrack/cli.py (`--db`, default `./actiontrack.db`, missing database error exit 1 and no file created, stdout only on success), sql/queries/list_items.sql
  - Done when: The table has the six headers in order with aligned columns; long tasks are never truncated; a missing database prints `no database found; run 'actiontrack ingest <folder>' first` on stderr, exits 1 and does not create a file.

- [ ] **T-LST-02** Computed status and default listing
  - Needs: T-LST-01
  - Requirements: LST-001..007, DM-010, DM-011
  - Test cases (16): TC-LST-001-01, TC-LST-002-01, TC-LST-003-01, TC-LST-004-01, TC-LST-004-02, TC-LST-005-01, TC-LST-005-02, TC-LST-006-01, TC-LST-007-01, TC-DM-010-01, TC-DM-010-02, TC-DM-011-01, TC-DM-011-02, TC-DM-011-03, TC-DM-011-04, TC-DM-011-05
  - Run: `pytest -k "LST_001 or LST_002 or LST_003 or LST_004 or LST_005 or LST_006 or LST_007 or DM_010 or DM_011"`
  - Files: src/actiontrack/listing.py (status: `done` if stored done, else `overdue` if due date < today, else `open`; never written back; depends only on the item and `--today`)
  - Done when: Done items stay `done` however old; due today is `open`; due yesterday is `overdue`; no due date is `open`; every row has exactly one status; `list` at different `--today` values leaves the `items` table unchanged.

- [ ] **T-LST-03** Sorting, count line, orphaned items and Source column
  - Needs: T-LST-02
  - Requirements: LST-022, LST-023, LST-030..036
  - Test cases (9): TC-LST-022-01, TC-LST-023-01, TC-LST-030-01, TC-LST-031-01, TC-LST-032-01, TC-LST-033-01, TC-LST-034-01, TC-LST-035-01, TC-LST-036-01
  - Run: `pytest -k "LST_022 or LST_023 or LST_030 or LST_031 or LST_032 or LST_033 or LST_034 or LST_035 or LST_036"`
  - Files: src/actiontrack/listing.py, sql/queries/list_items.sql (due date ascending, no due date last, then ID; Source = newest note filename plus ` +N`, ties by filename; orphaned items hidden unless `--include-orphaned`, shown with Source `-`; count line `N items` / `1 item`; `No items match.`)
  - Done when: Rows sort by due date then ID with undated rows last; the count line singular/plural is right; orphaned items appear only with `--include-orphaned` and show their computed status and `-` as Source; an empty result prints `No items match.` on stdout with exit 0.

- [ ] **T-LST-04** Filters --status and --due-before
  - Needs: T-LST-03
  - Requirements: LST-009..015
  - Test cases (9): TC-LST-009-01, TC-LST-010-01, TC-LST-011-01, TC-LST-012-01, TC-LST-013-01, TC-LST-013-02, TC-LST-014-01, TC-LST-015-01, TC-LST-015-02
  - Run: `pytest -k "LST_009 or LST_010 or LST_011 or LST_012 or LST_013 or LST_014 or LST_015"`
  - Files: src/actiontrack/cli.py (argument validation), src/actiontrack/listing.py, sql/queries/list_items.sql
  - Done when: `--status open|done|overdue` filters on the computed status; any other value is a usage error (exit 2); `--due-before D` is strict and excludes undated items; a non-date or impossible date is a usage error.

- [ ] **T-LST-05** Filter --owner and shared person lookup
  - Needs: T-LST-04
  - Requirements: LST-016..021, LST-039..042
  - Test cases (10): TC-LST-016-01, TC-LST-017-01, TC-LST-018-01, TC-LST-019-01, TC-LST-020-01, TC-LST-021-01, TC-LST-039-01, TC-LST-040-01, TC-LST-041-01, TC-LST-042-01
  - Run: `pytest -k "LST_016 or LST_017 or LST_018 or LST_019 or LST_020 or LST_021 or LST_039 or LST_040 or LST_041 or LST_042"`
  - Files: src/actiontrack/owners.py (`lookup_person(text)`: case-insensitive full name, unique first name, `First L.` with or without full stop; surname alone is unknown; reused by followup), src/actiontrack/listing.py, src/actiontrack/cli.py (`unknown person: <x>` exit 1; ambiguous first name exit 1 listing candidates)
  - Done when: `--owner "Priya Nair"` shows her items plus ambiguous items where she is a candidate; unassigned items never match; an ambiguous first name, an unknown name, a group word and a surname alone each give the specified error; combined filters are ANDed.

- [ ] **T-LST-06** list usage errors and error precedence
  - Needs: T-LST-05
  - Requirements: LST-008, LST-043, LST-048
  - Test cases (5): TC-LST-008-01, TC-LST-008-02, TC-LST-043-01, TC-LST-048-01, TC-LST-048-02
  - Run: `pytest -k "LST_008 or LST_043 or LST_048"`
  - Files: src/actiontrack/cli.py (invalid `--today`, unknown option, missing option value all exit 2 with nothing on stdout; usage errors win over a missing database, D-67)
  - Done when: A bad `--today`, an unknown option or a missing value is exit 2 on stderr; a usage error is reported before a missing-database error; empty results still exit 0 with `No items match.` on stdout and nothing on stderr.

---

## Done (DON)

Implements `specs/done.md`. Tests live in `tests/done/`. DON-014 (done items stay out of drafts) needs followup and is tasked in T-FUP-02.

- [ ] **T-DON-01** done command core and messages
  - Needs: T-LST-06
  - Requirements: DON-001..005, DON-007, DON-008, DON-010..013, DON-015, DON-017..019, DM-021 (case 02), DM-033
  - Test cases (19): TC-DON-001-01, TC-DON-002-01, TC-DON-003-01, TC-DON-004-01, TC-DON-005-01, TC-DON-007-01, TC-DON-008-01, TC-DON-008-02, TC-DON-010-01, TC-DON-011-01, TC-DON-012-01, TC-DON-013-01, TC-DON-015-01, TC-DON-017-01, TC-DON-018-01, TC-DON-018-02, TC-DON-019-01, TC-DM-021-02, TC-DM-033-01
  - Run: `pytest -k "DON_001 or DON_002 or DON_003 or DON_004 or DON_005 or DON_007 or DON_008 or DON_010 or DON_011 or DON_012 or DON_013 or DON_015 or DON_017 or DON_018 or DON_019 or DM_021 or DM_033"`
  - Files: src/actiontrack/done.py (set status done, `done_origin`=cli, `done_at`=injected today; only the given item; no note or occurrence changes; leading zeros accepted; no-op on an already-done item), src/actiontrack/cli.py (`Marked #<id> done: <task> (<owner>)`, `#<id> is already done.`, `no item with id <n>` exit 1), sql/queries/mark_item_done.sql
  - Done when: Open, orphaned, ambiguous and unassigned items can be marked done; the other items and the notes are untouched; a second `done` is a no-op with the exact message; `done 0` and unknown IDs are runtime errors (exit 1); `done_at` is the `--today` date.

- [ ] **T-DON-02** Done is sticky across ingest
  - Needs: T-DON-01, T-DM-03
  - Requirements: DON-006, DON-016, DM-020 (case 02), DM-038
  - Test cases (6): TC-DON-006-01, TC-DON-016-01, TC-DM-020-02, TC-DM-038-01, TC-DM-038-02, TC-ING-065-01
  - Run: `pytest -k "DON_006 or DON_016 or DM_020 or DM_038"`
  - Files: src/actiontrack/merge.py (a later tick or unticked line never changes `done_origin`/`done_at` set by `done`; a tick followed by `done` keeps origin `note` and the first tick date)
  - Done when: After re-ingest, including an unticked or removed source line and a later ticked line, a CLI-done item keeps `done_origin`=cli and its `done_at`; the first closure always wins.

- [ ] **T-DON-03** done usage errors, --db and no reopen
  - Needs: T-DON-01
  - Requirements: DON-009, DON-020..027
  - Test cases (10): TC-DON-009-01, TC-DON-020-01, TC-DON-021-01, TC-DON-022-01, TC-DON-023-01, TC-DON-024-01, TC-DON-025-01, TC-DON-026-01, TC-DON-027-01, TC-DON-027-02
  - Run: `pytest -k "DON_009 or DON_020 or DON_021 or DON_022 or DON_023 or DON_024 or DON_025 or DON_026 or DON_027"`
  - Files: src/actiontrack/cli.py (non-integer, missing, negative or extra IDs exit 2; all errors on stderr only; `--db` and default database; missing database exit 1 without creating a file; no `reopen`/`undo` command; usage before missing database)
  - Done when: Every error goes to stderr with empty stdout and the specified exit code; `reopen` and `undo` are rejected as unknown commands; `--db` selects the database that is changed.

---

## Followup (FUP)

Implements `specs/followup.md` and the two-phase Gmail design (plan.md section 5, P-01). Tests live in `tests/followup/` and use FakeGateway (T-SET-07). No task may call or reference any Gmail operation except `create_draft` (CLAUDE.md rule 1).

- [ ] **T-FUP-01** followup shell: arguments, lookup errors, database and precedence
  - Needs: T-LST-05, T-DON-03
  - Requirements: FUP-004..007, FUP-047 (case 03), FUP-048 (case 04), FUP-049, FUP-050..052, FUP-054 (case 03)
  - Test cases (17): TC-FUP-004-01, TC-FUP-004-02, TC-FUP-005-01, TC-FUP-005-02, TC-FUP-006-01, TC-FUP-007-01, TC-FUP-047-03, TC-FUP-048-04, TC-FUP-049-01, TC-FUP-050-01, TC-FUP-050-02, TC-FUP-051-01, TC-FUP-051-02, TC-FUP-052-01, TC-FUP-052-02, TC-FUP-052-03, TC-FUP-054-03
  - Run: `pytest -k "FUP_004 or FUP_005 or FUP_006 or FUP_007 or FUP_047 or FUP_048 or FUP_049 or FUP_050 or FUP_051 or FUP_052 or FUP_054"`
  - Files: src/actiontrack/cli.py (followup parser: exactly one of `<owner>` / `--all`, unknown options including `--send` are usage errors, `--today` validated), src/actiontrack/followup.py (person lookup via `owners.lookup_person`; `ambiguous name '<x>': matches <A>, <B>`, `unknown person: <x>`, no-database error, precedence usage 2, then database 1, then lookup 1)
  - Done when: Ambiguous first names (case-insensitively), unknown names, a surname alone and `Priya K.` fail with exit 1 and the exact stderr lines; both-or-neither of owner/`--all`, `--send` and a bad `--today` exit 2; nothing is written in any of these cases.

- [ ] **T-FUP-02** Item selection and sections
  - Needs: T-FUP-01, T-DON-01
  - Requirements: FUP-008..013, FUP-034, DON-014
  - Test cases (18): TC-FUP-008-01, TC-FUP-008-02, TC-FUP-008-03, TC-FUP-008-04, TC-FUP-008-05, TC-FUP-009-01, TC-FUP-009-02, TC-FUP-009-03, TC-FUP-010-01, TC-FUP-011-01, TC-FUP-012-01, TC-FUP-012-02, TC-FUP-012-03, TC-FUP-013-01, TC-FUP-013-02, TC-FUP-034-01, TC-FUP-034-02, TC-DON-014-01
  - Run: `pytest -k "FUP_008 or FUP_009 or FUP_010 or FUP_011 or FUP_012 or FUP_013 or FUP_034 or DON_014"`
  - Files: src/actiontrack/followup.py (resolved items for the person: overdue if due < today, else open; ambiguous items where the person is a candidate go to Please confirm; never done, orphaned, unassigned, helper-only or other people's items), sql/queries/select_followup_items.sql, interim plain renderer (replaced by T-FUP-03)
  - Done when: Overdue/Open/Please-confirm membership matches the spec for the Acme, Priya Nair, Karan and confirm-only fixtures; done (ticked or via `done`) and orphaned items never appear; another person's same-wording item is excluded; a confirm-only person still qualifies.

- [ ] **T-FUP-03** Exact subject and body rendering
  - Needs: T-FUP-02
  - Requirements: FUP-018..022, FUP-036..043
  - Test cases (21): TC-FUP-018-01, TC-FUP-019-01, TC-FUP-019-02, TC-FUP-020-01, TC-FUP-021-01, TC-FUP-021-02, TC-FUP-022-01, TC-FUP-036-01, TC-FUP-036-02, TC-FUP-037-01, TC-FUP-037-02, TC-FUP-037-03, TC-FUP-038-01, TC-FUP-039-01, TC-FUP-040-01, TC-FUP-040-02, TC-FUP-041-01, TC-FUP-041-02, TC-FUP-042-01, TC-FUP-042-02, TC-FUP-043-01
  - Run: `pytest -k "FUP_018 or FUP_019 or FUP_020 or FUP_021 or FUP_022 or FUP_036 or FUP_037 or FUP_038 or FUP_039 or FUP_040 or FUP_041 or FUP_042 or FUP_043"`
  - Files: src/actiontrack/followup.py (pure rendering: subject `Follow-up: your open action items (<N>)`, `Hi <First>,`, intro line, sections in order with empty sections omitted, item line `- <task> (due YYYY-MM-DD) - from <Meeting title>, <date>` or `(no due date)`, ordering by due date then ID, newest source meeting with filename tie-break, LF endings, final line `Thanks`, CLI template text ASCII only, note text kept as-is D-63)
  - Done when: Priya Nair's body matches the worked example byte for byte; `N` equals the item-line count; a confirm-only body has no Overdue or Open heading and no placeholder text.

- [ ] **T-FUP-04** Prepare mode: pending requests, --json, --all
  - Needs: T-FUP-03, T-ING-07
  - Requirements: FUP-001..003, FUP-014..017, FUP-023, FUP-024, FUP-035, FUP-044, FUP-047 (case 01, 02), FUP-048 (case 01, 02, 03), FUP-055, FUP-056
  - Test cases (24): TC-FUP-001-01, TC-FUP-001-02, TC-FUP-002-01, TC-FUP-003-01, TC-FUP-003-02, TC-FUP-014-01, TC-FUP-014-02, TC-FUP-015-01, TC-FUP-015-02, TC-FUP-016-01, TC-FUP-017-01, TC-FUP-017-02, TC-FUP-023-01, TC-FUP-024-01, TC-FUP-035-01, TC-FUP-044-01, TC-FUP-047-01, TC-FUP-047-02, TC-FUP-048-01, TC-FUP-048-02, TC-FUP-048-03, TC-FUP-055-01, TC-FUP-055-02, TC-FUP-056-01
  - Run: `pytest -k "FUP_001 or FUP_002 or FUP_003 or FUP_014 or FUP_015 or FUP_016 or FUP_017 or FUP_023 or FUP_024 or FUP_035 or FUP_044 or FUP_047 or FUP_048 or FUP_055 or FUP_056"`
  - Files: src/actiontrack/followup.py (one pending `draft_requests` row plus `draft_request_items` per qualifying owner; `--all` in ascending full-name order, including confirm-only people; empty To with the stderr warning when there is no email; nothing to follow up prints the D-65 message and creates nothing; second prepare creates a new request and notes the old pending one, D-77), src/actiontrack/gateway.py (`prepare` payload), src/actiontrack/cli.py (`--json` array with request_id, to, subject, body, owner; `[]` when empty, D-76), sql/queries/insert_draft_request.sql
  - Done when: Prepare writes pending requests only (no `drafts` rows); `--json` output matches the payload shape; `--all` makes exactly one request per qualifying person and none for unassigned items; full name, first name and `First L.` all select the right person.

- [ ] **T-FUP-05** followup --record
  - Needs: T-FUP-04
  - Requirements: FUP-025..027, FUP-029, FUP-057, FUP-059 (case 01, 05, 06), DM-031, DM-032, DM-044 (case 02), DM-045
  - Test cases (16): TC-FUP-025-01, TC-FUP-026-01, TC-FUP-027-01, TC-FUP-027-02, TC-FUP-027-03, TC-FUP-029-01, TC-FUP-057-01, TC-FUP-059-01, TC-FUP-059-05, TC-FUP-059-06, TC-DM-031-01, TC-DM-031-02, TC-DM-032-01, TC-DM-032-02, TC-DM-044-02, TC-DM-045-01
  - Run: `pytest -k "FUP_025 or FUP_026 or FUP_027 or FUP_029 or FUP_057 or FUP_059 or DM_031 or DM_032 or DM_044 or DM_045"`
  - Files: src/actiontrack/followup.py and gateway.py (`record(request_id, gmail_draft_id)`: in one transaction write `drafts` + `draft_items` copying person, To and sections, mark the request created), src/actiontrack/cli.py (`Draft created for <Full Name> (draft id <id>)` on stdout; earlier recorded drafts noted on stderr as `notice: earlier draft for <Full Name> exists (draft id <id>, created YYYY-MM-DDTHH:MM:SS); ...`, D-78; unknown, 0 and already-created request IDs refused), sql/queries/record_draft.sql
  - Done when: Recording writes exactly one `drafts` row and the right `draft_items`; recording twice or for an unknown ID is refused and changes nothing; a re-run adds a new draft and never updates the earlier one.

- [ ] **T-FUP-06** followup --failed and failure reporting
  - Needs: T-FUP-05
  - Requirements: FUP-028, FUP-045, FUP-046, FUP-054 (case 02), FUP-058, FUP-059 (case 02, 03, 04), DM-044 (case 01, 03)
  - Test cases (12): TC-FUP-028-01, TC-FUP-045-01, TC-FUP-046-01, TC-FUP-046-02, TC-FUP-046-03, TC-FUP-054-02, TC-FUP-058-01, TC-FUP-059-02, TC-FUP-059-03, TC-FUP-059-04, TC-DM-044-01, TC-DM-044-03
  - Run: `pytest -k "FUP_028 or FUP_045 or FUP_046 or FUP_054 or FUP_058 or FUP_059 or DM_044"`
  - Files: src/actiontrack/followup.py (`mark_failed(request_id, reason)`: status failed, nothing recorded, no retry, D-62/D-66), src/actiontrack/cli.py (`failed to create drafts for: <A>, <B>` summary; single-owner failure error; exit 1 when any failed; remaining owners still processed), sql/queries/mark_request_failed.sql
  - Done when: A failed request is final (cannot be recorded) and a created request cannot be failed; `--all` continues after a failure, attempts each owner exactly once and lists every failed owner on stderr.

- [ ] **T-FUP-07** Mode exclusivity, output streams and exact wording
  - Needs: T-FUP-06
  - Requirements: FUP-053, FUP-054 (case 01), FUP-060
  - Test cases (8): TC-FUP-053-01, TC-FUP-054-01, TC-FUP-060-01, TC-FUP-060-02, TC-FUP-060-03, TC-FUP-060-04, TC-FUP-060-05, TC-FUP-060-06
  - Run: `pytest -k "FUP_053 or FUP_054 or FUP_060"`
  - Files: src/actiontrack/cli.py (`--record` and `--failed` take exactly two values and cannot be combined with each other, `<owner>` or `--all`; stdout carries results, stderr warnings/notices/errors, exact D-65 text)
  - Done when: Every mode-combination error exits 2 with nothing written; draft-created lines are only on stdout and warnings/notices only on stderr; the D-65 line is exact and the body keeps non-ASCII note text.

- [ ] **T-FUP-08** Never-send gateway
  - Needs: T-FUP-06
  - Requirements: FUP-030..033
  - Test cases (6): TC-FUP-030-01, TC-FUP-031-01, TC-FUP-031-02, TC-FUP-032-01, TC-FUP-032-02, TC-FUP-033-01
  - Run: `pytest -k "FUP_030 or FUP_031 or FUP_032 or FUP_033"`
  - Files: src/actiontrack/gateway.py (protocol exposes only `prepare` and `record`; no send, reply, forward, update or trash anywhere), src/actiontrack/cli.py (no send-like flag, option or environment variable; `--help` lists none)
  - Done when: After success and failure runs the fake only ever saw `create_draft`; the gateway interface has no other operation; `src/` and `sql/` contain no Gmail send/reply/forward/update/trash reference; `--send` is an unknown option.

- [ ] **T-FUP-09** The /followup skill
  - Needs: T-FUP-08
  - Requirements: FUP-061
  - Test cases (2): TC-FUP-061-01, TC-FUP-061-02
  - Run: `pytest -k "FUP_061"`
  - Files: .claude/skills/followup/SKILL.md (run `actiontrack followup <owner>|--all --json`, call Gmail MCP `create_draft` once per payload, then `followup --record <request_id> <gmail_draft_id>` or `--failed <request_id> "<reason>"`; never send; one attempt per payload)
  - Done when: The static checks pass: SKILL.md names `create_draft`, `--json`, `--record` and `--failed`, states one attempt per payload, and mentions no other Gmail operation as something to call. The skill has not been run against a real mailbox.

---

## Edge cases (EDG)

Implements `specs/edge-cases.md`: end-to-end scenarios over the sample notes. They should already pass if the module tasks are right; each task fixes whatever cross-module gap a scenario exposes. Tests live in `tests/edge-cases/`.

- [ ] **T-EDG-01** Edge cases through ingest, list and done
  - Needs: T-DON-03
  - Requirements: EDG-001, EDG-002, EDG-004, EDG-005, EDG-006, EDG-008, EDG-009
  - Test cases (7): TC-EDG-001-01, TC-EDG-002-01, TC-EDG-004-01, TC-EDG-005-01, TC-EDG-006-01, TC-EDG-008-01, TC-EDG-009-01
  - Run: `pytest -k "EDG_001 or EDG_002 or EDG_004 or EDG_005 or EDG_006 or EDG_008 or EDG_009"`
  - Files: fixes only where a scenario fails (src/actiontrack/*, sql/*); new fixture notes go in tests/fixtures/extra/
  - Done when: Duplicates merge, earliest due date wins, undated items list as open with `-`, the filename date fallback works, ambiguous first names stay ambiguous, malformed files are skipped and reported, and ignored regions never become items.

- [ ] **T-EDG-02** Edge cases that involve followup and done
  - Needs: T-FUP-09, T-EDG-01
  - Requirements: EDG-003, EDG-007, EDG-010
  - Test cases (3): TC-EDG-003-01, TC-EDG-007-01, TC-EDG-010-01
  - Run: `pytest -k "EDG_003 or EDG_007 or EDG_010"`
  - Files: fixes only where a scenario fails
  - Done when: No-owner items are listed but never drafted; `followup Priya` fails listing both candidates and editing the note to `Priya N.` then re-ingesting resolves it; a CLI-done item stays done after its note is changed, emptied or removed.

---

## Non-functional (NFR)

Implements `specs/nfr.md`: cross-cutting checks over the finished modules. Tests live in `tests/nfr/`.

- [ ] **T-NFR-01** Determinism, stable IDs and idempotency
  - Needs: T-EDG-02
  - Requirements: NFR-001..003
  - Test cases (3): TC-NFR-001-01, TC-NFR-002-01, TC-NFR-003-01
  - Run: `pytest -k "NFR_001 or NFR_002 or NFR_003"`
  - Files: fixes only where a check fails (ordering in SQL, stable sorts, no clock reads outside clock.py)
  - Done when: Identical input and `--today` give byte-identical output; IDs do not depend on file read order; re-ingesting an unchanged folder changes no row in any table.

- [ ] **T-NFR-02** Never crash on input, encoding and Windows paths
  - Needs: T-NFR-01
  - Requirements: NFR-004..006
  - Test cases (4): TC-NFR-004-01, TC-NFR-005-01, TC-NFR-005-02, TC-NFR-006-01
  - Run: `pytest -k "NFR_004 or NFR_005 or NFR_006"`
  - Files: src/actiontrack/discovery.py, note_parser.py, cli.py (pathlib everywhere; `\` or `/` accepted in folder and `--db`; paths with spaces)
  - Done when: Malformed, huge-line, odd-Unicode and unclosed-construct notes cause no traceback; CRLF and BOM are handled; stored note paths use `/` on Windows.

- [ ] **T-NFR-03** Local-only, SQL in files, exit codes and streams
  - Needs: T-NFR-02
  - Requirements: NFR-008..010
  - Test cases (5): TC-NFR-008-01, TC-NFR-009-01, TC-NFR-010-01, TC-NFR-010-02, TC-NFR-010-03
  - Run: `pytest -k "NFR_008 or NFR_009 or NFR_010"`
  - Files: src/actiontrack/* and sql/* (move any inline SQL into sql/queries/; parameterised queries only)
  - Done when: ingest, list, done and followup work with sockets blocked and the CLI itself never calls the Gmail gateway (NFR-008, D-80); no SQL is built by string formatting; exit 0/1/2 and stdout/stderr usage match NFR-010 across all four commands.

- [ ] **T-NFR-04** Never-send, whole codebase and Claude settings
  - Needs: T-FUP-09, T-NFR-03
  - Requirements: NFR-007, NFR-011
  - Test cases (4): TC-NFR-007-01, TC-NFR-007-02, TC-NFR-011-01, TC-NFR-011-02
  - Run: `pytest -k "NFR_007 or NFR_011"`
  - Files: .claude/settings.json (deny rules for the Gmail MCP tools send_message, reply, forward, update_draft, trash_message and trash_thread; no allow entry matching them), tests/nfr static scan
  - Done when: The static scan finds no Gmail send, reply, forward or update reference in any source, test or skill file; `.claude/settings.json` denies all six tools and allows none of them; the gateway interface exposes only `create_draft`.

- [ ] **T-NFR-05** Final regression run and traceability sign-off
  - Needs: T-NFR-04
  - Requirements: -
  - Test cases (2): TC-DM-037-01, TC-DM-037-02
  - Files: test cases/*/Test.md and test cases/README.md (Actual outcome and Status from the real run only), tests/tools/check_traceability.py
  - Done when: The whole suite passes (`pytest`); the traceability script reports every non-retired requirement with a TC and a test function; every TC row has Actual outcome and Status filled from this run (never `Pass` without running).

---

## Coverage

| Module | Requirements | Retired | Tasked requirements | Test cases | Tasked test cases |
|---|---|---|---|---|---|
| DM | 45 | 0 | 45 | 96 | 96 |
| ING | 92 | 4 | 88 | 95 | 95 |
| LST | 48 | 0 | 48 | 54 | 54 |
| DON | 27 | 0 | 27 | 30 | 30 |
| FUP | 61 | 0 | 61 | 115 | 115 |
| EDG | 10 | 0 | 10 | 10 | 10 |
| NFR | 11 | 0 | 11 | 16 | 16 |
| **Total** | 294 | 4 | 290 | 416 | 416 |

Checked by script on generation: every non-retired requirement ID in `specs/` appears in at least one task, and every test case ID in the seven `Test.md` files is listed under exactly one task. Retired IDs (ING-081, ING-083, ING-089, ING-091) have no task and no test case of their own.

## Resolved questions

The seven open questions from the first draft were answered with the recommended options (user choice, relayed 2026-12-02) and logged in specs/README.md as D-79 to D-85.

| # | Question | Decision | Answer |
|---|---|---|---|
| 1 | Who writes the Stage 3 pytest files and conftest.py? | D-81 | Stage 3 writes them red before any code task; conftest.py and FakeGateway (T-SET-06, T-SET-07) are part of that work. New task T-SET-00 writes the pytest files, after Python is installed and before T-ING-01. |
| 2 | DM-001 says exactly eight entities, but A-2 adds two tables | D-79 | DM-001 now says ten entities (the eight plus draft_requests and draft_request_items), matching TC-DM-001-01. |
| 3 | NFR-008 allows a Gmail network gateway | D-80 | NFR-008 now says the CLI opens no network connection of any kind; Claude creates drafts through the /followup skill (P-01). T-NFR-03 and TC-NFR-008-01 follow. |
| 4 | tests/data-model/ is not an importable package name | D-82 | Keep the name; pytest runs with --import-mode=importlib (T-SET-02, plan.md section 8). |
| 5 | ING-077 totals are provisional | D-83 | Unchanged: T-ING-09 shows the first real numbers to the user before they go into specs/ingest.md (D-75). |
| 6 | Python install route | D-84 | winget install Python.Python.3.12, only after the user gives the go-ahead; leave the Microsoft Store alias alone. |
| 7 | Test-case placement is unverified | D-85 | Unchanged: cases move at execution time (rule 7) when they need a later task. |

