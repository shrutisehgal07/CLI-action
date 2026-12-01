# Edge cases (EDG)

Cross-command scenarios for the four edge cases in `../requirements.md`. Each EDG requirement is an end-to-end run (ingest -> list -> done -> followup) that relies on module requirements instead of restating them. Fixtures: the sample notes folder `C:\Users\shruti.sehgal_codita\Downloads\notes (1)\notes\` (copied to `tests/fixtures/notes/`). Every scenario ingests into a fresh database and passes `--today 2026-10-15` (D-24). Gmail is the fake gateway (NFR-007).

## Coverage of the brief

| Brief edge case | EDG | Modules and decisions |
|---|---|---|
| Duplicates across meetings | EDG-001, 002, 010 | DM-012..DM-018, ING-039; D-03, D-11, D-33, D-38 |
| No owner or no date | EDG-003, 004, 005 | ING-033, ING-036, ING-037, ING-014..015, LST-005, LST-029, FUP-011; D-01, D-05, D-09 |
| Two people, same first name | EDG-006, 007 | DM-016, DM-025, ING-034, ING-035, LST-019, FUP-004, FUP-013; D-10, D-13, D-32, D-68 |
| Malformed notes: skip and report | EDG-008, 009 | ING-007..ING-011, ING-003, ING-024..026; D-01, D-12, D-20, D-25, D-26 |

No coverage gap. Traps (blockquote, fence, HTML comment, ignored `.txt`) are in EDG-008 and EDG-009.

## Requirements

**EDG-001** Duplicate Acme quote task across meetings. The Acme revised-quote task mentioned on 2026-09-01, 2026-09-08 and 2026-09-15 shall be one item shown by `list`, with the 09-15 `[x]` marking it done.
Relies on: DM-012, DM-014, DM-017, ING-028, LST-002, D-03.
- AC-EDG-001.1: Given the sample folder ingested, When `list --owner Priya` runs, Then exactly one row mentions the Acme revised quote, with status `done`, and `followup` for that owner lists no Acme quote line.

**EDG-002** Duplicate with differing due dates. A task repeated with different due dates shall keep the earliest date, and a later mention without a date shall not clear it.
Relies on: DM-018, DM-019, D-11.
- AC-EDG-002.1: Given a task in two sample notes where the earlier note has a due date and the later one has none, When ingest then `list` runs, Then one row is shown whose Due equals the earlier resolved date.

**EDG-003** No-owner words. Items owned by `Everyone`, `Team`, `Someone` or `TBD` shall appear in `list` as `(unassigned)` and shall never appear in any draft, including `followup --all`.
Relies on: ING-033, DM-026, LST-029, FUP-011, FUP-016, D-05.
- AC-EDG-003.1: Given the sample folder ingested, When `list` then `followup --all` run, Then unassigned rows show `(unassigned)` and no draft body contains any of their task texts.

**EDG-004** No due date. An item with no due date shall be listed with Due `-`, status `open` (never `overdue`), sorted after dated items, and excluded by `--due-before`.
Relies on: LST-003, LST-005, LST-014, LST-026, LST-031, D-09.
- AC-EDG-004.1: Given the sample folder ingested and an undated item, When `list --due-before 2026-10-15` runs, Then the undated item is absent, and When `list --status overdue` runs, Then it is absent too.

**EDG-005** Date fallback. A note whose `Date:` is unparseable shall take its date from the filename, and weekday due dates in it shall resolve against that date.
Relies on: ING-015, ING-044, DM-008, D-01, D-04.
- AC-EDG-005.1: Given 2026-10-03-sales-pipeline.md (`Date: sometime last week`), When ingested and listed, Then "Meera to chase Orbit Labs by Friday" has Due 2026-10-09, the note is not reported as skipped, and its `date_source` is `filename`.

**EDG-006** Ambiguous first name. A bare first name matching two attendees shall be ambiguous in `list`, never guessed, and shown under both candidates' "Please confirm" sections.
Relies on: ING-035, DM-016, DM-025, LST-028, LST-019, FUP-013, D-13.
- AC-EDG-006.1: Given 2026-09-17-billing-migration-sync.md ingested, When `list` runs, Then "Priya to sign off the cutover checklist" shows `Priya? (Priya Nair | Priya Shah)`, and When `followup Priya Nair` and `followup Priya Shah` run, Then each draft lists it under "Please confirm if this is yours".

**EDG-007** Ambiguous name argument and fix by edit. `followup Priya` shall fail listing both candidates and create no draft; after the note is edited to `Priya N.` and re-ingested, the item shall be resolved to Priya Nair with the same ID.
Relies on: FUP-004, ING-038, D-68, DM-022, DM-030, D-14, D-65.
- AC-EDG-007.1: Given the sample folder ingested, When `followup Priya` runs, Then exit status is 1, stderr is `ambiguous name 'Priya': matches Priya Nair, Priya Shah`, stdout is empty, and no draft is created; When the 09-17 line is edited to `Priya N.` and re-ingested, Then `list` shows the same ID owned by Priya Nair.

**EDG-008** Malformed files skipped and reported. Empty, binary, undated and non-`.md` files shall not stop ingest: empty 2026-09-09-notes-final-v2.md, binary scratch.md and undated untitled.md are skipped with reasons on stderr; 2026-09-19-offsite-draft.txt is ignored silently; all other notes are ingested.
Relies on: ING-003, ING-007, ING-008, ING-009, ING-010, D-01, D-12, D-25, D-26.
- AC-EDG-008.1: Given the sample folder, When `ingest` runs, Then exit status is 0, stderr names exactly the three `.md` files with their reasons, `.txt` is not mentioned, and `list` shows items from the other notes.

**EDG-009** Ignored regions never become items. Blockquote, fenced and HTML-comment lines shall create no items, so nothing from them is listable, completable or emailed.
Relies on: ING-024, ING-025, ING-026, D-02.
- AC-EDG-009.1: Given 2026-09-21-incident-review.md and 2026-10-09-security-review.md ingested, When `list` runs, Then no row contains "refund affected customers" or "buy hardware tokens", and no draft body does.

**EDG-010** Done survives re-ingest and later bad reads. An item marked done by `done <id>` shall stay done when the folder is re-ingested, including after its note is changed to `[ ]`, deleted, or becomes malformed.
Relies on: DON-006, DM-020, D-08, D-14, D-20, ING-010.
- AC-EDG-010.1: Given the sample folder ingested and `done` run on an open Priya Nair item, When the source note is overwritten with an empty file and the folder is re-ingested, Then `list --status done` still shows that ID and `followup Priya Nair` omits it.
