# actiontrack test cases

Stage 3 test-case documents, generated from `../specs/` with the `test-case-generator` skill. The skill's validator and xlsx builder scripts are not installed, so its workflow and quality gates were applied by hand and there is no workbook. Each module's `Test.md` has a requirement-to-case traceability table and one test-case table in the 8-column project format (Test case Id, Test summary, Precondition, Test steps, Test data, Expected outcome, Actual outcome, Status).

**No case has been executed. Every Status is `Not run`.** The pytest code lives in `../tests/`, and each test function is named after its requirement ID (`test_<REQ>_<slug>`).

## Summary (2026-12-01)

| Module | File | Requirements | Cases | Smoke | E2E | P1 | Inferred |
|---|---|---|---|---|---|---|---|
| Data model | [data-model/Test.md](data-model/Test.md) | DM-001..045 (45) | 96 | 18 | 0 | 73 | 0 |
| Ingest | [ingest/Test.md](ingest/Test.md) | ING-001..092 (92) | 94 | 6 | 4 | 62 | 2 |
| List | [list/Test.md](list/Test.md) | LST-001..048 (48) | 54 | 3 | 0 | 27 | 0 |
| Done | [done/Test.md](done/Test.md) | DON-001..027 (27) | 30 | 3 | 0 | 15 | 0 |
| Followup | [followup/Test.md](followup/Test.md) | FUP-001..061 (61) | 111 | 5 | 0 | 61 | 2 |
| Edge cases | [edge-cases/Test.md](edge-cases/Test.md) | EDG-001..010 (10) | 10 | 0 | 10 | 10 | 3 |
| NFR | [nfr/Test.md](nfr/Test.md) | NFR-001..011 (11) | 16 | 2 | 0 | 13 | 0 |
| **Total** | | **294** | **411** | **37** | **14** | **261** | **7** |

- **Coverage:** all 294 requirement IDs in `specs/` appear in a traceability table or a test case (checked by script on 2026-12-01). None are uncovered.
- **Size:** `ingest`, `list` and `done` were regenerated in a short form at the user's request: one case per requirement, plus a few key boundary and error cases. The other modules use the fuller regression depth.
- **Inferred:** "Inferred" cases have an expected result that is not stated word for word in the specs. Confirm the expected result before logging a defect against one.
- **A-4 (plan.md):** ING-081, ING-083, ING-089 and ING-091 repeat earlier requirements. They have no case of their own, are mapped to the earlier cases, and are candidates to retire in `specs/ingest.md`.

## Open questions from test-case writing

| # | From | Question | Affects |
|---|---|---|---|
| TQ-01 | ingest | ING-070 cites count definitions in "ING-092 and ING-093", but ING-092 is the DB path and ING-093 does not exist. Where are "items updated" and the other counts defined? | TC-ING-070-01 |
| TQ-02 | ingest | AC-ING-091.1 uses the table header `Task \| owner \| Due`, but ING-023 requires an `Action` column. | ING-091 (A-4 retire) |
| TQ-03 | ingest | Several cross-references inside ingest.md point to IDs that are missing or mean something else (e.g. ING-096..107). | ingest.md text only |
| TQ-04 | ingest | ING-074 does not give the exit code for a folder that exists but cannot be read. | no case written |
| TQ-05 | ingest | ING-077 whole-folder totals other than 32 notes / 3 skipped / 1 ignored are provisional, and they feed ING-070. | TC-ING-077-01, TC-ING-070-01 |
| TQ-06 | followup | With `--json`, what is printed when there is nothing to follow up: `[]`, the D-65 message, or both? | TC-FUP-014-01, TC-FUP-017-01 |
| TQ-07 | followup | If an owner already has a pending (unrecorded) request, does a second prepare create another request or reuse the pending one? | TC-FUP-026-01, TC-FUP-055-01 |
| TQ-08 | followup | Is the earlier-draft notice printed by `--record` only for recorded drafts (not pending requests), and in what time format? | TC-FUP-027-01 |
