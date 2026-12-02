# actiontrack specs

Stage 1 of the spec-first workflow (see `../CLAUDE.md`). Specs say **what** the tool does. `plan.md` (stage 2) will say how.

## Files

| File | Prefix | Scope |
|---|---|---|
| [data-model.md](data-model.md) | `DM` | Shared entities, fields, derived status, duplicate key, merge rules |
| [ingest.md](ingest.md) | `ING` | `actiontrack ingest <folder> [--people]` |
| [list.md](list.md) | `LST` | `actiontrack list` and its filters |
| [done.md](done.md) | `DON` | `actiontrack done <id>` |
| [followup.md](followup.md) | `FUP` | `actiontrack followup <owner> \| --all`, Gmail drafts only |
| [edge-cases.md](edge-cases.md) | `EDG` | Cross-cutting edge cases from the brief |
| [nfr.md](nfr.md) | `NFR` | Non-functional: determinism, idempotency, encoding, never-send |

## Decision log

These are the user's answers to the clarifying questions asked before the specs were written (2026-12-01). They are authoritative. A spec that contradicts one of them is wrong.

| # | Topic | Decision |
|---|---|---|
| D-01 | Malformed notes | A missing or unparseable `Date:` falls back to the ISO date at the start of the filename. With no filename date either (`untitled.md`), the note is malformed. Empty files, files that aren't valid UTF-8, and binary files are malformed. Malformed files are skipped and reported. |
| D-02 | What counts as an item | Checkbox lines (`-`, `*`, `+`, nested, `[ ]`/`[x]`/`[X]`) anywhere in the note, plus `ACTION:` lines and Owner \| Action \| Due table rows. Lines in blockquotes, fenced code blocks and HTML comments are ignored. |
| D-03 | Duplicates | Duplicate key = same resolved owner + normalized task text (lowercase, no punctuation, no due phrase, filler words removed). Different people never merge. A ticked occurrence marks the item done. |
| D-04 | Due-date resolution | Weekday = the next such day strictly after the meeting date (+7 if the meeting is on that weekday). `next <weekday>` = following calendar week. `tomorrow` = +1. `EOD`/`today` = the meeting date. End of week / end of next week = that Friday. End of month = last day. Mid-month = the 15th. Explicit dates take the meeting's year. |
| D-05 | Owner forms | `A & B` becomes one item per owner. `(with X)` means X is a helper, stored as a note. `@name` is treated as a name. `Everyone`/`Team`/`Someone`/`TBD`/unknown become unassigned: listed, never emailed. |
| D-06 | Email addresses | From a people file. An owner without an email still gets a draft with an empty To field, plus a warning. |
| D-07 | followup arguments | `followup <owner>` (full name or unique first name; an ambiguous first name is an error that lists the candidates) or `followup --all`. An owner with nothing open gets no draft. |
| D-08 | IDs and done | IDs are short integers, stable across re-ingests and never reused. Done is sticky: never reopened by ingest. `done` on an unknown ID is an error; on an already-done item it is a no-op. |
| D-09 | List status and filters | Three exclusive states: done, overdue (not done and due < today), open. Filters combine with AND. `--due-before` is strict, and items with no due date are excluded. Sort by due date (no date last), then ID. |
| D-10 | Name lookup | Meeting attendees first. If there are none or none match, everyone known from any note. One match resolves the owner, two or more make it ambiguous, zero make it unassigned (raw name kept). |
| D-11 | Duplicate due dates | Earliest date wins. A later mention without a date never clears it. |
| D-12 | Ingest report | Summary, skipped files with reasons, and warnings, with problems on stderr. Exit 0 when the folder was processed. Non-zero only if the folder is missing or nothing could be read. |
| D-13 | Ambiguous owners | Shown as ambiguous in list. Included for each candidate in a "Please confirm if this is yours" draft section. Fixed by editing the note (`Priya N.`) and re-ingesting. |
| D-14 | Re-ingest | Per-file re-sync, and unchanged files are skipped by content hash. Items left with no occurrences become orphaned (kept). Done is never reopened. |
| D-15 | People file | Supplied with `ingest <folder> --people people.csv` (optional). |
| D-16 | Orphaned items | Hidden in list unless `--include-orphaned`. Never in followup. `done` still works on them. |
| D-17 | Re-running followup | Each run creates a new draft (create_draft only). Drafts are recorded, and the CLI prints a notice when an earlier draft for that owner exists. |
| D-18 | Draft content | Plain text. Subject `Follow-up: your open action items (<N>)`. First-name greeting, then Overdue / Open / Please confirm sections. Each line gives the task, due date and source meeting. Neutral sign-off. |
| D-19 | List output | Aligned text table: ID, Owner, Task, Due, Status, Source. Ambiguous owners shown as `Priya? (Priya Nair \| Priya Shah)`, unassigned as `(unassigned)`. Count line at the end. `No items match.` when the result is empty. |
| D-20 | Notes now malformed or missing | Their earlier items stay unchanged. A bad read never wipes data. |
| D-21 | Due markers | `by`, `due`, `on` followed by a phrase that parses as a date, or a trailing bare `today`/`tomorrow`/`EOD`/`EOD tomorrow`. `from`, `for` and `before` never introduce a due date. |
| D-22 | Folder scan | Recursive: `.md` files (case-insensitive) in the folder and all its subfolders. |
| D-23 | Never send | followup only creates Gmail drafts through the Gmail MCP connector's `create_draft`. It never sends, and no send option exists. |
| D-24 | Today | Injected via `--today YYYY-MM-DD` (defaults to the system date), so overdue is deterministic in tests. |

### Spec-stage open questions (answered 2026-12-01)

The 38 merged open questions in [open-questions.md](open-questions.md) were answered on 2026-12-01. The user decided Q-01, Q-05, Q-08, Q-09, Q-14, Q-18, Q-24 and Q-36 explicitly, and accepted the recommended answer for every other one. Every answer is the **Recommended** column of that file, so decision **D-(24+n) = Q-n** (D-25 = Q-01 ... D-62 = Q-38). Key points:

| # | Decision |
|---|---|
| D-25 (Q-01) | Exit codes: 0 success (including empty or no-op results), 1 runtime error, 2 usage error. |
| D-26 (Q-02) | Results go to stdout; errors, warnings and notices go to stderr. |
| D-29 (Q-05) | `--db PATH`, default `./actiontrack.db`. No DB means an error on list/done/followup, and no empty DB is created (D-30). |
| D-32 (Q-08) | Ambiguous items merge by their sorted candidate set. |
| D-33 (Q-09) | Unassigned items share one "unassigned" identity: the same normalized task merges whatever the owner word was. |
| D-38 (Q-14) | Normalization replaces joining punctuation with a space. Filler words: the, a, an. |
| D-42 (Q-18) | When the set of known people changes, every note is re-parsed. |
| D-48 (Q-24) | Year rollover: use the meeting's year, unless the result is more than 6 months before the meeting. |
| D-60 (Q-36) | A person with only "Please confirm" items still gets a draft (`<owner>` and `--all`). |

### Follow-up open questions (answered 2026-12-01, recommended defaults)

The user's instruction was "make recommended options as the answer", so the small questions raised in the second pass take these defaults:

| # | Decision |
|---|---|
| D-63 | In drafts, note-derived text (task, meeting title, name) is kept as-is, including non-ASCII such as `—`. "ASCII only" (D-61) applies to the CLI's own template text. |
| D-64 | Draft body uses LF line endings and ends with a newline after `Thanks`. |
| D-65 | Message wording. stdout: `Draft created for <Full Name> (draft id <id>)`, `Nothing to follow up for <Full Name>.`, `No items match.`, `#<id> is already done.`. stderr: `warning: no email address for <Full Name>; draft created with empty To`, `notice: earlier draft for <Full Name> exists (draft id <id>); delete it in Gmail if stale`, `ambiguous name '<x>': matches <A>, <B>`, `failed to create drafts for: <A>, <B>`. |
| D-66 | Each owner's `create_draft` is attempted exactly once, with no retry. |
| D-67 | Error precedence: usage errors (exit 2) are checked first, then a missing DB (exit 1), then name or ID lookup (exit 1). |
| D-68 | `First L` without the full stop is accepted, the same as `First L.`, in notes and in arguments. |
| D-70 | Gmail integration (plan.md P-01, approved 2026-12-01). Two phases: `followup` prepares draft requests, the `/followup` skill has Claude call Gmail MCP `create_draft`, and `followup --record` / `--failed` records the outcome. The specs are amended accordingly: FUP-055..061, DM-044..045, NFR-011. |
| D-69 | In `done` messages, `<owner>` uses the list Owner display (`Priya? (Priya Nair \| Priya Shah)`, `(unassigned)`). |
| D-71 (TQ-01) | The ING-070 counts are defined as in D-50: files read = every valid `.md` file scanned, including unchanged ones; items new = items created this run; items updated = existing items whose status, due date, display text, orphaned flag or occurrence set changed; duplicates merged = occurrences beyond the first per item; unchanged files = files skipped by content hash. AC-ING-070.1 text fixed (it cited the non-existent ING-093). |
| D-72 (TQ-02) | AC-ING-091.1 uses the table header `Due \| action \| Owner` (reordered, any case), since ING-023 requires an `Action` column. ING-081, ING-083, ING-089 and ING-091 are retired (plan.md A-4): text kept, each marked "Retired (A-4): covered by ING-054 / ING-047 / ING-062 / ING-013, 019, 022, 023, 025, 026". |
| D-73 (TQ-03) | Cross-references in `specs/ingest.md` repaired by decision: D-43/D-44 to ING-080, D-45 to ING-081, D-46 to ING-082, D-47 to ING-083, D-48 to ING-084, D-27/D-68 to ING-085, D-49 to ING-086, D-51 to ING-087, D-41 to ING-088, D-42 to ING-089, D-52 to ING-090, D-53 to ING-091, D-29/D-26 to ING-092. The ING-072 warning list and the ING-068 people-file reference follow the same mapping. |
| D-74 (TQ-04) | A folder that exists but cannot be read: exit 2, error on stderr, nothing stored (same as a missing folder, ING-074). |
| D-75 (TQ-05) | The ING-077 totals other than 32 / 3 / 1 stay provisional until the first test run against the sample folder. No change. |
| D-76 (TQ-06) | `followup --json` with nothing to follow up: stdout is `[]`, the message `Nothing to follow up for <Full Name>.` goes to stderr, exit 0. For `--all --json` stdout is `[]` and the nothing-to-follow-up message is on stderr (wording as in FUP-017). Without `--json` the D-65 stdout message is unchanged. |
| D-77 (TQ-07) | A second prepare for an owner who already has a pending request creates a new request and leaves the old one pending, with stderr `notice: draft request <id> for <Full Name> is still pending` per old pending request. |
| D-78 (TQ-08) | The earlier-draft notice (FUP-027) covers recorded drafts only, never pending or failed requests. Format, replacing the D-65 form: `notice: earlier draft for <Full Name> exists (draft id <id>, created YYYY-MM-DDTHH:MM:SS); delete it in Gmail if stale`. |
| D-79 (TQ-09) | DM-001 says ten entities: the eight original plus `draft_requests` and `draft_request_items` (A-2, DM-044/045); matches TC-DM-001-01. |
| D-80 (TQ-10) | NFR-008 now says the CLI opens no network connection of any kind; Gmail drafts are created by Claude through the `/followup` skill (P-01). |
| D-81 (TQ-11) | Stage 3 writes the pytest files (red), including `conftest.py` and FakeGateway, before any code task: new task T-SET-00 in `tasks.md`. |
| D-82 (TQ-12) | The test folder keeps the name `tests/data-model/` and pytest uses `--import-mode=importlib` (plan.md section 8). |
| D-83 (TQ-13) | ING-077 stays as is: T-ING-09 shows the first real totals to the user before they go into `specs/ingest.md` (D-75). |
| D-84 (TQ-14) | Python install: recommended route is `winget install Python.Python.3.12`, only after the user says go; the Microsoft Store alias is left alone. |
| D-85 (TQ-15) | Test-case placement in `tasks.md` stays by requirement; cases move at execution time (rule 7) when they need a later task. |
