# done test cases

Scope: DON-001..DON-027 (`specs/done.md`). Depth: Regression with a Smoke subset. All cases **Not run**. One case per requirement plus 2 extras (id `0`, state transition open -> done -> done); `-1` and `007` are covered by TC-DON-020-01 and TC-DON-019-01.
Assumptions: sets QP/AR/BM/OR as defined in the spec, ingested from `tests/fixtures/notes/` into an empty temp DB; `<ID of X>` is the ID shown by `list`; "DB unchanged" = full table dump equal before/after.

## Traceability

| Requirement | Test cases | Note |
|---|---|---|
| DON-001 | TC-DON-001-01 | |
| DON-002 | TC-DON-002-01 | |
| DON-003 | TC-DON-003-01 | |
| DON-004 | TC-DON-004-01 | |
| DON-005 | TC-DON-005-01 | |
| DON-006 | TC-DON-006-01 | |
| DON-007 | TC-DON-007-01 | note-closed variant shared with TC-DON-018-01 |
| DON-008 | TC-DON-008-01, TC-DON-008-02 | 02 = id 0 |
| DON-009 | TC-DON-009-01 | |
| DON-010 | TC-DON-010-01 | |
| DON-011 | TC-DON-011-01 | also TC-DON-027-02 |
| DON-012 | TC-DON-012-01 | also TC-DON-027-02 |
| DON-013 | TC-DON-013-01 | |
| DON-014 | TC-DON-014-01 | |
| DON-015 | TC-DON-015-01 | also TC-DON-002-01 |
| DON-016 | TC-DON-016-01 | |
| DON-017 | TC-DON-017-01 | |
| DON-018 | TC-DON-018-01, TC-DON-018-02 | 02 = ST open -> done -> done |
| DON-019 | TC-DON-019-01 | `007` form |
| DON-020 | TC-DON-020-01 | `-1` |
| DON-021 | TC-DON-021-01 | |
| DON-022 | TC-DON-022-01 | |
| DON-023 | TC-DON-023-01 | |
| DON-024 | TC-DON-024-01 | |
| DON-025 | TC-DON-025-01 | |
| DON-026 | TC-DON-026-01 | |
| DON-027 | TC-DON-027-01, TC-DON-027-02 | |

## Test cases

| Test case Id | Test summary | Precondition | Test steps | Test data | Expected outcome | Actual outcome | Status |
|---|---|---|---|---|---|---|---|
| TC-DON-001-01 | Verify that done on an open item sets status done and exits 0 [Smoke · P1 · EP] (`test_DON_001_done_sets_status`) | Set AR ingested into `ar.db` | 1. `actiontrack --db ar.db done <ID of A3>` | AR (3 notes in `tests/fixtures/notes/`) | Stdout has `#<ID of A3>`, exit 0, `items.status`=`done` for A3 | - | Not run |
| TC-DON-002-01 | Verify that done records done_origin=cli and done_at=injected today [Regression · P1 · EP] (`test_DON_002_origin_cli_done_at_today`) | Set AR ingested; A3 done_origin/done_at empty | 1. `actiontrack --db ar.db --today 2026-10-15 done <ID of A3>` | AR | A3 `done_origin`=`cli`, `done_at`=`2026-10-15` (also satisfies DON-015) | - | Not run |
| TC-DON-003-01 | Verify that done changes only the targeted item [Regression · P1 · EP] (`test_DON_003_only_target_changes`) | Set AR ingested; snapshot all items | 1. `done <ID of A3>`<br>2. Compare other items | AR | Every other item has identical `status`, `done_origin`, `done_at` | - | Not run |
| TC-DON-004-01 | Verify that done on a multi-note item marks the one item done in list [Regression · P2 · EP] (`test_DON_004_multi_note_item_done_whole`) | Set AR ingested | 1. `done <ID of A4>`<br>2. `list --today 2026-10-15 --owner "Priya Nair"` | AR (A4 in 2 notes) | A4 appears once, Status `done`, Source `2026-10-14-acme-renewal-wrapup.md +1` | - | Not run |
| TC-DON-005-01 | Verify that done leaves note files and occurrences untouched [Regression · P1 · EP] (`test_DON_005_notes_occurrences_unchanged`) | Set AR ingested; hash 3 notes, dump `occurrences` | 1. `done <ID of A3>`<br>2. Re-hash and re-dump | AR | Files byte-identical; `occurrences` rows (incl. `checked`) unchanged | - | Not run |
| TC-DON-006-01 | Verify that a done item stays done with done_origin=cli after re-ingest with a new unticked line [Regression · P1 · ST] (`test_DON_006_done_sticky_after_ingest`) | Set AR ingested; `done <ID of A3>` run | 1. Add `2026-10-20-acme-contract-chase.md` (`Date: 2026-10-20`, `Attendees: Karan Joshi`, `- [ ] Karan to send the final contract to legal by Friday`)<br>2. `ingest`<br>3. `list --today 2026-10-26` | AR + new fixture | A3 single item, same ID, `status`=`done`, `done_origin`=`cli`, list shows `done` | - | Not run |
| TC-DON-007-01 | Verify that done on an already-done CLI item changes nothing and exits 0 [Regression · P1 · ST] (`test_DON_007_already_done_noop`) | Set AR ingested; `--today 2026-10-15 done <ID of A3>` run | 1. `--today 2026-10-20 done <ID of A3>` | AR | Already-done message with ID, exit 0, `done_origin`=`cli`, `done_at`=`2026-10-15` | - | Not run |
| TC-DON-008-01 | Verify that done with an unknown ID is a runtime error [Regression · P1 · EG] (`test_DON_008_unknown_id_exit_1`) | Set QP ingested (8 items) | 1. `done 9999` | QP | Stderr contains `9999`, exit 1, DB unchanged | - | Not run |
| TC-DON-008-02 | Verify that done 0 is an unknown-ID runtime error, not a usage error [Regression · P2 · BVA] (`test_DON_008_id_zero_exit_1`) | Set QP ingested | 1. `done 0` | QP | Stderr contains `0`, exit 1, DB unchanged | - | Not run |
| TC-DON-009-01 | Verify that done with a non-integer or missing argument is a usage error [Regression · P2 · EG] (`test_DON_009_non_integer_exit_2`) | Set QP ingested | 1. `done abc`<br>2. `done 3.5`<br>3. `done` | QP | Each: stderr non-empty, exit 2, DB unchanged | - | Not run |
| TC-DON-010-01 | Verify that done works on an orphaned item and keeps it orphaned [Regression · P2 · EP] (`test_DON_010_orphaned_item`) | Set OR (`2026-10-07-standup.md` ingested, re-ingested with the `Anita to update the style guide` line removed) | 1. `list --include-orphaned` to get ID of S2<br>2. `done <ID of S2>`<br>3. `list --today 2026-10-15 --include-orphaned --status done` | OR | Exit 0; S2 `status`=`done`, `done_origin`=`cli`, `orphaned`=1; list shows Status `done (orphaned)`, Source `-` | - | Not run |
| TC-DON-011-01 | Verify that done on an ambiguous-owner item keeps the owner ambiguous [Regression · P2 · EP] (`test_DON_011_ambiguous_owner_item`) | Set BM ingested | 1. `done <ID of B1>`<br>2. `list --today 2026-10-15` | BM | Exit 0; `status`=`done`, `owner_state`=`ambiguous`, candidates Priya Nair + Priya Shah; list Owner `Priya? (Priya Nair \| Priya Shah)`, Status `done` | - | Not run |
| TC-DON-012-01 | Verify that done on an unassigned item keeps it unassigned [Regression · P2 · EP] (`test_DON_012_unassigned_item`) | Set AR ingested | 1. `done <ID of A2>`<br>2. `list --today 2026-10-15` | AR | Exit 0; `status`=`done`, `owner_state`=`unassigned`; list Owner `(unassigned)`, Status `done` | - | Not run |
| TC-DON-013-01 | Verify that a done overdue item lists as done and leaves open/overdue filters [Smoke · P1 · DT] (`test_DON_013_list_after_done`) | Set QP ingested; `list --today 2026-10-15 --status overdue` shows Q4 | 1. `done <ID of Q4>`<br>2. `list --today 2026-10-15`<br>3. `... --status done`<br>4. `... --status overdue`<br>5. `... --status open` | QP | Q4 Status `done` (not overdue); in `--status done`; absent from overdue and open | - | Not run |
| TC-DON-014-01 | Verify that a done item is excluded from a later followup draft [Regression · P1 · EP] (`test_DON_014_done_excluded_from_followup`) | Set AR ingested; Gmail faked | 1. `done <ID of A3>`<br>2. `followup Karan --today 2026-10-15` | AR | One draft for Karan Joshi lists `confirm discount ceiling with the CFO` and `send Acme the revised pricing sheet`, not `send the final contract to legal`; no `draft_items` row references A3 | - | Not run |
| TC-DON-015-01 | Verify that done without --today stores the stubbed system date [Regression · P2 · EP] (`test_DON_015_system_date_default`) | Set AR ingested; system date stubbed to 2026-12-01 | 1. `done <ID of A3>` (no `--today`) | AR | A3 `done_at`=`2026-12-01` | - | Not run |
| TC-DON-016-01 | Verify that a later ticked occurrence does not change CLI done_origin or done_at [Regression · P1 · ST] (`test_DON_016_first_closure_wins`) | Set AR ingested; `--today 2026-10-15 done <ID of A3>` run | 1. Add `2026-10-21-acme-contract-signed.md` (`Date: 2026-10-21`, `Attendees: Karan Joshi, Meera Iyer`, `## Action items`, `- [x] Karan to send the final contract to legal`)<br>2. `ingest` | AR + new fixture | A3 single item, same ID, `status`=`done`, `done_origin`=`cli`, `done_at`=`2026-10-15` | - | Not run |
| TC-DON-017-01 | Verify that done prints the exact confirmation on stdout and nothing on stderr [Smoke · P1 · EP] (`test_DON_017_confirmation_text`) | Set AR ingested | 1. `done <ID of A3>` | AR | Stdout exactly `Marked #<ID of A3> done: send the final contract to legal (Karan Joshi)`, stderr empty, exit 0 | - | Not run |
| TC-DON-018-01 | Verify that done on a note-closed item prints the exact already-done message [Regression · P1 · EP] (`test_DON_018_already_done_message`) | Set QP ingested (Q1 done_origin=note, done_at=2026-09-15) | 1. `--today 2026-10-15 done <ID of Q1>` | QP | Stdout exactly `#<ID of Q1> is already done.`, exit 0, DB unchanged (Q1 `note`, `2026-09-15`) | - | Not run |
| TC-DON-018-02 | Verify that done run twice (open -> done -> done) is a no-op the second time [Regression · P1 · ST] (`test_DON_018_open_done_done`) | Set AR ingested; A3 open | 1. `done <ID of A3>`<br>2. Snapshot DB<br>3. `done <ID of A3>` | AR | Step 1 prints `Marked ...`; step 3 stdout exactly `#<ID of A3> is already done.`, exit 0, DB identical to snapshot | - | Not run |
| TC-DON-019-01 | Verify that an ID with leading zeros is accepted as the same integer [Regression · P2 · BVA] (`test_DON_019_leading_zeros`) | Set QP ingested; Q4 ID = N | 1. `done 00N` (e.g. `004`)<br>2. `done 0009999` | QP | Step 1: Q4 done, stdout `Marked #N done: confirm cloud budget with finance (Sam Okafor)` (no zeros), exit 0. Step 2: stderr contains `9999`, exit 1 | - | Not run |
| TC-DON-020-01 | Verify that a negative ID is a usage error with empty stdout [Regression · P2 · BVA] (`test_DON_020_negative_id_exit_2`) | Set QP ingested | 1. `done -1` | QP | Stderr non-empty, stdout empty, exit 2, DB unchanged | - | Not run |
| TC-DON-021-01 | Verify that two IDs in one call is a usage error and changes nothing [Regression · P2 · EG] (`test_DON_021_two_ids_exit_2`) | Set QP ingested; Q4, Q5 open | 1. `done <ID of Q4> <ID of Q5>` | QP | Stderr non-empty, stdout empty, exit 2; Q4 and Q5 still `open` | - | Not run |
| TC-DON-022-01 | Verify that errors go only to stderr with empty stdout [Regression · P2 · EP] (`test_DON_022_errors_on_stderr`) | Set QP ingested | 1. `done 9999`<br>2. `done abc` | QP | Step 1: stderr contains `9999`; step 2: stderr non-empty; stdout empty in both | - | Not run |
| TC-DON-023-01 | Verify that --db makes done touch only the given database [Regression · P1 · EP] (`test_DON_023_db_option_isolation`) | AR in `ar.db`, QP in `qp.db`; hash `qp.db` | 1. `actiontrack --db ar.db --today 2026-10-15 done <ID of A3 in ar.db>` | AR, QP | A3 in `ar.db` is `done`, `done_at`=`2026-10-15`; `qp.db` byte-identical | - | Not run |
| TC-DON-024-01 | Verify that done without --db uses actiontrack.db in the cwd [Regression · P2 · EP] (`test_DON_024_default_db`) | Empty temp dir T as cwd; AR ingested there without `--db` | 1. `done <ID of A3>` | AR | A3 in `T/actiontrack.db` is `done` | - | Not run |
| TC-DON-025-01 | Verify that done with a missing database errors and creates no file [Regression · P1 · EG] (`test_DON_025_missing_db`) | Empty temp dir T as cwd; no DB | 1. `done 1`<br>2. `actiontrack --db <tmp>/missing.db done 1` | none | Stderr contains `no database found; run 'actiontrack ingest <folder>' first`, stdout empty, exit 1; neither `T/actiontrack.db` nor `missing.db` exists | - | Not run |
| TC-DON-026-01 | Verify that reopen and undo are usage errors that change nothing [Regression · P2 · EG] (`test_DON_026_no_reopen_undo`) | Set QP ingested (Q1 done) | 1. `actiontrack reopen <ID of Q1>`<br>2. `actiontrack undo <ID of Q1>` | QP | Stderr non-empty, exit 2 each; Q1 still `done`, `done_origin`=`note`; DB unchanged | - | Not run |
| TC-DON-027-01 | Verify that a usage error takes precedence over a missing database [Regression · P2 · DT] (`test_DON_027_usage_before_missing_db`) | No database file exists | 1. `done abc` | none | Exit 2; stderr holds the usage error, not `no database found ...`; stdout empty | - | Not run |
| TC-DON-027-02 | Verify that ambiguous and unassigned owners print in list Owner display and re-run goes to stdout [Regression · P2 · EP] (`test_DON_027_owner_display_and_rerun`) | Set BM and set AR ingested (separate DBs) | 1. `done <ID of B1>`<br>2. `done <ID of A2>`<br>3. Re-run each | BM, AR | Step 1 stdout `Marked #<id> done: sign off the cutover checklist (Priya? (Priya Nair \| Priya Shah))`; step 2 `... update the CRM notes ((unassigned))`; step 3 stdout `#<id> is already done.`, stderr empty, exit 0 | - | Not run |

## Open questions

None.
