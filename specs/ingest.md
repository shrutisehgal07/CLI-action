# Ingest specification

`actiontrack ingest <folder> [--people people.csv]` reads every markdown meeting note in a folder tree, finds the action items in each note, works out who owns each item and when it is due, and stores them so that `list`, `done` and `followup` can work on them. It skips and reports files it cannot use, never crashes on a bad file, and can be re-run on the same folder any number of times without duplicating items or reopening finished ones.

This spec says what `ingest` must do. What is stored (entities, fields, the duplicate key, merge rules, IDs, orphaning) is defined in `specs/data-model.md`; this spec refers to those rules by description. Requirement IDs use the prefix `ING-`; test cases live in `tests/ingest/Test.md`.

## Conventions

- Sample notes are the 36 files in the sample folder (copied to `tests/fixtures/notes/`). "The sample folder" means all of them. Line numbers are 1-based line numbers in the file.
- An "inline fixture" is a small new note file created for the test; its content is quoted in the AC. Sample files are never edited; a "modified copy" is a new fixture file with the stated change.
- Unless an AC says otherwise: the database starts empty (a fresh `--db` path), the command is run with `--today 2026-10-15`, and no `--people` option is given. Ingest results never depend on `--today` (ING-079).
- Exit codes follow D-25: `0` success, `1` runtime error, `2` usage error. Results go to stdout; errors, warnings and notices go to stderr (D-26).
- Weekdays of dates used in sections 13 onwards: 2026-10-04 Sun, 2026-10-09 Fri, 2026-10-10 Sat, 2026-10-11 Sun, 2026-10-27 Tue, 2026-10-28 Wed, 2026-10-29 Thu, 2026-10-30 Fri, 2026-11-06 Fri, 2026-12-28 Mon.
- "Status" in this spec is the stored status (`open` or `done`). `overdue` is computed by `list`/`followup`, never by ingest.
- Owner names in expected results are full names: Priya Nair, Priya Shah, Rahul Mehta, Rahul Verma, Anita Desai, Sam Okafor, Karan Joshi, Meera Iyer, Lena Fischer.

### Calendar used in the examples (September to October 2026)

| Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|
| | 09-01 | 09-02 | 09-03 | 09-04 | 09-05 | 09-06 |
| 09-07 | 09-08 | 09-09 | 09-10 | 09-11 | 09-12 | 09-13 |
| 09-14 | 09-15 | 09-16 | 09-17 | 09-18 | 09-19 | 09-20 |
| 09-21 | 09-22 | 09-23 | 09-24 | 09-25 | 09-26 | 09-27 |
| 09-28 | 09-29 | 09-30 | 10-01 | 10-02 | 10-03 | 10-04 |
| 10-05 | 10-06 | 10-07 | 10-08 | 10-09 | 10-10 | 10-11 |
| 10-12 | 10-13 | 10-14 | 10-15 | 10-16 | 10-17 | 10-18 |
| 10-19 | 10-20 | 10-21 | 10-22 | 10-23 | 10-24 | 10-25 |
| 10-26 | 10-27 | 10-28 | 10-29 | 10-30 | 10-31 | |

## 1. Command and file discovery

**ING-001** The `ingest` command shall take exactly one positional argument, the folder to read, and shall accept an optional `--people <file>` option and the global `--today YYYY-MM-DD` and `--db PATH` options (changed per D-29: `--db` added, see ING-092).

- AC-ING-001.1: Given the sample folder, When `ingest <sample folder>` is run, Then the command completes and stores items.
- AC-ING-001.2: Given no folder argument, When `ingest` is run, Then it prints a usage error to stderr, exits with code 2 and stores nothing (changed per D-25: exit code fixed at 2).

**ING-002** Ingest shall read every file whose extension is `.md` (case-insensitive) in the given folder and in all of its subfolders, at any depth.

- AC-ING-002.1: Given the sample folder, When ingest runs, Then all 35 `.md` files are considered (32 ingested, 3 skipped as malformed, see ING-006 to ING-008).
- AC-ING-002.2: Given a folder containing `2026-09-02-standup.md` at the top level and a copy of `2026-09-03-billing-migration-sync.md` in a subfolder `archive/`, When ingest runs, Then items from both files are stored (e.g. `Sam to share the VPN guide` and `Karan to export last quarter invoices by 10 Sep`).
- AC-ING-002.3: Given a copy of `2026-09-02-standup.md` renamed to `2026-09-02-standup.MD`, When ingest runs, Then its two items are stored.

**ING-003** Files with any other extension shall not be read and shall not be reported as malformed notes.

- AC-ING-003.1: Given the sample folder, When ingest runs, Then nothing from `2026-09-19-offsite-draft.txt` is stored (no item `Book the venue`) and that file does not appear in the skipped-files list of the report.

**ING-004** Each stored note shall be identified by its path relative to the ingested folder.

- AC-ING-004.1: Given AC-ING-002.2, When the stored notes are read, Then the subfolder note's path is `archive/2026-09-03-billing-migration-sync.md` (relative, including the subfolder) and the top-level note's path is `2026-09-02-standup.md`.

## 2. Reading files and malformed notes

**ING-005** Note files shall be read as UTF-8 text. CRLF and LF line endings shall be treated the same, and no carriage-return character shall appear in any stored text.

- AC-ING-005.1: Given `2026-10-02-finance-sync.md` (CRLF line endings), When ingested, Then four items are found from lines 9 to 12, and the item from line 12 has task `prepare the board finance slide` (no trailing CR), owner Karan Joshi, due 2026-10-12.
- AC-ING-005.2: Given `2026-10-02-finance-sync.md`, When ingested, Then its attendees are exactly Karan Joshi, Sam Okafor, Meera Iyer (no trailing CR on `Meera Iyer`).

**ING-006** Non-ASCII characters in a valid UTF-8 note shall be preserved in stored text and shall not cause the note to be skipped.

- AC-ING-006.1: Given `2026-10-02-finance-sync.md` line 10 `* [ ] Sam to cut cloud costs by 10% — proposal by 2026-10-09`, When ingested, Then the stored task contains the em dash character unchanged (task `cut cloud costs by 10% — proposal`, see ING-054).

**ING-007** A `.md` file whose bytes are not valid UTF-8, or that contains NUL bytes, or that cannot be read at all, shall be skipped as malformed with a reason, and nothing from it shall be stored.

- AC-ING-007.1: Given `scratch.md` (starts with bytes `00 01 02 FF FE`, contains NUL bytes and PNG bytes), When the sample folder is ingested, Then no note and no item from `scratch.md` is stored, and the report lists `scratch.md` as skipped with a reason stating it is not valid UTF-8 text / corrupt.

**ING-008** A `.md` file that is empty or contains only whitespace shall be skipped as malformed with a reason.

- AC-ING-008.1: Given `2026-09-09-notes-final-v2.md` (0 bytes), When the sample folder is ingested, Then it is listed as skipped with a reason stating it is empty, and nothing from it is stored.
- AC-ING-008.2: Given an inline fixture `2026-09-30-blank.md` containing only three blank lines and spaces, When ingested, Then it is skipped with the reason "empty".

**ING-009** A `.md` file for which no meeting date can be determined (ING-014, ING-015) shall be skipped as malformed with a reason, and none of its lines shall be stored as items.

- AC-ING-009.1: Given `untitled.md` (no header, no date, no attendees, no date in the file name; contains `- [ ] Sam to chase the vendor` and `- [ ] Priya to send the slides by Friday`), When the sample folder is ingested, Then it is listed as skipped with a reason stating no meeting date was found, and neither item is stored.

**ING-010** Skipping a malformed file shall not stop ingest: all other files in the folder shall still be processed in the same run.

- AC-ING-010.1: Given the sample folder (which contains `scratch.md`, `2026-09-09-notes-final-v2.md` and `untitled.md`), When ingest runs, Then all 32 valid notes are stored and the command does not crash or abort.

**ING-011** A valid note (readable, non-empty, with a meeting date) that contains no action items shall be stored as a note with zero items and shall not be reported as malformed.

- AC-ING-011.1: Given an inline fixture `2026-10-16-retro.md` with `# Meeting: Retro`, `Date: 2026-10-16`, `Attendees: Sam Okafor` and a `## Discussion` paragraph but no item lines, When ingested, Then a note is stored for it with zero occurrences and it is not in the skipped list.

## 3. Note header

**ING-012** Ingest shall read the header-line format: a `# Meeting: <title>` line giving the title, a `Date:` line giving the meeting date and an `Attendees:` line giving a comma-separated list of full names.

- AC-ING-012.1: Given `2026-09-01-quote-portal-kickoff.md`, When ingested, Then the note's title is `Quote portal kickoff`, meeting date 2026-09-01 (date source `header`) and attendees Priya Nair, Rahul Mehta, Anita Desai, Sam Okafor.
- AC-ING-012.2: Given `2026-09-21-incident-review.md` (`# Meeting: Incident review: billing double-charge`), When ingested, Then the title is `Incident review: billing double-charge` (text after the first `Meeting: ` kept whole).

**ING-013** Ingest shall read YAML front matter: a block opened by a first line `---` and closed by the next `---` line, with keys `title`, `date` and `attendees` given as a bracketed list `[A, B]` or as a YAML block list (changed per D-53: block lists added, see ING-091). Front matter lines shall never be treated as items.

- AC-ING-013.1: Given `2026-09-16-standup.md`, When ingested, Then title `Team standup`, meeting date 2026-09-16 (date source `front_matter`), attendees Anita Desai, Lena Fischer, Meera Iyer, and two items (Lena Fischer `draft the case study outline` due 2026-09-21; Meera Iyer `update the pipeline sheet` due 2026-09-18).
- AC-ING-013.2: Given `2026-09-30-standup.md`, When ingested, Then attendees Priya Nair, Sam Okafor, Karan Joshi, and the line `- [ ] Priya to share the Q4 roadmap draft by Friday` resolves to Priya Nair, due 2026-10-02.

**ING-014** The meeting date shall be parsed from the `Date:` line or front matter `date:` value in any of these forms: ISO `YYYY-MM-DD`; `D Month YYYY` (full month name); `Weekday, D Month YYYY`.

| File | Date value | Meeting date |
|---|---|---|
| `2026-09-01-quote-portal-kickoff.md` | `2026-09-01` | 2026-09-01 |
| `2026-09-09-qa-standup.md` | `9 September 2026` | 2026-09-09 |
| `2026-09-14-onboarding-flow-design.md` | `Monday, 14 September 2026` | 2026-09-14 |
| `2026-09-30-standup.md` | front matter `date: 2026-09-30` | 2026-09-30 |

- AC-ING-014.1: Given each file in the table, When ingested, Then the stored meeting date is the value in the last column and the date source is `header` (or `front_matter` for `2026-09-30-standup.md`).

**ING-015** When the note has no `Date:`/`date:` value, or the value cannot be parsed under ING-014, the meeting date shall be taken from an ISO date `YYYY-MM-DD` at the start of the file name, the date source shall be `filename`, the note shall be ingested, and a warning shall be reported.

- AC-ING-015.1: Given `2026-10-03-sales-pipeline.md` (`Date: sometime last week`), When ingested, Then the meeting date is 2026-10-03, the date source is `filename`, its two items are stored (Meera Iyer `chase Orbit Labs` due 2026-10-09; Lena Fischer `clean up duplicate leads`, no due date), and the report contains a warning naming the file, the unparseable value `sometime last week` and the fallback date 2026-10-03.
- AC-ING-015.2: Given an inline fixture `2026-10-20-sync.md` with `# Meeting: Sync`, no `Date:` line and the item `- [ ] Sam to send the notes by Friday`, When ingested, Then the meeting date is 2026-10-20 (Tuesday) from the file name, the item is due 2026-10-23, and a fallback warning is reported.

**ING-016** When a parseable `Date:`/`date:` value is present, it shall be used even if the file name starts with a different date, and no fallback warning shall be reported.

- AC-ING-016.1: Given an inline fixture `2026-10-20-moved.md` with `Date: 2026-10-21`, When ingested, Then the meeting date is 2026-10-21 with date source `header`.

**ING-017** Attendee names shall be trimmed of surrounding whitespace, blank entries ignored, and each attendee recorded against the note and added to the known people (one person per distinct full name).

- AC-ING-017.1: Given the sample folder, When ingested, Then exactly nine people are known: Priya Nair, Rahul Mehta, Anita Desai, Sam Okafor, Karan Joshi, Rahul Verma, Priya Shah, Meera Iyer, Lena Fischer.
- AC-ING-017.2: Given `2026-09-30-q4-offsite.md`, When ingested, Then the note has all nine of those people as attendees.

**ING-018** A note without an attendee list shall be ingested normally with no attendees.

- AC-ING-018.1: Given `2026-09-23-standup.md` (header and `Date: 2026-09-23` but no `Attendees:` line), When ingested, Then the note is stored with no attendees and its two items are stored (owners resolved per ING-036).

## 4. What is an action item

**ING-019** A line shall be an action item when, after optional leading indentation, it starts with a list marker `-`, `*` or `+`, a space, and a checkbox `[ ]`, `[x]` or `[X]`, followed by text, with or without a space after `]` (changed per D-44, see ING-080). A checkbox with any other mark, such as `[-]` or `[~]`, does not make an item (changed per D-53, see ING-091).

- AC-ING-019.1: Given `2026-10-02-finance-sync.md`, When ingested, Then line 9 (`- [X] ...`), line 10 (`* [ ] ...`), line 11 (`+ [ ] ...`) and line 12 (`- [ ] ...`) each produce an item.
- AC-ING-019.2: Given `2026-09-30-q4-offsite.md` lines 11 (`* [ ] Lena to run the customer survey, results due 15 October`) and 12 (`+ [ ] Sam to propose the on-call rotation by mid-October`), When ingested, Then both are items (Lena Fischer due 2026-10-15; Sam Okafor due 2026-10-15).

**ING-020** Indented (nested) checkbox lines shall be items in their own right, independent of the line they are nested under.

- AC-ING-020.1: Given `2026-09-30-q4-offsite.md` line 10 `  - [ ] Karan to validate targets against the budget by Oct 5th`, When ingested, Then an item is stored with owner Karan Joshi, task `validate targets against the budget`, due 2026-10-05, separate from the line 9 Meera item.

**ING-021** Item lines shall be recognised anywhere in the note body, not only under an `## Action items` heading.

- AC-ING-021.1: Given `2026-09-30-q4-offsite.md`, When ingested, Then items are found under `## Morning: where we are` (lines 9 to 12) and `## Afternoon: people and process` (lines 16 to 18, table row line 22, ACTION line 24): nine occurrences in total from this note (owners of lines 16 to 18 per ING-033 and ING-035).

**ING-022** A line whose text (after optional indentation) starts with `ACTION:`, in any letter case (changed per D-53, see ING-091), shall be an action item; the text after `ACTION:` is parsed for owner, task and due date like a checkbox line, and the item is always open.

- AC-ING-022.1: Given `2026-09-30-q4-offsite.md` line 24 `ACTION: Karan to circulate the offsite summary tomorrow`, When ingested, Then an item is stored with owner Karan Joshi, task `circulate the offsite summary`, due 2026-10-01, status open, occurrence form `action_line`.

**ING-023** A markdown table whose header row has the columns `Owner`, `Action`, `Due` (matched case-insensitively, in any column order; changed per D-53, see ING-091) shall yield one action item per data row (owner from the Owner cell, task from the Action cell, due date from the Due cell per ING-052). The header row and the separator row (`|---|---|---|`) shall not be items. Table rows are always open.

- AC-ING-023.1: Given `2026-09-30-q4-offsite.md` lines 20 to 22, When ingested, Then exactly one item comes from the table: owner Anita Desai, task `Refresh the brand kit`, due 2026-10-09, status open, form `table_row`; no item has owner text `Owner` or task `Action`.

**ING-024** Lines inside a blockquote (first non-blank character `>`) shall never be items, and ignoring them shall not hide items elsewhere in the same note.

- AC-ING-024.1: Given `2026-09-21-incident-review.md`, When ingested, Then line 9 `> - [ ] Karan to refund affected customers by Friday` produces no occurrence; exactly one Karan Joshi item `refund affected customers` exists, its only occurrence is line 17, and it has no due date (the quoted `by Friday` is not used).
- AC-ING-024.2: Given the same file, When ingested, Then exactly four occurrences are stored for it (lines 14, 15, 16, 17).

**ING-025** Lines inside a fenced code block (from a line starting with three backticks to the next such line, or the same with `~~~`) shall never be items (changed per D-53: `~~~` fences added; an unclosed fence, see ING-091).

- AC-ING-025.1: Given `2026-10-09-security-review.md`, When ingested, Then line 10 `- [ ] Owner to remediate finding by <date>` produces no item (no unassigned item with owner text `Owner`, no task `remediate finding`).

**ING-026** Text inside an HTML comment (`<!--` to `-->`, on one line or across several lines) shall never be an item (changed per D-53: an unclosed comment, see ING-091).

- AC-ING-026.1: Given `2026-10-09-security-review.md`, When ingested, Then line 13 `<!-- - [ ] Sam to buy hardware tokens for everyone by Friday ... -->` produces no item, and the note yields exactly the four items on lines 18 to 21.
- AC-ING-026.2: Given an inline fixture `2026-10-21-sync.md` (valid header) with the lines `<!--`, `- [ ] Sam to order laptops`, `-->`, `- [ ] Sam to order chairs`, When ingested, Then only `order chairs` is stored.

**ING-027** Checkbox-like text that is not at the start of a line (after indentation) shall not be an item, and plain prose lines shall not be items even if they name a person and a verb.

- AC-ING-027.1: Given an inline fixture `2026-10-22-sync.md` (valid header) with the prose line `We said - [ ] Sam to fix it, but nobody agreed.`, When ingested, Then no item is stored from that line.
- AC-ING-027.2: Given `2026-09-30-q4-offsite.md` line 6 (prose containing `someone has to own the plan`), When ingested, Then no item is stored from it.

**ING-028** A checkbox `[x]` or `[X]` shall mark the occurrence as checked (done); `[ ]` shall mark it unchecked (open).

- AC-ING-028.1: Given `2026-09-08-quote-portal-weekly.md` line 12 `- [x] Rahul to set up the staging environment`, When ingested, Then the occurrence is checked.
- AC-ING-028.2: Given `2026-10-02-finance-sync.md` line 9 `- [X] Karan to approve the Q4 cloud spend`, When ingested, Then the occurrence is checked (uppercase X).
- AC-ING-028.3: Given `2026-10-09-security-review.md` line 21 `- [x] Karan to revoke access for the two ex-contractors` (only occurrence), When ingested, Then a Karan Joshi item `revoke access for the two ex-contractors` is stored with status done.

## 5. Owner parsing

**ING-029** For checkbox and `ACTION:` lines, the owner text shall be the text before the first ` to ` (case-insensitive), and the task text shall start after it. A line with no ` to ` and no `@name:` has no owner text (changed per D-43, see ING-080).

- AC-ING-029.1: Given `2026-09-01-quote-portal-kickoff.md` line 9 `- [ ] Priya to send the revised quote to Acme by Friday`, When ingested, Then the owner text is `Priya` and the task is `send the revised quote to Acme` (the second ` to ` stays in the task).

**ING-030** The form `@name: task` shall give the owner `name`, matched like a bare first name, case-insensitively.

- AC-ING-030.1: Given `2026-09-18-design-review.md` line 11 `- [ ] @anita: audit colour contrast on the dashboard by Mon`, When ingested, Then owner Anita Desai (owner text `@anita`), task `audit colour contrast on the dashboard`, due 2026-09-21.

**ING-031** Owner text of the form `A & B` shall produce one item per owner, each with the same task and due date, each linked to the same note line, and each owner resolved independently.

- AC-ING-031.1: Given `2026-09-18-design-review.md` line 12 `- [ ] Anita & Rahul to agree on the component API by Wednesday` (meeting Fri 2026-09-18, attendees Anita Desai, Rahul Mehta, Priya Nair, Lena Fischer), When ingested, Then two items exist with task `agree on the component API`, due 2026-09-23: one owned by Anita Desai, one by Rahul Mehta, each with an occurrence at line 12.

**ING-032** Owner text of the form `Name (with Helper)` shall have owner `Name` only; the parenthesised helper text shall be kept as the occurrence's helper note and shall not be an owner or candidate.

- AC-ING-032.1: Given `2026-09-18-design-review.md` line 13 `- [ ] Lena (with Priya) to collect user feedback on the prototype by 2026-09-25`, When ingested, Then one item: owner Lena Fischer, task `collect user feedback on the prototype`, due 2026-09-25, occurrence helper note `with Priya`; no item is created for Priya from this line.

**ING-033** Owner text that is one of the words `Everyone`, `Team`, `Someone`, `TBD` or `Owner` (case-insensitive) shall make the item unassigned, with the raw owner text kept.

| File | Line | Owner text | Task | Due |
|---|---|---|---|---|
| `2026-09-10-acme-renewal-prep.md` | 12 | `Someone` | `update the CRM notes` | none |
| `2026-09-18-design-review.md` | 14 | `Everyone` | `review the prototype before the next review` | none |
| `2026-09-18-design-review.md` | 15 | `TBD` | `write the design-system changelog` | none |
| `2026-09-30-q4-offsite.md` | 18 | `Everyone` | `submit their Q4 goals` | 2026-10-07 |
| `2026-10-01-quote-portal-weekly.md` | 12 | `Team` | `decide on the launch date` | none |

- AC-ING-033.1: Given each line in the table, When ingested, Then the item is unassigned with the owner text, task and due date shown.
- AC-ING-033.2: Given an inline fixture `2026-10-23-audit.md` (valid header, attendees `Sam Okafor`) with `- [ ] Owner to remediate finding by 2026-10-30` outside any code block, When ingested, Then the item is unassigned with owner text `Owner`, task `remediate finding`, due 2026-10-30.

**ING-034** A bare first name shall be resolved case-insensitively against the meeting's attendees first: if exactly one attendee has that first name, the owner is that person.

| File | Line | Owner text | Resolved owner |
|---|---|---|---|
| `2026-09-01-quote-portal-kickoff.md` | 9 | `Priya` | Priya Nair |
| `2026-09-03-billing-migration-sync.md` | 11 | `Priya` | Priya Shah |
| `2026-09-02-standup.md` | 9 | `Rahul` | Rahul Mehta |
| `2026-09-14-onboarding-flow-design.md` | 11 | `Rahul` | Rahul Verma |
| `2026-09-17-billing-migration-sync.md` | 12 | `Rahul` | Rahul Verma |

- AC-ING-034.1: Given each line in the table, When ingested, Then the item's owner is resolved to the person in the last column.

**ING-035** If two or more of the meeting's attendees share the first name, the owner shall be ambiguous, with every matching attendee stored as a candidate; ingest shall never pick one.

| File | Line | Owner text | Candidates |
|---|---|---|---|
| `2026-09-17-billing-migration-sync.md` | 9 | `Priya` | Priya Nair, Priya Shah |
| `2026-09-30-q4-offsite.md` | 16 | `Priya` | Priya Nair, Priya Shah |
| `2026-09-30-q4-offsite.md` | 17 | `Rahul` | Rahul Mehta, Rahul Verma |
| `2026-10-07-standup.md` | 9 | `Rahul` | Rahul Mehta, Rahul Verma |
| `2026-10-08-billing-go-no-go.md` | 9 | `Priya` | Priya Nair, Priya Shah |

- AC-ING-035.1: Given each line in the table, When ingested, Then the item is ambiguous with exactly the candidates shown and no resolved owner.
- AC-ING-035.2: Given `2026-10-07-standup.md` line 9 `- [ ] Rahul to review Anita's PR by tomorrow`, When ingested, Then the ambiguous item has task `review Anita's PR` and due 2026-10-08.

**ING-036** If the meeting has no attendees, or no attendee has that first name, the name shall be resolved against all known people (people from every note's attendee list in the folder being ingested, people already stored, and people from the people file): exactly one match resolves; two or more make the owner ambiguous with those candidates.

- AC-ING-036.1: Given the sample folder, When ingested, Then `2026-09-23-standup.md` line 9 `- [ ] Sam to rotate the staging credentials` is resolved to Sam Okafor.
- AC-ING-036.2: Given the sample folder, When ingested, Then `2026-09-23-standup.md` line 8 `- [ ] Rahul to rebase the feature branch by Thursday` is ambiguous with candidates Rahul Mehta and Rahul Verma, due 2026-09-24.
- AC-ING-036.3: Given an inline fixture `2026-10-24-sync.md` with `Date: 2026-10-24`, `Attendees: Meera Iyer` and the line `- [ ] Karan to send the invoice`, ingested together with `2026-09-02-standup.md` and `2026-09-03-billing-migration-sync.md`, When ingested, Then the item is resolved to Karan Joshi (no attendee is called Karan; exactly one known person is).

**ING-037** If no attendee and no known person has the name, the item shall be unassigned with the raw owner text kept, and an unknown-owner warning shall be reported (changed per D-49: warning added, see ING-086).

- AC-ING-037.1: Given an inline fixture `2026-10-25-sync.md` (valid header, attendees `Sam Okafor`) with `- [ ] Jordan to book the room by Friday`, ingested into an otherwise empty database, When ingested, Then the item is unassigned, owner text `Jordan`, task `book the room`, due 2026-10-30.

**ING-038** Owner text `First I.` (first name plus a surname initial, with or without the period) shall be resolved like a bare first name, but only people whose surname starts with that initial (case-insensitive) match.

- AC-ING-038.1: Given `2026-09-29-billing-cutover-planning.md` (both Priyas attend), When ingested, Then line 9 `Priya S.` resolves to Priya Shah (task `run the invoice rounding tests`, due 2026-10-01) and line 10 `Priya N.` resolves to Priya Nair (task `notify customers about the maintenance window`, due 2026-10-05).
- AC-ING-038.2: Given `2026-09-08-quote-portal-weekly.md` line 9 `Priya N.`, When ingested, Then the owner is Priya Nair.

**ING-039** Owner resolution shall not depend on the order in which files are read: the set of known people used for the fallback (ING-036) shall include the attendees of every valid note in the run.

- AC-ING-039.1: Given a folder containing only `2026-09-23-standup.md` and `2026-10-07-standup.md`, When ingested, Then `Rahul to rebase the feature branch` in `2026-09-23-standup.md` is ambiguous (Rahul Mehta, Rahul Verma) even though `2026-10-07-standup.md` sorts after it.

## 6. Due dates

**ING-040** A due date shall be recognised only when the marker word `by`, `due` or `on` is followed by a phrase that parses as a date under ING-043 to ING-049. A marker followed by text that does not parse shall give no due date from that marker, and the text stays in the task.

- AC-ING-040.1: Given `2026-10-06-quote-portal-weekly.md` line 10 `- [ ] Meera to demo the portal to Acme on 2026-10-14`, When ingested, Then due 2026-10-14, task `demo the portal to Acme`.
- AC-ING-040.2: Given `2026-10-13-quote-portal-weekly.md` line 12 `- [ ] Meera to follow up on the demo`, When ingested, Then no due date and task `follow up on the demo`.
- AC-ING-040.3: Given `2026-10-02-finance-sync.md` line 10 `* [ ] Sam to cut cloud costs by 10% — proposal by 2026-10-09`, When ingested, Then `by 10%` gives no date and the due date is 2026-10-09.
- AC-ING-040.4: Given `2026-09-30-q4-offsite.md` line 11 `... results due 15 October`, When ingested, Then due 2026-10-15.

**ING-041** A trailing bare `today`, `tomorrow`, `EOD` or `EOD tomorrow` at the end of the item text shall be recognised as a due phrase without a marker word.

- AC-ING-041.1: Given `2026-09-30-q4-offsite.md` line 24 `ACTION: Karan to circulate the offsite summary tomorrow` (meeting 2026-09-30), When ingested, Then due 2026-10-01.

**ING-042** The words `from`, `for` and `before` shall never introduce a due date, and the text after them stays in the task.

| File | Line | Text | Due | Task keeps |
|---|---|---|---|---|
| `2026-09-29-billing-cutover-planning.md` | 12 | `Karan to freeze invoice edits from 9 Oct` | none | `freeze invoice edits from 9 Oct` |
| `2026-09-29-billing-cutover-planning.md` | 11 | `Sam to schedule cutover for Saturday 10 Oct` | none | `schedule cutover for Saturday 10 Oct` |
| `2026-10-14-acme-renewal-wrapup.md` | 10 | `Lena to schedule the quarterly business review for November` | none | `schedule the quarterly business review for November` |
| `2026-09-03-billing-migration-sync.md` | 12 | `Sam to snapshot the production DB before cutover` | none | `snapshot the production DB before cutover` |

- AC-ING-042.1: Given each line in the table, When ingested, Then the item has no due date and the task shown.

**ING-043** Explicit dates shall resolve to the date given, taking the year from the meeting date, except that a date written without a year rolls over to the next year when the meeting's year would put it more than 6 months before the meeting (changed per D-48, see ING-084). Accepted forms: ISO `YYYY-MM-DD` (year as written); `D Mon` / `D Month` (`10 Sep`, `15 October`); `Mon D` with optional ordinal suffix (`Oct 3rd`, `Oct 5th`); and a weekday name followed by an explicit date (`Wed 16 Sep`), which resolves to the explicit date. A day that does not exist in that month (e.g. `31 Sep`) does not parse.

- AC-ING-043.1: Given the explicit-date rows of the worked table below, When ingested, Then each resolves as shown.
- AC-ING-043.2: Given `2026-09-14-onboarding-flow-design.md` line 9 `by Wed 16 Sep`, When ingested, Then due 2026-09-16 and task `finalise the welcome-email copy`.
- AC-ING-043.3: Given an inline fixture `2026-09-14-explicit.md` with `Date: 2026-09-14` (Monday) and `- [ ] Sam to send the report by Wed 23 Sep`, When ingested, Then due 2026-09-23 (the explicit date governs, not the next Wednesday 2026-09-16).
- AC-ING-043.4: Given an inline fixture `2026-10-26-sync.md` (Monday) with `- [ ] Sam to file the report by 31 Sep`, When ingested, Then no due date and task `file the report by 31 Sep`.

**ING-044** A weekday name, full or abbreviated (`Friday`, `Wed`, `Mon`), shall resolve to the next such weekday strictly after the meeting date; if the meeting falls on that weekday, the result is the meeting date plus 7 days.

- AC-ING-044.1: Given the weekday rows of the worked table below, When ingested, Then each resolves as shown.
- AC-ING-044.2: Given an inline fixture `2026-09-01-same-day.md` with `Date: 2026-09-01` (Tuesday) and `- [ ] Sam to send the report by Tuesday`, When ingested, Then due 2026-09-08.

**ING-045** `next <weekday>` shall resolve to that weekday in the calendar week following the meeting's week, where weeks run Monday to Sunday (changed per D-47: week definition fixed, see ING-083).

- AC-ING-045.1: Given `2026-10-05-onboarding-retro.md` line 9 `- [ ] Rahul to start SSO spike by next Tuesday` (meeting Mon 2026-10-05), When ingested, Then due 2026-10-13 (owner Rahul Verma, task `start SSO spike`).
- AC-ING-045.2: Given an inline fixture `2026-09-01-next.md` with `Date: 2026-09-01` (Tuesday) and `- [ ] Sam to send the report by next Friday`, When ingested, Then due 2026-09-11 (Friday of the week starting Mon 2026-09-07), not 2026-09-04.

**ING-046** `today` and `EOD` shall resolve to the meeting date; `tomorrow` and `EOD tomorrow` to the meeting date plus 1 day.

- AC-ING-046.1: Given `2026-10-08-billing-go-no-go.md` line 9 `by EOD` (meeting 2026-10-08), When ingested, Then due 2026-10-08.
- AC-ING-046.2: Given `2026-09-21-incident-review.md` line 14 `by EOD tomorrow` (meeting 2026-09-21), When ingested, Then due 2026-09-22, task `write the postmortem`.
- AC-ING-046.3: Given `2026-09-02-standup.md` line 9 `by tomorrow` (meeting 2026-09-02), When ingested, Then due 2026-09-03.
- AC-ING-046.4: Given an inline fixture `2026-09-01-today.md` with `Date: 2026-09-01` and `- [ ] Sam to send the agenda today`, When ingested, Then due 2026-09-01, task `send the agenda`.

**ING-047** `end of week` shall resolve to the Friday of the meeting's week; `end of next week` to the Friday of the following week. Weeks run Monday to Sunday, and for a meeting on a Saturday or Sunday `end of week` is the following Friday (changed per D-47, see ING-083).

- AC-ING-047.1: Given `2026-09-03-billing-migration-sync.md` line 11 `by end of next week` (meeting Thu 2026-09-03), When ingested, Then due 2026-09-11 (owner Priya Shah, task `draft the test plan for invoice rounding`).
- AC-ING-047.2: Given an inline fixture `2026-09-01-eow.md` with `Date: 2026-09-01` (Tuesday) and `- [ ] Sam to send the report by end of week`, When ingested, Then due 2026-09-04.

**ING-048** `end of month` and `end of the month` shall resolve to the last day of the meeting's month.

- AC-ING-048.1: Given `2026-09-14-onboarding-flow-design.md` line 12 `by end of month` (meeting 2026-09-14), When ingested, Then due 2026-09-30 (owner Lena Fischer, task `collect 5 customer quotes for the landing page`).
- AC-ING-048.2: Given an inline fixture `2026-10-06-eom.md` with `Date: 2026-10-06` and `- [ ] Sam to close the books by end of the month`, When ingested, Then due 2026-10-31.

**ING-049** `mid-<Month>` shall resolve to the 15th of that month in the meeting's year; `mid-month` to the 15th of the meeting's month.

- AC-ING-049.1: Given `2026-09-30-q4-offsite.md` line 12 `by mid-October`, When ingested, Then due 2026-10-15 (owner Sam Okafor, task `propose the on-call rotation`).
- AC-ING-049.2: Given an inline fixture `2026-09-01-mid.md` with `Date: 2026-09-01` and `- [ ] Sam to send the report by mid-month`, When ingested, Then due 2026-09-15.

**ING-050** An item with no recognised due phrase shall have no due date.

- AC-ING-050.1: Given `2026-09-14-onboarding-flow-design.md` line 11 `- [ ] Rahul to estimate the SSO work`, When ingested, Then the occurrence has no due date.
- AC-ING-050.2: Given `2026-09-30-q4-offsite.md` line 16 `- [ ] Priya to own the hiring plan for the two QA roles`, When ingested, Then no due date (owner ambiguous per ING-035).

**ING-051** Weekday, `next <weekday>`, relative and explicit phrases shall resolve against the meeting date of the note, including a meeting date taken from the file name.

- AC-ING-051.1: Given `2026-10-03-sales-pipeline.md` line 6 `- [ ] Meera to chase Orbit Labs by Friday` (meeting date 2026-10-03, a Saturday, from the file name), When ingested, Then due 2026-10-09.

**ING-052** For a table row, the Due cell shall be resolved with the date rules of ING-043 to ING-049 (no marker word needed); an empty Due cell gives no due date.

- AC-ING-052.1: Given `2026-09-30-q4-offsite.md` line 22 `| Anita | Refresh the brand kit | 2026-10-09 |`, When ingested, Then due 2026-10-09.
- AC-ING-052.2: Given an inline fixture `2026-10-01-table.md` (valid header, attendees `Sam Okafor`) with an `| Owner | Action | Due |` table whose data row is `| Sam | Order badges |  |`, When ingested, Then owner Sam Okafor, task `Order badges`, no due date.

### Worked due-date table (every due phrase in the sample notes)

| File | Line | Phrase | Meeting date | Rule | Resolved due |
|---|---|---|---|---|---|
| `2026-09-01-quote-portal-kickoff.md` | 9 | `by Friday` | 2026-09-01 Tue | weekday | 2026-09-04 |
| `2026-09-01-quote-portal-kickoff.md` | 10 | `by 2026-09-08` | 2026-09-01 Tue | explicit | 2026-09-08 |
| `2026-09-01-quote-portal-kickoff.md` | 11 | `by Thursday` | 2026-09-01 Tue | weekday | 2026-09-03 |
| `2026-09-02-standup.md` | 9 | `by tomorrow` | 2026-09-02 Wed | relative | 2026-09-03 |
| `2026-09-03-billing-migration-sync.md` | 9 | `by 10 Sep` | 2026-09-03 Thu | explicit | 2026-09-10 |
| `2026-09-03-billing-migration-sync.md` | 10 | `by Monday` | 2026-09-03 Thu | weekday | 2026-09-07 |
| `2026-09-03-billing-migration-sync.md` | 11 | `by end of next week` | 2026-09-03 Thu | end of next week | 2026-09-11 |
| `2026-09-03-billing-migration-sync.md` | 12 | `before cutover` | 2026-09-03 Thu | not a marker | none |
| `2026-09-08-quote-portal-weekly.md` | 9 | `— by Friday` | 2026-09-08 Tue | weekday | 2026-09-11 |
| `2026-09-08-quote-portal-weekly.md` | 10 | `by Wed` | 2026-09-08 Tue | weekday | 2026-09-09 |
| `2026-09-09-qa-standup.md` | 9 | `by Friday` | 2026-09-09 Wed | weekday | 2026-09-11 |
| `2026-09-10-acme-renewal-prep.md` | 9 | `by tomorrow` | 2026-09-10 Thu | relative | 2026-09-11 |
| `2026-09-10-acme-renewal-prep.md` | 10 | `by 2026-09-14` | 2026-09-10 Thu | explicit | 2026-09-14 |
| `2026-09-14-onboarding-flow-design.md` | 9 | `by Wed 16 Sep` | 2026-09-14 Mon | explicit | 2026-09-16 |
| `2026-09-14-onboarding-flow-design.md` | 10 | `by 18 Sep` | 2026-09-14 Mon | explicit | 2026-09-18 |
| `2026-09-14-onboarding-flow-design.md` | 12 | `by end of month` | 2026-09-14 Mon | end of month | 2026-09-30 |
| `2026-09-15-quote-portal-weekly.md` | 10 | `by Thursday` | 2026-09-15 Tue | weekday | 2026-09-17 |
| `2026-09-15-quote-portal-weekly.md` | 11 | `by Friday` | 2026-09-15 Tue | weekday | 2026-09-18 |
| `2026-09-16-standup.md` | 11 | `by 2026-09-21` | 2026-09-16 Wed | explicit | 2026-09-21 |
| `2026-09-16-standup.md` | 12 | `by Friday` | 2026-09-16 Wed | weekday | 2026-09-18 |
| `2026-09-17-billing-migration-sync.md` | 9 | `by Monday` | 2026-09-17 Thu | weekday | 2026-09-21 |
| `2026-09-17-billing-migration-sync.md` | 10 | `by 2026-09-22` | 2026-09-17 Thu | explicit | 2026-09-22 |
| `2026-09-18-design-review.md` | 11 | `by Mon` | 2026-09-18 Fri | weekday | 2026-09-21 |
| `2026-09-18-design-review.md` | 12 | `by Wednesday` | 2026-09-18 Fri | weekday | 2026-09-23 |
| `2026-09-18-design-review.md` | 13 | `by 2026-09-25` | 2026-09-18 Fri | explicit | 2026-09-25 |
| `2026-09-18-design-review.md` | 14 | `before the next review` | 2026-09-18 Fri | not a marker | none |
| `2026-09-21-incident-review.md` | 14 | `by EOD tomorrow` | 2026-09-21 Mon | relative | 2026-09-22 |
| `2026-09-21-incident-review.md` | 15 | `by Friday` | 2026-09-21 Mon | weekday | 2026-09-25 |
| `2026-09-21-incident-review.md` | 16 | `by 25 Sep` | 2026-09-21 Mon | explicit | 2026-09-25 |
| `2026-09-22-quote-portal-weekly.md` | 9 | `by Thursday` | 2026-09-22 Tue | weekday | 2026-09-24 |
| `2026-09-22-quote-portal-weekly.md` | 11 | `by 2026-09-25` | 2026-09-22 Tue | explicit | 2026-09-25 |
| `2026-09-22-quote-portal-weekly.md` | 12 | `by Wednesday` | 2026-09-22 Tue | weekday | 2026-09-23 |
| `2026-09-23-standup.md` | 8 | `by Thursday` | 2026-09-23 Wed | weekday | 2026-09-24 |
| `2026-09-24-onboarding-flow-design.md` | 9 | `by Friday` | 2026-09-24 Thu | weekday | 2026-09-25 |
| `2026-09-24-onboarding-flow-design.md` | 11 | `by 2 Oct` | 2026-09-24 Thu | explicit | 2026-10-02 |
| `2026-09-24-onboarding-flow-design.md` | 12 | `by Monday` | 2026-09-24 Thu | weekday | 2026-09-28 |
| `2026-09-25-qa-sync.md` | 9 | `by Monday` | 2026-09-25 Fri | weekday | 2026-09-28 |
| `2026-09-25-qa-sync.md` | 10 | `by 2026-10-02` | 2026-09-25 Fri | explicit | 2026-10-02 |
| `2026-09-28-acme-renewal-checkin.md` | 9 | `by Wednesday` | 2026-09-28 Mon | weekday | 2026-09-30 |
| `2026-09-28-acme-renewal-checkin.md` | 10 | `by 2026-10-01` | 2026-09-28 Mon | explicit | 2026-10-01 |
| `2026-09-28-acme-renewal-checkin.md` | 12 | `by Friday` | 2026-09-28 Mon | weekday | 2026-10-02 |
| `2026-09-29-billing-cutover-planning.md` | 9 | `by Thursday` | 2026-09-29 Tue | weekday | 2026-10-01 |
| `2026-09-29-billing-cutover-planning.md` | 10 | `by 2026-10-05` | 2026-09-29 Tue | explicit | 2026-10-05 |
| `2026-09-29-billing-cutover-planning.md` | 11 | `for Saturday 10 Oct` | 2026-09-29 Tue | not a marker | none |
| `2026-09-29-billing-cutover-planning.md` | 12 | `from 9 Oct` | 2026-09-29 Tue | not a marker | none |
| `2026-09-30-q4-offsite.md` | 9 | `by Oct 3rd` | 2026-09-30 Wed | explicit | 2026-10-03 |
| `2026-09-30-q4-offsite.md` | 10 | `by Oct 5th` | 2026-09-30 Wed | explicit | 2026-10-05 |
| `2026-09-30-q4-offsite.md` | 11 | `due 15 October` | 2026-09-30 Wed | explicit | 2026-10-15 |
| `2026-09-30-q4-offsite.md` | 12 | `by mid-October` | 2026-09-30 Wed | mid-month | 2026-10-15 |
| `2026-09-30-q4-offsite.md` | 17 | `by Friday` | 2026-09-30 Wed | weekday | 2026-10-02 |
| `2026-09-30-q4-offsite.md` | 18 | `by 7 Oct` | 2026-09-30 Wed | explicit | 2026-10-07 |
| `2026-09-30-q4-offsite.md` | 22 | Due cell `2026-10-09` | 2026-09-30 Wed | table cell | 2026-10-09 |
| `2026-09-30-q4-offsite.md` | 24 | trailing `tomorrow` | 2026-09-30 Wed | relative | 2026-10-01 |
| `2026-09-30-standup.md` | 11 | `by 2026-10-02` | 2026-09-30 Wed | explicit | 2026-10-02 |
| `2026-09-30-standup.md` | 12 | `by Friday` | 2026-09-30 Wed | weekday | 2026-10-02 |
| `2026-10-01-quote-portal-weekly.md` | 10 | `by Friday` | 2026-10-01 Thu | weekday | 2026-10-02 |
| `2026-10-01-quote-portal-weekly.md` | 11 | `by 2026-10-06` | 2026-10-01 Thu | explicit | 2026-10-06 |
| `2026-10-02-finance-sync.md` | 10 | `by 10%` / `by 2026-10-09` | 2026-10-02 Fri | no parse / explicit | 2026-10-09 |
| `2026-10-02-finance-sync.md` | 11 | `by Wednesday` | 2026-10-02 Fri | weekday | 2026-10-07 |
| `2026-10-02-finance-sync.md` | 12 | `by 12 Oct` | 2026-10-02 Fri | explicit | 2026-10-12 |
| `2026-10-03-sales-pipeline.md` | 6 | `by Friday` | 2026-10-03 Sat (filename) | weekday | 2026-10-09 |
| `2026-10-05-onboarding-retro.md` | 9 | `by next Tuesday` | 2026-10-05 Mon | next weekday | 2026-10-13 |
| `2026-10-05-onboarding-retro.md` | 10 | `by 9 Oct` | 2026-10-05 Mon | explicit | 2026-10-09 |
| `2026-10-06-quote-portal-weekly.md` | 9 | `by tomorrow` | 2026-10-06 Tue | relative | 2026-10-07 |
| `2026-10-06-quote-portal-weekly.md` | 10 | `on 2026-10-14` | 2026-10-06 Tue | explicit | 2026-10-14 |
| `2026-10-06-quote-portal-weekly.md` | 12 | `by Thursday` | 2026-10-06 Tue | weekday | 2026-10-08 |
| `2026-10-07-standup.md` | 9 | `by tomorrow` | 2026-10-07 Wed | relative | 2026-10-08 |
| `2026-10-08-billing-go-no-go.md` | 9 | `by EOD` | 2026-10-08 Thu | relative | 2026-10-08 |
| `2026-10-08-billing-go-no-go.md` | 10 | `by 2026-10-09` | 2026-10-08 Thu | explicit | 2026-10-09 |
| `2026-10-08-billing-go-no-go.md` | 11 | `from 9 Oct` | 2026-10-08 Thu | not a marker | none |
| `2026-10-09-security-review.md` | 18 | `by 2026-10-16` | 2026-10-09 Fri | explicit | 2026-10-16 |
| `2026-10-09-security-review.md` | 19 | `by Monday` | 2026-10-09 Fri | weekday | 2026-10-12 |
| `2026-10-09-security-review.md` | 20 | `by 23 Oct` | 2026-10-09 Fri | explicit | 2026-10-23 |
| `2026-10-10-sales-weekly.md` | 9 | `by Tuesday` | 2026-10-10 Sat | weekday | 2026-10-13 |
| `2026-10-10-sales-weekly.md` | 10 | `by EOD` | 2026-10-10 Sat | relative | 2026-10-10 |
| `2026-10-12-billing-post-cutover.md` | 9 | `by 2026-10-30` | 2026-10-12 Mon | explicit | 2026-10-30 |
| `2026-10-12-billing-post-cutover.md` | 10 | `by Wednesday` | 2026-10-12 Mon | weekday | 2026-10-14 |
| `2026-10-12-billing-post-cutover.md` | 11 | `by 15 Oct` | 2026-10-12 Mon | explicit | 2026-10-15 |
| `2026-10-13-quote-portal-weekly.md` | 10 | `by Friday` | 2026-10-13 Tue | weekday | 2026-10-16 |
| `2026-10-13-quote-portal-weekly.md` | 11 | `by 2026-10-20` | 2026-10-13 Tue | explicit | 2026-10-20 |
| `2026-10-14-acme-renewal-wrapup.md` | 9 | `by tomorrow` | 2026-10-14 Wed | relative | 2026-10-15 |
| `2026-10-14-acme-renewal-wrapup.md` | 10 | `for November` | 2026-10-14 Wed | not a marker | none |

**ING-053** Every row of the worked due-date table shall resolve to the due date shown when the sample folder is ingested.

- AC-ING-053.1: Given the sample folder, When ingested, Then for every row above the occurrence at that file and line has the resolved due shown (`none` = no due date), and every other occurrence in the sample has no due date.

## 7. Task text

**ING-054** The stored task text shall be the item text with the list marker, checkbox, owner text and the following ` to ` (or `@name:`) removed, and with the recognised due phrase (marker word included) removed together with a dash separator (`-` or `—`) and whitespace directly before it. Text that is not a recognised due phrase shall stay in the task. Surrounding whitespace is trimmed, and then trailing commas and dashes are trimmed; no words are removed (changed per D-45, see ING-081).

| File | Line | Stored task |
|---|---|---|
| `2026-09-01-quote-portal-kickoff.md` | 9 | `send the revised quote to Acme` |
| `2026-09-08-quote-portal-weekly.md` | 9 | `send revised quote to Acme` |
| `2026-10-02-finance-sync.md` | 10 | `cut cloud costs by 10% — proposal` |
| `2026-10-06-quote-portal-weekly.md` | 10 | `demo the portal to Acme` |
| `2026-09-30-q4-offsite.md` | 24 | `circulate the offsite summary` |
| `2026-09-29-billing-cutover-planning.md` | 12 | `freeze invoice edits from 9 Oct` |

- AC-ING-054.1: Given each line in the table, When ingested, Then the occurrence's parsed task equals the stored task shown.

**ING-055** Each occurrence shall keep the source line exactly as written (raw text, without line terminator), its line number, its form (`checkbox`, `action_line`, `table_row`), whether it is checked, and the due phrase as written.

- AC-ING-055.1: Given `2026-09-08-quote-portal-weekly.md` line 9, When ingested, Then the occurrence has line number 9, raw text `- [ ] Priya N. to send revised quote to Acme — by Friday`, form `checkbox`, unchecked, due phrase `by Friday`, due 2026-09-11.

## 8. Storing items and merging duplicates

**ING-056** Each parsed (line, owner) pair shall be stored as one occurrence linked to its note and line, and attached to the item with the same duplicate key, creating that item if none exists (duplicate key and normalisation as defined in `specs/data-model.md`).

- AC-ING-056.1: Given the Acme quote family (`2026-09-01-quote-portal-kickoff.md` line 9 `Priya`, `2026-09-08-quote-portal-weekly.md` line 9 `Priya N.` reworded with em dash, `2026-09-15-quote-portal-weekly.md` line 9 `[x]`), When the sample folder is ingested, Then one item owned by Priya Nair exists with exactly those three occurrences.
- AC-ING-056.2: Given `2026-09-14-onboarding-flow-design.md` line 11 `Rahul to estimate the SSO work` and `2026-09-24-onboarding-flow-design.md` line 12 `Rahul to estimate SSO work by Monday` (both Rahul Verma), When ingested, Then they are one item with two occurrences and due 2026-09-28.

**ING-057** Occurrences whose owners are different people shall never be merged, even with identical task text; an ambiguous owner shall never merge with a resolved one (per `specs/data-model.md`).

- AC-ING-057.1: Given `2026-09-18-design-review.md` line 12 (Anita & Rahul), When ingested, Then the two `agree on the component API` occurrences belong to two different items.

**ING-058** An item shall be done when any of its occurrences is checked, regardless of note order; otherwise open.

- AC-ING-058.1: Given the sample folder, When ingested, Then these items are done: Acme quote (Priya Nair), set up the staging environment (Rahul Mehta), confirm cloud budget with finance (Sam Okafor), export last quarter invoices (Karan Joshi), book the renewal call with Acme's CTO (Meera Iyer), send Acme the procurement form (Meera Iyer), finalise the welcome-email copy (Anita Desai), write acceptance tests for the signup flow (Priya Shah), approve the Q4 cloud spend (Karan Joshi), deploy the beta to staging (Rahul Mehta), notify customers about the maintenance window (Priya Nair), revoke access for the two ex-contractors (Karan Joshi), update the Acme account notes (Lena Fischer); 13 done items in total, and all other items are open.

**ING-059** A merged item's due date shall be the earliest due date among its occurrences; an occurrence without a due date shall not clear it (per `specs/data-model.md`).

| Family | Occurrence due dates | Item due |
|---|---|---|
| Acme quote (Priya Nair) | 2026-09-04, 2026-09-11, none | 2026-09-04 |
| Meera renewal call | none, 2026-09-30, none | 2026-09-30 |
| Lena customer quotes (`2026-09-14-onboarding-flow-design.md`, `2026-09-24-onboarding-flow-design.md`) | 2026-09-30, 2026-10-02 | 2026-09-30 |
| Rahul Mehta deploy the beta | 2026-10-02, 2026-10-07, none | 2026-10-02 |
| Karan freeze invoice edits | none, none | none |

- AC-ING-059.1: Given the sample folder, When ingested, Then each family in the table has the item due date shown.

**ING-060** Each item shall receive a short integer ID when first created; re-ingesting shall find the same item by its duplicate key and keep its ID (per `specs/data-model.md`).

- AC-ING-060.1: Given the sample folder is ingested and the Acme quote item has ID N, When ingest runs again on the same folder, Then the Acme quote item still has ID N.

**ING-061** For each ingested note, ingest shall store its relative path, content hash, title (or none), meeting date and date source.

- AC-ING-061.1: Given `2026-10-03-sales-pipeline.md`, When ingested, Then the stored note has path `2026-10-03-sales-pipeline.md`, title `Sales pipeline`, meeting date 2026-10-03, date source `filename`, and a content hash.

## 9. Re-ingest and re-sync

**ING-062** On a later run, a previously ingested file whose content hash is unchanged shall not be re-parsed and shall be counted as unchanged; its note and occurrences stay as they are. Exception: when the set of known people changes in the run, every note is re-parsed (changed per D-42, see ING-089).

- AC-ING-062.1: Given the sample folder has been ingested, When ingest runs again with no file changed, Then the report shows 32 unchanged files and 0 new items.

**ING-063** A previously ingested file whose content hash has changed shall be re-synced: its occurrences shall be replaced by the occurrences the file now contains; occurrences from other notes are unaffected.

- AC-ING-063.1: Given the sample folder has been ingested, When `2026-09-02-standup.md` is replaced by a modified copy where line 10 reads `- [ ] Sam to share the VPN guide by Friday` and ingest runs, Then the Sam Okafor item `share the VPN guide` keeps its ID, still has exactly one occurrence, and now has due 2026-09-04.
- AC-ING-063.2: Given the same, When a modified copy of `2026-09-02-standup.md` adds the line `- [ ] Anita to book the demo room`, Then a new Anita Desai item is created and the report counts it as new.

**ING-064** An item left with no occurrences in any note after a run shall be kept and marked orphaned, never deleted (per `specs/data-model.md`).

- AC-ING-064.1: Given the sample folder has been ingested, When `2026-09-01-quote-portal-kickoff.md` is replaced by a modified copy without line 11 (`Anita to share first wireframes by Thursday`, its only occurrence) and ingest runs, Then that item still exists with the same ID, task, owner and due date, has no occurrences and is orphaned.

**ING-065** Done shall be sticky: an unchecked line, a re-sync or the removal of occurrences shall never reopen a done item, whether it was done from a note or via `done <id>`.

- AC-ING-065.1: Given the sample folder has been ingested (Acme quote item done), When `2026-09-15-quote-portal-weekly.md` is replaced by a modified copy where line 9 reads `- [ ] Priya to send the revised quote to Acme` and ingest runs, Then the Acme quote item is still done.
- AC-ING-065.2: Given `done <id>` was run on the Karan freeze-invoice item, When `2026-10-08-billing-go-no-go.md` is changed (any edit) and ingest runs, Then the item is still done.

**ING-066** A previously ingested file that is missing from the folder on a later run shall be ignored: its stored note, occurrences and items shall be left unchanged and it shall not be reported as malformed.

- AC-ING-066.1: Given the sample folder has been ingested, When `2026-09-22-quote-portal-weekly.md` is removed and ingest runs, Then the Sam Okafor cloud budget item is still done and still has its occurrence from `2026-09-22-quote-portal-weekly.md` line 10, and the Rahul Mehta pagination item still has due 2026-09-23.

**ING-067** A previously ingested file that is now malformed (ING-007 to ING-009) shall be skipped and reported with its reason, and its earlier note, occurrences and items shall be left unchanged.

- AC-ING-067.1: Given the sample folder has been ingested, When `2026-09-02-standup.md` is replaced by a 0-byte file and ingest runs, Then the file is reported as skipped (empty), and the Rahul Mehta item `open the repo access request` keeps its occurrence, due 2026-09-03, and is not orphaned.

## 10. People file

**ING-068** When `--people <file>` is given, ingest shall load each listed person (full name and email) before resolving owners, adding new people and filling in the empty email of an existing person whose full name matches case-insensitively; these people take part in the all-people fallback (ING-036). (Changed per D-41: name match is case-insensitive and the file email fills an empty one; file format and errors in ING-088.)

- AC-ING-068.1: Given a people file listing `Sam Okafor` with an email address, When the sample folder is ingested with `--people`, Then Sam Okafor has that email and there is still exactly one Sam Okafor.
- AC-ING-068.2: Given a people file listing `Sam Smith` with an email address, When the sample folder is ingested for the first time with `--people`, Then `2026-09-23-standup.md` line 9 `Sam to rotate the staging credentials` is ambiguous with candidates Sam Okafor and Sam Smith.
- AC-ING-068.3: Given a people file listing `Sam Smith`, When `2026-09-01-quote-portal-kickoff.md` is ingested with `--people`, Then line 12 `Sam to confirm cloud budget with finance` still resolves to Sam Okafor (the only attendee called Sam).

**ING-069** Without `--people`, people shall come only from attendee lists and shall have no email.

- AC-ING-069.1: Given the sample folder ingested without `--people`, When people are read, Then all nine people have no email.

## 11. Report and exit codes

**ING-070** Ingest shall print to stdout a summary with: files read, items new, items updated, duplicates merged, and unchanged files.

- AC-ING-070.1: Given the sample folder and an empty database, When ingested, Then the summary shows 32 files read, 95 new items, 0 updated items, 23 duplicates merged and 0 unchanged files (changed per D-50: all five counts stated and defined: files read = every valid `.md` file scanned, including unchanged ones; items new = items created in this run; items updated = existing items whose status, due date, display text, orphaned flag or occurrence set changed; duplicates merged = occurrences beyond the first per item; unchanged files = files skipped because their content hash is unchanged).
- AC-ING-070.2: Given the sample folder ingested once, When ingested again unchanged, Then the summary shows 32 files read, 0 new items, 0 updated items and 32 unchanged files (changed per D-50: files read includes unchanged files).

**ING-071** After the summary, ingest shall print each skipped file with its reason, to stderr.

- AC-ING-071.1: Given the sample folder, When ingested, Then stderr lists exactly `2026-09-09-notes-final-v2.md` (empty), `scratch.md` (not valid UTF-8 / corrupt) and `untitled.md` (no meeting date), each with its reason, and does not list `2026-09-19-offsite-draft.txt`.

**ING-072** After the skipped files, ingest shall print warnings to stderr for: each ambiguous owner (file, line, owner text, candidate full names) and each meeting date taken from the file name (file, unparseable value if any, date used). The other warnings are the unknown owner and unrecognised due text (ING-086), an unclosed fence or comment (ING-091) and a bad people-file row (ING-088) (changed per D-49 and D-53: list of warning kinds completed).

- AC-ING-072.1: Given the sample folder, When ingested, Then stderr contains one ambiguous-owner warning for each of: `2026-09-17-billing-migration-sync.md` line 9 (`Priya`: Priya Nair, Priya Shah), `2026-09-23-standup.md` line 8 (`Rahul`: Rahul Mehta, Rahul Verma), `2026-09-30-q4-offsite.md` line 16 (`Priya`), `2026-09-30-q4-offsite.md` line 17 (`Rahul`), `2026-10-07-standup.md` line 9 (`Rahul`), `2026-10-08-billing-go-no-go.md` line 9 (`Priya`).
- AC-ING-072.2: Given the sample folder, When ingested, Then stderr contains a date-fallback warning for `2026-10-03-sales-pipeline.md` (`sometime last week`, 2026-10-03) and for no other file.

**ING-073** Ingest shall exit with code 0 when the folder was processed, even if some files were skipped or all files were unchanged.

- AC-ING-073.1: Given the sample folder (three malformed files), When ingested, Then exit code 0.
- AC-ING-073.2: Given the sample folder already ingested, When ingested again unchanged, Then exit code 0.

**ING-074** Ingest shall exit with code 2 (usage error), with an error on stderr and nothing stored, when the folder does not exist or is not a folder. When the folder exists but cannot be read, ingest shall also exit 2 with an error on stderr and nothing stored. (Changed per D-51, D-25 and D-71..D-78 (TQ-04): exit code 2 for a missing, non-folder or unreadable folder.)

- AC-ING-074.1: Given a path that does not exist, When `ingest <path>` runs, Then an error naming the path is printed to stderr, the exit code is 2, and the database is unchanged (no database file is created if none existed).
- AC-ING-074.2: Given the path of the file `2026-09-02-standup.md` instead of a folder, When `ingest <that path>` runs, Then an error naming the path is printed to stderr and the exit code is 2.

**ING-075** Ingest shall exit with code 1 (runtime error) when the folder contains `.md` files but none of them could be read as a valid note (nothing at all ingested). (Changed per D-51: exit code fixed at 1.)

- AC-ING-075.1: Given a folder containing only copies of `scratch.md`, `2026-09-09-notes-final-v2.md` and `untitled.md`, When ingested, Then all three are reported as skipped on stderr and the exit code is 1.
- AC-ING-075.2: Given the sample folder already ingested, When ingested again with no file changed, Then the exit code is 0 (unchanged valid notes count as read, so this is not "nothing ingested"; see ING-073).

## 12. Idempotency and whole-folder results

**ING-076** Running ingest twice on the same unchanged folder shall leave the same items, IDs, owners, due dates, statuses and occurrences as after the first run.

- AC-ING-076.1: Given the sample folder ingested once, When a snapshot of all items and occurrences is taken, ingest runs again, and a second snapshot is taken, Then the two snapshots are identical.

**ING-077** Ingesting the sample folder into an empty database shall report 32 notes ingested, 3 malformed files skipped (`2026-09-09-notes-final-v2.md`, `scratch.md`, `untitled.md`) and 1 non-`.md` file ignored (`2026-09-19-offsite-draft.txt`). The other totals (9 people, 118 occurrences, 95 items, 13 done, 6 ambiguous owner, 5 unassigned, 23 duplicates merged into 18 multi-occurrence items) are provisional - confirmed by the first test run against the sample folder.

- AC-ING-077.1: Given the sample folder and an empty database, When ingested, Then 32 notes are ingested, 3 skipped and 1 non-`.md` file ignored; the provisional totals are checked in the same run and corrected here if it differs.

How the provisional numbers are made up (all from the 32 valid notes; the 3 malformed files and the `.txt` file contribute nothing):

- 117 item lines: 115 checkbox lines, 1 `ACTION:` line and 1 table row (both in `2026-09-30-q4-offsite.md`). Excluded: the blockquote line in `2026-09-21-incident-review.md`, the fenced line and the HTML-comment line in `2026-10-09-security-review.md`. No sample `.md` line lacks an owner (D-43 adds nothing).
- 118 occurrences = 117 lines plus one extra for the `Anita & Rahul` split.
- 23 duplicates merged (D-50: occurrences beyond the first per item), in these 18 items: three occurrences each for Acme quote (Priya Nair), Sam cloud budget, Meera renewal call, Anita welcome-email copy, Rahul Mehta beta deploy (5 items, 10 merged); two occurrences each for Rahul Mehta staging, Karan export invoices, Rahul Verma schema mapping doc, Priya Shah acceptance tests, Rahul Verma SSO estimate, Lena customer quotes, Anita updated wireframes, Rahul Mehta pagination bug, Meera procurement form, Priya Nair renewal one-pager, Priya Nair maintenance window, Karan freeze invoice edits, Karan Q4 cloud spend (13 items, 13 merged). 95 items = 118 minus 23.
- 6 ambiguous items, one occurrence each, all with different task keys, so D-32 merges none: `2026-09-17-billing-migration-sync.md` line 9, `2026-09-23-standup.md` line 8, `2026-09-30-q4-offsite.md` lines 16 and 17, `2026-10-07-standup.md` line 9, `2026-10-08-billing-go-no-go.md` line 9.
- 5 unassigned items, one occurrence each, all with different task keys, so the shared identity of D-33 merges none: the five lines of the ING-033 table.
- 13 done items: the list in AC-ING-058.1.
- D-38 (punctuation to space) creates no new merge in the samples: `welcome-email` appears in the same form in all three Anita occurrences, and no other family differs only by punctuation.

**ING-078** Ingest results shall not depend on the order in which files are discovered.

- AC-ING-078.1: Given the sample folder ingested into an empty database, and the same files ingested from a folder in which they are placed in reversed subfolder order (e.g. October notes in `a/`, September notes in `b/`), When the items are compared by (owner, task key), Then owners, due dates, statuses and occurrence counts are identical.

**ING-079** Ingest results shall not depend on the `--today` value; all due-date resolution uses the meeting date.

- AC-ING-079.1: Given the sample folder, When ingested into two empty databases with `--today 2026-09-02` and `--today 2026-12-01`, Then the stored items (owners, tasks, due dates, statuses) are identical.

## 13. Requirements from resolved questions

(Fixtures: tiny inline notes; 2026-09-01 is a Tuesday.)

**ING-080** A checkbox, `ACTION:` or table line with no owner (no ` to ` and no `@name:`) shall be stored as an unassigned item whose task is the whole text, and `- [ ]Priya to ...` (no space after `]`) shall be accepted as an item. (D-43, D-44)

- AC-ING-080.1: Given a note with `- [ ] Book the venue` and `- [ ]Priya to send the quote`, When ingested, Then there is one unassigned item with task `Book the venue` and one item owned by Priya with task `send the quote`.

**ING-081** Retired (A-4): covered by ING-054. After due-date stripping, ingest shall trim trailing commas and dashes from the task text and remove no words. (D-45)

- AC-ING-081.1: Given `- [ ] Lena to run the customer survey, results due 15 October` in a note dated 2026-09-30, When ingested, Then the task is `run the customer survey, results` and due is 2026-10-15; given `Karan to cut cloud costs by 10% — proposal by 2026-10-09`, Then the task is `cut cloud costs by 10% — proposal`.

**ING-082** When a line has several parseable due phrases, the last one on the line shall win, wherever it sits. (D-46)

- AC-ING-082.1: Given `- [ ] Priya to send the quote by Friday, latest by 12 Oct` in a note dated 2026-09-01, When ingested, Then the due date is 2026-10-12.

**ING-083** Retired (A-4): covered by ING-047. Weeks shall run Monday to Sunday; for a meeting on a Saturday or Sunday, `end of week` shall resolve to the following Friday. (D-47)

- AC-ING-083.1: Given `- [ ] Sam to file the report by end of week` in a note dated 2026-09-05 (Saturday), When ingested, Then the due date is 2026-09-11; in a note dated 2026-09-01 (Tuesday) it is 2026-09-04.

**ING-084** An explicit due date without a year shall take the meeting's year, unless the result is more than 6 months before the meeting date, in which case it shall take the next year. (D-48)

- AC-ING-084.1: Given `Priya to book travel by 3 Jan` in a note dated 2026-12-28, Then the due date is 2027-01-03; given `Sam to pay by 10 Sep` in a note dated 2026-09-12, Then it is 2026-09-10.

**ING-085** Owner names shall match case-insensitively as a bare first name, a full name (`Priya Nair`), or `First L` with or without a period (`Priya N`, `Priya N.`); a surname alone (`Nair to ...`) shall not match and shall make the item unassigned with the raw text kept and a warning. (D-27, D-68)

- AC-ING-085.1: Given attendees Priya Nair and Priya Shah and lines `priya nair to a`, `Priya N to b`, `Nair to c`, When ingested, Then a and b are owned by Priya Nair, and c is unassigned with a warning on stderr.

**ING-086** Ingest shall warn only (a) when a line has `by` or `due` followed by non-date text and no due date was found on the line, and (b) when an owner name matches nobody; each warning names file and line. (D-49)

- AC-ING-086.1: Given `- [ ] Karan to send invoices by the next release`, When ingested, Then the item has no due date and one warning is printed; given `- [ ] Karan to send invoices by 2026-09-08`, Then no warning.

**ING-087** Ingest shall exit 1 with `no .md files found in <folder>` when the folder holds no `.md` files, and exit 2 (usage) when the folder is missing or a `--people` path is bad. (D-51, D-25)

- AC-ING-087.1: Given an empty folder, When ingested, Then exit 1 with that message; given `--people missing.csv`, Then exit 2 and the database is unchanged.

**ING-088** The people file shall be a CSV with required header `name,email`; a missing or unreadable file shall abort ingest with exit 2 before any change, and a bad row shall be skipped with a warning. (D-41)

- AC-ING-088.1: Given a people CSV with rows `Priya Nair,p@x.com` and `Broken`, When ingested, Then Priya Nair is known with that email and a warning names the bad row.

**ING-089** Retired (A-4): covered by ING-062. When the set of known people changes between runs, ingest shall re-parse all notes, not only changed ones. (D-42)

- AC-ING-089.1: Given a folder ingested with no people file, When ingested again with a CSV that adds a person named as owner in an unchanged note, Then that note is re-parsed and the owner is resolved.

**ING-090** A leading UTF-8 BOM in a note shall be stripped before parsing. (D-52)

- AC-ING-090.1: Given a note whose first bytes are EF BB BF followed by `# Meeting: Sync`, When ingested, Then the title is `Sync` and the note is ingested normally.

**ING-091** Retired (A-4): covered by ING-013, ING-019, ING-022, ING-023, ING-025, ING-026. Ingest shall support these syntax variants: `~~~` fences; an unclosed fence or HTML comment excludes the rest of the file and gives a warning; YAML block-list `attendees:`; `- [-]` and `- [~]` are not items; `ACTION:` in any case; table headers in any case and column order. (D-53)

- AC-ING-091.1: Given a note with `action: Sam to ship it`, a table with header `Due | action | Owner`, and an unclosed `~~~` fence followed by `- [ ] Rahul to skip`, When ingested, Then the action and table row are items, the fenced line is not, and one warning is printed.

**ING-092** The database path shall come from `--db`, default `./actiontrack.db`; the summary shall go to stdout and warnings, skipped files and errors to stderr. (D-29, D-26)

- AC-ING-092.1: Given no `--db`, When ingest runs in an empty directory, Then `actiontrack.db` is created there, the summary is on stdout and a skipped `scratch.md` is named on stderr only.

## Resolved questions

All answered 2026-12-01 with the recommended option (see `open-questions.md`; D-(24+n) = Q-n). These answers are binding on this spec.

| Local | Q / D | Answer |
|---|---|---|
| OQ-1 | Q-19 / D-43 | A line with no owner (no ` to ` and no `@name:`), e.g. `- [ ] Book the venue`, is an unassigned item with the whole text as the task. |
| OQ-2 | Q-20 / D-44 | `- [ ]Priya to ...` (no space after `]`) is accepted as an item. |
| OQ-3 | Q-21 / D-45 | Keep the task text as specified, then trim trailing commas and dashes: `run the customer survey, results due 15 October` gives `run the customer survey, results`, and `cut cloud costs by 10% — proposal by 2026-10-09` gives `cut cloud costs by 10% — proposal`. No word removal. |
| OQ-4 | Q-22 / D-46 | Several parseable due phrases: the last one on the line wins. It need not be at the end of the line. |
| OQ-5 | Q-23 / D-47 | Weeks run Monday to Sunday. For a Saturday or Sunday meeting, `end of week` = the following Friday. |
| OQ-6 | Q-24 / D-48 | An explicit date without a year takes the meeting's year, unless the result is more than 6 months before the meeting; then the next year (meeting 2026-12-28, `by 3 Jan` gives 2027-01-03; meeting 2026-09-12, `by 10 Sep` gives 2026-09-10). |
| OQ-7 | Q-03 / D-27 | A full name in owner position (`Priya Nair to ...`) matches case-insensitively. A surname alone (`Nair to ...`) is not supported and makes the item unassigned (raw text kept, warning). |
| OQ-8 | Q-25 / D-49 | Warn only when the line has `by` or `due` followed by non-date text **and** no due date was found on the line. Also warn when an owner name matches nobody. |
| OQ-9 | Q-26 / D-50 | Use the definitions as written in this spec. "Files read" = every valid `.md` file scanned, including unchanged ones. "Duplicates merged" = occurrences beyond the first per item. |
| OQ-10 | Q-27, Q-01 / D-51, D-25 | A folder with no `.md` files: exit 1 `no .md files found in <folder>`. A missing folder or bad `--people` path: exit 2 (usage). Nothing at all ingested: exit 1. |
| OQ-11 | Q-17 / D-41 | The people CSV has a required header `name,email`. Names match case-insensitively, and a file email overrides an empty one. A missing or unreadable file aborts ingest with exit 2 before any change. A bad row is skipped with a warning. |
| OQ-12 | Q-18 / D-42 | When the set of known people changes, every note is re-parsed, not only the changed ones. |
| OQ-13 | Q-28 / D-52 | A UTF-8 BOM is accepted and stripped. |
| OQ-14 | Q-29 / D-53 | `~~~` fences are supported. An unclosed fence or comment excludes the rest of the file, with a warning. YAML block-list attendees are supported. `[-]`/`[~]` are not items. `ACTION:` matches in any case. Table headers match case-insensitively in any column order. |
| OQ-15 | Q-15, Q-13 / D-39, D-37 | Note identity = the relative path with `/`, the same across roots. New IDs are assigned by meeting date, then path, then line, then owner full name. |

**ING-077 totals:** only 32 ingested / 3 skipped / 1 ignored are fixed. The rest (9 people, 118 occurrences, 95 items, 13 done, 6 ambiguous, 5 unassigned, 23 duplicates merged) are provisional - confirmed by the first test run against the sample folder.

### Original wording of the questions

- OQ-1: Item line with no owner. A checkbox, `ACTION:` or table line with no ` to ` and no `@name:` (e.g. `- [ ] Book the venue`, only present in the non-note `2026-09-19-offsite-draft.txt`) is not covered. Options: (a) unassigned item with empty owner text and the whole text as task; (b) not an item. Edge case "items with no owner" makes this relevant; no `.md` sample contains such a line.
- OQ-2: Checkbox without a space after `]`. `requirements.md` shows `- [ ]Priya to send the revised quote by Friday` (no space). Options: (a) accept it as an item; (b) require a space. No sample note uses this form.
- OQ-3: Task text left awkward by due stripping. `2026-09-30-q4-offsite.md` line 11 `Lena to run the customer survey, results due 15 October` gives task `run the customer survey, results` under ING-054; `2026-10-02-finance-sync.md` line 10 gives `cut cloud costs by 10% — proposal`. Options: (a) accept as specified; (b) also strip a trailing comma/dash and a single word directly before `due` (e.g. `results`); (c) keep the whole original text as the task and only record the due date.
- OQ-4: Several parseable due phrases in one line (e.g. `by Friday, latest by 12 Oct`). Options: (a) the last one; (b) the first one; (c) the earliest date. Must the due phrase be at the end of the line? No sample has two parseable phrases.
- OQ-5: Week definition for `next <weekday>`, `end of week` and `end of next week`: Monday to Sunday (ISO) or Sunday to Saturday? All sample cases give the same result either way; it only differs for meetings held on a Sunday. Also, for `end of week` in a note dated Saturday or Sunday, is "that week's Friday" the day before the meeting (in the past) or the following Friday?
- OQ-6: Explicit date earlier in the year than the meeting (e.g. meeting 2026-12-28, `by 3 Jan`). The brief says the meeting's year is used, giving 2026-01-03, before the meeting. Confirm, or roll over to the next year when the result would be before the meeting date?
- OQ-7: Full name or surname in owner position (e.g. `Priya Nair to ...`, `Nair to ...`). Not in the samples. Options: (a) match full name exactly (case-insensitive), surname not supported; (b) treat the first word as first name and the rest as surname initial narrowing.
- OQ-8: Trigger for the "unrecognised due text" warning listed in the report decisions. `on` and `by` appear in many tasks without a date (`on the dashboard`, `on the demo`, `by 10%`). Options: (a) warn only for `by`/`due` followed by non-date text; (b) warn for all three markers; (c) no such warning. Should zero-match owners (unassigned with an unknown name, e.g. `Jordan`) also be warned?
- OQ-9: Exact definitions of the summary counts "items updated" and "duplicates merged" (e.g. updated = an existing item whose due date, status or occurrences changed; merged = occurrences attached to an item that already had an occurrence). With definition "merged = occurrences beyond the first per item", a fresh ingest of the sample folder gives 23. "Files read" on a re-run: all valid `.md` files, or only changed ones?
- OQ-10: Exit code for a folder with no `.md` files at all (empty folder): is that "nothing at all could be read" (non-zero) or "processed, 0 files" (exit 0)? Also, is the specific non-zero code value fixed (e.g. 1 vs 2)?
- OQ-11: People file: columns and header (see data-model OQ-5), and behaviour when the file is missing, unreadable or has a bad row: abort before ingesting (non-zero), or warn and continue?
- OQ-12: Re-resolution when the set of known people changes. If a new note or a people file adds a second `Sam`, items in unchanged files (hash skip, ING-062) keep their earlier resolution (`2026-09-23-standup.md` stays resolved to Sam Okafor) while a fresh database would make them ambiguous. Options: (a) accept (unchanged files are never re-parsed); (b) re-resolve all fallback-resolved owners whenever people change; (c) re-parse every file when the people set changes.
- OQ-13: UTF-8 with a byte-order mark (`EF BB BF`, common on Windows): accept and strip it, or treat as malformed? No sample has one (`scratch.md` starts with `FF FE`, which is invalid UTF-8 anyway).
- OQ-14: Variant syntax not in the samples: fenced code with `~~~`; an unclosed code fence or HTML comment (does the rest of the file count as excluded?); YAML front matter attendees as a block list (`- Name` lines); checkbox marks other than space/x/X (`[-]`, `[~]`); `ACTION:` in other cases (`Action:`); `Owner | Action | Due` headers in other cases or column orders. Options: (a) not supported (lines are not items / values ignored); (b) supported like the sample forms.
- OQ-15: The same relative path ingested from two different root folders (see data-model OQ-11), and whether ID assignment order for a fresh database is fixed (data-model OQ-9), which ING-078 relies on only for owners/dates/statuses, not for IDs.
