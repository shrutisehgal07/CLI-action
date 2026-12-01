# Spec: list

The `list` command shows the action items stored by `ingest`, with their computed status, and narrows them with filters. It is read-only: it never changes stored data. Status `overdue` is computed at list time from the injected "today" and is never stored (`items.status` holds only `open` or `done`).

Command form (decided; `--db` added per D-29):

```
actiontrack [--db PATH] [--today YYYY-MM-DD] list [--owner NAME] [--status open|done|overdue] [--due-before YYYY-MM-DD] [--include-orphaned]
```

`--db` defaults to `actiontrack.db` in the current working directory (LST-045, LST-046). Exit codes follow D-25 (0 success, 1 runtime error, 2 usage error) and streams follow D-26 (results on stdout, errors on stderr).

Vocabulary (`items`, `item_candidates`, `occurrences`, `notes`, `people`, `owner_state`, `orphaned`, ...) is defined in [data-model.md](data-model.md). Owner resolution, due-date resolution and duplicate merging are defined in [ingest.md](ingest.md); this spec relies on their results.

## Fixture sets used in the examples

Each example states which sample notes were ingested (into an empty database) and the injected today. Item IDs are assigned by `ingest`, so examples identify items by owner and task, never by a literal ID. All files are from the sample folder (copied to `tests/fixtures/notes/`).

| Set | Files ingested | Resulting items relevant here (owner, task, due, stored status, notes mentioning it) |
|---|---|---|
| QP | `2026-09-01-quote-portal-kickoff.md` (Tue), `2026-09-08-quote-portal-weekly.md` (Tue), `2026-09-15-quote-portal-weekly.md` (Tue) | Q1 Priya Nair, send revised quote to Acme, due 2026-09-04 (09-01 "by Friday" = 2026-09-04; 09-08 "by Friday" = 2026-09-11; earliest wins), done (ticked on 09-15), 3 notes. Q2 Rahul Mehta, set up the staging environment, due 2026-09-08, done (ticked 09-08), 2 notes. Q3 Anita Desai, share first wireframes, due 2026-09-03 (Thursday after Tue 09-01), open, 1 note. Q4 Sam Okafor, confirm cloud budget with finance, due 2026-09-18 (09-15 "by Friday"; the 09-01 occurrence has no date), open, 2 notes. Q5 Rahul Mehta, finish login screen, due 2026-09-09 (Wed after Tue 09-08), open, 1 note. Q6 Meera Iyer, ask Acme for their procurement contact, no due date, open, 1 note. Q7 Anita Desai, share updated wireframes, due 2026-09-17 (Thursday after Tue 09-15), open, 1 note. Q8 Rahul Mehta, fix the pagination bug, no due date, open, 1 note. |
| BM | `2026-09-17-billing-migration-sync.md` (Thu) | B1 ambiguous `Priya` (candidates Priya Nair, Priya Shah), sign off the cutover checklist, due 2026-09-21 (Monday after Thu 09-17), open. B2 Sam Okafor, run the dry-run migration on staging, due 2026-09-22, open. B3 Karan Joshi, export last quarter invoices, no due date, done. B4 Rahul Verma (only Rahul attending), review the schema mapping doc, no due date, open. |
| SU | `2026-10-07-standup.md` (Wed) | S1 ambiguous `Rahul` (candidates Rahul Mehta, Rahul Verma), review Anita's PR, due 2026-10-08 ("by tomorrow"), open. S2 Anita Desai, update the style guide, no due date, open. |
| AR | `2026-09-10-acme-renewal-prep.md` (Thu), `2026-09-28-acme-renewal-checkin.md` (Mon), `2026-10-14-acme-renewal-wrapup.md` (Wed) | A1 Meera Iyer, book the renewal call with Acme's CTO, due 2026-09-30 (09-28 "by Wednesday"), done (ticked 10-14), 3 notes. A2 unassigned (`Someone`), update the CRM notes, no due date, open. A3 Karan Joshi, send the final contract to legal, due 2026-10-15 (10-14 "by tomorrow"), open. A4 Priya Nair (only Priya attending), prepare the renewal one-pager, due 2026-10-02 (09-28 "by Friday"; the 10-14 occurrence has no date), open, 2 notes. |
| BC | `2026-09-29-billing-cutover-planning.md`, `2026-10-08-billing-go-no-go.md` | C1 Karan Joshi, freeze invoice edits from 9 Oct, no due date (`from` never introduces a due date), open, 2 notes (identical lines merged). |
| OR | Set SU ingested, then re-ingested after replacing `2026-10-07-standup.md` with a new fixture of the same name and path in which the line `- [ ] Anita to update the style guide` is removed | S2 becomes orphaned (`items.orphaned` = 1); S1 unchanged. |
| OX | Set AR ingested, then re-ingested after replacing `2026-10-14-acme-renewal-wrapup.md` with a new fixture of the same name and path in which the line `- [ ] Karan to send the final contract to legal by tomorrow` is removed (all other lines kept) | A3 becomes orphaned and keeps its last values (due 2026-10-15, open; D-35). A1, A2, A4 unchanged. |
| TB | `2026-09-30-standup.md` (Wed) plus a new fixture `2026-09-30-finance-huddle.md` (`# Meeting: Finance huddle`, `Date: 2026-09-30`, `Attendees: Karan Joshi, Sam Okafor`, `## Action items`, `- [ ] Karan to approve the Q4 cloud spend by 2026-10-02`) | T1 Karan Joshi, approve the Q4 cloud spend, due 2026-10-02, open, 2 notes, both with meeting date 2026-09-30. T2 Priya Nair, share the Q4 roadmap draft, due 2026-10-02 (Friday after Wed 09-30), open, 1 note. |
| LT | A new fixture `2026-10-21-research-readout.md` (`# Meeting: Research readout`, `Date: 2026-10-21`, `Attendees: Lena Fischer, Meera Iyer`, `## Action items`, `- [ ] Lena to write up the findings from all twelve customer interviews, including quotes, pain points, feature requests and the pricing feedback from Orbit Labs and Acme by 2026-10-30`) | L1 Lena Fischer, task `write up the findings from all twelve customer interviews, including quotes, pain points, feature requests and the pricing feedback from Orbit Labs and Acme` (156 characters), due 2026-10-30, open. |

## Requirements

### Default listing and computed status

**LST-001** With no filter options, `list` shall show every item that is not orphaned, whatever its status (open, overdue and done).

- AC-LST-001.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then exactly the 8 items Q1 to Q8 are shown, including the done items Q1 and Q2, and the command exits with status 0.

**LST-002** An item whose stored `items.status` is `done` shall be shown with status `done`, regardless of its due date and of today.

- AC-LST-002.1: Given set QP is ingested, When `list --today 2026-12-01` is run, Then Q1 (due 2026-09-04, ticked on 09-15) shows status `done`, not `overdue`.
- AC-LST-002.2: Given set BM is ingested, When `list --today 2026-10-15` is run, Then B3 (no due date, ticked) shows status `done`.

**LST-003** An item that is not done and whose due date is strictly before today shall be shown with status `overdue`.

- AC-LST-003.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then Q3 (due 2026-09-03) and Q5 (due 2026-09-09) show status `overdue`.

**LST-004** An item that is not done and whose due date equals today shall be shown with status `open`, not `overdue`.

- AC-LST-004.1: Given set QP is ingested, When `list --today 2026-09-09` is run, Then Q5 (due 2026-09-09) shows status `open`.
- AC-LST-004.2: Given set AR is ingested, When `list --today 2026-10-15` is run, Then A3 (due 2026-10-15) shows `open`; When `list --today 2026-10-16` is run, Then A3 shows `overdue`.

**LST-005** An item that is not done and has no due date shall be shown with status `open` and shall never be `overdue`, whatever today is.

- AC-LST-005.1: Given set QP is ingested, When `list --today 2026-12-01` is run, Then Q6 and Q8 (no due date) show status `open`.
- AC-LST-005.2: Given set AR is ingested, When `list --today 2026-12-01` is run, Then A2 (unassigned, no due date) shows status `open`.

**LST-006** Each listed item shall have exactly one of the computed statuses `done`, `overdue`, `open`. (changed per D-55) For an orphaned item shown with `--include-orphaned`, the Status cell is that computed status followed by ` (orphaned)` (LST-034); the computed status itself is still exactly one of the three.

- AC-LST-006.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then every row's Status value is exactly one of `done`, `overdue`, `open`, and the rows are: Q1 `done`, Q2 `done`, Q3 `overdue`, Q4 `open`, Q5 `overdue`, Q6 `open`, Q7 `open`, Q8 `open`.

**LST-007** The computed status shall depend only on the stored item and the injected today (`--today`, defaulting to the system date when omitted); `list` shall not store any status and shall not modify the database.

- AC-LST-007.1: Given set QP is ingested, When `list --today 2026-09-02` is run and then `list --today 2026-09-10` is run, Then Q3 shows `open` in the first output and `overdue` in the second, and the database content (all tables) is identical before and after both runs.
- AC-LST-007.2: Given set QP is ingested, When `list` is run twice with the same `--today 2026-09-10`, Then the two outputs are byte-identical.

**LST-008** An invalid `--today` value (not a real date in `YYYY-MM-DD` form) shall be rejected as a usage error: an error message naming the bad value on stderr, nothing on stdout, exit status 2, and no items listed. (changed per D-25, D-26)

- AC-LST-008.1: Given set QP is ingested, When `list --today 2026-13-01` is run, Then stderr contains `2026-13-01`, stdout is empty (no table), and the exit status is 2.
- AC-LST-008.2: Given set QP is ingested, When `list --today 15/10/2026` is run, Then the same error behaviour occurs.

### --status filter

**LST-009** `--status open` shall show only items whose computed status is `open`.

- AC-LST-009.1: Given set QP is ingested, When `list --today 2026-09-10 --status open` is run, Then exactly Q4, Q6, Q7, Q8 are shown.

**LST-010** `--status done` shall show only items whose computed status is `done`.

- AC-LST-010.1: Given set QP is ingested, When `list --today 2026-09-10 --status done` is run, Then exactly Q1 and Q2 are shown.

**LST-011** `--status overdue` shall show only items whose computed status is `overdue`.

- AC-LST-011.1: Given set QP is ingested, When `list --today 2026-09-10 --status overdue` is run, Then exactly Q3 and Q5 are shown.
- AC-LST-011.2: Given set QP is ingested, When `list --today 2026-09-09 --status overdue` is run, Then only Q3 is shown (Q5 is due today, so open).

**LST-012** A `--status` value other than `open`, `done` or `overdue` shall be rejected as a usage error: an error message naming the allowed values on stderr, nothing on stdout, exit status 2, and no items listed. (changed per D-25, D-26)

- AC-LST-012.1: Given set QP is ingested, When `list --status closed` is run, Then stderr contains `open`, `done` and `overdue`, stdout is empty (no table), and the exit status is 2.

### --due-before filter

**LST-013** `--due-before D` shall show only items whose due date is strictly before D.

- AC-LST-013.1: Given set QP is ingested, When `list --today 2026-09-10 --due-before 2026-09-09` is run, Then exactly Q3 (2026-09-03), Q1 (2026-09-04) and Q2 (2026-09-08) are shown; Q5 (due 2026-09-09, equal to D) is not shown.

**LST-014** `--due-before` shall exclude items that have no due date.

- AC-LST-014.1: Given set QP is ingested, When `list --today 2026-09-10 --due-before 2099-12-31` is run, Then Q1, Q2, Q3, Q4, Q5, Q7 are shown and Q6 and Q8 (no due date) are not.

**LST-015** An invalid `--due-before` value (not a real date in `YYYY-MM-DD` form) shall be rejected as a usage error: an error message naming the bad value on stderr, nothing on stdout, exit status 2, and no items listed. (changed per D-25, D-26)

- AC-LST-015.1: Given set QP is ingested, When `list --due-before "next friday"` is run, Then stderr contains `next friday`, stdout is empty (no table), and the exit status is 2.
- AC-LST-015.2: Given set QP is ingested, When `list --due-before 2026-02-30` is run, Then the same error behaviour occurs.

### --owner filter

**LST-016** `--owner` given a person's full name shall show the items whose owner is resolved to that person.

- AC-LST-016.1: Given set QP is ingested, When `list --today 2026-09-10 --owner "Rahul Mehta"` is run, Then exactly Q2, Q5, Q8 are shown.

**LST-017** `--owner` given a first name that matches exactly one known person (`people`) shall behave as if that person's full name were given.

- AC-LST-017.1: Given set QP is ingested, When `list --today 2026-09-10 --owner Anita` is run, Then exactly Q3 and Q7 (Anita Desai) are shown.

**LST-018** `--owner` given a first name that matches two or more known people shall be rejected as a runtime error: an error message listing the candidate full names on stderr, nothing on stdout, exit status 1, and no items listed. (changed per D-25, D-26)

- AC-LST-018.1: Given set BM is ingested, When `list --owner Priya` is run, Then stderr names both `Priya Nair` and `Priya Shah`, stdout is empty (no table), and the exit status is 1.
- AC-LST-018.2: Given set SU is ingested, When `list --owner Rahul` is run, Then stderr names both `Rahul Mehta` and `Rahul Verma` and the exit status is 1.

**LST-019** `--owner` naming a person shall also show items with an ambiguous owner where that person is one of the candidates (`item_candidates`); such items keep their ambiguous owner display (LST-028).

- AC-LST-019.1: Given set BM is ingested, When `list --today 2026-10-15 --owner "Priya Shah"` is run, Then B1 is shown with Owner `Priya? (Priya Nair | Priya Shah)`.
- AC-LST-019.2: Given set BM is ingested, When `list --today 2026-10-15 --owner "Priya Nair"` is run, Then B1 is shown, with the same ambiguous Owner display.
- AC-LST-019.3: Given set SU is ingested, When `list --today 2026-10-15 --owner "Rahul Verma"` is run, Then S1 is shown and S2 is not.

**LST-020** Unassigned items shall never be matched by `--owner`.

- AC-LST-020.1: Given set AR is ingested, When `list --today 2026-10-15 --owner "Meera Iyer"` is run, Then A2 (`Someone to update the CRM notes`) is not shown.

### Combining filters

**LST-021** When several filter options are given, an item shall be shown only if it satisfies all of them (logical AND).

- AC-LST-021.1: Given set QP is ingested, When `list --today 2026-09-10 --owner "Rahul Mehta" --status overdue` is run, Then only Q5 is shown.
- AC-LST-021.2: Given set QP is ingested, When `list --today 2026-09-10 --status open --due-before 2026-09-18` is run, Then only Q7 (due 2026-09-17) is shown (Q4 is due on 2026-09-18, not before; Q6 and Q8 have no due date).
- AC-LST-021.3: Given set QP is ingested, When `list --today 2026-09-10 --owner Anita --status done` is run, Then no items are shown and the empty-result output of LST-032 is printed.

### Orphaned items

**LST-022** Orphaned items (`items.orphaned` = 1) shall not be shown unless `--include-orphaned` is given.

- AC-LST-022.1: Given set OR, When `list --today 2026-10-15` is run, Then S1 is shown and S2 is not.

**LST-023** With `--include-orphaned`, orphaned items that satisfy the other filters shall be shown, each marked `orphaned` in its Status cell (format: LST-034); non-orphaned rows carry no such marker. (changed per D-55)

- AC-LST-023.1: Given set OR, When `list --today 2026-10-15 --include-orphaned` is run, Then S2 is shown with Status `open (orphaned)`, and S1 is shown with Status `overdue` (due 2026-10-08) and no marker.
- AC-LST-023.2: Given set OR, When `list --today 2026-10-15 --include-orphaned --owner Anita` is run, Then S2 is shown with Status `open (orphaned)`.

### Output format

**LST-024** Output shall be an aligned text table with a header row and the columns, in this order: `ID`, `Owner`, `Task`, `Due`, `Status`, `Source`. Each column's values start at the same character position on every row.

- AC-LST-024.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then the first line contains the headers `ID`, `Owner`, `Task`, `Due`, `Status`, `Source` in that order, and for every row the Due value starts at the same character offset as the `Due` header.

**LST-025** The ID column shall show the item's stable integer `items.id`, the value accepted by `done <id>`.

- AC-LST-025.1: Given set QP is ingested, When `list --today 2026-09-10` is run twice with an `ingest` of the same folder in between, Then each item (identified by owner and task) shows the same ID in both outputs.

**LST-026** The Due column shall show the due date as `YYYY-MM-DD`, or `-` when the item has no due date.

- AC-LST-026.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then Q1 shows `2026-09-04`, Q5 shows `2026-09-09`, and Q6 and Q8 show `-`.
- AC-LST-026.2: Given set BC is ingested, When `list --today 2026-10-15` is run, Then C1 (`Karan to freeze invoice edits from 9 Oct`) shows Due `-`.

**LST-027** For an item with a resolved owner, the Owner column shall show the person's full name.

- AC-LST-027.1: Given set QP is ingested (the 09-08 occurrence of Q1 was written `Priya N.`), When `list --today 2026-09-10` is run, Then Q1 shows Owner `Priya Nair`.

**LST-028** For an item with an ambiguous owner, the Owner column shall show the raw first name followed by `?` and the candidate full names in parentheses separated by ` | `, in the order defined by LST-037. (changed per D-57)

- AC-LST-028.1: Given set BM is ingested, When `list --today 2026-10-15` is run, Then B1 shows Owner `Priya? (Priya Nair | Priya Shah)`.
- AC-LST-028.2: Given set SU is ingested, When `list --today 2026-10-15` is run, Then S1 shows Owner `Rahul? (Rahul Mehta | Rahul Verma)`.

**LST-029** For an unassigned item, the Owner column shall show `(unassigned)`.

- AC-LST-029.1: Given set AR is ingested, When `list --today 2026-10-15` is run, Then A2 shows Owner `(unassigned)`, Due `-`, Status `open`.

**LST-030** The Source column shall show the filename of the newest note (latest `notes.meeting_date`) that has an occurrence of the item, followed by ` +N` where N is the number of other distinct notes that also have an occurrence of it; when only one note mentions the item, no suffix is shown. (changed per D-55, D-56) Ties on the newest meeting date are broken by LST-036; an orphaned item shows `-` instead (LST-035).

- AC-LST-030.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then Q1 shows Source `2026-09-15-quote-portal-weekly.md +2`, Q2 shows `2026-09-08-quote-portal-weekly.md +1`, and Q3 shows `2026-09-01-quote-portal-kickoff.md`.
- AC-LST-030.2: Given set AR is ingested, When `list --today 2026-10-15` is run, Then A1 shows Source `2026-10-14-acme-renewal-wrapup.md +2`.
- AC-LST-030.3: Given set BC is ingested, When `list --today 2026-10-15` is run, Then C1 shows Source `2026-10-08-billing-go-no-go.md +1`.

**LST-031** Rows shall be sorted by due date ascending, items without a due date after all items with one, and ties (same due date, or both without one) by ID ascending.

- AC-LST-031.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then the rows appear in the order Q3 (2026-09-03), Q1 (2026-09-04), Q2 (2026-09-08), Q5 (2026-09-09), Q7 (2026-09-17), Q4 (2026-09-18), then Q6 and Q8 in ascending ID order.

**LST-032** When at least one item is shown, the table shall be followed by a count line stating the number of items shown (exact format: LST-033); when no item matches, `list` shall print `No items match.` instead of the table and exit with status 0. (changed per D-54)

- AC-LST-032.1: Given set QP is ingested, When `list --today 2026-09-10 --status overdue` is run, Then the output ends with the count line `2 items`.
- AC-LST-032.2: Given set QP is ingested, When `list --today 2026-09-10 --owner Meera --status done` is run, Then the output is `No items match.` and the exit status is 0.

### Output details (added from resolved questions)

**LST-033** The count line shall be `<N> items` when N is not 1 and `1 item` when N is 1, on its own line, preceded by one empty line after the last table row. (D-54)

- AC-LST-033.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then the last non-empty line of stdout is `8 items`, the line before it is empty, and the line before that is a table row.
- AC-LST-033.2: Given set QP is ingested, When `list --today 2026-09-10 --owner "Rahul Mehta" --status overdue` is run, Then the last non-empty line of stdout is `1 item` (singular), preceded by an empty line.

**LST-034** With `--include-orphaned`, the Status cell of an orphaned item shall be its computed status followed by ` (orphaned)`: `open (orphaned)`, `overdue (orphaned)` or `done (orphaned)`. The `--status` filter shall match the computed status without the marker. (D-55)

- AC-LST-034.1: Given set OX, When `list --today 2026-10-20 --include-orphaned` is run, Then A3 (due 2026-10-15) is shown with Status `overdue (orphaned)`.
- AC-LST-034.2: Given set OX, When `list --today 2026-10-15 --include-orphaned` is run, Then A3 is shown with Status `open (orphaned)`.
- AC-LST-034.3: Given set OX, When `list --today 2026-10-20 --include-orphaned --status overdue` is run, Then A3 is among the rows, with Status `overdue (orphaned)`; When `list --today 2026-10-20 --include-orphaned --status open` is run, Then A3 is not shown.
- AC-LST-034.4: Given set OR and `done <ID of S2>` has been run, When `list --today 2026-10-15 --include-orphaned --status done` is run, Then S2 is shown with Status `done (orphaned)` (see also DON-010).

**LST-035** The Source column of an orphaned item shall be `-`. (D-55)

- AC-LST-035.1: Given set OR, When `list --today 2026-10-15 --include-orphaned` is run, Then S2 shows Source `-` and S1 shows Source `2026-10-07-standup.md`.
- AC-LST-035.2: Given set OX, When `list --today 2026-10-15 --include-orphaned` is run, Then A3 shows Source `-`, and A4 still shows `2026-10-14-acme-renewal-wrapup.md +1`.

**LST-036** When two or more notes mentioning an item share the newest meeting date, the Source column shall name the one whose filename sorts first in ascending order; the ` +N` suffix still counts all other notes. (D-56)

- AC-LST-036.1: Given set TB is ingested, When `list --today 2026-10-01` is run, Then T1 shows Source `2026-09-30-finance-huddle.md +1` (not `2026-09-30-standup.md +1`), and T2 shows `2026-09-30-standup.md`.

**LST-037** In the ambiguous Owner display, the candidate full names shall be sorted alphabetically by full name, regardless of attendee order or ingest order. (D-57)

- AC-LST-037.1: Given set BM is ingested (its attendee line lists `Priya Shah` before `Priya Nair`), When `list --today 2026-10-15` is run, Then B1 shows Owner `Priya? (Priya Nair | Priya Shah)`.
- AC-LST-037.2: Given set SU is ingested, When `list --today 2026-10-15` is run, Then S1 shows Owner `Rahul? (Rahul Mehta | Rahul Verma)`.

**LST-038** Task and Owner values shall be shown in full, never truncated or wrapped, whatever their length and whatever the terminal width; each item occupies exactly one line and each column is as wide as its longest value (or header). (D-58)

- AC-LST-038.1: Given set LT is ingested, When `list --today 2026-10-22` is run with the environment variable `COLUMNS=40`, Then L1's row contains the full 156-character task text, is a single line, contains no `...` or `…`, and its Due value `2026-10-30` starts at the same character offset as the `Due` header.
- AC-LST-038.2: Given set BM is ingested, When `list --today 2026-10-15` is run, Then B1's Owner cell is the full `Priya? (Priya Nair | Priya Shah)` and every row's Task value starts at the same offset as the `Task` header.

### --owner name matching (added from resolved questions)

**LST-039** `--owner` matching shall be case-insensitive for full names, first names and the `First L.` form. (D-27)

- AC-LST-039.1: Given set QP is ingested, When `list --today 2026-09-10 --owner anita` is run, Then exactly Q3 and Q7 are shown.
- AC-LST-039.2: Given set QP is ingested, When `list --today 2026-09-10 --owner "RAHUL MEHTA"` is run, Then exactly Q2, Q5, Q8 are shown.
- AC-LST-039.3: Given set BM is ingested, When `list --owner priya` is run, Then the ambiguous-name error of LST-018 occurs (stderr names `Priya Nair` and `Priya Shah`, exit status 1).

**LST-040** `--owner` given `First L.` (first name, space, surname initial, period) shall match the one known person with that first name whose surname starts with that initial, and then behave as if that person's full name were given (including LST-019). A `First L.` that matches no known person is an unknown person (LST-042). (D-27, D-28)

- AC-LST-040.1: Given set AR is ingested, When `list --today 2026-10-15 --owner "Priya N."` is run, Then exactly A4 is shown, with Owner `Priya Nair`.
- AC-LST-040.2: Given set QP is ingested, When `list --today 2026-09-10 --owner "rahul m."` is run, Then exactly Q2, Q5, Q8 are shown.
- AC-LST-040.3: Given set BM is ingested, When `list --today 2026-10-15 --owner "Priya S."` is run, Then B1 is shown with Owner `Priya? (Priya Nair | Priya Shah)`.
- AC-LST-040.4: Given set QP is ingested, When `list --owner "Anita X."` is run, Then stderr contains `unknown person: Anita X.`, stdout is empty, and the exit status is 1.

**LST-041** `--owner` given a surname alone shall not be matched to anyone and shall be treated as an unknown person (LST-042). (D-27, D-28)

- AC-LST-041.1: Given set QP is ingested, When `list --owner Mehta` is run, Then stderr contains `unknown person: Mehta`, stdout is empty, and the exit status is 1.

**LST-042** `--owner` given a name that matches no known person, including a group or placeholder word (`Everyone`, `Team`, `Someone`, `TBD`), shall be rejected as a runtime error: `unknown person: <name>` on stderr (with the name as given), nothing on stdout, exit status 1. (D-28, D-25, D-26)

- AC-LST-042.1: Given set QP is ingested, When `list --owner Zoe` is run, Then stderr contains `unknown person: Zoe`, stdout is empty (no table, no `No items match.`), and the exit status is 1.
- AC-LST-042.2: Given set AR is ingested (A2 was written `Someone to update the CRM notes`), When `list --owner Someone` is run, Then stderr contains `unknown person: Someone`, stdout is empty, A2 is not listed, and the exit status is 1.
- AC-LST-042.3: Given set AR is ingested, When `list --owner TBD` is run, Then stderr contains `unknown person: TBD` and the exit status is 1.

### Exit codes, streams and database (added from resolved questions)

**LST-043** An unknown option, or an option missing its value, shall be rejected as a usage error: a message on stderr, nothing on stdout, exit status 2, and no items listed. (D-25, D-26)

- AC-LST-043.1: Given set QP is ingested, When `list --sort owner` is run, Then stderr is not empty, stdout is empty, and the exit status is 2.
- AC-LST-043.2: Given set QP is ingested, When `list --status` is run with no value, Then stderr is not empty, stdout is empty, and the exit status is 2.

**LST-044** A successful `list` that shows at least one item shall write the table and the count line to stdout and nothing to stderr. (D-26)

- AC-LST-044.1: Given set QP is ingested, When `list --today 2026-09-10` is run, Then stdout holds the header row, the 8 item rows and the count line `8 items`, stderr is empty, and the exit status is 0.

**LST-045** The global `--db PATH` option shall make `list` read the database at PATH. (D-29)

- AC-LST-045.1: Given set QP is ingested with `actiontrack --db <tmp>/qp.db ingest ...` and set BM with `actiontrack --db <tmp>/bm.db ingest ...`, When `actiontrack --db <tmp>/bm.db --today 2026-10-15 list` is run, Then exactly B1, B2, B3, B4 are shown; When `actiontrack --db <tmp>/qp.db --today 2026-09-10 list` is run, Then exactly Q1 to Q8 are shown.

**LST-046** Without `--db`, `list` shall read `actiontrack.db` in the current working directory. (D-29)

- AC-LST-046.1: Given an empty temporary directory T is the current working directory and set QP has been ingested there without `--db` (so `T/actiontrack.db` exists), When `list --today 2026-09-10` is run in T without `--db`, Then exactly Q1 to Q8 are shown.

**LST-047** When the database file (`--db PATH`, or the default) does not exist, `list` shall print `no database found; run 'actiontrack ingest <folder>' first` to stderr, print nothing to stdout, exit with status 1, and shall not create a database file. (D-30, D-25, D-26)

- AC-LST-047.1: Given an empty temporary directory T is the current working directory, When `list` is run without `--db`, Then stderr contains exactly `no database found; run 'actiontrack ingest <folder>' first`, stdout is empty, the exit status is 1, and `T/actiontrack.db` does not exist afterwards.
- AC-LST-047.2: Given `<tmp>/missing.db` does not exist, When `actiontrack --db <tmp>/missing.db list` is run, Then the same message and exit status 1 occur, and `<tmp>/missing.db` does not exist afterwards.

Already covered, no new requirement: exit 0 for a successful list including `No items match.` (D-25, OQ-11) is stated by LST-001 (AC-LST-001.1) and LST-032 (AC-LST-032.2).

## Resolved questions

All answered 2026-12-01 with the recommended option (see `open-questions.md`; D-(24+n) = Q-n). These answers are binding on this spec.

| Local | Q / D | Answer | Requirements |
|---|---|---|---|
| OQ-1 | Q-04 / D-28 | `--owner` with an unknown name or a group word (`Zoe`, `Someone`): exit 1 with `unknown person: <name>` on stderr. | LST-042 (also LST-040, LST-041) |
| OQ-2 | Q-03 / D-27 | `--owner` matching is case-insensitive and accepts the full name, a unique first name or `First L.`. | LST-039, LST-040, LST-041 |
| OQ-3 | Q-30 / D-54 | The count line is `8 items` / `1 item`, on its own line after a blank line. | LST-033 (LST-032 changed) |
| OQ-4 | Q-31 / D-55 | With `--include-orphaned`, the orphaned marker is shown in the Status column: `open (orphaned)` / `done (orphaned)` / `overdue (orphaned)`. | LST-034 (LST-006, LST-023 changed) |
| OQ-5 | Q-31 / D-55 | Source for an orphaned item is `-`. | LST-035 (LST-030 changed) |
| OQ-6 | Q-32 / D-56 | Source tie-break: when two notes share the newest meeting date, the first by filename ascending is shown. | LST-036 (LST-030 changed) |
| OQ-7 | Q-33 / D-57 | Ambiguous candidates are shown alphabetically by full name: `Priya? (Priya Nair \| Priya Shah)`. | LST-037 (LST-028 changed) |
| OQ-8 | Q-34 / D-58 | No truncation or wrapping of Task or Owner. | LST-038 |
| OQ-9 | Q-01, Q-02 / D-25, D-26 | Bad `--status`, bad date or unknown option is exit 2. Ambiguous or unknown `--owner` is exit 1. Errors go to stderr and the table to stdout. | LST-043, LST-044 (LST-008, LST-012, LST-015, LST-018 changed) |
| OQ-10 | Q-06 / D-30 | No DB file: exit 1 `no database found; run 'actiontrack ingest <folder>' first`. No empty DB is created. | LST-045, LST-046, LST-047 |
| OQ-11 | Q-01 / D-25 | Exit 0 for a successful list, including `No items match.`. | Already covered by LST-001, LST-032 |

### Original wording of the questions

- OQ-1: `--owner` with a name that matches no known person (e.g. `--owner Zoe`, or a group word such as `--owner Someone`): error with non-zero exit, or empty result `No items match.` with exit 0?
- OQ-2: Is `--owner` matching case-insensitive (`--owner anita`, `--owner "priya nair"`), as name resolution in ingest is? Options: case-insensitive (consistent with ingest) or exact.
- OQ-3: Exact wording of the count line (e.g. `8 items`, `1 item` singular) and whether it goes on its own line after a blank line.
- OQ-4: Where the `orphaned` marker appears: in the Status column (e.g. `open (orphaned)`), in the Source column, or as an extra column shown only with `--include-orphaned`.
- OQ-5: Source column for an orphaned item, which by definition has no remaining occurrences in any note: `-`, or the last note that mentioned it (requires keeping that reference)?
- OQ-6: Tie-break for the Source column when two notes with the same newest meeting date mention the item (e.g. `2026-09-30-q4-offsite.md` and `2026-09-30-standup.md`): by filename ascending, or something else?
- OQ-7: Order of candidate names inside the ambiguous display (`Priya? (Priya Nair | Priya Shah)`): alphabetical by full name (as in the example) or another order?
- OQ-8: Whether long Task (or Owner) values are truncated or wrapped to keep the table readable, and at what width.
- OQ-9: Specific non-zero exit code values for invalid options (bad date, bad status, ambiguous owner); whether error messages go to stderr (ingest sends problems to stderr; not decided for list).
- OQ-10: Behaviour when the database does not exist or `ingest` has never been run: `No items match.` with exit 0, or an error telling the user to run `ingest` first? (Also depends on the undecided DB location / `--db` option.)
- OQ-11: Exit status 0 for a successful list, including an empty result, is assumed by analogy with followup ("nothing open: message, exit 0"); please confirm.

**LST-048** `list` shall write `No items match.` to stdout (exit 0), and shall exit 2 for a usage error even when the database is also missing. (D-65, D-67, D-26)
- AC-LST-048.1: Given no database file exists, When `list --status closed` is run, Then the exit status is 2 and stderr holds the usage error, not `no database found ...`.
- AC-LST-048.2: Given a database where no item matches the filters, When `list` is run, Then stdout is `No items match.` and stderr is empty (changed per D-65, clarifies AC-LST-032.2).

## Resolved follow-up questions

- LST-OQ-12 -> D-65 -> `No items match.` goes to stdout (exit 0).
- LST-OQ-13 -> D-68 -> `First L` without the full stop is accepted, same as `First L.`.
- LST-OQ-14 -> D-67 -> usage error (exit 2) wins over missing DB (exit 1), which wins over name lookup (exit 1).
