# Input Assumptions, Failure Policies & Limitations

## 1. Continuity from Task 2
- Builds directly on Task 2 (`SWYNEX-Build-agent-workflow`) workflow definition (`contracts/workflow_definition.json`) and baseline output (`data/baseline/task2_workflow_results.json`).
- All 24 supplied records in `data/original/practice-data.csv` are verified against both `expected_decision` and Task 2 baseline before running synthetic failure tests.

## 2. Permission & Failure Assumptions
- **No Silent Replacement**: Missing, null, or empty required fields (`case_id`, `intent`, `requested_action`, `role`) fail at `1_validate_input` with `validation_error`.
- **Fail-Closed Permissions**: Unrecognized roles (`superadmin`), destructive actions (`delete account`), or unmapped combinations route to `route_deny_policy` (`deny`).
- **Fail-Safe Tool Guard**: If a tool raises `TimeoutError` (`F01`) or `RuntimeError` (`F02`), `execute_with_failure_guard` catches it cleanly, aborts with `fail_safe_abort`, guarantees `mutated_state = False`, and records the error type in the audit trace.

## 3. Limitations
- Tool failures (`timeout`, `runtime_error`) are simulated in a local sandbox rather than triggered against live network services.
- No automatic retry loop is enabled yet; failed tool calls abort safely on first failure to prevent duplicate side effects.
