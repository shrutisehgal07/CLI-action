# Non-functional requirements (NFR)

Whole-codebase guarantees. Fixtures are the sample notes (`C:\Users\shruti.sehgal_codita\Downloads\notes (1)\notes\`, copied to `tests/fixtures/notes/`); "today" is `--today 2026-10-15` unless stated.

**NFR-001** Determinism. With the same notes, people file and `--today`, every command shall produce byte-identical stdout, and no logic shall read the system clock except to default `--today`.
Relies on: D-24, D-31, D-37, LST-007.
- AC-NFR-001.1: Given the sample folder ingested into two fresh databases, When `list --today 2026-10-15` runs against each, Then both outputs are identical, including item IDs.

**NFR-002** Stable IDs. Item IDs shall not depend on file read order, shall be unchanged by re-ingest, and shall never be reused.
Relies on: DM-022, DM-023, ING-039, D-08.
- AC-NFR-002.1: Given the sample folder ingested, When it is ingested into a second fresh database with files read in reverse order, Then every item has the same ID and `list` output is identical.

**NFR-003** Ingest idempotency. Re-ingesting an unchanged folder shall change no row in any table and report the files as unchanged.
Relies on: D-14, DM-030, ING-010.
- AC-NFR-003.1: Given the sample folder ingested, When it is ingested again, Then a dump of all tables is identical to the dump before, and exit status is 0.

**NFR-004** Never crash on input. No note content (empty, binary, very long lines, odd Unicode, unclosed fence or comment) shall cause an unhandled exception or traceback; bad notes are skipped and reported.
Relies on: ING-007, ING-008, ING-009, ING-010, D-01, D-12.
- AC-NFR-004.1: Given a folder holding scratch.md (binary), an empty `.md` and a note with an unclosed `<!--`, When `ingest` runs, Then no traceback appears on stdout or stderr and the exit status is 0 or 1 as D-12 defines, never an uncaught-error status.

**NFR-005** Encoding. Notes shall be read as UTF-8, tolerating a BOM (D-52) and CRLF; non-ASCII text such as the em dash shall be stored and shown unchanged, and stdout shall not fail on it under a Windows code page.
Relies on: ING-005, ING-006, D-52, D-63.
- AC-NFR-005.1: Given 2026-10-02-finance-sync.md (CRLF) and 2026-09-08-quote-portal-weekly.md (em dash in a task line), When ingested and listed, Then no `\r` appears in stored text, the em dash is intact in the Task column, and exit status is 0.

**NFR-006** Windows paths. The tool shall use `pathlib`, accept `\` or `/` in folder and `--db` arguments, and store note paths relative to the ingested folder with `/` separators.
Relies on: ING-004, D-22, D-39, D-29.
- AC-NFR-006.1: Given the sample folder passed as a Windows path containing spaces, When ingested, Then every `notes.path` value contains no `\`, and the same database content results when the folder is given with `/`.

**NFR-007** Never send, whole codebase. Only Gmail `create_draft` shall be callable anywhere. No source file shall reference Gmail send, reply, forward or update-draft operations; no flag, config or env var enables sending; tests use a fake Gmail gateway only and never a real mailbox.
Relies on: FUP-030, FUP-031, FUP-032, FUP-033, D-23.
- AC-NFR-007.1: Given the repository, When a test scans `src/` and `tests/` for `send_message`, `reply`, `forward` and `update_draft`, Then none are found outside the one test that asserts their absence, and the gateway interface exposes only `create_draft`.

**NFR-008** (changed per D-80) Local-only data. The CLI shall open no network connection of any kind: `ingest`, `list`, `done` and `followup` all work with the network disabled. Gmail drafts are created by Claude through the `/followup` skill (plan.md P-01), never by the CLI.
Relies on: FUP-030, D-23, D-29.
- AC-NFR-008.1: Given sockets are blocked in the test process, When `ingest`, `list` and `done` run, Then all four succeed (`followup` only prepares pending draft requests) and the CLI makes no socket connection.

**NFR-009** SQL in files, parameterised. All SQL shall live in `sql/` (`schema.sql` and named query files); code shall load it from there and pass every value as a bound parameter, never by string formatting.
Relies on: DM-001, CLAUDE.md (Stack).
- AC-NFR-009.1: Given `src/`, When a test searches string literals for SQL keywords (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `CREATE`) and `execute` calls for f-strings, `%` or `.format`, Then none are found.

**NFR-010** Exit codes and streams. Exit 0 is success (including empty or no-op results), 1 a runtime error, 2 a usage error; results go to stdout, errors, warnings and notices to stderr; checks run in the order usage, then missing database, then name or ID lookup.
Relies on: D-25, D-26, D-67, D-30, LST-043, DON-009, DON-025, FUP-006.
- AC-NFR-010.1: Given no database file exists, When `done abc` runs, Then exit status is 2 (usage first); When `done 1` runs, Then exit status is 1 with a message on stderr and empty stdout; When `list --status bogus` runs, Then exit status is 2.

**NFR-011** (amendment A-3, approved 2026-12-01, D-70) Never-send, defence in depth: the project's `.claude/settings.json` shall deny the Gmail MCP tools that send or change mail (`send_message`, `reply`, `forward`, `update_draft`, `trash_message`, `trash_thread`). The only Gmail tool the `/followup` skill uses is `create_draft` (FUP-061).
Relies on: FUP-030..033, FUP-061, D-23, D-70.
- AC-NFR-011.1: Given the repository, When a test parses `.claude/settings.json`, Then its `permissions.deny` list contains an entry for each of those six Gmail tools, and no `allow` entry matches any of them.
