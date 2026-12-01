# Open questions from the spec stage

> **Status: RESOLVED 2026-12-01.** Every question below takes its **Recommended** answer. The user chose explicitly on Q-01, Q-05, Q-08, Q-09, Q-14, Q-18, Q-24 and Q-36, and accepted the rest. They are logged as D-25 to D-62 in [README.md](README.md) (D-(24+n) = Q-n).

The spec writers raised about 57 open questions. Many overlap, so they are merged here into 38 decisions. No requirement in the specs depends on any of them yet. Each row has a **recommended** answer. Mark the ones you want changed, and accept the rest. Once you answer, the decisions go into `README.md` (D-25 onwards) and the affected spec files get the requirements they unblock.

Source tags: `DM` data-model, `ING` ingest, `LST` list, `DON` done, `FUP` followup (e.g. `ING OQ-4` = ingest.md open question 4).

## A. CLI conventions (all commands)

| # | Question | Recommended | Raised in |
|---|---|---|---|
| Q-01 | Exit codes | `0` success, including an empty result, a no-op `done`, or nothing to follow up. `1` runtime error: unknown ID, unknown or ambiguous name, nothing ingested, a draft creation failed. `2` usage error: bad option, bad date or status value, non-integer ID, both or neither of `<owner>`/`--all`. | FUP 3,7 · LST 9,11 · DON 2 · ING 10 |
| Q-02 | Output streams | Results (tables, confirmations, draft created lines) go to stdout. Errors, warnings and notices go to stderr. | FUP 8 · LST 9 · DON 2 |
| Q-03 | Name matching (`--owner`, `followup <owner>`, owner text in notes) | Case-insensitive. Accepts the full name, a unique first name, or `First L.`. A surname alone is not supported. | FUP 10 · LST 2 · ING 7 |
| Q-04 | Unknown person (`--owner Zoe`, `followup Someone`) | Error, exit 1, `unknown person: Zoe`. | LST 1 · FUP 3 |
| Q-05 | Database location | Global `--db PATH` option, defaulting to `actiontrack.db` in the current directory. | DM 6 |
| Q-06 | `list`/`done`/`followup` before any ingest (no DB file) | Error, exit 1: `no database found; run 'actiontrack ingest <folder>' first`. No empty DB file is created. | LST 10 · DON 7 |
| Q-07 | Clock for stored timestamps | `done_at` stores the `--today` date, so it is deterministic. `last_ingested_at` and `drafts.created_at` are real timestamps used for audit only, and tests do not assert their values. | DM 7 · DON 1 |

## B. Data model and merging

| # | Question | Recommended | Raised in |
|---|---|---|---|
| Q-08 | Duplicate-key owner for an **ambiguous** item | The sorted set of candidate people, so the same task by the same ambiguous `Priya` merges. | DM 1 |
| Q-09 | Duplicate-key owner for an **unassigned** item | One shared "unassigned" identity: the same normalized task with no owner is one item, whether it said `Someone`, `TBD` or `Everyone`. | DM 2 |
| Q-10 | Which occurrence supplies the displayed task text and owner text | The newest note by meeting date, the same note the `list` Source column shows. | DM 3 |
| Q-11 | Re-sync removes the occurrence that gave the earliest due date | Recompute: the earliest due date among the remaining occurrences, or none if none has one. Orphaned items keep their last values. | DM 4 |
| Q-12 | `done_at` / `done_origin` when closed by a ticked line, and when closed twice | A tick sets `done_origin=note` and `done_at` = the meeting date of the first ticked occurrence. The first closure wins: a later tick or CLI `done` never overwrites origin or date. | DM 8 · DON 6 |
| Q-13 | Order of ID assignment for new items in one ingest | By meeting date, then note path, then line number, then owner full name. The same folder in a fresh DB always gives the same IDs. | DM 9 · ING 15 |
| Q-14 | Normalizing word-joining punctuation (`go/no-go`, `welcome-email`, `Acme's`) | **Replace with a space** rather than delete, so `welcome-email` matches `welcome email`. Filler words: only `the`, `a`, `an`. *(data-model.md currently deletes punctuation, DM-013, and will be changed.)* | DM 10 |
| Q-15 | Note identity | The path relative to the ingested folder, always stored with `/`. The same relative path from a different root is the same note, so a moved copy of the folder does not duplicate items. | DM 11 · ING 15 |
| Q-16 | Are people ever deleted? | No, people are kept forever, like items. | DM 12 |
| Q-17 | People file format and errors | CSV with a required header `name,email`. Names match attendees case-insensitively, and a people-file email overrides an empty one. A missing or unreadable file aborts ingest with exit 2 before anything is changed. A bad row (no name, email without `@`) is skipped with a warning. | DM 5 · ING 11 |
| Q-18 | When the people set changes (new note or people file adds a second `Sam`) | Re-parse every note, not only changed ones, so owner resolution always matches a fresh build. Items whose owner changes get a new duplicate key, and the old item becomes orphaned. | ING 12 |

## C. Ingest parsing

| # | Question | Recommended | Raised in |
|---|---|---|---|
| Q-19 | Item line with no owner (`- [ ] Book the venue`) | Unassigned item, with the whole text as the task. This covers the brief's "items with no owner". | ING 1 |
| Q-20 | Checkbox without a space after `]` (`- [ ]Priya to ...`, as written in requirements.md) | Accepted as an item. | ING 2 |
| Q-21 | Awkward task text after due stripping (`run the customer survey, results`) | Accept as specified, then trim trailing commas and dashes. No word removal. | ING 3 |
| Q-22 | Several parseable due phrases on one line | The last one wins. It need not be at the end of the line. | ING 4 |
| Q-23 | Week definition, and `end of week` on a Saturday or Sunday meeting | Weeks run Monday to Sunday. On a Saturday or Sunday, `end of week` = the following Friday. | ING 5 |
| Q-24 | Explicit date that falls well before the meeting (meeting 2026-12-28, `by 3 Jan`) | Use the meeting's year, unless the result is more than 6 months before the meeting; then use the next year (2027-01-03). | ING 6 |
| Q-25 | When to warn about due text | Warn only when the line has `by` or `due` followed by non-date text **and** no due date was found on the line (`by 10%` alone warns; with `by 2026-10-09` later on the line it does not). Also warn when an owner name matches nobody. | ING 8 |
| Q-26 | Summary count definitions | As in ingest.md. "Files read" = every valid `.md` file scanned, including unchanged ones. "Duplicates merged" = occurrences beyond the first per item. | ING 9 |
| Q-27 | Folder with no `.md` files at all | Error, exit 1: `no .md files found in <folder>`. | ING 10 |
| Q-28 | UTF-8 with a byte-order mark | Accepted, and the BOM is stripped. | ING 13 |
| Q-29 | Syntax variants not in the samples | `~~~` fences are supported like backtick fences. An unclosed fence or comment excludes the rest of the file, with a warning. YAML block-list attendees are supported. Checkbox marks other than space, `x` or `X` (`[-]`, `[~]`) are not items. `ACTION:` matches in any case. Table headers match case-insensitively in any column order. | ING 14 |

## D. list output

| # | Question | Recommended | Raised in |
|---|---|---|---|
| Q-30 | Count line wording | `8 items` / `1 item` on its own line after a blank line. | LST 3 |
| Q-31 | Orphaned marker and its Source | Shown in the Status column as `open (orphaned)` / `done (orphaned)`. Source is `-`. | LST 4,5 |
| Q-32 | Source tie-break when two newest notes share a meeting date | Filename ascending, first one. | LST 6 |
| Q-33 | Order of candidates in `Priya? (Priya Nair \| Priya Shah)` | Alphabetical by full name. | LST 7 |
| Q-34 | Truncating long Task or Owner values | No truncation or wrapping. | LST 8 |

## E. done

| # | Question | Recommended | Raised in |
|---|---|---|---|
| Q-35 | Messages and argument edge cases | Success: `Marked #7 done: <task> (<owner>)`. Already done: `#7 is already done.` (exit 0). `007` is accepted as 7. A negative ID, extra IDs or a missing ID is a usage error (exit 2). There is no reopen command; that is out of scope. | DON 3,4,5,8 |

## F. followup

| # | Question | Recommended | Raised in |
|---|---|---|---|
| Q-36 | Person with only "Please confirm" items | Gets a draft that contains only that section, both for `followup <owner>` and with `--all`. | FUP 1 |
| Q-37 | Draft layout | N in the subject counts every listed item, including the confirm section. Empty sections are left out. Each line shows the newest source meeting. Items within a section are ordered like `list` (due ascending, no date last, then ID). `--all` processes owners by full name ascending. Exact text: `Hi <First>,` / `Here are your action items from recent meetings.` / line `- <Task> (due 2026-10-02) - from <Meeting title>, 2026-09-28` or `(no due date)` / sign-off `Thanks`. ASCII only. | FUP 2,4,5,6,9,11 |
| Q-38 | `create_draft` fails | Nothing is recorded for that owner. `--all` continues with the others and lists the failures at the end. Exit 1 if any draft failed. Never retries via any other mail operation. | FUP 7 |

## Pending

`edge-cases.md` and `nfr.md` are not written yet: their subagent was stopped before it wrote anything. Their questions will be added here when they are written.

## Note for review

`ingest.md` ING-077 states whole-folder totals for the samples (32 notes, 9 people, 118 occurrences, 95 items, 13 done, 6 ambiguous, 5 unassigned). They were counted by hand and depend on Q-08, Q-09, Q-18 and Q-19. Treat them as provisional: they will be re-checked once these questions are answered and again when the tests first run.
