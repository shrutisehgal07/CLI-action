# Data model (shared spec)

This spec defines the logical data model that every actiontrack command (`ingest`, `list`, `done`, `followup`) reads and writes: the entities, their fields, how they relate, which values are derived rather than stored, how duplicate action items are recognised and merged, and how IDs stay stable. It is a logical model only. Physical column types, DDL, indexes and the SQL itself are decided in `plan.md` and `sql/`, not here. Parsing rules (what counts as an item, how owners and due phrases are read from a line) belong to `specs/ingest.md`; this spec only fixes what is stored once a line has been parsed.

Requirement IDs use the prefix `DM-`. Test cases for these requirements live in `tests/data-model/Test.md`.

## Conventions

- Logical types: `integer`, `text`, `ISO date` (`YYYY-MM-DD`), `timestamp` (ISO 8601 date-time), `boolean` (stored as 0/1), `enum(...)` (text restricted to the listed values).
- "Today" always means the value of the global `--today YYYY-MM-DD` option (defaulting to the system date at the CLI boundary). No rule in this spec reads the clock itself.
- Sample weekdays used below: 2026-09-01 is a Tuesday, 2026-09-18 a Friday, 2026-09-28 a Monday, 2026-10-01 a Thursday.

## Entities and fields

### `people`

One row per distinct person known to actiontrack.

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| id | integer | no | yes | Internal identifier. |
| full_name | text | no | yes | Full name as written in an attendee list or the people file, e.g. `Priya Nair`. |
| first_name | text | no | no | First word of `full_name`, e.g. `Priya`. Used for first-name resolution. |
| email | text | yes | no | Email address from the people file; null when the person is known only from attendee lists. |
| source | enum(attendee, people_file) | no | no | Where the person was first or last defined (see OQ-5). |

### `notes`

One row per successfully ingested note file.

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| id | integer | no | yes | Internal identifier. |
| path | text | no | yes | Path of the file relative to the folder given to `ingest`, always with `/` separators (changed per D-39), e.g. `2026-09-01-quote-portal-kickoff.md`. |
| content_hash | text | no | no | Hash of the file content at its last ingest; used to detect unchanged files. |
| title | text | yes | no | Meeting title from `# Meeting:` or front matter `title:`; null when absent. |
| meeting_date | ISO date | no | no | Resolved meeting date. |
| date_source | enum(header, front_matter, filename) | no | no | Where `meeting_date` came from. |
| last_ingested_at | timestamp | no | no | When the note was last read and synced. |

### `note_attendees`

Link between a note and the people listed as its attendees.

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| note_id | integer | no | (note_id, person_id) | The note. |
| person_id | integer | no | (note_id, person_id) | An attendee of that note. |

### `items`

One row per tracked action item (after duplicate merging).

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| id | integer | no | yes | Stable short integer shown to the user and passed to `done <id>`. |
| owner_state | enum(resolved, ambiguous, unassigned) | no | no | Whether the owner is one known person, one of several candidates, or nobody. |
| owner_person_id | integer | yes | no | The owner when `owner_state` is `resolved`; null otherwise. |
| owner_raw | text | no | no | Owner text as written in the note, e.g. `Priya N.`, `@anita`, `Someone`. May be empty when a line names no owner. |
| task | text | no | no | Display text of the task (owner, connective and recognised due phrase removed). |
| task_key | text | no | no | Normalized task text used in the duplicate key (DM-011). |
| due_date | ISO date | yes | no | The item's due date after merging (DM-016); null when no occurrence has one. |
| status | enum(open, done) | no | no | Stored status. `overdue` is never stored (DM-008). |
| done_origin | enum(note, cli) | yes | no | How the item became done; null while open. |
| done_at | ISO date | yes | no | The `--today` date of `done` or the meeting date of the first ticked occurrence (changed per D-31, D-36); null while open. |
| orphaned | boolean | no | no | 1 when no note currently contains an occurrence of the item (DM-028). |

### `item_candidates`

The candidate people for an item whose owner is ambiguous.

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| item_id | integer | no | (item_id, person_id) | The ambiguous item. |
| person_id | integer | no | (item_id, person_id) | One person the owner text could mean. |

### `occurrences`

One row per appearance of an item in a note (one note line can produce several occurrences when it names several owners).

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| id | integer | no | yes | Internal identifier. |
| item_id | integer | no | (item_id, note_id, line_no) | The merged item this appearance belongs to. |
| note_id | integer | no | (item_id, note_id, line_no) | The note it appears in. |
| line_no | integer | no | (item_id, note_id, line_no) | 1-based line number in the note file. |
| raw_text | text | no | no | The source line as written. |
| form | enum(checkbox, action_line, table_row) | no | no | Which item syntax the line used. |
| checked | boolean | no | no | 1 for a `[x]`/`[X]` checkbox, 0 otherwise. |
| due_raw | text | yes | no | The recognised due phrase as written in this line; null when none. |
| due_date | ISO date | yes | no | This occurrence's own resolved due date; null when none. |
| helper_note | text | yes | no | Helper text attached to the owner, e.g. `with Priya`; null when none. |

### `drafts`

One row per Gmail draft actiontrack has created.

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| id | integer | no | yes | Internal identifier. |
| person_id | integer | no | no | The owner the draft was written for. |
| gmail_draft_id | text | no | no | Draft identifier returned by Gmail when the draft was created. |
| created_at | timestamp | no | no | When the draft was created. |
| to_address | text | yes | no | The `To` address used; null when the person had no email. |

### `draft_items`

Which items each draft covered, and in which section.

| Field | Type | Null | Unique | Meaning |
|---|---|---|---|---|
| draft_id | integer | no | (draft_id, item_id) | The draft. |
| item_id | integer | no | (draft_id, item_id) | An item listed in it. |
| section | enum(overdue, open, confirm) | no | no | The draft section the item was listed under. |

### Relationships

| From | To | Cardinality |
|---|---|---|
| notes | note_attendees | one note has zero or more attendee rows |
| people | note_attendees | one person attends zero or more notes |
| people | items (owner_person_id) | one person owns zero or more resolved items |
| items | item_candidates | an ambiguous item has two or more candidate rows; other items have none |
| items | occurrences | one item has zero or more occurrences (zero only when orphaned) |
| notes | occurrences | one note has zero or more occurrences |
| people | drafts | one person has zero or more drafts |
| drafts | draft_items | one draft lists one or more items |

## Requirements

### Structure

**DM-001** (changed per D-79) The data model shall consist of exactly ten entities: `people`, `notes`, `note_attendees`, `items`, `item_candidates`, `occurrences`, `drafts`, `draft_items` and, per A-2 (DM-044, DM-045), `draft_requests` and `draft_request_items`, with the fields, nullability and uniqueness given in "Entities and fields".

- AC-DM-001.1: Given a newly initialised database, When its structure is inspected, Then the ten entities exist and each has exactly the fields listed above.
- AC-DM-001.2: Given a newly initialised database, When an `items` row is written with `status` = `overdue`, Then the write is rejected.

**DM-002** All calendar dates shall be stored as ISO `YYYY-MM-DD` and all timestamps as ISO 8601 date-times.

- AC-DM-002.1: Given `2026-09-09-qa-standup.md` (`Date: 9 September 2026`) is ingested, When its `notes` row is read, Then `meeting_date` is `2026-09-09`.
- AC-DM-002.2: Given `2026-10-03-sales-pipeline.md` has been ingested, When its `notes` row is read, Then `last_ingested_at` parses as an ISO 8601 date-time.

**DM-003** Every reference between entities shall point at an existing row: `note_attendees`, `occurrences`, `item_candidates`, `items.owner_person_id`, `drafts` and `draft_items` never reference a missing note, person, item or draft.

- AC-DM-003.1: Given the full sample folder has been ingested, When every reference field is checked, Then each one resolves to an existing row.

### People

**DM-004** A person shall be stored once per distinct `full_name`, however many notes list them, and `first_name` shall be the first word of `full_name`.

- AC-DM-004.1: Given the full sample folder is ingested (Priya Nair attends `2026-09-01-quote-portal-kickoff.md`, `2026-09-08-quote-portal-weekly.md` and many more), When `people` is read, Then there is exactly one row with `full_name` `Priya Nair`, and its `first_name` is `Priya`.
- AC-DM-004.2: Given the same ingest, When `people` is read, Then `Priya Nair` and `Priya Shah` are two rows sharing `first_name` `Priya`, and `Rahul Mehta` and `Rahul Verma` are two rows sharing `first_name` `Rahul`.

**DM-005** A person first learned from an attendee list shall be stored with `source` = `attendee` and a null `email`.

- AC-DM-005.1: Given `ingest` runs on the sample folder without `--people`, When the `Sam Okafor` row is read, Then `source` is `attendee` and `email` is null.

**DM-006** Loading a people file shall set the email of the person with the same `full_name`, creating the person if absent, so that one row per full name remains.

- AC-DM-006.1: Given the sample folder was ingested without `--people`, When `ingest` runs again with a people file listing `Sam Okafor` and an email address, Then there is still exactly one `Sam Okafor` row and its `email` is that address.
- AC-DM-006.2: Given a people file listing a person who attends no sample note, When it is loaded, Then a new `people` row exists for that person with the given email.

### Notes and attendees

**DM-007** Each successfully ingested note file shall have exactly one `notes` row, identified by its `path`; a skipped (malformed) file shall have no `notes` row and no occurrences.

- AC-DM-007.1: Given the full sample folder is ingested, When `notes` is read, Then there is one row for `2026-09-01-quote-portal-kickoff.md` and none for `scratch.md`, `2026-09-09-notes-final-v2.md`, `untitled.md` or `2026-09-19-offsite-draft.txt`.
- AC-DM-007.2: Given the same folder is ingested a second time unchanged, When `notes` is read, Then the number of rows is unchanged.

**DM-008** `notes.date_source` shall record where `meeting_date` came from: `header` for a `Date:` line, `front_matter` for a YAML `date:` field, `filename` for the ISO date at the start of the file name.

- AC-DM-008.1: Given `2026-09-01-quote-portal-kickoff.md` (`Date: 2026-09-01`), When ingested, Then `meeting_date` = `2026-09-01` and `date_source` = `header`.
- AC-DM-008.2: Given `2026-09-16-standup.md` (front matter `date: 2026-09-16`), When ingested, Then `meeting_date` = `2026-09-16` and `date_source` = `front_matter`.
- AC-DM-008.3: Given `2026-10-03-sales-pipeline.md` (`Date: sometime last week`), When ingested, Then `meeting_date` = `2026-10-03` and `date_source` = `filename`.
- AC-DM-008.4: Given `2026-09-14-onboarding-flow-design.md` (`Date: Monday, 14 September 2026`), When ingested, Then `meeting_date` = `2026-09-14` and `date_source` = `header`.

**DM-009** `note_attendees` shall hold one row per attendee listed by the note and none for a note that lists no attendees.

- AC-DM-009.1: Given `2026-09-16-standup.md` (`attendees: [Anita Desai, Lena Fischer, Meera Iyer]`), When ingested, Then its note has exactly three attendee rows, for those three people.
- AC-DM-009.2: Given `2026-09-23-standup.md` (no attendees line), When ingested, Then its note has no attendee rows.

### Status

**DM-010** `items.status` shall store only `open` or `done`; `overdue` shall never be stored and is always derived (DM-011).

- AC-DM-010.1: Given the full sample folder is ingested with `--today 2026-12-01`, When all `items` rows are read, Then every `status` is `open` or `done`.
- AC-DM-010.2: Given the same database, When `list` is run with `--today 2026-09-02` and then with `--today 2026-12-01`, Then no `items` row has changed between the two runs.

**DM-011** The displayed status of an item shall be derived as: `done` if `status` = `done`; otherwise `overdue` if `due_date` is not null and `due_date` is strictly before today; otherwise `open` (including items with no due date). The three values are mutually exclusive. Orphaned, ambiguous and unassigned items follow the same rule.

- AC-DM-011.1: Given `2026-09-10-acme-renewal-prep.md` line `- [ ] Lena to pull Acme's usage report for the last 6 months by tomorrow` (meeting 2026-09-10, so `due_date` 2026-09-11), When status is derived with today `2026-09-10`, Then it is `open`.
- AC-DM-011.2: Given the same item, When today is `2026-09-11` (equal to the due date), Then it is `open`.
- AC-DM-011.3: Given the same item, When today is `2026-09-12`, Then it is `overdue`.
- AC-DM-011.4: Given `2026-09-23-standup.md` line `- [ ] Sam to rotate the staging credentials` (no due date), When today is `2026-12-01`, Then it is `open`.
- AC-DM-011.5: Given the Acme quote item (DM-014 family, done via `2026-09-15-quote-portal-weekly.md`, `due_date` 2026-09-04), When today is `2026-12-01`, Then it is `done`, not `overdue`.

### Duplicate key and task normalization

**DM-012** Two parsed occurrences shall belong to the same item if and only if they have the same duplicate key: (owner identity, `task_key`). For a resolved owner, the owner identity is the resolved person (`owner_person_id`). The owner identity of an ambiguous owner is its sorted set of candidate people (changed per D-32); the owner identity of every unassigned owner is one shared "unassigned" identity (changed per D-33).

- AC-DM-012.1: Given `2026-09-01-quote-portal-kickoff.md` line `- [ ] Priya to send the revised quote to Acme by Friday` (attendees include only one Priya: Priya Nair) and `2026-09-08-quote-portal-weekly.md` line `- [ ] Priya N. to send revised quote to Acme — by Friday`, When both files are ingested, Then both lines are occurrences of one item owned by Priya Nair.
- AC-DM-012.2: Given `2026-09-29-billing-cutover-planning.md` and `2026-10-08-billing-go-no-go.md` each containing `- [ ] Karan to freeze invoice edits from 9 Oct`, When both are ingested, Then there is one item (owner Karan Joshi) with two occurrences.

**DM-013** `task_key` shall be computed from the item's `task` text (owner, connective ` to ` and any recognised due phrase with its separator already removed by ingest) by these steps, in order:

1. Convert to lower case (Unicode-aware).
2. Replace every character that is not a letter, a digit or whitespace with a single space (changed per D-38: `welcome-email` becomes `welcome email`, `go/no-go` becomes `go no go`, `Acme's` becomes `acme s`).
3. Split on whitespace (any run of whitespace, including non-breaking spaces and tabs).
4. Remove the whole words `the`, `a`, `an` (whole words only: `plan`, `another`, `then` are kept).
5. Join the remaining words with a single space.

Worked examples from the sample families (meeting date gives the resolved due date):

| Source note | Raw line | task | task_key | Occurrence due_date |
|---|---|---|---|---|
| `2026-09-01-quote-portal-kickoff.md` | `- [ ] Priya to send the revised quote to Acme by Friday` | `send the revised quote to Acme` | `send revised quote to acme` | 2026-09-04 |
| `2026-09-08-quote-portal-weekly.md` | `- [ ] Priya N. to send revised quote to Acme — by Friday` | `send revised quote to Acme` | `send revised quote to acme` | 2026-09-11 |
| `2026-09-15-quote-portal-weekly.md` | `- [x] Priya to send the revised quote to Acme` | `send the revised quote to Acme` | `send revised quote to acme` | null |
| `2026-09-01-quote-portal-kickoff.md` | `- [ ] Sam to confirm cloud budget with finance` | `confirm cloud budget with finance` | `confirm cloud budget with finance` | null |
| `2026-09-15-quote-portal-weekly.md` | `- [ ] Sam to confirm cloud budget with finance by Friday` | `confirm cloud budget with finance` | `confirm cloud budget with finance` | 2026-09-18 |
| `2026-09-22-quote-portal-weekly.md` | `- [x] Sam to confirm cloud budget with finance` | `confirm cloud budget with finance` | `confirm cloud budget with finance` | null |
| `2026-09-01-quote-portal-kickoff.md` | `- [ ] Rahul to set up the staging environment by 2026-09-08` | `set up the staging environment` | `set up staging environment` | 2026-09-08 |
| `2026-09-08-quote-portal-weekly.md` | `- [x] Rahul to set up the staging environment` | `set up the staging environment` | `set up staging environment` | null |
| `2026-09-03-billing-migration-sync.md` | `- [ ] Karan to export last quarter invoices by 10 Sep` | `export last quarter invoices` | `export last quarter invoices` | 2026-09-10 |
| `2026-09-17-billing-migration-sync.md` | `- [x] Karan to export last quarter invoices` | `export last quarter invoices` | `export last quarter invoices` | null |
| `2026-09-29-billing-cutover-planning.md` | `- [ ] Karan to freeze invoice edits from 9 Oct` | `freeze invoice edits from 9 Oct` | `freeze invoice edits from 9 oct` | null |
| `2026-10-08-billing-go-no-go.md` | `- [ ] Karan to freeze invoice edits from 9 Oct` | `freeze invoice edits from 9 Oct` | `freeze invoice edits from 9 oct` | null |
| `2026-09-30-standup.md` | `- [ ] Karan to approve the Q4 cloud spend by 2026-10-02` | `approve the Q4 cloud spend` | `approve q4 cloud spend` | 2026-10-02 |
| `2026-10-02-finance-sync.md` | `- [X] Karan to approve the Q4 cloud spend` | `approve the Q4 cloud spend` | `approve q4 cloud spend` | null |
| `2026-09-10-acme-renewal-prep.md` | `- [ ] Meera to book the renewal call with Acme's CTO` | `book the renewal call with Acme's CTO` | `book renewal call with acme s cto` | null |
| `2026-09-28-acme-renewal-checkin.md` | `- [ ] Meera to book the renewal call with Acme's CTO by Wednesday` | `book the renewal call with Acme's CTO` | `book renewal call with acme s cto` | 2026-09-30 |
| `2026-10-14-acme-renewal-wrapup.md` | `- [x] Meera to book the renewal call with Acme's CTO` | `book the renewal call with Acme's CTO` | `book renewal call with acme s cto` | null |
| `2026-10-08-billing-go-no-go.md` | `- [ ] Priya to circulate the go/no-go summary by EOD` | `circulate the go/no-go summary` | `circulate go no go summary` | 2026-10-08 |
| `2026-09-14-onboarding-flow-design.md` | `- [ ] Anita to finalise the welcome-email copy by Wed 16 Sep` | `finalise the welcome-email copy` | `finalise welcome email copy` | 2026-09-16 |

- AC-DM-013.1: Given each raw line in the table above is ingested from its source note, When the resulting occurrence's item is read, Then its `task_key` equals the table's `task_key` value.
- AC-DM-013.2: Given the task text `send the revised quote to Acme`, When `task_key` is computed, Then it equals the `task_key` of `send revised quote to Acme` (`send revised quote to acme`).
- AC-DM-013.3: Given the task text `review the plan`, When `task_key` is computed, Then it is `review plan` (the word `plan` is kept).
- AC-DM-013.4: Given the task text `freeze invoice edits from 9 Oct` (no due phrase: `from` never introduces one), When `task_key` is computed, Then `from 9 oct` is still part of it.

**DM-014** Occurrences with the same duplicate key shall be merged into exactly one item, and every occurrence shall stay linked to its own note and line.

- AC-DM-014.1: Given the three Acme quote lines (`2026-09-01-quote-portal-kickoff.md` line 9, `2026-09-08-quote-portal-weekly.md` line 9, `2026-09-15-quote-portal-weekly.md` line 9), When the folder is ingested, Then there is one item owned by Priya Nair with three occurrences whose (note path, `line_no`) are exactly those three.
- AC-DM-014.2: Given the three Meera renewal-call lines (`2026-09-10-acme-renewal-prep.md`, `2026-09-28-acme-renewal-checkin.md`, `2026-10-14-acme-renewal-wrapup.md`), When the folder is ingested, Then there is one item owned by Meera Iyer with three occurrences.

**DM-015** Occurrences whose owners resolve to different people shall never be merged, even when their wording is identical.

- AC-DM-015.1: Given an inline fixture note dated 2026-09-29 with attendees `Priya Nair, Priya Shah` and the lines `- [ ] Priya N. to update the runbook` and `- [ ] Priya S. to update the runbook`, When it is ingested, Then there are two items with the same `task_key` (`update runbook`), one owned by Priya Nair and one by Priya Shah.

**DM-016** An item whose owner is ambiguous shall never be merged with an item whose owner is resolved, even when one of the ambiguous candidates is that resolved person and the wording is identical.

- AC-DM-016.1: Given an inline fixture note dated 2026-10-08 with attendees `Priya Nair, Priya Shah` and the lines `- [ ] Priya to circulate the summary` and `- [ ] Priya N. to circulate the summary`, When it is ingested, Then there are two items: one ambiguous (candidates Priya Nair, Priya Shah) and one resolved to Priya Nair.

### Merge rules

**DM-017** An item shall be `done` if any of its occurrences is checked (`[x]` or `[X]`), regardless of the order or dates of the notes; a later ticked occurrence closes the item opened by earlier unticked ones.

- AC-DM-017.1: Given the Acme quote family (open on 2026-09-01 and 2026-09-08, `[x]` on 2026-09-15), When the folder is ingested, Then the item's `status` is `done` and `done_origin` is `note`.
- AC-DM-017.2: Given the Karan Q4 cloud spend family (`2026-09-30-standup.md` open, `2026-10-02-finance-sync.md` `[X]`), When ingested, Then the item's `status` is `done`.
- AC-DM-017.3: Given the Karan freeze-invoice family (both occurrences `[ ]`), When ingested, Then the item's `status` is `open`.

**DM-018** When occurrences of one item resolve to different due dates, the item's `due_date` shall be the earliest non-null occurrence due date; an occurrence with no due date shall never clear or replace an existing due date.

- AC-DM-018.1: Given the Acme quote family (occurrence dates 2026-09-04, 2026-09-11, null), When ingested, Then the item's `due_date` is `2026-09-04`.
- AC-DM-018.2: Given the Sam cloud budget family (null, 2026-09-18, null), When ingested, Then the item's `due_date` is `2026-09-18`.
- AC-DM-018.3: Given the Rahul beta deploy family (`2026-10-01-quote-portal-weekly.md` `by Friday` = 2026-10-02, `2026-10-06-quote-portal-weekly.md` `by tomorrow` = 2026-10-07, `2026-10-13-quote-portal-weekly.md` `[x]` no date), When ingested, Then the item's `due_date` is `2026-10-02`.
- AC-DM-018.4: Given only `2026-09-08-quote-portal-weekly.md` has been ingested (Acme item `due_date` 2026-09-11), When `2026-09-01-quote-portal-kickoff.md` is added to the folder and ingest runs again, Then the item keeps its ID and its `due_date` becomes `2026-09-04`.
- AC-DM-018.5: Given only `2026-09-15-quote-portal-weekly.md` has been ingested (Sam cloud budget item `due_date` 2026-09-18), When `2026-09-01-quote-portal-kickoff.md` (same item, no date) is added and ingest runs again, Then the item's `due_date` is still `2026-09-18`.

**DM-019** Each occurrence shall keep its own `due_raw` and `due_date` as resolved from its own line and note, independent of the merged item's `due_date`.

- AC-DM-019.1: Given the Acme quote family is ingested, When its occurrences are read, Then they have `due_date` 2026-09-04 (`2026-09-01-quote-portal-kickoff.md`), 2026-09-11 (`2026-09-08-quote-portal-weekly.md`) and null (`2026-09-15-quote-portal-weekly.md`), while the item's `due_date` is 2026-09-04.

**DM-020** Done shall be sticky: once an item's `status` is `done`, no later ingest, re-sync, unticked (`[ ]`) occurrence, removal of occurrences or orphaning shall set it back to `open`.

- AC-DM-020.1: Given the Acme quote item is `done` after ingesting the sample folder, When an inline fixture note dated 2026-10-20 with attendees `Priya Nair` and the line `- [ ] Priya to send the revised quote to Acme` is added and ingest runs, Then the item is still `done`.
- AC-DM-020.2: Given an item marked done with `done <id>` (e.g. `Sam to rotate the staging credentials` from `2026-09-23-standup.md`), When the unchanged folder is ingested again, Then the item is still `done` with `done_origin` `cli`.
- AC-DM-020.3: Given the Karan export-invoices item is `done` via `2026-09-17-billing-migration-sync.md`, When that file is removed from the folder and ingest runs, Then the item is still `done`.

**DM-021** `done_origin` and `done_at` shall be null while an item is open. When `done <id>` marks an item done, `done_origin` shall be `cli` and `done_at` the `--today` date of that command (changed per D-31). When an item becomes done because an occurrence is checked, `done_origin` shall be `note` and `done_at` the meeting date of the first ticked occurrence (changed per D-36).

- AC-DM-021.1: Given the Karan freeze-invoice item (open), When its fields are read, Then `done_origin` and `done_at` are null.
- AC-DM-021.2: Given the same item, When `done <id> --today 2026-10-15` is run, Then `status` = `done`, `done_origin` = `cli` and `done_at` = `2026-10-15` (changed per D-31).
- AC-DM-021.3: Given the Meera renewal-call family is ingested (ticked in `2026-10-14-acme-renewal-wrapup.md`), When the item is read, Then `done_origin` = `note`.

### Item IDs

**DM-022** Each item shall have a positive integer `id` assigned when the item is first created; the ID shall stay the same for as long as the item exists, across any number of re-ingests, re-syncs, orphaning and done changes, because the item is found again by its duplicate key.

- AC-DM-022.1: Given the full sample folder is ingested and the Acme quote item has ID N, When the same folder is ingested again, Then the Acme quote item still has ID N and the total number of items is unchanged.
- AC-DM-022.2: Given the Karan freeze-invoice item has ID M after ingesting only `2026-09-29-billing-cutover-planning.md`, When `2026-10-08-billing-go-no-go.md` is added and ingest runs, Then the merged item still has ID M.

**DM-023** An item ID shall never be reused: a newly created item shall always receive an ID greater than every ID ever assigned in that database, and items are never deleted.

- AC-DM-023.1: Given the sample folder has been ingested and the highest item ID is H, When a new inline fixture note with one new item is added and ingest runs, Then the new item's ID is greater than H.
- AC-DM-023.2: Given an item has become orphaned (DM-028), When ingest runs again, Then the item row still exists with its ID, and no other item takes that ID.

### Owner state

**DM-024** An item with `owner_state` = `resolved` shall have a non-null `owner_person_id`, no `item_candidates` rows, and `owner_raw` holding the owner text as written.

- AC-DM-024.1: Given `2026-09-08-quote-portal-weekly.md` line `- [ ] Priya N. to send revised quote to Acme — by Friday`, When ingested, Then the occurrence's item is `resolved` to Priya Nair with no candidates.
- AC-DM-024.2: Given `2026-09-18-design-review.md` line `- [ ] @anita: audit colour contrast on the dashboard by Mon`, When ingested, Then the item is `resolved` to Anita Desai.

**DM-025** An item with `owner_state` = `ambiguous` shall have a null `owner_person_id`, two or more `item_candidates` rows (one per matching person) and `owner_raw` holding the owner text as written.

- AC-DM-025.1: Given `2026-10-08-billing-go-no-go.md` line `- [ ] Priya to circulate the go/no-go summary by EOD` (attendees include Priya Nair and Priya Shah), When ingested, Then the item is `ambiguous`, `owner_person_id` is null, its candidates are exactly Priya Nair and Priya Shah, `owner_raw` is `Priya` and `due_date` is `2026-10-08`.
- AC-DM-025.2: Given `2026-09-23-standup.md` line `- [ ] Rahul to rebase the feature branch by Thursday` (no attendees; both Rahuls known from other notes), When the full sample folder is ingested, Then the item is `ambiguous` with candidates exactly Rahul Mehta and Rahul Verma.

**DM-026** An item with `owner_state` = `unassigned` shall have a null `owner_person_id`, no `item_candidates` rows, and `owner_raw` holding the raw owner text (group words, unknown names, the word `Owner`, or empty).

- AC-DM-026.1: Given `2026-09-10-acme-renewal-prep.md` line `- [ ] Someone to update the CRM notes`, When ingested, Then the item is `unassigned`, `owner_person_id` is null, it has no candidates and `owner_raw` is `Someone`.
- AC-DM-026.2: Given `2026-09-18-design-review.md` lines `- [ ] Everyone to review the prototype before the next review` and `- [ ] TBD to write the design-system changelog`, When ingested, Then both items are `unassigned` with `owner_raw` `Everyone` and `TBD` respectively.

**DM-027** A line that names several owners shall produce one item per owner, each with its own occurrence pointing at the same note and line; a helper named in parentheses shall be stored only as the occurrence's `helper_note`, never as an owner or candidate.

- AC-DM-027.1: Given `2026-09-18-design-review.md` line 12 `- [ ] Anita & Rahul to agree on the component API by Wednesday` (meeting 2026-09-18, a Friday; attendees include Rahul Mehta only), When ingested, Then there are two items with task `agree on the component API` and `due_date` 2026-09-23, one resolved to Anita Desai and one to Rahul Mehta, each with an occurrence at line 12 of that note.
- AC-DM-027.2: Given `2026-09-18-design-review.md` line 13 `- [ ] Lena (with Priya) to collect user feedback on the prototype by 2026-09-25`, When ingested, Then the item is resolved to Lena Fischer, has no candidates, and its occurrence has `helper_note` `with Priya`.

### Occurrences

**DM-028** `occurrences.form` shall record the item syntax and `checked` shall be 1 only for a ticked checkbox; `action_line` and `table_row` occurrences are always unchecked.

- AC-DM-028.1: Given `2026-09-30-q4-offsite.md`, When ingested, Then the occurrence for `ACTION: Karan to circulate the offsite summary tomorrow` has `form` `action_line` and `checked` 0, and the occurrence for `| Anita | Refresh the brand kit | 2026-10-09 |` has `form` `table_row` and `checked` 0.
- AC-DM-028.2: Given `2026-10-02-finance-sync.md` line `- [X] Karan to approve the Q4 cloud spend`, When ingested, Then its occurrence has `form` `checkbox` and `checked` 1.

### Orphaning and re-sync

**DM-029** An item shall have `orphaned` = 1 exactly when it has no occurrences after an ingest, and 0 otherwise. Orphaned items are kept with all their fields; an orphaned item that gains an occurrence again (same duplicate key) shall become `orphaned` = 0 with the same ID.

- AC-DM-029.1: Given `2026-09-23-standup.md` has been ingested (item `Sam to rotate the staging credentials`, ID S, its only occurrence), When the file is replaced by a modified fixture copy without that line and ingest runs, Then item S still exists with `orphaned` = 1, its `task`, owner and status unchanged, and no occurrences.
- AC-DM-029.2: Given item S is orphaned, When the original `2026-09-23-standup.md` content is restored and ingest runs, Then item S has `orphaned` = 0 and one occurrence, and no new item was created for that line.

**DM-030** When a previously ingested note has changed, its occurrences shall be replaced by the occurrences the file now contains; occurrences from other notes shall not change.

- AC-DM-030.1: Given the full sample folder is ingested, When `2026-09-08-quote-portal-weekly.md` is replaced by a modified fixture copy with line 11 (`Meera to ask Acme for their procurement contact`) removed and ingest runs, Then that note no longer has an occurrence for that line, the Acme quote item still has its occurrences from `2026-09-01-quote-portal-kickoff.md` and `2026-09-15-quote-portal-weekly.md`, and its occurrence from the modified note is still present.
- AC-DM-030.2: Given a note's content hash is unchanged, When ingest runs, Then its occurrences and `last_ingested_at` are untouched.

### Drafts

**DM-031** Every Gmail draft created by `followup` shall be recorded as one new `drafts` row for the owner it was written for, holding the Gmail draft ID, the creation time and the `To` address used (null when the person has no email); `drafts` rows are never updated or deleted, and re-running `followup` adds a new row rather than changing an earlier one.

- AC-DM-031.1: Given the sample folder was ingested without `--people` and Gmail is faked, When `followup Lena --today 2026-10-15` creates a draft, Then one `drafts` row exists with `person_id` = Lena Fischer, the fake's draft ID in `gmail_draft_id`, a `created_at` timestamp and a null `to_address`.
- AC-DM-031.2: Given that row exists, When `followup Lena --today 2026-10-15` runs again, Then there are two `drafts` rows for Lena Fischer with different `gmail_draft_id` values, and the first row is unchanged.

**DM-032** Each item listed in a draft shall be recorded in `draft_items` with the section it appeared under: `overdue`, `open` or `confirm` (the latter for ambiguous items where the draft's owner is a candidate).

- AC-DM-032.1: Given the full sample folder is ingested and `followup Lena --today 2026-10-15` creates a draft, When its `draft_items` are read, Then the item `pull Acme's usage report for the last 6 months` (due 2026-09-11) is recorded with section `overdue`.
- AC-DM-032.2: Given the full sample folder is ingested and `followup "Priya Nair" --today 2026-10-15` creates a draft, When its `draft_items` are read, Then the item `collect beta feedback from Acme` (from `2026-10-13-quote-portal-weekly.md`, due 2026-10-20) has section `open` and the ambiguous item `circulate the go/no-go summary` (from `2026-10-08-billing-go-no-go.md`) has section `confirm`.

## Requirements from resolved questions

**DM-033** `done <id>` shall store `done_at` as the `--today` date, not the system clock (D-31).

- AC-DM-033.1: Given the Karan freeze-invoice item (open), When `done <id> --today 2026-10-15` runs, Then `done_at` is `2026-10-15`.

**DM-034** The owner identity of an ambiguous item shall be its sorted set of candidate people, so identical tasks with the same candidate set merge (D-32).

- AC-DM-034.1: Given `Priya` (Priya Nair, Priya Shah) with the same task in `2026-09-17-billing-migration-sync.md` and `2026-10-08-billing-go-no-go.md`, When both are ingested, Then they are one ambiguous item with two occurrences.

**DM-035** All unassigned items shall share one "unassigned" owner identity, so the same `task_key` merges whatever the owner word was (D-33).

- AC-DM-035.1: Given `Someone to update the CRM notes` (`2026-09-10-acme-renewal-prep.md`) and an inline note with `TBD to update the CRM notes`, When both are ingested, Then they are one unassigned item with two occurrences.

**DM-036** The item's display `task` and `owner_raw` shall come from the occurrence in the newest note by `meeting_date`, with `notes.path` ascending as the tie-break (D-34).

- AC-DM-036.1: Given the Acme quote family, When ingested, Then `owner_raw` is `Priya` and `task` is `send the revised quote to Acme` (from `2026-09-15-quote-portal-weekly.md`), not `Priya N.` from `2026-09-08-quote-portal-weekly.md`.

**DM-037** On every re-sync, `items.due_date` shall be recomputed as the earliest due date among the item's remaining occurrences, or null if none has one; an orphaned item keeps its last values (D-35).

- AC-DM-037.1: Given the Acme quote item (`due_date` 2026-09-04), When `2026-09-01-quote-portal-kickoff.md` is removed and ingest runs, Then `due_date` is `2026-09-11`.

**DM-038** The first closure shall win: a tick sets `done_origin` = `note` and `done_at` = the meeting date of the first ticked occurrence, and a later tick or `done` shall never change `done_origin` or `done_at` (D-36).

- AC-DM-038.1: Given the Acme quote item done via `2026-09-15-quote-portal-weekly.md`, When `done <id> --today 2026-10-15` runs, Then `done_origin` stays `note` and `done_at` stays `2026-09-15`.

**DM-039** New item IDs in one ingest run shall be assigned in order of meeting date, then note path, then line number, then owner full name, so the same folder in a fresh database always gets the same IDs (D-37).

- AC-DM-039.1: Given the full sample folder ingested into two fresh databases, When the (ID, `task_key`, owner) lists are compared, Then they are identical.

**DM-040** `notes.path` shall be the path relative to the ingested folder with `/` separators, so the same relative path from a different root is the same note (D-39).

- AC-DM-040.1: Given `sub\2026-09-01-x.md` ingested on Windows, When `notes` is read, Then `path` is `sub/2026-09-01-x.md`.

**DM-041** `people` rows shall never be deleted, even when no note lists the person any more (D-40).

- AC-DM-041.1: Given Lena Fischer is only in `2026-09-16-standup.md`, When that file is removed and ingest runs, Then the `Lena Fischer` row still exists.

**DM-042** The people CSV shall have the required header `name,email` (D-41); a missing or wrong header aborts ingest (default).

- AC-DM-042.1: Given a CSV `name,email` with `Sam Okafor,sam@example.com`, When loaded, Then `Sam Okafor` has that email.

**DM-043** When the set of known people changes (new person, or a person loaded from the people file), every note shall be re-parsed, even if its content hash is unchanged (D-42).

- AC-DM-043.1: Given only `2026-09-23-standup.md` (no attendees) is ingested with `Rahul` resolving to Rahul Mehta, When a note introducing Rahul Verma is added and ingest runs, Then the `Rahul` item becomes ambiguous (the old item is orphaned, done stays sticky).

## Resolved questions

All answered 2026-12-01 with the recommended option (see `open-questions.md` and the README decision log, D-(24+n) = Q-n). These answers are binding on this spec.

| Local | Q / D | Answer |
|---|---|---|
| OQ-1 | Q-08 / D-32 | The owner identity of an ambiguous item is its sorted set of candidate people, so the same task by the same ambiguous `Priya` (Nair + Shah) merges. It never merges with a resolved owner (DM-016). |
| OQ-2 | Q-09 / D-33 | One shared "unassigned" identity: the same `task_key` with no owner is one item, whatever owner word was used (`Someone`, `TBD`, `Everyone`, `Team`, unknown, none). |
| OQ-3 | Q-10 / D-34 | Display `task` and `owner_raw` come from the occurrence in the newest note by meeting date (filename ascending on ties). |
| OQ-4 | Q-11 / D-35 | On re-sync, `due_date` is recomputed as the earliest due date among the remaining occurrences, or null if none has one. Orphaned items keep their last values. |
| OQ-5 | Q-17 / D-41 | The people CSV has a required header `name,email`. Names match attendees case-insensitively, and a people-file email overrides an empty one (`source = people_file` when the person is in the file). A missing or unreadable file aborts ingest (exit 2) before any change. A bad row is skipped with a warning. |
| OQ-6 | Q-05 / D-29 | Global `--db PATH`, default `./actiontrack.db`. list/done/followup with no DB file give exit 1 `no database found; run 'actiontrack ingest <folder>' first`, and no empty DB is created (D-30). |
| OQ-7 | Q-07 / D-31 | `done_at` stores the `--today` date. `last_ingested_at` and `drafts.created_at` are real timestamps used for audit only, and tests do not assert their values. |
| OQ-8 | Q-12 / D-36 | A tick sets `done_origin = note` and `done_at` = the meeting date of the first ticked occurrence. The first closure wins: a later tick or CLI `done` never overwrites origin or date. |
| OQ-9 | Q-13 / D-37 | New item IDs are assigned in order of meeting date, then note path, then line number, then owner full name. The same folder in a fresh DB always gets the same IDs. |
| OQ-10 | Q-14 / D-38 | Joining punctuation is replaced by a space (DM-013 changed). Filler words are only `the`, `a`, `an`. |
| OQ-11 | Q-15 / D-39 | `notes.path` is the path relative to the ingested folder, always with `/`. The same relative path from a different root is the same note. |
| OQ-12 | Q-16 / D-40 | People are never deleted. |
| (new) | Q-18 / D-42 | When the set of known people changes, every note is re-parsed. An item whose owner identity changes gets a new duplicate key, and the old item becomes orphaned (done stays sticky). |

### Original wording of the questions

- OQ-1: What owner identity does an ambiguous item use in the duplicate key? Options: (a) the sorted set of candidate people, so `Priya` (ambiguous Nair/Shah) in `2026-09-17-billing-migration-sync.md` and the same wording in `2026-10-08-billing-go-no-go.md` merge; (b) the candidate set plus `owner_raw`; (c) ambiguous items never merge with anything.
- OQ-2: What owner identity does an unassigned item use in the duplicate key? Options: (a) lower-cased `owner_raw` (so `Everyone to X` merges with `Everyone to X`, but not with `Team to X`); (b) a single shared "unassigned" identity (all unassigned items with the same task merge); (c) unassigned items never merge.
- OQ-3: When merged occurrences have different wording (e.g. `send the revised quote to Acme` vs `send revised quote to Acme`) or different owner text (`Priya` vs `Priya N.`), which occurrence supplies the item's display `task` and `owner_raw`? Options: first ingested, newest note by meeting date, oldest note by meeting date.
- OQ-4: When a re-sync removes or changes the occurrence that supplied the item's earliest due date, is `items.due_date` recomputed from the remaining occurrences (possibly becoming later or null), or kept as previously stored? (Orphaned items keep their values in either case.)
- OQ-5: People file: which CSV columns (e.g. `full_name,email`; header required?), and what `source` a person has when they appear both in attendee lists and in the people file (`people_file` overrides `attendee`, or first source wins)? Is a people-file name matched to an attendee name case-sensitively or case-insensitively?
- OQ-6: Where does the database live: a fixed file name in the working directory, a per-user location, or a global `--db PATH` option (with which default)?
- OQ-7: Which clock supplies audit timestamps (`notes.last_ingested_at`, `items.done_at`, `drafts.created_at`): the real system clock, or a value derived from the injected `--today` (needed for fully deterministic tests)?
- OQ-8: For an item that becomes done from a ticked line, what is `done_at`: null, the ingest time, or the meeting date of the first ticked occurrence? And if an item already done from a note is later run through `done <id>` (or the reverse), are `done_origin`/`done_at` kept from the first time it became done or overwritten?
- OQ-9: In what order are IDs assigned to new items within one ingest run (e.g. by note path, then line number, then owner name), so that a fresh database built from the same folder always gets the same IDs?
- OQ-10: Normalization detail: should word-joining punctuation (hyphen, slash, apostrophe) be deleted, as DM-013 states (`go/no-go` -> `gonogo`, `Acme's` -> `acmes`), or replaced by a space (`go no go`, `acme s`)? Should the filler-word list contain more than `the`, `a`, `an`?
- OQ-11: How is `notes.path` stored so that it is stable across platforms and ingest roots: always with `/` separators? And if `ingest` is run on two different folders that contain the same relative path, are they the same note or two notes?
- OQ-12: Are `people` rows ever deleted (for example a person who no longer appears in any note after re-syncs), or kept forever like items?

## Amendment A-2: pending draft requests (approved 2026-12-01, D-70)

The two-phase followup (followup.md section 9) needs two more tables. `drafts` and `draft_items` keep their meaning (DM-031, DM-032): they are written only when a Gmail draft id is recorded.

| Table | Field | Type | Null | Meaning |
|---|---|---|---|---|
| `draft_requests` | id | integer | no | Request id, never reused |
| | person_id | integer -> people | no | Owner the draft is for |
| | to_address | text | yes | Email used, null when the person has none |
| | subject | text | no | Exact subject |
| | body | text | no | Exact body (LF, trailing newline, D-64) |
| | status | text | no | `pending`, `created` or `failed` |
| | created_at | timestamp | no | Audit only (D-31) |
| | gmail_draft_id | text | yes | Set when recorded |
| | failure_reason | text | yes | Set when failed |
| `draft_request_items` | request_id, item_id, section | integer, integer, text | no | Items listed in the request, with section `overdue`/`open`/`confirm` |

**DM-044** A draft request's status shall move only from `pending` to `created` or from `pending` to `failed`, exactly once. `created` and `failed` are final.
- AC-DM-044.1: Given request 1 is `failed`, When `followup --record 1 r-x` runs, Then request 1 stays `failed` and no `drafts` row is written (FUP-059).

**DM-045** When a request is recorded, the new `drafts` row shall copy the request's `person_id` and `to_address` and take the given Gmail draft id. Its `draft_items` rows shall equal the request's `draft_request_items` rows.
- AC-DM-045.1: Given pending request 1 for Priya Nair with 7 `draft_request_items` (3 overdue, 1 open, 3 confirm), When `followup --record 1 r-abc123` runs, Then the new `drafts` row has Priya Nair's `person_id` and `gmail_draft_id` `r-abc123`, and its 7 `draft_items` rows have the same item ids and sections.
