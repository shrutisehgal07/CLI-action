# list test cases

Scope: LST-001..LST-048 (`specs/list.md`). Depth: Regression with a Smoke subset (3 cases). All cases **Not run**. Compact suite: one case per requirement plus 6 boundary/negative extras.
Assumptions: "Set X ingested" = only that set's files from `tests/fixtures/notes/` (plus the new fixtures named in the spec) ingested into an empty DB `t.db`; every command is `actiontrack --db t.db ...`. Item names Q1..Q8, B1.., etc. are the spec's labels.

## Traceability

| Requirement | Test cases | Note |
|---|---|---|
| LST-001 | TC-LST-001-01 | |
| LST-002 | TC-LST-002-01 | |
| LST-003 | TC-LST-003-01 | |
| LST-004 | TC-LST-004-01, TC-LST-004-02 | due == today and day after |
| LST-005 | TC-LST-005-01, TC-LST-005-02 | |
| LST-006 | TC-LST-006-01 | |
| LST-007 | TC-LST-007-01 | |
| LST-008 | TC-LST-008-01, TC-LST-008-02 | |
| LST-009 | TC-LST-009-01 | |
| LST-010 | TC-LST-010-01 | |
| LST-011 | TC-LST-011-01 | |
| LST-012 | TC-LST-012-01 | |
| LST-013 | TC-LST-013-01, TC-LST-013-02 | strict boundary |
| LST-014 | TC-LST-014-01 | |
| LST-015 | TC-LST-015-01, TC-LST-015-02 | |
| LST-016 | TC-LST-016-01 | |
| LST-017 | TC-LST-017-01 | |
| LST-018 | TC-LST-018-01 | |
| LST-019 | TC-LST-019-01 | |
| LST-020 | TC-LST-020-01 | |
| LST-021 | TC-LST-021-01 | |
| LST-022 | TC-LST-022-01 | |
| LST-023 | TC-LST-023-01 | |
| LST-024 | TC-LST-024-01 | |
| LST-025 | TC-LST-025-01 | |
| LST-026 | TC-LST-026-01 | |
| LST-027 | TC-LST-027-01 | |
| LST-028 | TC-LST-028-01 | |
| LST-029 | TC-LST-029-01 | |
| LST-030 | TC-LST-030-01 | |
| LST-031 | TC-LST-031-01 | |
| LST-032 | TC-LST-032-01 | |
| LST-033 | TC-LST-033-01 | |
| LST-034 | TC-LST-034-01 | |
| LST-035 | TC-LST-035-01 | |
| LST-036 | TC-LST-036-01 | |
| LST-037 | TC-LST-037-01 | |
| LST-038 | TC-LST-038-01 | |
| LST-039 | TC-LST-039-01 | |
| LST-040 | TC-LST-040-01 | |
| LST-041 | TC-LST-041-01 | |
| LST-042 | TC-LST-042-01 | |
| LST-043 | TC-LST-043-01 | |
| LST-044 | TC-LST-044-01 | |
| LST-045 | TC-LST-045-01 | |
| LST-046 | TC-LST-046-01 | |
| LST-047 | TC-LST-047-01 | |
| LST-048 | TC-LST-048-01, TC-LST-048-02 | |

## Test cases

| Test case Id | Test summary | Precondition | Test steps | Test data | Expected outcome | Actual outcome | Status |
|---|---|---|---|---|---|---|---|
| TC-LST-001-01 | Verify that default list shows all non-orphaned items incl. done [Smoke · P1 · EP] (`test_LST_001_default_lists_all`) | Set QP ingested | 1. `actiontrack --db t.db --today 2026-09-10 list` | Set QP | Exit 0; exactly Q1..Q8 shown, incl. done Q1 and Q2 | - | Not run |
| TC-LST-002-01 | Verify that a done item stays `done` long after its due date [Regression · P1 · BVA] (`test_LST_002_done_never_overdue`) | Set QP ingested | 1. `actiontrack --db t.db --today 2026-12-01 list` | Set QP | Q1 (due 2026-09-04) Status `done`, not `overdue` | - | Not run |
| TC-LST-003-01 | Verify that an open item due before today is `overdue` [Regression · P1 · BVA] (`test_LST_003_due_before_today_overdue`) | Set QP ingested | 1. `actiontrack --db t.db --today 2026-09-10 list` | Set QP | Q3 (09-03) and Q5 (09-09) Status `overdue` | - | Not run |
| TC-LST-004-01 | Verify that an open item due today is `open` [Regression · P1 · BVA] (`test_LST_004_due_today_open`) | Set QP ingested | 1. `actiontrack --db t.db --today 2026-09-09 list` | Set QP | Q5 (due 2026-09-09) Status `open` | - | Not run |
| TC-LST-004-02 | Verify that the same item becomes `overdue` the day after its due date [Regression · P1 · BVA] (`test_LST_004_day_after_due_overdue`) | Set AR ingested | 1. `--today 2026-10-15 list`<br>2. `--today 2026-10-16 list` | Set AR | A3 (due 2026-10-15): `open` in step 1, `overdue` in step 2 | - | Not run |
| TC-LST-005-01 | Verify that an open item without due date is never `overdue` [Regression · P2 · EP] (`test_LST_005_no_due_date_open`) | Set QP ingested | 1. `--today 2026-12-01 list` | Set QP | Q6 and Q8 (Due `-`) Status `open` | - | Not run |
| TC-LST-005-02 | Verify that an unassigned item without due date is `open` [Regression · P3 · EP] (`test_LST_005_unassigned_no_due_open`) | Set AR ingested | 1. `--today 2026-12-01 list` | Set AR | A2 Status `open` | - | Not run |
| TC-LST-006-01 | Verify that every row has exactly one of done/overdue/open [Regression · P2 · EP] (`test_LST_006_exactly_one_status`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | Statuses: Q1 done, Q2 done, Q3 overdue, Q4 open, Q5 overdue, Q6 open, Q7 open, Q8 open | - | Not run |
| TC-LST-007-01 | Verify that status follows injected today and list leaves the DB unchanged [Regression · P1 · ST] (`test_LST_007_status_computed_db_unchanged`) | Set QP ingested; DB dump saved | 1. `--today 2026-09-02 list`<br>2. `--today 2026-09-10 list`<br>3. `--today 2026-09-10 list` again<br>4. Dump DB | Set QP | Q3 `open` in step 1, `overdue` in step 2; steps 2 and 3 byte-identical; DB dump identical to before | - | Not run |
| TC-LST-008-01 | Verify that a non-existent month in `--today` is a usage error [Regression · P2 · EG] (`test_LST_008_bad_today_month`) | Set QP ingested | 1. `--today 2026-13-01 list` | Set QP | Exit 2; stderr contains `2026-13-01`; stdout empty | - | Not run |
| TC-LST-008-02 | Verify that a wrong-format `--today` is a usage error [Regression · P3 · EG] (`test_LST_008_bad_today_format`) | Set QP ingested | 1. `--today 15/10/2026 list` | Set QP | Exit 2; stderr contains `15/10/2026`; stdout empty | - | Not run |
| TC-LST-009-01 | Verify that `--status open` shows only open items [Smoke · P1 · EP] (`test_LST_009_status_open`) | Set QP ingested | 1. `--today 2026-09-10 list --status open` | Set QP | Exactly Q4, Q6, Q7, Q8 | - | Not run |
| TC-LST-010-01 | Verify that `--status done` shows only done items [Regression · P2 · EP] (`test_LST_010_status_done`) | Set QP ingested | 1. `--today 2026-09-10 list --status done` | Set QP | Exactly Q1, Q2 | - | Not run |
| TC-LST-011-01 | Verify that `--status overdue` shows only overdue items [Regression · P1 · EP] (`test_LST_011_status_overdue`) | Set QP ingested | 1. `--today 2026-09-10 list --status overdue` | Set QP | Exactly Q3, Q5 | - | Not run |
| TC-LST-012-01 | Verify that an invalid `--status` value is a usage error [Regression · P1 · EG] (`test_LST_012_bad_status`) | Set QP ingested | 1. `list --status closed` | Set QP | Exit 2; stderr contains `open`, `done`, `overdue`; stdout empty | - | Not run |
| TC-LST-013-01 | Verify that `--due-before` excludes an item due exactly on D [Regression · P1 · BVA] (`test_LST_013_due_before_strict`) | Set QP ingested | 1. `--today 2026-09-10 list --due-before 2026-09-09` | Set QP | Exactly Q3, Q1, Q2; Q5 (due 09-09) not shown | - | Not run |
| TC-LST-013-02 | Verify that `--due-before` equal to the earliest due date matches nothing [Regression · P2 · BVA] (`test_LST_013_due_before_earliest_equal`) | Set QP ingested | 1. `--today 2026-09-10 list --due-before 2026-09-03` | Set QP | stdout `No items match.`; exit 0 | - | Not run |
| TC-LST-014-01 | Verify that `--due-before` excludes items with no due date [Regression · P1 · EP] (`test_LST_014_excludes_no_due`) | Set QP ingested | 1. `--today 2026-09-10 list --due-before 2099-12-31` | Set QP | Q1, Q2, Q3, Q4, Q5, Q7 shown; Q6, Q8 not | - | Not run |
| TC-LST-015-01 | Verify that a non-date `--due-before` is a usage error [Regression · P2 · EG] (`test_LST_015_bad_due_before_text`) | Set QP ingested | 1. `list --due-before "next friday"` | Set QP | Exit 2; stderr contains `next friday`; stdout empty | - | Not run |
| TC-LST-015-02 | Verify that an impossible calendar date in `--due-before` is a usage error [Regression · P3 · BVA] (`test_LST_015_bad_due_before_calendar`) | Set QP ingested | 1. `list --due-before 2026-02-30` | Set QP | Exit 2; stderr contains `2026-02-30`; stdout empty | - | Not run |
| TC-LST-016-01 | Verify that `--owner` full name shows that person's items [Regression · P1 · EP] (`test_LST_016_owner_full_name`) | Set QP ingested | 1. `--today 2026-09-10 list --owner "Rahul Mehta"` | Set QP | Exactly Q2, Q5, Q8 | - | Not run |
| TC-LST-017-01 | Verify that a unique first name acts as the full name [Regression · P2 · EP] (`test_LST_017_unique_first_name`) | Set QP ingested | 1. `--today 2026-09-10 list --owner Anita` | Set QP | Exactly Q3, Q7 (Anita Desai) | - | Not run |
| TC-LST-018-01 | Verify that an ambiguous first name in `--owner` is a runtime error [Regression · P1 · EG] (`test_LST_018_ambiguous_first_name`) | Set BM ingested | 1. `list --owner Priya` | Set BM | Exit 1; stderr names `Priya Nair` and `Priya Shah`; stdout empty | - | Not run |
| TC-LST-019-01 | Verify that `--owner` also returns ambiguous items where the person is a candidate [Regression · P1 · EP] (`test_LST_019_candidate_match`) | Set BM ingested | 1. `--today 2026-10-15 list --owner "Priya Shah"` | Set BM | B1 shown, Owner `Priya? (Priya Nair \| Priya Shah)` | - | Not run |
| TC-LST-020-01 | Verify that unassigned items never match `--owner` [Regression · P2 · EP] (`test_LST_020_unassigned_not_matched`) | Set AR ingested | 1. `--today 2026-10-15 list --owner "Meera Iyer"` | Set AR | A2 not shown | - | Not run |
| TC-LST-021-01 | Verify that combined filters are ANDed [Regression · P1 · DT] (`test_LST_021_filters_and`) | Set QP ingested | 1. `--today 2026-09-10 list --owner "Rahul Mehta" --status overdue`<br>2. `--today 2026-09-10 list --status open --due-before 2026-09-18` | Set QP | Step 1: only Q5. Step 2: only Q7 (Q4 due 09-18 excluded) | - | Not run |
| TC-LST-022-01 | Verify that orphaned items are hidden by default [Regression · P1 · ST] (`test_LST_022_orphaned_hidden`) | Set OR | 1. `--today 2026-10-15 list` | Set OR | S1 shown; S2 not shown | - | Not run |
| TC-LST-023-01 | Verify that `--include-orphaned` shows orphaned items, marked only on those rows [Regression · P1 · ST] (`test_LST_023_include_orphaned`) | Set OR | 1. `--today 2026-10-15 list --include-orphaned` | Set OR | S2 Status `open (orphaned)`; S1 Status `overdue`, no marker | - | Not run |
| TC-LST-024-01 | Verify that output is an aligned table with the 6 headers in order [Smoke · P1 · EP] (`test_LST_024_table_headers_aligned`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | Line 1 has `ID`, `Owner`, `Task`, `Due`, `Status`, `Source` in order; each row's Due starts at the `Due` header offset | - | Not run |
| TC-LST-025-01 | Verify that item IDs are stable across a re-ingest [Regression · P1 · ST] (`test_LST_025_stable_ids`) | Set QP ingested | 1. `--today 2026-09-10 list`<br>2. `ingest` same folder again<br>3. `--today 2026-09-10 list` | Set QP | Every item (owner+task) has the same ID in steps 1 and 3 | - | Not run |
| TC-LST-026-01 | Verify that Due shows YYYY-MM-DD or `-` [Regression · P2 · EP] (`test_LST_026_due_format`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | Q1 `2026-09-04`; Q5 `2026-09-09`; Q6, Q8 `-` | - | Not run |
| TC-LST-027-01 | Verify that a resolved owner shows the full name [Regression · P2 · EP] (`test_LST_027_owner_full_name`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | Q1 Owner `Priya Nair` (written `Priya N.` in 09-08 note) | - | Not run |
| TC-LST-028-01 | Verify that an ambiguous owner shows `First? (A \| B)` [Regression · P1 · EP] (`test_LST_028_ambiguous_owner_display`) | Set SU ingested | 1. `--today 2026-10-15 list` | Set SU | S1 Owner `Rahul? (Rahul Mehta \| Rahul Verma)` | - | Not run |
| TC-LST-029-01 | Verify that an unassigned item shows `(unassigned)` [Regression · P2 · EP] (`test_LST_029_unassigned_display`) | Set AR ingested | 1. `--today 2026-10-15 list` | Set AR | A2 Owner `(unassigned)`, Due `-`, Status `open` | - | Not run |
| TC-LST-030-01 | Verify that Source is the newest note file plus ` +N` for other notes [Regression · P1 · EP] (`test_LST_030_source_newest_plus_n`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | Q1 `2026-09-15-quote-portal-weekly.md +2`; Q2 `2026-09-08-quote-portal-weekly.md +1`; Q3 `2026-09-01-quote-portal-kickoff.md` (no suffix) | - | Not run |
| TC-LST-031-01 | Verify that rows sort by due date, no-due last, ties by ID [Regression · P1 · EP] (`test_LST_031_sort_order`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | Order: Q3, Q1, Q2, Q5, Q7, Q4, Q6, Q8 | - | Not run |
| TC-LST-032-01 | Verify that an empty result prints `No items match.` with exit 0 [Regression · P1 · EG] (`test_LST_032_no_items_match`) | Set QP ingested | 1. `--today 2026-09-10 list --owner Meera --status done` | Set QP | stdout `No items match.`; no table or count; exit 0 | - | Not run |
| TC-LST-033-01 | Verify that the count line is `N items` / `1 item` after a blank line [Regression · P2 · BVA] (`test_LST_033_count_line`) | Set QP ingested | 1. `--today 2026-09-10 list`<br>2. `--today 2026-09-10 list --owner "Rahul Mehta" --status overdue` | Set QP | Step 1 ends with a blank line then `8 items`; step 2 ends with a blank line then `1 item` | - | Not run |
| TC-LST-034-01 | Verify that the orphaned marker follows the computed status and `--status` ignores it [Regression · P1 · DT] (`test_LST_034_orphaned_marker_status`) | Set OX | 1. `--today 2026-10-15 list --include-orphaned`<br>2. `--today 2026-10-20 list --include-orphaned --status overdue`<br>3. same with `--status open` | Set OX | Step 1: A3 `open (orphaned)`. Step 2: A3 `overdue (orphaned)`. Step 3: A3 not shown | - | Not run |
| TC-LST-035-01 | Verify that an orphaned item's Source is `-` [Regression · P2 · EP] (`test_LST_035_orphaned_source_dash`) | Set OR | 1. `--today 2026-10-15 list --include-orphaned` | Set OR | S2 Source `-`; S1 Source `2026-10-07-standup.md` | - | Not run |
| TC-LST-036-01 | Verify that a same-date Source tie is broken by filename ascending [Regression · P2 · BVA] (`test_LST_036_source_tie_filename`) | Set TB | 1. `--today 2026-10-01 list` | Set TB | T1 Source `2026-09-30-finance-huddle.md +1`; T2 `2026-09-30-standup.md` | - | Not run |
| TC-LST-037-01 | Verify that ambiguous candidates are sorted alphabetically, not by attendee order [Regression · P2 · EP] (`test_LST_037_candidates_alphabetical`) | Set BM ingested (attendees list Priya Shah first) | 1. `--today 2026-10-15 list` | Set BM | B1 Owner `Priya? (Priya Nair \| Priya Shah)` | - | Not run |
| TC-LST-038-01 | Verify that long Task text is never truncated or wrapped [Regression · P2 · BVA] (`test_LST_038_no_truncation`) | Set LT ingested | 1. `COLUMNS=40 actiontrack --db t.db --today 2026-10-22 list` | Set LT | L1 row single line with full 156-char task; no `...` or `…`; Due `2026-10-30` at the `Due` header offset | - | Not run |
| TC-LST-039-01 | Verify that `--owner` is case-insensitive [Regression · P2 · EP] (`test_LST_039_owner_case_insensitive`) | Set QP ingested | 1. `--today 2026-09-10 list --owner anita`<br>2. `--today 2026-09-10 list --owner "RAHUL MEHTA"` | Set QP | Step 1: Q3, Q7. Step 2: Q2, Q5, Q8 | - | Not run |
| TC-LST-040-01 | Verify that `--owner "First L."` resolves the person and unknown initials error [Regression · P2 · EP] (`test_LST_040_first_initial_form`) | Set QP ingested | 1. `--today 2026-09-10 list --owner "rahul m."`<br>2. `list --owner "Anita X."` | Set QP | Step 1: Q2, Q5, Q8. Step 2: exit 1, stderr `unknown person: Anita X.`, stdout empty | - | Not run |
| TC-LST-041-01 | Verify that a surname alone is an unknown person [Regression · P2 · EG] (`test_LST_041_surname_unknown`) | Set QP ingested | 1. `list --owner Mehta` | Set QP | Exit 1; stderr contains `unknown person: Mehta`; stdout empty | - | Not run |
| TC-LST-042-01 | Verify that an unknown name or placeholder word is `unknown person: <name>` [Regression · P1 · EG] (`test_LST_042_unknown_person`) | Set AR ingested | 1. `list --owner Zoe`<br>2. `list --owner Someone` | Set AR | Both: exit 1; stderr `unknown person: Zoe` / `unknown person: Someone`; stdout empty (no `No items match.`) | - | Not run |
| TC-LST-043-01 | Verify that an unknown option or a missing value is a usage error [Regression · P2 · EG] (`test_LST_043_unknown_option_missing_value`) | Set QP ingested | 1. `list --sort owner`<br>2. `list --status` | Set QP | Both: exit 2; stderr not empty; stdout empty | - | Not run |
| TC-LST-044-01 | Verify that a successful list writes only to stdout [Regression · P2 · EP] (`test_LST_044_streams`) | Set QP ingested | 1. `--today 2026-09-10 list` | Set QP | stdout: header, 8 rows, `8 items`; stderr empty; exit 0 | - | Not run |
| TC-LST-045-01 | Verify that `--db` selects the database to read [Regression · P1 · EP] (`test_LST_045_db_option`) | qp.db holds QP, bm.db holds BM | 1. `actiontrack --db bm.db --today 2026-10-15 list`<br>2. `actiontrack --db qp.db --today 2026-09-10 list` | Sets QP, BM | Step 1: exactly B1..B4. Step 2: exactly Q1..Q8 | - | Not run |
| TC-LST-046-01 | Verify that without `--db` the cwd `actiontrack.db` is read [Regression · P2 · EP] (`test_LST_046_default_db`) | Empty temp dir T as cwd; QP ingested there without `--db` | 1. `actiontrack --today 2026-09-10 list` in T | Set QP | Exactly Q1..Q8 | - | Not run |
| TC-LST-047-01 | Verify that a missing database gives an error and is not created [Regression · P1 · EG] (`test_LST_047_missing_db`) | Empty temp dir T; no DB files | 1. `actiontrack list` in T<br>2. `actiontrack --db missing.db list` | None | Both: exit 1; stderr `no database found; run 'actiontrack ingest <folder>' first`; stdout empty; no db file created | - | Not run |
| TC-LST-048-01 | Verify that a usage error wins over a missing database [Regression · P2 · DT] (`test_LST_048_usage_error_beats_missing_db`) | No DB file | 1. `actiontrack list --status closed` | None | Exit 2; stderr holds the usage error, not `no database found` | - | Not run |
| TC-LST-048-02 | Verify that `No items match.` goes to stdout with empty stderr [Regression · P2 · EP] (`test_LST_048_no_match_stdout`) | DB where no item matches | 1. `--today 2026-09-10 list --owner Meera --status done` | Set QP | stdout exactly `No items match.`; stderr empty; exit 0 | - | Not run |

## Open questions

None.
