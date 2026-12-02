# actiontrack test cases

Stage 3 test-case documents, generated from `../specs/` with the `test-case-generator` skill. The skill's validator and xlsx builder scripts are not installed, so its workflow and quality gates were applied by hand and there is no workbook. Each module's `Test.md` has a requirement-to-case traceability table and one test-case table in the 8-column project format (Test case Id, Test summary, Precondition, Test steps, Test data, Expected outcome, Actual outcome, Status).

**No case has been executed. Every Status is `Not run`.** The pytest code lives in `../tests/`, and each test function is named after its requirement ID (`test_<REQ>_<slug>`).

## Summary (2026-12-02)

| Module | File | Requirements | Cases | Smoke | E2E | P1 | Inferred |
|---|---|---|---|---|---|---|---|
| Data model | [data-model/Test.md](data-model/Test.md) | DM-001..045 (45) | 96 | 18 | 0 | 73 | 0 |
| Ingest | [ingest/Test.md](ingest/Test.md) | ING-001..092 (92) | 95 | 6 | 4 | 62 | 2 |
| List | [list/Test.md](list/Test.md) | LST-001..048 (48) | 54 | 3 | 0 | 27 | 0 |
| Done | [done/Test.md](done/Test.md) | DON-001..027 (27) | 30 | 3 | 0 | 15 | 0 |
| Followup | [followup/Test.md](followup/Test.md) | FUP-001..061 (61) | 115 | 5 | 0 | 62 | 2 |
| Edge cases | [edge-cases/Test.md](edge-cases/Test.md) | EDG-001..010 (10) | 10 | 0 | 10 | 10 | 3 |
| NFR | [nfr/Test.md](nfr/Test.md) | NFR-001..011 (11) | 16 | 2 | 0 | 13 | 0 |
| **Total** | | **294** | **416** | **37** | **14** | **262** | **7** |

- **Coverage:** all 294 requirement IDs in `specs/` appear in a traceability table or a test case (checked by script on 2026-12-01). None are uncovered.
- **Size:** `ingest`, `list` and `done` were regenerated in a short form at the user's request: one case per requirement, plus a few key boundary and error cases. The other modules use the fuller regression depth.
- **Inferred:** "Inferred" cases have an expected result that is not stated word for word in the specs. Confirm the expected result before logging a defect against one.
- **A-4 (plan.md):** ING-081, ING-083, ING-089 and ING-091 repeat earlier requirements. They have no case of their own and are mapped to the earlier cases. They are retired in `specs/ingest.md` (D-72).

## Questions from test-case writing (all resolved 2026-12-02)

| # | From | Question | Resolution |
|---|---|---|---|
| TQ-01 | ingest | Where are the ING-070 counts defined? | D-71: definitions written into AC-ING-070.1 (from D-50). |
| TQ-02 | ingest | AC-ING-091.1 table header vs the `Action` column in ING-023. | D-72: header fixed to `Due \| action \| Owner`; ING-081, 083, 089, 091 retired (A-4). |
| TQ-03 | ingest | Broken cross-references inside ingest.md. | D-73: repaired by decision mapping. |
| TQ-04 | ingest | Exit code for a folder that exists but cannot be read. | D-74: exit 2, error on stderr, nothing stored (new case TC-ING-074-02). |
| TQ-05 | ingest | ING-077 totals are provisional and feed ING-070. | D-75: stay provisional until the first test run. |
| TQ-06 | followup | `--json` with nothing to follow up. | D-76: stdout `[]`, message on stderr, exit 0 (new cases TC-FUP-014-02, TC-FUP-017-02). |
| TQ-07 | followup | Second prepare with a pending request. | D-77: new request, old stays pending, stderr notice (new case TC-FUP-055-02). |
| TQ-08 | followup | Earlier-draft notice scope and time format. | D-78: recorded drafts only, `YYYY-MM-DDTHH:MM:SS` (new case TC-FUP-027-03). |
