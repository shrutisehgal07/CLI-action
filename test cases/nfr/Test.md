# NFR test cases

Scope: NFR-001..NFR-011 (`specs/nfr.md`). Depth: Regression with a Smoke subset. All cases are **Not run**.
Assumptions: `$F` = copy of `tests/fixtures/notes/`; `$DB`, `$DB1`, `$DB2` are fresh temp databases; "today" is `--today 2026-10-15`; Gmail is the fake gateway. Static-scan cases run from the repository root.

## Traceability

| Requirement | Test cases | Note |
|---|---|---|
| NFR-001 | TC-NFR-001-01 | |
| NFR-002 | TC-NFR-002-01 | |
| NFR-003 | TC-NFR-003-01 | |
| NFR-004 | TC-NFR-004-01 | |
| NFR-005 | TC-NFR-005-01, -02 | -02 adds BOM (D-52) |
| NFR-006 | TC-NFR-006-01 | |
| NFR-007 | TC-NFR-007-01, -02 | |
| NFR-008 | TC-NFR-008-01 | |
| NFR-009 | TC-NFR-009-01 | |
| NFR-010 | TC-NFR-010-01, -02, -03 | |
| NFR-011 | TC-NFR-011-01, -02 | |

## Test cases

| Test case Id | Test summary | Precondition | Test steps | Test data | Expected outcome | Actual outcome | Status |
|---|---|---|---|---|---|---|---|
| TC-NFR-001-01 | Verify that identical input gives byte-identical list output across two fresh databases [Smoke · P1 · EP] (test_NFR_001_deterministic_list_output) | Two fresh databases `$DB1`, `$DB2` | 1. `actiontrack --db $DB1 ingest $F`<br>2. `actiontrack --db $DB2 ingest $F`<br>3. `actiontrack --db $DB1 --today 2026-10-15 list` and same with `$DB2`<br>4. Compare stdout bytes | All 36 sample files | Both stdouts byte-identical, including item IDs; exit 0 | - | Not run |
| TC-NFR-002-01 | Verify that item IDs do not depend on file read order [Regression · P1 · EP] (test_NFR_002_ids_independent_of_read_order) | `$DB1` ingested in normal order; `$DB2` fresh, file iteration reversed (patched directory scan) | 1. `actiontrack --db $DB1 ingest $F`<br>2. Ingest `$F` into `$DB2` with files read in reverse order<br>3. `list --today 2026-10-15` on both | All 36 sample files | Every item has the same ID in both; list outputs identical | - | Not run |
| TC-NFR-003-01 | Verify that re-ingesting an unchanged folder changes no row in any table [Regression · P1 · ST] (test_NFR_003_reingest_idempotent) | `$DB` ingested once; full dump of all tables saved | 1. `actiontrack --db $DB ingest $F`<br>2. Dump all tables again; compare<br>3. Check stdout/exit | All 36 sample files | Dumps identical; exit 0; files reported as unchanged | - | Not run |
| TC-NFR-004-01 | Verify that malformed notes cause no traceback and exit 0 or 1 only [Regression · P1 · EG] (test_NFR_004_no_traceback_on_bad_notes) | Temp folder with the three files below; no database | 1. `actiontrack --db $DB ingest <folder>`<br>2. Scan stdout and stderr for `Traceback` | `scratch.md` (binary), empty `empty.md`, `unclosed.md` = `# Meeting: X\nDate: 2026-10-01\n<!-- - [ ] A to b` | No `Traceback` text; exit 0 or 1 per D-12 (never an uncaught-error status); bad files reported on stderr | - | Not run |
| TC-NFR-005-01 | Verify that CRLF text is stored without `\r` and the em dash is intact [Regression · P1 · EP] (test_NFR_005_crlf_and_emdash) | Fresh `$DB`; Windows code page (e.g. `PYTHONIOENCODING=cp1252` or `chcp 1252`) | 1. `actiontrack --db $DB ingest $F`<br>2. `actiontrack --db $DB --today 2026-10-15 list`<br>3. Search stored text for `\r` | `2026-10-02-finance-sync.md` (CRLF), `2026-09-08-quote-portal-weekly.md` (em dash in task line) | No `\r` in stored text; em dash unchanged in the Task column; stdout does not raise an encoding error; exit 0 | - | Not run |
| TC-NFR-005-02 | Verify that a UTF-8 BOM at the start of a note is tolerated [Regression · P2 · EP] (test_NFR_005_bom_tolerated) | Temp folder with one file; fresh `$DB` | 1. `actiontrack --db $DB ingest <folder>`<br>2. `actiontrack --db $DB --today 2026-10-15 list` | `bom.md` = BOM + `# Meeting: Sync\nDate: 2026-10-01\nAttendees: Sam Okafor\n## Action items\n- [ ] Sam to ship it by 2026-10-05` | Note ingested (not skipped); one item `ship it` owned by Sam Okafor, Due `2026-10-05`; no BOM char in stored text | - | Not run |
| TC-NFR-006-01 | Verify that Windows paths with spaces work and stored note paths use `/` [Regression · P1 · EP] (test_NFR_006_windows_paths) | Copy of sample folder at a path containing spaces (e.g. `<tmp>\my notes\notes`); `$DB1` and `$DB2` fresh | 1. `actiontrack --db <tmp>\a.db ingest "<tmp>\my notes\notes"`<br>2. `actiontrack --db <tmp>/b.db ingest "<tmp>/my notes/notes"`<br>3. Query `notes.path` in both<br>4. Compare table dumps | Sample folder incl. subfolder file if present | No `notes.path` contains `\`; paths relative to the folder; both dumps equal (except db path) | - | Not run |
| TC-NFR-007-01 | Verify that no source or test file references Gmail send, reply, forward or update-draft [Regression · P1 · EP] (test_NFR_007_no_send_symbols) | Repository checked out | 1. Scan `src/` and `tests/` for `send_message`, `reply`, `forward`, `update_draft` | Repository files | No matches outside the single test asserting absence | - | Not run |
| TC-NFR-007-02 | Verify that the Gmail gateway interface exposes only `create_draft` and no send switch exists [Regression · P1 · EP] (test_NFR_007_gateway_only_create_draft) | Repository checked out | 1. Inspect the gateway class/protocol public methods<br>2. Run `actiontrack followup --help` and search for `send`<br>3. Search `src/` for env/config keys enabling send | Gateway module; fake gateway | Only `create_draft` is public; no `--send` flag, config key or env var | - | Not run |
| TC-NFR-008-01 | Verify that ingest, list, done and followup make no network connection (sockets blocked) [Regression · P1 · EP] (test_NFR_008_no_network) | Sockets blocked in the test process; fake Gmail (never called by the CLI) | 1. `actiontrack --db $DB ingest $F`<br>2. `actiontrack --db $DB --today 2026-10-15 list`<br>3. `actiontrack --db $DB done <id>`<br>4. `actiontrack --db $DB --today 2026-10-15 followup "Karan Joshi"`<br>5. Read the fake gateway call log | All 36 sample files | Steps 1-4 exit 0 with no socket attempt; step 4 only writes a pending draft request; the fake gateway has zero calls from the CLI after step 4 | - | Not run |
| TC-NFR-009-01 | Verify that SQL lives only in `sql/` and is never built by string formatting [Regression · P2 · EP] (test_NFR_009_sql_in_files_parameterised) | Repository checked out | 1. Search string literals in `src/` for `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `CREATE`<br>2. Inspect `execute` calls for f-strings, `%`, `.format` | `src/actiontrack/`, `sql/` | No SQL keyword literals in `src/`; no formatted `execute` arguments | - | Not run |
| TC-NFR-010-01 | Verify that a usage error (exit 2) wins over a missing database [Regression · P1 · DT] (test_NFR_010_usage_before_missing_db) | No database file exists | 1. `actiontrack --db <tmp>/none.db done abc` | None | Exit 2; stderr holds the usage error; stdout empty | - | Not run |
| TC-NFR-010-02 | Verify that a missing database gives exit 1, stderr message and empty stdout [Regression · P1 · DT] (test_NFR_010_missing_db_exit_1) | No database file exists | 1. `actiontrack --db <tmp>/none.db done 1` | None | Exit 1; stderr `no database found; run 'actiontrack ingest <folder>' first`; stdout empty | - | Not run |
| TC-NFR-010-03 | Verify that an invalid `--status` value is a usage error [Regression · P2 · EG] (test_NFR_010_list_bogus_status_exit_2) | `$DB` ingested from sample folder | 1. `actiontrack --db $DB --today 2026-10-15 list --status bogus` | Sample folder | Exit 2; stderr not empty; stdout empty | - | Not run |
| TC-NFR-011-01 | Verify that `.claude/settings.json` denies all six Gmail send/change tools [Smoke · P1 · EP] (test_NFR_011_settings_deny_gmail_tools) | Repository checked out | 1. Parse `.claude/settings.json`<br>2. Read `permissions.deny` | `.claude/settings.json` | `deny` contains an entry for each of `send_message`, `reply`, `forward`, `update_draft`, `trash_message`, `trash_thread` (Gmail MCP tool names) | - | Not run |
| TC-NFR-011-02 | Verify that no `allow` entry matches any of the six denied Gmail tools [Regression · P1 · EG] (test_NFR_011_no_allow_for_denied_tools) | Repository checked out | 1. Parse `.claude/settings.json`<br>2. Match every `permissions.allow` entry (including wildcards such as a Gmail server-wide pattern) against the six tool names | `.claude/settings.json` | No `allow` entry matches any of the six tools | - | Not run |

## Open questions

None.
