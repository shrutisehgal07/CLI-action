# Spec: followup

`actiontrack followup <owner>` or `actiontrack followup --all` builds one plain-text follow-up email per owner. The email lists that owner's overdue and open action items, plus any ambiguous items they may own. The CLI saves it as a **Gmail draft** for a person to review. The tool **never sends mail**. This spec names the mail side only as "the Gmail draft gateway" and its single operation `create_draft`. How the gateway reaches Gmail is decided in `plan.md`.

Vocabulary (`people`, `items`, `item_candidates`, `occurrences`, `notes`, `drafts`, `draft_items`, `owner_state`, `orphaned`) is defined in `data-model.md`. "Today" is the global `--today YYYY-MM-DD` value. Item status is computed from it: an item is **overdue** when it is not done and its due date is strictly before today. It is **open** when it is not done and not overdue, which includes items with no due date. In tests the Gmail draft gateway is always a fake that records calls. No test ever touches a real mailbox.

Unless stated otherwise, the acceptance criteria assume that all 36 sample notes from `tests/fixtures/notes/` were ingested and that `--today 2026-10-15` is given.

## 1. Arguments and owner selection

**FUP-001** The `followup` command shall accept exactly one of two forms: `followup <owner>` or `followup --all`.
- AC-FUP-001.1 Given the samples are ingested, when `followup "Priya Nair" --today 2026-10-15` runs, then the command completes with exit 0 and creates exactly one draft.
- AC-FUP-001.2 Given the samples are ingested, when `followup --all --today 2026-10-15` runs, then the command completes with exit 0 and creates one draft per qualifying owner (see FUP-015).

**FUP-002** `<owner>` given as a person's full name shall select that person.
- AC-FUP-002.1 Given `people` holds `Priya Nair`, when `followup "Priya Nair"` runs, then the draft is for Priya Nair (`drafts.person_id` = Priya Nair) and not for Priya Shah.

**FUP-003** `<owner>` given as a first name that matches exactly one person shall select that person.
- AC-FUP-003.1 Given `Karan Joshi` is the only person whose first name is Karan, when `followup Karan` runs, then the draft is for Karan Joshi.
- AC-FUP-003.2 Given `Meera Iyer` is the only Meera, when `followup Meera` runs, then the draft is for Meera Iyer.

**FUP-004** (changed per D-25, D-26) `<owner>` given as a first name that matches two or more people shall be an error. The error is written to stderr and lists every candidate's full name. The command exits 1, calls `create_draft` zero times and writes no `drafts` or `draft_items` rows.
- AC-FUP-004.1 Given Priya Nair and Priya Shah exist, when `followup Priya` runs, then stderr names `Priya Nair` and `Priya Shah`, the exit code is 1, the fake gateway records 0 calls and the `drafts` table is unchanged.
- AC-FUP-004.2 Given Rahul Mehta and Rahul Verma exist, when `followup Rahul` runs, then stderr names `Rahul Mehta` and `Rahul Verma`, the exit code is 1, the fake gateway records 0 calls and no rows are written.

**FUP-005** (changed per D-28, D-25, D-26) `<owner>` that matches no person shall be an error: the CLI writes `unknown person: <owner>` to stderr (with `<owner>` as typed), exits 1, calls `create_draft` zero times and writes no `drafts` row.
- AC-FUP-005.1 Given no person named Zoe exists, when `followup Zoe --today 2026-10-15` runs, then stderr contains `unknown person: Zoe`, stdout is empty, the exit code is 1, the fake gateway records 0 calls and the `drafts` table is unchanged.
- AC-FUP-005.2 Given the samples (where `Someone` is only a group word, never a person), when `followup Someone` runs, then stderr contains `unknown person: Someone`, the exit code is 1 and the fake gateway records 0 calls.

**FUP-006** (changed per D-25) Giving both `<owner>` and `--all` shall be a usage error. The usage message goes to stderr, the command exits 2, calls `create_draft` zero times and writes no rows.
- AC-FUP-006.1 Given the samples are ingested, when `followup "Priya Nair" --all` runs, then a usage error is written to stderr, the exit code is 2 and the fake gateway records 0 calls.

**FUP-007** (changed per D-25) Giving neither `<owner>` nor `--all` shall be a usage error. The usage message goes to stderr, the command exits 2 and calls `create_draft` zero times.
- AC-FUP-007.1 Given the samples are ingested, when `followup` runs with no owner and no `--all`, then a usage error is written to stderr, the exit code is 2 and the fake gateway records 0 calls.

## 2. Which items go in a draft

**FUP-008** A draft for a person shall list every item whose `owner_state` is `resolved` and whose owner is that person, where the item is not done and not orphaned. Each item is classed as overdue or open using `--today`.
- AC-FUP-008.1 Given `2026-10-13-quote-portal-weekly.md` (`- [ ] Priya to collect beta feedback from Acme by 2026-10-20`, resolved to Priya Nair, due 2026-10-20), when `followup "Priya Nair" --today 2026-10-15` runs, then the item is listed under **Open**.
- AC-FUP-008.2 Given the same item, when `followup "Priya Nair" --today 2026-10-21` runs, then the item is listed under **Overdue**.
- AC-FUP-008.3 Given the same item, when `followup "Priya Nair" --today 2026-10-20` runs (due date equals today), then the item is listed under **Open**, because overdue requires a due date strictly before today.
- AC-FUP-008.4 Given `2026-09-30-standup.md` (`- [ ] Priya to share the Q4 roadmap draft by Friday`, attendees include only one Priya, so it resolves to Priya Nair; meeting Wed 2026-09-30, due Fri 2026-10-02), when `followup "Priya Nair" --today 2026-10-15` runs, then the item is listed under **Overdue**.
- AC-FUP-008.5 Given an inline fixture item resolved to Priya Nair with no due date, when `followup "Priya Nair"` runs, then the item is listed under **Open** with `no due date`.

**FUP-009** Done items shall never appear in a draft, whether they were ticked in a note or marked done with `done <id>`.
- AC-FUP-009.1 Given the Acme quote family (`2026-09-01-quote-portal-kickoff.md` `[ ]`, `2026-09-08-quote-portal-weekly.md` `[ ]`, `2026-09-15-quote-portal-weekly.md` `[x]`) merged into one done item for Priya Nair, when `followup "Priya Nair"` runs, then "send the revised quote to Acme" appears in no section.
- AC-FUP-009.2 Given `notify customers about the maintenance window` (`2026-09-29-billing-cutover-planning.md` `[ ]`, `2026-10-08-billing-go-no-go.md` `[x]`, both `Priya N.`), when `followup "Priya Nair"` runs, then that item appears in no section.
- AC-FUP-009.3 Given the item from AC-FUP-008.1 was marked done with `done <id>`, when `followup "Priya Nair" --today 2026-10-15` runs, then that item is not in the draft.

**FUP-010** Orphaned items (`orphaned` = 1) shall never appear in a draft.
- AC-FUP-010.1 Given an inline fixture note containing `- [ ] Meera to send the pricing deck by 2026-10-20` is ingested, and the note is then edited to remove that line and re-ingested (the item becomes orphaned), when `followup Meera --today 2026-10-15` runs, then the pricing deck item is not in any section.

**FUP-011** Unassigned items (`owner_state` = `unassigned`) shall never appear in any draft, with either `<owner>` or `--all`.
- AC-FUP-011.1 Given `2026-09-30-q4-offsite.md` (`- [ ] Everyone to submit their Q4 goals by 7 Oct`, unassigned), when `followup --all --today 2026-10-15` runs, then no created draft contains "submit their Q4 goals".

**FUP-012** A draft for a person shall not contain items that belong to other people. This includes items whose text mentions that person and ambiguous items for which that person is not a candidate.
- AC-FUP-012.1 Given `2026-09-09-qa-standup.md` (`- [ ] Priya to set up the test data`, resolved to Priya Shah, the only Priya attending), when `followup "Priya Nair"` runs, then "set up the test data" is not in the draft.
- AC-FUP-012.2 Given `2026-09-18-design-review.md` (`- [ ] Lena (with Priya) to collect user feedback on the prototype by 2026-09-25`, owner Lena Fischer), when `followup "Priya Nair"` runs, then the item is not in the draft.
- AC-FUP-012.3 Given `2026-09-30-q4-offsite.md` (`- [ ] Rahul to prepare the architecture overview by Friday`, ambiguous between Rahul Mehta and Rahul Verma), when `followup "Priya Nair"` runs, then the item is not in the draft.

**FUP-013** An item whose `owner_state` is `ambiguous`, whose `item_candidates` include the person, and which is not done and not orphaned shall appear in that person's draft under **Please confirm if this is yours**. It shall not appear under Overdue or Open.
- AC-FUP-013.1 Given `2026-09-17-billing-migration-sync.md` (attendees include both Priya Shah and Priya Nair; `- [ ] Priya to sign off the cutover checklist by Monday`, ambiguous), when `followup "Priya Nair" --today 2026-10-15` runs, then the item is listed under **Please confirm if this is yours** with due 2026-09-21 and not under Overdue.
- AC-FUP-013.2 Given the same samples, when `followup "Priya Shah" --today 2026-10-15` runs, then the same item is listed under **Please confirm if this is yours** in Priya Shah's draft.

**FUP-014** When a person has no item for Overdue, Open or Please confirm, the CLI shall create no draft, print a message saying there is nothing to follow up, and exit 0. No `drafts` row is written. (changed per D-60: a person with *only* Please-confirm items is not in this case; they get a draft, see FUP-034.) With `--json` the stdout is `[]` and the message `Nothing to follow up for <Full Name>.` goes to stderr instead (D-76).
- AC-FUP-014.1 Given an inline fixture where every item owned by Sam Okafor is done, when `followup Sam` runs, then the fake gateway records 0 calls, a "nothing to follow up" message names Sam Okafor, the exit code is 0 and the `drafts` table is unchanged.
- AC-FUP-014.2 Given the same fixture, when `followup Sam --json` runs, then stdout is exactly `[]`, stderr holds `Nothing to follow up for Sam Okafor.`, the exit code is 0, no request row is written and the fake gateway records 0 calls.

## 3. `--all`

**FUP-015** (changed per D-60) `followup --all` shall create exactly one draft for each person who has at least one item that would be listed in their own draft: a resolved, not-done, non-orphaned item they own (FUP-008), or an ambiguous, not-done, non-orphaned item that lists them as a candidate (FUP-013). No person gets more than one draft per run.
- AC-FUP-015.1 Given the samples are ingested, when `followup --all --today 2026-10-15` runs, then the fake gateway records exactly one `create_draft` call per qualifying person and one `drafts` row per call: 9 calls, for the 9 people listed in AC-FUP-044.1.
- AC-FUP-015.2 Given the same run, then Priya Nair's draft from `--all` has the same sections and items as the draft from `followup "Priya Nair" --today 2026-10-15`.

**FUP-016** `followup --all` shall never create a draft for unassigned items. No draft is addressed to a group word such as `Everyone`, `Team`, `Someone`, `TBD` or `Owner`.
- AC-FUP-016.1 Given `2026-09-30-q4-offsite.md` (`Everyone to submit their Q4 goals by 7 Oct`), when `followup --all` runs, then no draft is created for "Everyone" and no `drafts` row has a null `person_id`.

**FUP-017** When no person qualifies, `followup --all` shall create no draft, print a message saying there is nothing to follow up, and exit 0. With `--json` the stdout is `[]` and the nothing-to-follow-up message goes to stderr instead (D-76).
- AC-FUP-017.1 Given an inline fixture where every item is done or unassigned, when `followup --all` runs, then the fake gateway records 0 calls and the exit code is 0.
- AC-FUP-017.2 Given the same fixture, when `followup --all --json` runs, then stdout is exactly `[]`, stderr holds the nothing-to-follow-up message, the exit code is 0 and no request row is written.

## 4. Draft content

**FUP-018** (changed per D-61) The subject shall be exactly `Follow-up: your open action items (<N>)`, where `<N>` is the whole number defined in FUP-036 (every listed item, including the Please-confirm section).
- AC-FUP-018.1 Given an inline fixture where Karan Joshi has 2 overdue and 1 open resolved item and no ambiguous items, when `followup Karan` runs, then the subject is exactly `Follow-up: your open action items (3)`.

**FUP-019** (changed per D-61) The first line of the body shall be exactly `Hi <First>,`, where `<First>` is the owner's first name only.
- AC-FUP-019.1 Given `followup "Priya Nair"`, then the greeting contains `Priya` and does not contain `Nair`.
- AC-FUP-019.2 Given the samples, when `followup Karan --today 2026-10-15` runs, then the first line of the body is exactly `Hi Karan,`.

**FUP-020** (changed per D-61) The body shall present the sections in this order: **Overdue**, **Open**, **Please confirm if this is yours**, with the heading lines exactly `Overdue`, `Open` and `Please confirm if this is yours`. Each item appears in exactly one section. A section with no items is left out (FUP-037).
- AC-FUP-020.1 Given the Priya Nair worked example (section 7), then the line `Overdue` comes before the line `Open`, `Open` comes before `Please confirm if this is yours`, and no item appears twice.

**FUP-021** (changed per D-61) Each item line shall be exactly `- <task> (due YYYY-MM-DD) - from <Meeting title>, YYYY-MM-DD`, or `- <task> (no due date) - from <Meeting title>, YYYY-MM-DD` when the item has no due date. The second date is the source meeting's date; which source meeting is shown is FUP-041. The owner prefix and the due phrase are not repeated in the task text.
- AC-FUP-021.1 Given `2026-10-06-quote-portal-weekly.md` (Tue 2026-10-06, `- [ ] Priya to write the beta test checklist by Thursday`), then Priya Nair's draft contains the line `- write the beta test checklist (due 2026-10-08) - from Quote portal weekly, 2026-10-06`, and no line contains `by Thursday`.
- AC-FUP-021.2 Given `2026-09-30-q4-offsite.md` (`- [ ] Priya to own the hiring plan for the two QA roles`, no due phrase), then Priya Nair's draft contains the line `- own the hiring plan for the two QA roles (no due date) - from Q4 planning offsite, 2026-09-30`.

**FUP-022** The body shall be plain text with a neutral sign-off. It contains no sender name, signature or other invented identity.
- AC-FUP-022.1 Given any created draft, then the body contains no HTML markup and no personal name in the sign-off.

**FUP-023** The draft's To address shall be the owner's `people.email`, which comes from the people file.
- AC-FUP-023.1 Given `ingest <folder> --people people.csv`, where the people file gives Priya Nair an email address, when `followup "Priya Nair"` runs, then the `create_draft` call's To is exactly that address and `drafts.to_address` stores it.

**FUP-024** (changed per D-26) When the owner has no email, the draft shall still be created with an empty To, and the CLI shall write a warning that names the owner to stderr. The warning does not change the exit code.
- AC-FUP-024.1 Given the samples are ingested without `--people`, when `followup "Priya Nair"` runs, then exactly one `create_draft` call is recorded with an empty To, a warning on stderr names `Priya Nair` as having no email address, stdout does not contain that warning, `drafts.to_address` is null, and the exit code is 0.

## 5. Recording, re-runs and failures

**FUP-025** For every draft created, the CLI shall record one `drafts` row (`person_id`, `gmail_draft_id` returned by `create_draft`, `created_at`, `to_address`) and one `draft_items` row per listed item, with `section` set to `overdue`, `open` or `confirm` to match the section the item appeared in.
- AC-FUP-025.1 Given the Priya Nair worked example, after the run there is 1 new `drafts` row with the fake's returned draft id, and 7 `draft_items` rows: 3 `overdue`, 1 `open`, 3 `confirm`.

**FUP-026** Re-running followup for an owner shall create a new draft through `create_draft`. An earlier draft is never updated, replaced or deleted.
- AC-FUP-026.1 Given `followup "Priya Nair"` has already run once, when it runs again, then the fake gateway records a second `create_draft` call, no other gateway operation is called, and the `drafts` table holds two rows for Priya Nair with different `gmail_draft_id` values.

**FUP-027** (changed per D-26, D-78) When an earlier draft is recorded for the same owner, the CLI shall write to stderr, when `--record` records the new draft, one notice per earlier recorded draft, in the form `notice: earlier draft for <Full Name> exists (draft id <id>, created YYYY-MM-DDTHH:MM:SS); delete it in Gmail if stale`, so the user can delete stale drafts in Gmail. Pending or failed requests are not drafts and never trigger this notice.
- AC-FUP-027.1 Given the second run in AC-FUP-026.1, then stderr includes a notice in the FUP-027 form naming the first run's `gmail_draft_id` and its creation time (seconds precision, no timezone suffix), and stdout does not.
- AC-FUP-027.2 Given an owner with no earlier recorded draft, when followup runs for them, then no such notice is printed.

**FUP-028** (changed per D-62) When `create_draft` fails (gateway unavailable or returns an error), the CLI shall report the error for that owner and write no `drafts` or `draft_items` row for the failed draft. It shall not retry through any other mail operation. Exit code and stream: FUP-045. Behaviour of `--all` after a failure: FUP-046.
- AC-FUP-028.1 Given a fake gateway that raises an error on `create_draft`, when `followup "Priya Nair"` runs, then an error naming Priya Nair is reported, the `drafts` table is unchanged, and the fake records no operation other than the failed `create_draft`.

**FUP-029** (changed per D-26) For each draft created, the CLI shall write one "draft created" line to stdout that contains the owner's full name and the returned Gmail draft id.
- AC-FUP-029.1 Given Priya Nair has no earlier recorded draft and the fake returns draft id `draft-001`, when `followup "Priya Nair"` runs, then stdout contains a line with both `Priya Nair` and `draft-001`, and stderr does not contain `draft-001`.

## 6. Never send (hard requirements)

**FUP-030** The only Gmail operation that `followup` (or any other command) invokes shall be `create_draft`.
- AC-FUP-030.1 Given a recording fake gateway, when `followup --all --today 2026-10-15` runs on the samples, then every recorded call is `create_draft`. There are no `send_message`, `reply`, `forward`, `update_draft` or delete calls.

**FUP-031** The Gmail draft gateway shall expose no operation that sends, replies to, forwards, updates or deletes mail. A test checks this.
- AC-FUP-031.1 Given the gateway interface, when a test lists its public operations, then the list is exactly `create_draft`.
- AC-FUP-031.2 Given the project source (`src/`, `sql/`), when a test searches it for the Gmail operation names `send_message`, `reply`, `forward` and `update_draft`, then none is invoked or referenced as a Gmail operation. Ordinary words such as "send" in task text do not count.

**FUP-032** The CLI shall offer no option, flag, subcommand, configuration setting or environment variable that sends mail (for example `--send`, `--send-now`, `--deliver`, `send`).
- AC-FUP-032.1 Given the samples, when `followup "Priya Nair" --send` runs, then it fails as an unknown option, exits non-zero and the fake gateway records 0 calls.
- AC-FUP-032.2 Given `actiontrack --help` and `actiontrack followup --help`, then neither lists a send-like option or command.

**FUP-033** If `create_draft` fails, the CLI shall not fall back to sending. Failure never results in mail being sent.
- AC-FUP-033.1 Given the failing fake from AC-FUP-028.1, then no send, reply or forward call is recorded (covered together with FUP-030 and FUP-031).

## 7. Worked example: Priya Nair, `--today 2026-10-15`

Setup: all samples ingested without `--people`. `untitled.md` (`Priya to send the slides by Friday`) is malformed and skipped, so it contributes nothing.

| Section | Task | Due | Source meeting | How it was derived |
|---|---|---|---|---|
| Overdue | prepare the renewal one-pager | 2026-10-02 | Acme renewal wrap-up, 2026-10-14 (newest source, D-58) | `2026-09-28-acme-renewal-checkin.md` (Mon 09-28, `by Friday` = 10-02) merged with `2026-10-14-acme-renewal-wrapup.md` (no due date). The earliest non-empty due date wins. Only Priya Nair attends both meetings. |
| Overdue | share the Q4 roadmap draft | 2026-10-02 | Team standup, 2026-09-30 | `2026-09-30-standup.md` (front matter, Wed 09-30, `by Friday`) |
| Overdue | write the beta test checklist | 2026-10-08 | Quote portal weekly, 2026-10-06 | `2026-10-06-quote-portal-weekly.md` (Tue 10-06, `by Thursday`) |
| Open | collect beta feedback from Acme | 2026-10-20 | Quote portal weekly, 2026-10-13 | `2026-10-13-quote-portal-weekly.md` (explicit date, not before today) |
| Confirm | sign off the cutover checklist | 2026-09-21 | Billing migration sync, 2026-09-17 | `2026-09-17-billing-migration-sync.md` (Thu 09-17, `by Monday`). Both Priyas attend, so the owner is ambiguous. |
| Confirm | own the hiring plan for the two QA roles | no due date | Q4 planning offsite, 2026-09-30 | `2026-09-30-q4-offsite.md`. All four same-first-name people attend, so the owner is ambiguous. |
| Confirm | circulate the go/no-go summary | 2026-10-08 | Billing migration go/no-go, 2026-10-08 | `2026-10-08-billing-go-no-go.md` (`by EOD` = meeting date). Both Priyas attend, so the owner is ambiguous. |

Excluded: send the revised quote to Acme (done, FUP-009), notify customers about the maintenance window (done), Lena's prototype feedback item (owner Lena, FUP-012), and all items resolved to Priya Shah (for example `2026-09-09-qa-standup.md`, `2026-09-25-qa-sync.md`, and `Priya S. to run the invoice rounding tests` in `2026-09-29-billing-cutover-planning.md`).

The draft is shown below and is definitive (per D-61): N counts every listed item including the confirm section (N = 7). Empty sections are omitted. Within a section, items are ordered by due date ascending, no due date last, then item ID. Each line shows the newest source meeting. The text is ASCII only.

```
To: (empty; warning printed to stderr: no email address for Priya Nair)
Subject: Follow-up: your open action items (7)

Hi Priya,

Here are your action items from recent meetings.

Overdue
- prepare the renewal one-pager (due 2026-10-02) - from Acme renewal wrap-up, 2026-10-14
- share the Q4 roadmap draft (due 2026-10-02) - from Team standup, 2026-09-30
- write the beta test checklist (due 2026-10-08) - from Quote portal weekly, 2026-10-06

Open
- collect beta feedback from Acme (due 2026-10-20) - from Quote portal weekly, 2026-10-13

Please confirm if this is yours
- sign off the cutover checklist (due 2026-09-21) - from Billing migration sync, 2026-09-17
- circulate the go/no-go summary (due 2026-10-08) - from Billing migration go/no-go, 2026-10-08
- own the hiring plan for the two QA roles (no due date) - from Q4 planning offsite, 2026-09-30

Thanks
```

Recorded: 1 `drafts` row (Priya Nair, the returned `gmail_draft_id`, `to_address` null) and 7 `draft_items` rows (3 overdue, 1 open, 3 confirm).

## 8. Requirements from the resolved questions (added 2026-12-01)

These turn the answers in "Resolved questions" into testable behaviour. Unless stated otherwise they use the same setup as the rest of this spec (all 36 samples ingested without `--people`, `--today 2026-10-15`, recording fake gateway).

Inline fixtures used in this section (each ingested alone into a fresh database):

- **CONFIRM-ONLY**: one note `2026-10-01-release-pairing.md`:
  ```
  # Meeting: Release pairing
  Date: 2026-10-01
  Attendees: Priya Nair, Priya Shah

  ## Action items
  - [ ] Priya to update the release notes by 2026-10-20
  ```
  The only item is ambiguous between Priya Nair and Priya Shah, so each of them has only a Please-confirm item.
- **SAME-DATE**: two notes dated 2026-10-01, `2026-10-01-alpha-sync.md` (`# Meeting: Alpha sync`) and `2026-10-01-beta-sync.md` (`# Meeting: Beta sync`), each with `Attendees: Karan Joshi` and the line `- [ ] Karan to file the expense report`. Both lines are occurrences of one item owned by Karan Joshi.

### 8.1 Confirm-only owners (D-60)

**FUP-034** `followup <owner>` for a person whose only listable items are in the Please-confirm section shall create a draft that contains only that section, and exit 0.
- AC-FUP-034.1 Given CONFIRM-ONLY is ingested, when `followup "Priya Shah" --today 2026-10-15` runs, then the fake gateway records exactly 1 `create_draft` call with subject `Follow-up: your open action items (1)` and this body:
  ```
  Hi Priya,

  Here are your action items from recent meetings.

  Please confirm if this is yours
  - update the release notes (due 2026-10-20) - from Release pairing, 2026-10-01

  Thanks
  ```
  1 `drafts` row and 1 `draft_items` row with `section` = `confirm` are written, and the exit code is 0.
- AC-FUP-034.2 Given CONFIRM-ONLY is ingested, when `followup "Priya Nair" --today 2026-10-15` runs, then exactly 1 draft with the same subject and body is created and the exit code is 0 (no "nothing to follow up" message).

**FUP-035** `followup --all` shall include every person whose only listable items are in the Please-confirm section, each with a confirm-only draft.
- AC-FUP-035.1 Given CONFIRM-ONLY is ingested, when `followup --all --today 2026-10-15` runs, then the fake gateway records exactly 2 `create_draft` calls, for Priya Nair and then Priya Shah, each with subject `Follow-up: your open action items (1)` and one `draft_items` row with `section` = `confirm`; the exit code is 0.

### 8.2 Subject count and sections (D-61)

**FUP-036** `<N>` in the subject shall equal the total number of item lines in the body: Overdue + Open + Please confirm. It always equals the number of `draft_items` rows recorded for that draft.
- AC-FUP-036.1 Given the Priya Nair worked example (3 overdue, 1 open, 3 confirm), then the subject is exactly `Follow-up: your open action items (7)` and 7 `draft_items` rows are recorded.
- AC-FUP-036.2 Given AC-FUP-034.1 (0 overdue, 0 open, 1 confirm), then N is 1.

**FUP-037** A section with no items shall be left out of the body entirely: neither its heading line nor any placeholder line is written.
- AC-FUP-037.1 Given the samples, when `followup Meera --today 2026-10-15` runs (Meera Iyer is the only Meera, so she has no ambiguous items), then the body contains the lines `Overdue` and `Open` and no line `Please confirm if this is yours`.
- AC-FUP-037.2 Given AC-FUP-034.1, then the body contains no line `Overdue` and no line `Open`.
- AC-FUP-037.3 Given the inline fixture of AC-FUP-018.1 (Karan: 2 overdue, 1 open, no ambiguous items), then the body has no line `Please confirm if this is yours` and no line such as `none` in its place.

### 8.3 Exact body text (D-61)

**FUP-038** The third line of the body (after the greeting and one blank line) shall be exactly `Here are your action items from recent meetings.`
- AC-FUP-038.1 Given any draft created from the samples, then body line 2 is empty and body line 3 is exactly `Here are your action items from recent meetings.`

**FUP-039** The last line of the body shall be exactly `Thanks`, with no name, signature or other text after it.
- AC-FUP-039.1 Given the Priya Nair worked example and AC-FUP-034.1, then the last non-empty line of each body is exactly `Thanks` and no non-empty line follows it.

**FUP-040** The body shall be laid out as: the greeting line (FUP-019), one blank line, the intro line (FUP-038), one blank line, then for each non-empty section in FUP-020 order its heading line, its item lines (FUP-021) one per line, and one blank line, then the sign-off line (FUP-039).
- AC-FUP-040.1 Given the samples, when `followup "Priya Nair" --today 2026-10-15` runs, then the body from `Hi Priya,` to `Thanks` is exactly the body in the section 7 draft.
- AC-FUP-040.2 Given CONFIRM-ONLY, then the body is exactly the one in AC-FUP-034.1.

**FUP-041** For an item with several occurrences, the item line shall show the title and meeting date of the newest source note, which is the same note as `list`'s Source column. When two newest notes share a meeting date, the one whose filename sorts first (ascending) is shown (D-56).
- AC-FUP-041.1 Given the samples, the renewal one-pager item (due date from `2026-09-28-acme-renewal-checkin.md`, also in `2026-10-14-acme-renewal-wrapup.md`) appears in Priya Nair's draft as `- prepare the renewal one-pager (due 2026-10-02) - from Acme renewal wrap-up, 2026-10-14`.
- AC-FUP-041.2 Given SAME-DATE is ingested, when `followup Karan --today 2026-10-15` runs, then the body contains the line `- file the expense report (no due date) - from Alpha sync, 2026-10-01`.

**FUP-042** Within each section, items shall be ordered by due date ascending, items with no due date last, then by item ID ascending.
- AC-FUP-042.1 Given the Priya Nair worked example, then the Overdue lines are in the order prepare the renewal one-pager (2026-10-02), share the Q4 roadmap draft (2026-10-02), write the beta test checklist (2026-10-08). The first two share a due date and are ordered by item ID: the renewal one-pager item was created first because its first note (2026-09-28) is older than `2026-09-30-standup.md` (D-37).
- AC-FUP-042.2 Given the same draft, then the Please-confirm lines are in the order sign off the cutover checklist (2026-09-21), circulate the go/no-go summary (2026-10-08), own the hiring plan for the two QA roles (no due date, last).

**FUP-043** All text the CLI itself contributes to a draft (subject, greeting, intro, section headings, the `- `, ` (due `, ` (no due date)`, `) - from `, `, ` parts of item lines, and the sign-off) shall be ASCII only. (Non-ASCII characters coming from note text: OQ-12 under "Open questions".)
- AC-FUP-043.1 Given the Priya Nair worked example (all of whose task texts and meeting titles are ASCII), then every character of the subject and body has a code point below 128.

### 8.4 `--all` order (D-61)

**FUP-044** `followup --all` shall process qualifying owners, and call `create_draft` for them, in ascending order of full name. The "draft created" lines on stdout follow the same order.
- AC-FUP-044.1 Given the samples, when `followup --all --today 2026-10-15` runs, then the fake gateway records 9 `create_draft` calls whose greetings and `drafts.person_id` values are, in order: Anita Desai, Karan Joshi, Lena Fischer, Meera Iyer, Priya Nair, Priya Shah, Rahul Mehta, Rahul Verma, Sam Okafor; the stdout "draft created" lines name them in the same order.
- AC-FUP-044.2 Given CONFIRM-ONLY, then the `--all` calls are Priya Nair and then Priya Shah (AC-FUP-035.1).

### 8.5 `create_draft` failure (D-62)

**FUP-045** When `create_draft` fails for `followup <owner>`, the CLI shall write an error naming the owner to stderr, write no "draft created" line to stdout, and exit 1.
- AC-FUP-045.1 Given a fake gateway that raises an error on every `create_draft` call, when `followup "Priya Nair" --today 2026-10-15` runs, then stderr contains an error naming `Priya Nair`, stdout contains no "draft created" line, the `drafts` and `draft_items` tables are unchanged, and the exit code is 1.

**FUP-046** When `create_draft` fails for one or more owners during `followup --all`, the CLI shall continue with the remaining owners, record drafts only for the owners whose call succeeded, write a list of the failed owners to stderr after all owners have been processed, and exit 1. When no call fails, the exit code is 0.
- AC-FUP-046.1 Given the samples and a fake gateway that raises an error only on the call whose body starts with `Hi Karan,`, when `followup --all --today 2026-10-15` runs, then a `create_draft` call is recorded for each of the 9 owners in the AC-FUP-044.1 order, 8 `drafts` rows are written (none for Karan Joshi, one each for Lena Fischer and the later owners), stdout has 8 "draft created" lines, the failure list on stderr is written after the last owner (Sam Okafor) is processed and names `Karan Joshi`, and the exit code is 1.
- AC-FUP-046.2 Given the samples and a fake gateway that raises an error on every call, when `followup --all --today 2026-10-15` runs, then a call is attempted for each of the 9 owners, no `drafts` row is written, the failure list on stderr names all 9 owners, and the exit code is 1.
- AC-FUP-046.3 Given the runs in AC-FUP-046.1 and AC-FUP-046.2, then the fake records no operation other than `create_draft` (FUP-028, FUP-033). Whether a failed `create_draft` may itself be retried is OQ-15.

### 8.6 Owner argument matching (D-27, D-28)

**FUP-047** `<owner>` shall be matched case-insensitively against people's full names and first names.
- AC-FUP-047.1 Given the samples, when `followup "priya nair" --today 2026-10-15` runs, then the draft is for Priya Nair and is identical to the one from `followup "Priya Nair" --today 2026-10-15`.
- AC-FUP-047.2 Given the samples, when `followup KARAN` runs, then the draft is for Karan Joshi.
- AC-FUP-047.3 Given the samples, when `followup pRiYa` runs, then it fails as an ambiguous first name (FUP-004): stderr names `Priya Nair` and `Priya Shah`, the exit code is 1 and the fake gateway records 0 calls.

**FUP-048** `<owner>` given as `First L.` (first name plus surname initial, with or without the period, as in ING-038) shall select the one person whose first name matches and whose surname starts with that initial (case-insensitive). If no person matches, it is an unknown person (FUP-005).
- AC-FUP-048.1 Given the samples, when `followup "Priya N." --today 2026-10-15` runs, then the draft is for Priya Nair.
- AC-FUP-048.2 Given the samples, when `followup "priya s."` runs, then the draft is for Priya Shah.
- AC-FUP-048.3 Given the samples, when `followup "Rahul V"` runs, then the draft is for Rahul Verma.
- AC-FUP-048.4 Given the samples, when `followup "Priya K."` runs, then stderr contains `unknown person: Priya K.`, the exit code is 1 and the fake gateway records 0 calls.

**FUP-049** A surname alone shall not select a person; it is treated as an unknown person (FUP-005).
- AC-FUP-049.1 Given the samples, when `followup Nair` runs, then stderr contains `unknown person: Nair`, the exit code is 1, the fake gateway records 0 calls and no `drafts` row is written.

### 8.7 Missing database (D-29, D-30)

**FUP-050** When the database file (`--db PATH`, default `actiontrack.db` in the current directory) does not exist, `followup` shall write `no database found; run 'actiontrack ingest <folder>' first` to stderr, exit 1, call `create_draft` zero times and not create the database file.
- AC-FUP-050.1 Given an empty working directory, when `followup "Priya Nair" --db missing.db --today 2026-10-15` runs, then stderr contains `no database found; run 'actiontrack ingest <folder>' first`, the exit code is 1, the fake gateway records 0 calls and `missing.db` does not exist afterwards.
- AC-FUP-050.2 Given an empty working directory, when `followup --all --today 2026-10-15` runs without `--db`, then the same message is on stderr, the exit code is 1, the fake gateway records 0 calls and no `actiontrack.db` file is created.

### 8.8 Usage errors (D-25)

**FUP-051** Any option `followup` does not define, including `--send` and other send-like options, shall be a usage error: a message on stderr, exit 2, zero `create_draft` calls and no rows written. (Complements FUP-032, which forbids such options from existing.)
- AC-FUP-051.1 Given the samples, when `followup "Priya Nair" --send --today 2026-10-15` runs, then a usage error is on stderr, the exit code is 2, the fake gateway records 0 calls and the `drafts` table is unchanged.
- AC-FUP-051.2 Given the samples, when `followup --all --send-now` runs, then the exit code is 2 and the fake gateway records 0 calls.

**FUP-052** A `--today` value that is not a valid date in the form `YYYY-MM-DD` shall be a usage error: a message on stderr, exit 2, zero `create_draft` calls.
- AC-FUP-052.1 Given the samples, when `followup "Priya Nair" --today 2026-13-01` runs, then the exit code is 2 and the fake gateway records 0 calls.
- AC-FUP-052.2 Given the samples, when `followup --all --today 15/10/2026` runs, then the exit code is 2 and the fake gateway records 0 calls.

### 8.9 Output streams (D-26)

**FUP-053** Warnings, notices and errors from `followup` shall be written only to stderr, and "draft created" lines only to stdout.
- AC-FUP-053.1 Given the samples ingested without `--people` and one earlier recorded draft for Priya Nair, when `followup "Priya Nair" --today 2026-10-15` runs, then stdout contains the "draft created" line and neither the no-email warning nor the earlier-draft notice, and stderr contains both of those but not the new draft id's "draft created" line.

### 8.10 Decisions already fully covered

- D-60 "nothing open means no draft" boundary: FUP-014 and FUP-017 (exit 0) already cover it; only their wording was adjusted.
- D-28 unknown person: covered by the changed FUP-005 (no new ID).
- D-25 exit 1 for an ambiguous first name: covered by the changed FUP-004.
- D-25 exit 2 for both or neither of `<owner>`/`--all`: covered by the changed FUP-006 and FUP-007.
- D-17 re-running followup: FUP-026 and FUP-027 (only the notice's stream changed).
- D-62 "never retry through another mail operation": FUP-028, FUP-030 and FUP-033.

## Resolved questions

All answered 2026-12-01 with the recommended option (see `open-questions.md`; D-(24+n) = Q-n). These answers are binding on this spec. The requirements that deferred to an OQ have been updated and marked "(changed per D-nn)", and the decisions are turned into testable behaviour in section 8 (FUP-034 to FUP-053).

| Local | Q / D | Answer |
|---|---|---|
| OQ-1 | Q-36 / D-60 | A person whose only items are in "Please confirm" gets a draft containing only that section, both for `followup <owner>` and for `--all`. |
| OQ-2 | Q-37 / D-61 | N in the subject counts every listed item, including the confirm section. |
| OQ-3 | Q-04 / D-28 | Unknown owner: exit 1 with `unknown person: <name>` on stderr. No draft is created. |
| OQ-4 | Q-37 / D-61 | Each line shows the newest source meeting (the same note as list's Source column). |
| OQ-5 | Q-37 / D-61 | Empty sections are left out. |
| OQ-6 | Q-37 / D-61 | Exact text: `Hi <First>,` / blank line / `Here are your action items from recent meetings.` / section headings `Overdue`, `Open`, `Please confirm if this is yours` / lines `- <task> (due YYYY-MM-DD) - from <Meeting title>, YYYY-MM-DD` or `(no due date)` / sign-off `Thanks`. ASCII only. |
| OQ-7 | Q-38 / D-62 | If `create_draft` fails, nothing is recorded for that owner. `--all` continues with the others and lists the failures at the end. Exit 1 if any draft failed. No other mail operation is ever tried. |
| OQ-8 | Q-02 / D-26 | The "draft created" line for each owner (owner, Gmail draft id) goes to stdout. The no-email warning, the earlier-draft notice and errors go to stderr. |
| OQ-9 | Q-37 / D-61 | Within a section: due date ascending, no due date last, then item ID. |
| OQ-10 | Q-03 / D-27 | `<owner>` matching is case-insensitive and accepts the full name, a unique first name or `First L.`. A surname alone is not supported. |
| OQ-11 | Q-37 / D-61 | `--all` processes owners by full name ascending. |
| (new) | Q-01 / D-25 | Exit codes: 0 success, including nothing to follow up. 1 runtime error (unknown or ambiguous person, draft failure, no DB). 2 usage error (both or neither of `<owner>`/`--all`, bad `--today`, any unknown option such as `--send`). |

### Original wording of the questions

- OQ-1: A person with **only** Please-confirm items and no overdue or open items, such as Priya Shah if all her resolved items were done. Does `followup <owner>` create a draft for them, and does `--all` include them? Options: (a) yes, draft with only the confirm section; (b) no, treat as nothing to follow up; (c) yes for `<owner>`, no for `--all`.
- OQ-2: Does N in the subject count Please-confirm items? Options: (a) Overdue + Open only; (b) all listed items.
- OQ-3: Exit code for an unknown owner (`followup Zoe`). Options: (a) non-zero, like `done` with an unknown ID; (b) 0, like "nothing to follow up".
- OQ-4: For an item merged from several occurrences, which source meeting does its line show? Options: (a) the newest note, matching `list`'s Source column; (b) the oldest note, where it was first raised; (c) the note that supplied the winning due date; (d) all source meetings.
- OQ-5: Is a section with no items omitted from the body, or shown with a placeholder such as "none"?
- OQ-6: Exact item-line layout (separators, `due` label) and the exact greeting, intro and sign-off wording.
- OQ-7: When `create_draft` fails, what is the exit code, and does `--all` continue with the remaining owners (and report the failures at the end) or stop at the first failure? Is a partial `--all` run exit 0 or non-zero?
- OQ-8: Format and stream (stdout vs stderr) of the per-draft success report, the no-email warning and the earlier-draft notice.
- OQ-9: Order of items within each section. Options: (a) due date ascending, no due date last, then item ID (matches `list`); (b) item ID; (c) meeting date.
- OQ-10: Is the `<owner>` argument matched case-insensitively (`followup "priya nair"`), and is the name + initial form (`followup "Priya N."`) accepted?
- OQ-11: In `--all`, in what order are owners processed and drafts created (by full name, by person id)? This matters for deterministic output and test assertions.

**FUP-054** `followup` shall use the D-65 message wording exactly, create the draft body with LF endings and a final newline after `Thanks` (D-64), keep note-derived text as-is including non-ASCII (D-63), attempt each owner's `create_draft` once with no retry (D-66), and check errors in the order usage (2), missing DB (1), name lookup (1) (D-67).
- AC-FUP-054.1: Given Sam Okafor's open item with `cut cloud costs by 10% — proposal`, When `followup "Sam Okafor" --today 2026-10-15` runs, Then stdout is `Draft created for Sam Okafor (draft id <id>)`, the draft body contains the em dash unchanged, has no CR, and ends with `Thanks` plus one LF (changed per D-63, D-64, D-65; makes FUP-040 and FUP-043 exact).
- AC-FUP-054.2: Given `create_draft` fails for an owner, When `followup --all` runs, Then `create_draft` was called once for that owner and stderr is `failed to create drafts for: <A>, <B>`; given `--send` and no database, the exit status is 2 (changed per D-66, D-67).

## Resolved follow-up questions

- OQ-12 -> D-63 -> note-derived text kept as-is (incl. em dash); "ASCII only" covers the CLI's own template text only.
- OQ-13 -> D-64 -> body uses LF and ends with a newline after `Thanks`.
- OQ-14 -> D-65 -> wording fixed: stdout `Draft created for <Full Name> (draft id <id>)`, `Nothing to follow up for <Full Name>.`; stderr warning/notice/ambiguous/failed lines as in D-65.
- OQ-15 -> D-66 -> each owner's `create_draft` attempted exactly once, no retry.
- OQ-16 -> D-67 -> usage (exit 2) first, then missing DB (exit 1), then name/ID lookup (exit 1).

## 9. Two-phase draft creation (amendment A-1, approved 2026-12-01, D-70)

The Gmail MCP connector is available to Claude, not to the Python process (plan.md P-01). `followup` therefore runs in two phases. The CLI **prepares** each draft, and the project skill `/followup` has Claude call Gmail `create_draft`, then **records** the result through the CLI. Wherever an earlier FUP requirement says the CLI "creates" a draft or "calls `create_draft`", read it as this prepare / create / record sequence. FUP-006/007 (exactly one of `<owner>` / `--all`) apply to the prepare mode. The "draft created" line (FUP-029) and the earlier-draft notice (FUP-027) are printed by `--record`.

**FUP-055** `followup <owner>|--all` shall store each draft it builds as a pending draft request (owner, To, subject, exact body, listed items with their sections) and shall make no Gmail call itself. Without `--json` it prints one stdout line per request: `Draft prepared for <Full Name> (request <id>)`. If the owner already has a pending request, a new request is still created and the old one stays pending; stderr then gets `notice: draft request <id> for <Full Name> is still pending` for each such old request (D-77).
- AC-FUP-055.1: Given the sample folder is ingested, When `followup "Priya Nair" --today 2026-10-15` runs, Then one pending draft request exists for Priya Nair whose body equals the section 7 worked example, stdout is `Draft prepared for Priya Nair (request 1)`, no `drafts` row exists yet, and the fake gateway records 0 Gmail calls.
- AC-FUP-055.2: Given Priya Nair already has pending request 1, When `followup "Priya Nair" --today 2026-10-15` runs again, Then request 2 is created, request 1 is still `pending`, stdout is `Draft prepared for Priya Nair (request 2)` and stderr holds `notice: draft request 1 for Priya Nair is still pending`.

**FUP-056** With `--json`, the prepare mode shall print to stdout a JSON array with one object per prepared request: `request_id`, `owner`, `to` (empty string when there is no email), `subject`, `body`. Warnings still go to stderr.
- AC-FUP-056.1: Given the same setup, When `followup "Priya Nair" --json --today 2026-10-15` runs, Then stdout parses as a JSON array of length 1 whose `subject` is `Follow-up: your open action items (7)` and whose `to` is `""`, and stderr holds the no-email warning (D-65).

**FUP-057** `followup --record <request_id> <gmail_draft_id>` shall turn a pending request into a recorded draft: write one `drafts` row and its `draft_items` rows (FUP-025), mark the request `created`, print `Draft created for <Full Name> (draft id <gmail_draft_id>)` to stdout, print the earlier-draft notice to stderr when one exists, and exit 0.
- AC-FUP-057.1: Given pending request 1 for Priya Nair, When `followup --record 1 r-abc123` runs, Then a `drafts` row with `gmail_draft_id` `r-abc123` and 7 `draft_items` rows exist, request 1 has status `created`, stdout is `Draft created for Priya Nair (draft id r-abc123)`, and the exit status is 0.

**FUP-058** `followup --failed <request_id> <reason>` shall mark a pending request `failed`, write no `drafts` or `draft_items` row, print `failed to create drafts for: <Full Name> (<reason>)` to stderr, and exit 1 (D-62).
- AC-FUP-058.1: Given pending request 2 for Lena Fischer, When `followup --failed 2 "connector unavailable"` runs, Then request 2 is `failed`, Lena Fischer has no `drafts` row, stderr contains `failed to create drafts for: Lena Fischer (connector unavailable)`, and the exit status is 1.

**FUP-059** `--record` and `--failed` shall act only on an existing **pending** request. An unknown request id gives exit 1 with `unknown draft request: <id>`. A request that is already `created` or `failed` gives exit 1 with `draft request <id> is already <status>`. Nothing changes in either case.
- AC-FUP-059.1: Given request 1 is `created`, When `followup --record 1 r-other` runs, Then the exit status is 1, stderr is `draft request 1 is already created`, and there is still exactly one `drafts` row for request 1.

**FUP-060** The modes shall be mutually exclusive: `--record`, `--failed`, `<owner>` and `--all` cannot be combined, and `--record` and `--failed` need exactly two values. Any violation is a usage error, exit 2, checked before the database (D-67).
- AC-FUP-060.1: Given any database state, When `followup --all --record 1 r-x` runs, Then the exit status is 2 and nothing changes. When `followup --record 1` runs, Then the exit status is 2.

**FUP-061** The `/followup` skill (`.claude/skills/followup/SKILL.md`) shall run the prepare mode with `--json`, call Gmail MCP `create_draft` exactly once per payload (D-66) with that payload's To, subject and body, and then run `--record` on success or `--failed` on error. It shall name no other Gmail tool.
- AC-FUP-061.1: Given the repository, When a test reads `.claude/skills/followup/SKILL.md`, Then it references `create_draft`, `--json`, `--record` and `--failed`, and contains none of `send_message`, `reply`, `forward`, `update_draft`, `trash`.
