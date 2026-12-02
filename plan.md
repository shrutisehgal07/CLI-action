# actiontrack: implementation plan (stage 2)

Status: **approved 2026-12-01**. Spec amendments A-1 to A-3 are applied: FUP-055..061, DM-044..045 and NFR-011. A-4 is scheduled for the tests stage. Derived from `specs/` (DM-001..043, ING-001..092, LST-001..048, DON-001..027, FUP-001..054, EDG-001..010, NFR-001..010) and the decision log D-01..D-69 in `specs/README.md`. The specs say *what* the tool does; this plan says *how* it is built. Section 9 lists the spec amendments this plan needs. Those must be approved and written into `specs/` before tests start.

## 1. Key decisions

| # | Decision | Why |
|---|---|---|
| P-01 | **Gmail: the CLI prepares drafts and Claude creates them** (user decision, 2026-12-01). `followup` writes draft payloads to a pending outbox. A project skill has Claude call the Gmail MCP `create_draft` for each payload, then records the returned draft id through the CLI. | The Gmail MCP connector is available to Claude, not to a standalone Python process. No extra credentials are needed, and `create_draft` is the only mail operation anywhere in the system. |
| P-02 | Python **3.11+**, standard library only at runtime. `pytest` is the only dev dependency. | CLAUDE.md "standard library first". Everything needed (`argparse`, `sqlite3`, `csv`, `hashlib`, `pathlib`, `datetime`, `json`, `re`) is in the stdlib. |
| P-03 | No YAML library. A small parser for the front-matter subset seen in the samples (`key: value`, `key: [a, b]`, block lists `- a`, D-53). | Two sample notes use front matter, and only this subset is needed. It avoids a dependency, and the subset is fully covered by tests. |
| P-04 | SQLite with `PRAGMA foreign_keys=ON`. The schema is in `sql/schema.sql` and each query is a named file in `sql/queries/`, loaded by name. All queries are parameterised. The schema version is tracked in `PRAGMA user_version`. | CLAUDE.md rule; NFR on SQL. |
| P-05 | One ingest run = **one transaction**. Validation (folder, `--people` file) happens before the transaction opens, and an abort leaves the DB untouched. | D-41, D-51, D-20 (a bad read never wipes data). |
| P-06 | "Today" comes only from `clock.today(args)`: the `--today` value or `date.today()`, read once in `cli.py` and passed down. No other module reads the clock. Audit timestamps (`last_ingested_at`, `created_at`) go through `clock.now()`, which tests stub. | D-24, D-31, NFR determinism. |
| P-07 | Packaging: `pyproject.toml` with a console script `actiontrack = actiontrack.cli:main`, and `python -m actiontrack` also works. Installed as `pip install -e .[dev]` in a `.venv`. | Windows-friendly. No POSIX shell assumptions (NFR). |

## 2. Architecture

```
cli.py ── argparse, global --db/--today, exit codes (0/1/2), stdout vs stderr, error precedence (D-67)
  │
  ├─ ingest.py ─ discovery.py   recursive *.md scan, bytes -> text (UTF-8, BOM strip), malformed classification
  │             note_parser.py  header / front matter, meeting date + filename fallback, attendees,
  │                             line scanner (fences ``` ~~~, HTML comments, blockquotes),
  │                             item extraction (checkbox, ACTION:, Owner|Action|Due tables)
  │             owners.py       owner text forms (&, (with X), @name, First L(.), groups) + resolution
  │             dates.py        due-marker detection + phrase resolution (D-04, D-21, D-46..D-48)
  │             normalize.py    task_key (D-38)
  │             merge.py        duplicate key, item create/merge, done/due/display/orphan recompute
  │             people.py       --people CSV
  │             report.py       ingest summary, skips, warnings
  ├─ listing.py   status computation, filters, sorting, table rendering
  ├─ done.py
  ├─ followup.py  item selection, sections, exact body text (D-61, D-63..D-65)
  │   └─ gateway.py  DraftGateway protocol: OutboxGateway (prepare/record), FakeGateway (tests)
  └─ db.py        connection, schema init, named-query loader, transactions
```

Pure modules (`note_parser`, `owners`, `dates`, `normalize`, `followup` rendering) take values and return values, with no I/O. `ingest`, `listing`, `done` and `followup` do the orchestration and DB access. This keeps most tests fast unit tests on the pure modules.

## 3. Data model (SQLite)

Tables follow `specs/data-model.md` exactly: `people`, `notes`, `note_attendees`, `items`, `item_candidates`, `occurrences`, `drafts`, `draft_items`. There is one addition (spec amendment A-2): **`draft_requests`**, holding `id, person_id, to_address, subject, body, payload_json, status (pending|created|failed), created_at, gmail_draft_id`, plus `draft_request_items` holding `request_id, item_id, section`. A `drafts` row and its `draft_items` rows are written only when the Gmail draft id is recorded, so DM-031 ("drafts rows hold the Gmail id, never updated") still holds.

Indexes: `items(owner_key, task_key)` unique (the duplicate key, D-32/D-33 encoded as `owner_key` = `p:<person_id>` / `a:<sorted candidate ids>` / `u`), `occurrences(note_id)`, `notes(path)` unique, `people(lower(full_name))` unique.

`overdue` is never stored. It is computed in SQL with the injected today as a parameter (`status='open' AND due_date < :today`).

## 4. Ingest algorithm

1. Validate the folder (missing: exit 2) and the `--people` file (missing, unreadable or bad header: exit 2). No DB writes yet.
2. Discover `.md` files recursively, case-insensitive (D-22). Read bytes and classify: empty, not valid UTF-8, or no usable date are malformed (skipped and reported). No `.md` files at all: exit 1 (D-51).
3. Parse the headers of every readable note and upsert `people` from attendees and the people file. If the set of people changed, mark **all** notes for re-parse (D-42). Otherwise only new or changed notes, by content hash (D-14).
4. For each note to sync, in order of meeting date then path: extract items, then occurrences (owner resolution: attendees, then all people, D-10), then due date (resolved against the meeting date). Replace that note's occurrences (DM-030).
5. Recompute every touched item: merge by duplicate key, assign new IDs in D-37 order, done if any occurrence is ticked (first closure wins, D-36), due = earliest remaining (D-35), display text from the newest note (D-34), orphaned when no occurrences remain.
6. Commit, then print the report: summary to stdout, skips and warnings to stderr (D-12, D-26). Exit 0, or 1 when nothing was ingested.

Notes that are now malformed, and notes missing from the folder, are not touched (D-20).

## 5. Followup flow (two-phase, P-01)

```
Claude (skill /followup)                       actiontrack CLI
───────────────────────                        ────────────────
run: actiontrack followup <owner>|--all  ──►  select items, render body (exact D-61 text),
                                               insert draft_requests (pending), print JSON payloads
for each payload:
  mcp Gmail create_draft(to, subject, body)
  ├─ ok  ─► actiontrack followup --record <request_id> <gmail_draft_id>
  │                                        ──►  write drafts + draft_items, mark request created,
  │                                               print "Draft created for X (draft id ...)",
  │                                               earlier-draft notice on stderr (D-17, D-65)
  └─ err ─► actiontrack followup --failed <request_id> "<reason>"
                                           ──►  mark failed, nothing recorded (D-62)
```

- The skill lives at `.claude/skills/followup/SKILL.md`. It calls only Gmail `create_draft`, attempts each payload exactly once (D-66), and never sends.
- **Defence in depth for never-send:**
  - A project `.claude/settings.json` deny rule covers the Gmail MCP tools `send_message`, `reply`, `forward`, `update_draft` and `trash_*`.
  - `gateway.py` exposes only `prepare` and `record`.
  - A static test scans the whole repo (code and skill) for send/reply/forward/update operations (FUP-030..033, NFR never-send).
- Tests drive `followup` through `FakeGateway`, which plays Claude's part (create, or fail on demand). No test touches Gmail.

## 6. Requirement traceability

| Module / file | Covers |
|---|---|
| `cli.py` | Exit codes, streams and precedence across all commands (D-25, D-26, D-67); `--db` / no-DB error (D-29, D-30; LST-045..047, DON-023..025, FUP-050); usage errors (LST-043, DON-020/021/026, FUP-006/007/051/052) |
| `discovery.py` | ING file discovery, encoding, malformed rules; EDG malformed scenarios; NFR encoding/no-crash |
| `note_parser.py` | ING headers, dates, attendees, item forms and exclusions, syntax variants (D-44, D-53) |
| `dates.py` | ING due-marker and resolution requirements, including the worked phrase table (D-46..D-48) |
| `owners.py` | ING owner forms and resolution (D-05, D-10, D-27, D-43, D-68); EDG same-first-name |
| `normalize.py`, `merge.py` | DM-012..DM-043 (keys, merge, IDs, display, orphaning, recompute); EDG duplicates |
| `ingest.py`, `people.py`, `report.py` | ING re-sync, hash skip, people file, report, idempotency; DM-030; NFR idempotency |
| `listing.py` | LST-001..LST-048 |
| `done.py` | DON-001..DON-027 |
| `followup.py`, `gateway.py`, skill | FUP-001..FUP-054, never-send NFRs |
| whole suite | EDG-001..010 end-to-end, NFR-001..010 |

The tests stage will add a full ID-to-test mapping (each `tests/<module>/Test.md` row names its requirement ID). A check script will flag any requirement ID that has no test case.

## 7. Repository layout

```
CLI action/
  requirements.md  CLAUDE.md  plan.md  tasks.md (stage 4)
  pyproject.toml   .gitignore (.venv, *.db, outbox/, __pycache__)
  specs/           (stage 1, done)
  sql/schema.sql   sql/queries/*.sql
  src/actiontrack/ __init__.py __main__.py cli.py clock.py db.py discovery.py note_parser.py
                   dates.py owners.py normalize.py merge.py people.py ingest.py report.py
                   listing.py done.py followup.py gateway.py
  tests/           conftest.py (tmp DB, --today, FakeGateway, CLI runner capturing stdout/stderr/exit)
                   fixtures/notes/ (copy of the 36 samples, read-only)  fixtures/extra/ (new fixture notes from specs)
                   ingest/ list/ done/ followup/ data-model/ edge-cases/ nfr/   each: Test.md + test_*.py
                   tools/check_traceability.py
  .claude/skills/followup/SKILL.md   .claude/settings.json (deny rules)
```

## 8. Testing approach

- Each test is named after its requirement ID (`test_ING_046_...`), with a matching `TC-<ID>-<nn>` row in its module's `Test.md` (8 columns per CLAUDE.md). Status starts at `Not run`.
- CLI tests call `main(argv)` in-process with `tmp_path` databases and always pass `--today`. Fixture sets named in the specs (QP, BM, AR, OX, TB, LT, CONFIRM-ONLY, SAME-DATE, ...) are built by `conftest.py` helpers.
- Test folder `tests/data-model/` keeps its hyphenated name (CLAUDE.md); pytest runs with `--import-mode=importlib` so it needs no package `__init__` (decision D-82).
- ING-077 whole-folder totals: the first green run against `fixtures/notes/` fixes the provisional numbers, and `specs/ingest.md` is then updated with them in the same commit.
- Red first: stage 3 ends with all tests failing for the right reason, because the modules are stubs that raise `NotImplementedError`.

## 9. Spec amendments needed before tests (for approval)

| # | Change | Reason |
|---|---|---|
| A-1 | `followup.md`: add `--json` output of prepared payloads, plus `followup --record <request_id> <gmail_draft_id>` and `followup --failed <request_id> <reason>` modes. FUP-006/007 ("exactly one of `<owner>`/`--all`") apply to the prepare mode only. "Draft created" (FUP-029) is printed by `--record`. | P-01 two-phase Gmail flow |
| A-2 | `data-model.md`: add `draft_requests` and `draft_request_items` (section 3). | Pending payloads between the two phases |
| A-3 | `nfr.md`: add a requirement that the project's Claude settings deny the Gmail send/reply/forward/update/trash tools, and that the `/followup` skill uses only `create_draft`. | Never-send, defence in depth |
| A-4 | `ingest.md`: ING-080..092 were added quickly and may overlap ING-001..079. De-duplicate them during the tests stage (retire, never renumber). | Housekeeping |

## 10. Build order (preview for `tasks.md`)

1. `git init` (local only), scaffold, `pyproject.toml`, `.gitignore`, `.venv`, pytest runs.
2. `db.py` + `sql/schema.sql` + named-query loader.
3. `discovery.py` (malformed rules).
4. `note_parser.py` (headers, dates, item forms, exclusions).
5. `dates.py`.
6. `owners.py`.
7. `normalize.py` + `merge.py`.
8. `ingest.py` + `people.py` + `report.py` (re-sync, hash skip, re-parse on people change).
9. `listing.py`.
10. `done.py`.
11. `followup.py` rendering.
12. `gateway.py` + record/failed modes + skill + settings deny rules.
13. End-to-end EDG and NFR suites; fix ING-077 totals.

Each task is a single commit, made only when its tests are green (CLAUDE.md). Nothing is pushed.

## 11. Risks

| Risk | Mitigation |
|---|---|
| Due-phrase parsing is the most intricate part | `dates.py` is pure and table-driven from the worked phrase table in `ingest.md`, with one test per row |
| ING-077 hand counts may be wrong | Marked provisional, and fixed from the first real run (section 8) |
| Two-phase followup depends on Claude running the skill | The CLI side is fully testable with `FakeGateway`. The skill is short and only calls `create_draft`, and settings deny every other Gmail mail tool |
| Re-parsing all notes when people change can be slow | Fine at this scale (36 notes). Measure only if it becomes noticeable |
