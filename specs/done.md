# Spec: done

The `done` command marks one stored action item as done by its ID (the ID shown by `list`). Done is sticky: once an item is done, nothing that `ingest` reads can reopen it. Marking an item done from the CLI records that it was done from the CLI and when, so it can be told apart from an item closed by a ticked `[x]` line in a note.

Command form (decided; `--db` added per D-29):

```
actiontrack [--db PATH] [--today YYYY-MM-DD] done <id>
```

`--db` defaults to `actiontrack.db` in the current working directory (DON-023, DON-024). Exit codes follow D-25 (0 success or no-op, 1 runtime error, 2 usage error) and streams follow D-26 (confirmations on stdout, errors on stderr). There is no reopen or undo command (DON-026).

Vocabulary (`items.status`, `items.done_origin`, `items.done_at`, `items.orphaned`, `owner_state`, `occurrences`, `drafts`, `draft_items`) is defined in [data-model.md](data-model.md). Computed status and list output are defined in [list.md](list.md); followup drafts in [followup.md](followup.md).

## Fixture sets used in the examples

Each example states which sample notes were ingested into an empty database. Item IDs are assigned by `ingest`; examples refer to an item by owner and task, and "the ID of X" means the ID that `list` shows for X.

| Set | Files ingested | Items used here |
|---|---|---|
| QP | `2026-09-01-quote-portal-kickoff.md`, `2026-09-08-quote-portal-weekly.md`, `2026-09-15-quote-portal-weekly.md` | Q1 Priya Nair, send revised quote to Acme, due 2026-09-04, done from the 09-15 `[x]` line (`done_origin` = `note`). Q4 Sam Okafor, confirm cloud budget with finance, due 2026-09-18 (09-15 is a Tuesday, "by Friday"), open. Q5 Rahul Mehta, finish login screen, due 2026-09-09, open. 8 items in total. |
| AR | `2026-09-10-acme-renewal-prep.md`, `2026-09-28-acme-renewal-checkin.md`, `2026-10-14-acme-renewal-wrapup.md` | A2 unassigned (`Someone`), update the CRM notes, no due date, open. A3 Karan Joshi, send the final contract to legal, due 2026-10-15 (meeting Wed 2026-10-14, "by tomorrow"), open. A4 Priya Nair, prepare the renewal one-pager, due 2026-10-02 (meeting Mon 2026-09-28, "by Friday"), open, mentioned in 2 notes. Karan Joshi also owns: confirm discount ceiling with the CFO (due 2026-09-14) and send Acme the revised pricing sheet (due 2026-10-01), both open. |
| BM | `2026-09-17-billing-migration-sync.md` | B1 ambiguous `Priya` (candidates Priya Nair, Priya Shah), sign off the cutover checklist, due 2026-09-21, open. |
| OR | `2026-10-07-standup.md` ingested, then re-ingested after replacing it with a new fixture of the same name and path in which the line `- [ ] Anita to update the style guide` is removed | S2 Anita Desai, update the style guide, orphaned, open. |

## Requirements

**DON-001** `done <id>` on an existing item that is not done shall set its stored status to `done`, print the confirmation defined in DON-017 (which includes the item's ID) on stdout, and exit with status 0. (changed per D-59, D-26)

- AC-DON-001.1: Given set AR is ingested, When `done <ID of A3>` is run, Then the confirmation includes that ID, the exit status is 0, and `items.status` for A3 is `done`.

**DON-002** Marking an item done with the `done` command shall record `items.done_origin` = `cli` and set `items.done_at` to the value defined in DON-015. (changed per D-31)

- AC-DON-002.1: Given set AR is ingested and A3 has `done_origin` and `done_at` empty, When `--today 2026-10-15 done <ID of A3>` is run, Then A3 has `done_origin` = `cli` and `done_at` = `2026-10-15`.

**DON-003** `done` shall change only the item with the given ID; every other item's status, `done_origin` and `done_at` shall be unchanged.

- AC-DON-003.1: Given set AR is ingested, When `done <ID of A3>` is run, Then every other item in the database has the same `status`, `done_origin` and `done_at` as before the command.

**DON-004** An item mentioned in several notes is one item; `done <id>` shall mark that item done as a whole, so it shows as done regardless of which note's occurrence is considered.

- AC-DON-004.1: Given set AR is ingested, When `done <ID of A4>` is run and then `list --today 2026-10-15 --owner "Priya Nair"` is run, Then A4 appears exactly once, with Status `done` and Source `2026-10-14-acme-renewal-wrapup.md +1`.

**DON-005** `done` shall not modify any note file and shall not add, remove or change `occurrences`.

- AC-DON-005.1: Given set AR is ingested, When `done <ID of A3>` is run, Then the three note files are byte-identical to before, and the `occurrences` rows (including `checked`) are unchanged.

**DON-006** An item marked done with `done` shall stay done after any later `ingest`, including when a note still contains, or newly contains, an unticked `[ ]` line for the same task (done is sticky); its `done_origin` stays `cli`.

- AC-DON-006.1: Given set AR is ingested and `done <ID of A3>` has been run, When `ingest` is run again on the same unchanged folder, Then A3 keeps the same ID, `status` = `done` and `done_origin` = `cli`.
- AC-DON-006.2: Given set AR is ingested and `done <ID of A3>` has been run, When a new fixture note `2026-10-20-acme-contract-chase.md` (`Date: 2026-10-20`, `Attendees: Karan Joshi`, containing `- [ ] Karan to send the final contract to legal by Friday`) is added to the folder and `ingest` is run, Then A3 is still a single item with the same ID, `status` = `done`, `done_origin` = `cli`, and `list --today 2026-10-26` shows it as `done`.
- AC-DON-006.3: Given set AR is ingested and `done <ID of A3>` has been run, When `2026-10-14-acme-renewal-wrapup.md` is replaced by a new fixture of the same name with an added discussion sentence (so its content hash changes) and the `- [ ] Karan to send the final contract to legal by tomorrow` line kept, and `ingest` is run, Then A3 is still `done` with `done_origin` = `cli`.

**DON-007** `done <id>` on an item that is already done shall change nothing, print the already-done message defined in DON-018, and exit with status 0. This holds whether the item was done from the CLI or from a ticked line in a note (the first closure wins, D-36). (changed per D-59, D-36)

- AC-DON-007.1: Given set AR is ingested and `--today 2026-10-15 done <ID of A3>` has been run, When `--today 2026-10-20 done <ID of A3>` is run, Then the already-done message including the ID is printed, the exit status is 0, and A3's `done_origin` stays `cli` and `done_at` stays `2026-10-15`.
- AC-DON-007.2: Given set QP is ingested (Q1 closed by the `- [x] Priya to send the revised quote to Acme` line in `2026-09-15-quote-portal-weekly.md`, so `done_origin` = `note` and `done_at` = `2026-09-15`, the meeting date of its first ticked occurrence, per D-36), When `--today 2026-10-15 done <ID of Q1>` is run, Then the already-done message is printed, the exit status is 0, Q1's `done_origin` stays `note` and its `done_at` stays `2026-09-15`.

**DON-008** `done <id>` with an integer that is not the ID of any stored item shall be a runtime error: an error message naming the ID on stderr, exit status 1, and nothing changed in the database. (changed per D-25, D-26)

- AC-DON-008.1: Given set QP is ingested (8 items), When `done 9999` is run, Then stderr contains `9999`, the exit status is 1, and the database content is identical to before.
- AC-DON-008.2: Given set QP is ingested, When `done 0` is run, Then the same error behaviour occurs (0 is a non-negative integer that is no item's ID, so exit 1, not a usage error).

**DON-009** `done` with an argument that is not an integer, or with no argument, shall be a usage error: an error message on stderr, exit status 2, and nothing changed in the database. (changed per D-25, D-26, D-59)

- AC-DON-009.1: Given set QP is ingested, When `done abc` is run, Then stderr is not empty, the exit status is 2, and the database content is identical to before.
- AC-DON-009.2: Given set QP is ingested, When `done 3.5` is run, Then the same error behaviour occurs.
- AC-DON-009.3: Given set QP is ingested, When `done` is run with no ID, Then the same error behaviour occurs.

**DON-010** `done` shall work on an orphaned item; the item stays orphaned and becomes done.

- AC-DON-010.1: Given set OR, When `done <ID of S2>` is run (the ID taken from `list --include-orphaned`), Then the exit status is 0, S2 has `status` = `done`, `done_origin` = `cli`, `orphaned` = 1, and `list --today 2026-10-15 --include-orphaned --status done` shows S2 with Status `done (orphaned)` and Source `-` (list.md LST-034, LST-035; made definitive per D-55).

**DON-011** `done` shall work on an item with an ambiguous owner; the owner stays ambiguous with the same candidates.

- AC-DON-011.1: Given set BM is ingested, When `done <ID of B1>` is run, Then the exit status is 0, B1 has `status` = `done`, `owner_state` is still `ambiguous`, its `item_candidates` are still Priya Nair and Priya Shah, and `list --today 2026-10-15` shows B1 with Owner `Priya? (Priya Nair | Priya Shah)` and Status `done`.

**DON-012** `done` shall work on an unassigned item; the owner stays unassigned.

- AC-DON-012.1: Given set AR is ingested, When `done <ID of A2>` is run, Then the exit status is 0, A2 has `status` = `done`, `owner_state` is still `unassigned`, and `list --today 2026-10-15` shows A2 with Owner `(unassigned)` and Status `done`.

**DON-013** After `done`, `list` shall show the item with status `done` (never `overdue`), include it under `--status done`, and exclude it from `--status open` and `--status overdue`.

- AC-DON-013.1: Given set QP is ingested and `list --today 2026-10-15 --status overdue` shows Q4 (due 2026-09-18), When `done <ID of Q4>` is run, Then `list --today 2026-10-15` shows Q4 with Status `done`, `list --today 2026-10-15 --status done` includes Q4, and `list --today 2026-10-15 --status overdue` and `--status open` do not.

**DON-014** After `done`, the item shall not appear in any draft created by a later `followup`. Drafts created before the item was marked done are not changed.

- AC-DON-014.1: Given set AR is ingested, When `done <ID of A3>` is run and then `followup Karan --today 2026-10-15` is run (Gmail faked), Then the one draft created for Karan Joshi lists `confirm discount ceiling with the CFO` and `send Acme the revised pricing sheet` and does not list `send the final contract to legal`, and no `draft_items` row for the new draft references A3.
- AC-DON-014.2: Given set AR is ingested, When `done <ID of A4>` is run and then `followup "Priya Nair" --today 2026-10-15` is run (Gmail faked), Then no draft is created for Priya Nair (she has no other open or overdue item in set AR), a message says so, and the exit status is 0.
- AC-DON-014.3: Given set AR is ingested and `followup Karan --today 2026-10-15` has created a draft listing A3, When `done <ID of A3>` is run, Then the earlier `drafts` / `draft_items` rows are unchanged and no Gmail operation is made by `done`.

### Added from resolved questions

**DON-015** When `done <id>` marks an item done, `items.done_at` shall be the injected today date (`--today`, or the system date when `--today` is omitted, D-24) in `YYYY-MM-DD` form; the wall-clock time of the command is not stored. (D-31)

- AC-DON-015.1: Given set AR is ingested, When `--today 2026-10-15 done <ID of A3>` is run, Then A3's `done_at` is `2026-10-15`.
- AC-DON-015.2: Given set AR is ingested, When `--today 2026-11-02 done <ID of A4>` is run, Then A4's `done_at` is `2026-11-02`, whatever the real system date of the test run.
- AC-DON-015.3: Given set AR is ingested and the system date supplied to the CLI is stubbed to 2026-12-01, When `done <ID of A3>` is run without `--today`, Then A3's `done_at` is `2026-12-01`.

**DON-016** When an item already done from the CLI later gets a ticked (`[x]`/`[X]`) occurrence in an ingested note, `done_origin` shall stay `cli` and `done_at` shall stay unchanged (the first closure wins). (D-36)

- AC-DON-016.1: Given set AR is ingested and `--today 2026-10-15 done <ID of A3>` has been run, When a new fixture note `2026-10-21-acme-contract-signed.md` (`# Meeting: Acme contract signed`, `Date: 2026-10-21`, `Attendees: Karan Joshi, Meera Iyer`, `## Action items`, `- [x] Karan to send the final contract to legal`) is added to the folder and `ingest` is run, Then A3 is still a single item with the same ID, `status` = `done`, `done_origin` = `cli` and `done_at` = `2026-10-15` (not `2026-10-21`).

**DON-017** On success, `done` shall print exactly `Marked #<id> done: <task> (<owner>)` on stdout, where `<id>` is the item's ID without leading zeros, `<task>` is the item's display task text and `<owner>` is the owner's full name, and nothing on stderr. (D-59, D-26)

- AC-DON-017.1: Given set AR is ingested, When `done <ID of A3>` is run, Then stdout is exactly `Marked #<ID of A3> done: send the final contract to legal (Karan Joshi)`, stderr is empty, and the exit status is 0.
- AC-DON-017.2: Given set QP is ingested, When `done <ID of Q4>` is run, Then stdout is exactly `Marked #<ID of Q4> done: confirm cloud budget with finance (Sam Okafor)`.

**DON-018** On an item that is already done, `done` shall print exactly `#<id> is already done.` (ID without leading zeros) and exit with status 0, changing nothing. (D-59, D-25)

- AC-DON-018.1: Given set QP is ingested, When `done <ID of Q1>` is run, Then the output is exactly `#<ID of Q1> is already done.`, the exit status is 0, and the database content is identical to before.
- AC-DON-018.2: Given set AR is ingested and `done <ID of A3>` has been run, When `done <ID of A3>` is run again, Then the output is exactly `#<ID of A3> is already done.` and the exit status is 0.

**DON-019** An ID written with leading zeros shall be accepted as the same integer ID. (D-59)

- AC-DON-019.1: Given set QP is ingested and Q4's ID is N, When `done` is run with N written with two leading zeros (e.g. `004` for N = 4), Then Q4 becomes done, stdout is `Marked #N done: confirm cloud budget with finance (Sam Okafor)` (no leading zeros), and the exit status is 0.
- AC-DON-019.2: Given set QP is ingested, When `done 0009999` is run, Then the unknown-ID error of DON-008 occurs (stderr contains `9999`, exit status 1).

**DON-020** A negative ID shall be a usage error: a message on stderr, nothing on stdout, exit status 2, and nothing changed in the database. (D-59, D-25)

- AC-DON-020.1: Given set QP is ingested, When `done -1` is run, Then stderr is not empty, stdout is empty, the exit status is 2, and the database content is identical to before.

**DON-021** `done` shall accept exactly one ID per call; more than one ID shall be a usage error: a message on stderr, exit status 2, and no item changed. (D-59, D-25)

- AC-DON-021.1: Given set QP is ingested (Q4 and Q5 open), When `done <ID of Q4> <ID of Q5>` is run, Then stderr is not empty, stdout is empty, the exit status is 2, and Q4 and Q5 both still have `status` = `open`.

**DON-022** Every error from `done` (unknown ID, usage error, missing database) shall be written to stderr, and nothing shall be written to stdout in that case. (D-26)

- AC-DON-022.1: Given set QP is ingested, When `done 9999` is run, Then stderr contains `9999` and stdout is empty.
- AC-DON-022.2: Given set QP is ingested, When `done abc` is run, Then stderr is not empty and stdout is empty.

**DON-023** The global `--db PATH` option shall make `done` read and update the database at PATH only. (D-29)

- AC-DON-023.1: Given set AR is ingested with `actiontrack --db <tmp>/ar.db ingest ...` and set QP with `actiontrack --db <tmp>/qp.db ingest ...`, When `actiontrack --db <tmp>/ar.db --today 2026-10-15 done <ID of A3 in ar.db>` is run, Then A3 in `ar.db` is `done` with `done_at` = `2026-10-15`, and `qp.db` is byte-identical to before.

**DON-024** Without `--db`, `done` shall use `actiontrack.db` in the current working directory. (D-29)

- AC-DON-024.1: Given an empty temporary directory T is the current working directory and set AR has been ingested there without `--db`, When `done <ID of A3>` is run in T without `--db`, Then A3 in `T/actiontrack.db` is `done`.

**DON-025** When the database file (`--db PATH`, or the default) does not exist, `done` shall print `no database found; run 'actiontrack ingest <folder>' first` to stderr, print nothing to stdout, exit with status 1, and shall not create a database file. (D-30, D-25, D-26)

- AC-DON-025.1: Given an empty temporary directory T is the current working directory, When `done 1` is run without `--db`, Then stderr contains exactly `no database found; run 'actiontrack ingest <folder>' first`, stdout is empty, the exit status is 1, and `T/actiontrack.db` does not exist afterwards.
- AC-DON-025.2: Given `<tmp>/missing.db` does not exist, When `actiontrack --db <tmp>/missing.db done 1` is run, Then the same message and exit status 1 occur, and `<tmp>/missing.db` does not exist afterwards.

**DON-026** The CLI shall offer no way to reopen a done item: there is no `reopen` or `undo` command, and invoking one is a usage error (exit 2) that changes nothing. (D-59, D-25)

- AC-DON-026.1: Given set QP is ingested (Q1 done), When `actiontrack reopen <ID of Q1>` is run, Then stderr is not empty, the exit status is 2, and Q1 is still `done` with `done_origin` = `note`.
- AC-DON-026.2: Given set QP is ingested, When `actiontrack undo <ID of Q1>` is run, Then the exit status is 2 and the database content is identical to before.

## Resolved questions

All answered 2026-12-01 with the recommended option (see `open-questions.md`; D-(24+n) = Q-n). These answers are binding on this spec.

| Local | Q / D | Answer | Requirements |
|---|---|---|---|
| OQ-1 | Q-07 / D-31 | CLI `done` stores the injected `--today` date in `done_at`. | DON-015 (DON-002 changed) |
| OQ-2 | Q-01, Q-02 / D-25, D-26 | Unknown ID is exit 1. A non-integer, negative, missing or extra ID is a usage error, exit 2. Error messages go to stderr. | DON-020, DON-021, DON-022 (DON-008, DON-009 changed) |
| OQ-3 | Q-35 / D-59 | Success: `Marked #7 done: <task> (<owner>)` on stdout. Already done: `#7 is already done.`, exit 0. | DON-017, DON-018 (DON-001, DON-007 changed) |
| OQ-4 | Q-35 / D-59 | `007` is accepted as 7. `-1` is a usage error (exit 2). | DON-019, DON-020 |
| OQ-5 | Q-35 / D-59 | Only one ID per call. Extra IDs are a usage error (exit 2). | DON-021 |
| OQ-6 | Q-12 / D-36 | The first closure wins: a later ticked line leaves `done_origin = cli` and `done_at` unchanged. | DON-016 (AC-DON-007.2 made definitive) |
| OQ-7 | Q-06 / D-30 | No DB file: exit 1 `no database found; run 'actiontrack ingest <folder>' first`. No empty DB is created. | DON-023, DON-024, DON-025 |
| OQ-8 | Q-35 / D-59 | Reopening is out of scope. There is no undo command. | DON-026 |

### Original wording of the questions

- OQ-1: What value is stored in `items.done_at` for a CLI done: the injected `--today` date (deterministic, consistent with "never read the clock elsewhere"), or the actual date-time of the command? Tests need to know which to assert.
- OQ-2: Specific non-zero exit code values for unknown ID, non-integer ID and missing ID; whether these error messages go to stderr.
- OQ-3: Exact wording of the success confirmation and of the already-done message (e.g. whether they include the task text and owner).
- OQ-4: Is an ID with leading zeros (`done 007`) accepted as ID 7, or rejected? Is a negative value (`done -1`) treated as an unknown ID or as an invalid argument?
- OQ-5: Does `done` accept more than one ID in one call (`done 3 7`)? The decided form is `done <id>`; options are reject extra arguments with an error, or accept several.
- OQ-6: If an item already done from the CLI later gets a ticked `[x]` line in a note, does `done_origin` stay `cli` (first closure wins) or change to `note`? (DON-006 only fixes that it stays done and that an unticked line does not change the origin.)
- OQ-7: Behaviour when the database does not exist or `ingest` has never been run: treat every ID as unknown (DON-008 error), or a distinct error telling the user to run `ingest` first? (Also depends on the undecided DB location / `--db` option.)
- OQ-8: Is there any way to undo a done (reopen an item)? The decided command set has none; confirm that reopening is out of scope.

**DON-027** `done` shall write `#<id> is already done.` to stdout (exit 0), shall exit 2 for a usage error even when the database is also missing, and shall show `<owner>` in `Marked #<id> done: <task> (<owner>)` using the list Owner display. (D-65, D-67, D-69)
- AC-DON-027.1: Given no database file exists, When `done abc` is run, Then the exit status is 2 and stderr holds the usage error, not `no database found ...`.
- AC-DON-027.2: Given an ambiguous item (B1) or an unassigned item (A2), When `done <id>` is run, Then stdout is `Marked #<id> done: <task> (Priya? (Priya Nair | Priya Shah))` or `... ((unassigned))` respectively; and re-running prints `#<id> is already done.` to stdout with stderr empty (changed per D-65, D-69, clarifies DON-011, DON-012, DON-017, DON-018).

## Resolved follow-up questions

- DON-OQ-9 -> D-65 -> `#<id> is already done.` goes to stdout (exit 0).
- DON-OQ-10 -> D-69 -> `<owner>` uses the list Owner display (`Priya? (Priya Nair | Priya Shah)`, `(unassigned)`).
- DON-OQ-11 -> D-67 -> usage error (exit 2) is checked before missing DB (exit 1).
