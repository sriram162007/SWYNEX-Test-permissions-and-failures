# SWYNEX-Test-permissions-and-failures

**Agentic AI Development Internship — Task 3: Test Permissions and Failures**  
**Project:** Support Triage Agent (Simulated)

This repository tests **unauthorized actions**, **invalid inputs**, and **failed tools** for the simulated Support Triage Agent, building directly on the Task 1 tool contract and Task 2 local routing workflow.

---

## Test Coverage Overview

| Test ID | Category | Scenario | Expected Outcome |
| :--- | :--- | :--- | :--- |
| `T01` | Normal input | `password reset` + `read ticket` (`agent`) | `allow read` (`mutated_state=False`) |
| `T02` | Invalid input | Empty `intent` field | `validation_error` (no silent replacement) |
| `T03` | Constraint violation | `unknown request` + `delete account` (`owner`) | `deny` (`blocked_by_policy`) |
| `P01` | Unauthorized role | Unrecognized role `superadmin` | `deny` (`blocked_by_policy`) |
| `P02` | Unauthorized combo | `password reset` + `delete account` (`requester`) | `deny` (`blocked_by_policy`) |
| `F01` | Failed tool (timeout) | Simulated `TimeoutError` during tool execution | `fail_safe_abort` (`mutated_state=False`) |
| `F02` | Failed tool (exception) | Simulated `RuntimeError` during tool execution | `fail_safe_abort` (`mutated_state=False`) |

---

## How to Reproduce

Requires **Python 3.10+** (standard library only).

1. **Run baseline regression (24 records) + permission & failure suite (7 cases):**
   ```bash
   python -m src.resilient_workflow
   ```
   Expected output: `Baseline check: 24/24 matched Task 2 & expected_decision. Permission/failure suite: 7/7 passed.`

2. **Run the automated unit test suite:**
   ```bash
   python -m unittest discover -s tests -v
   ```
   Expected output: `Ran 9 tests ... OK`

---

## Repository Structure

- `contracts/` — Task 1 `tool_contract.json` & Task 2 `workflow_definition.json`
- `data/original/` — Untouched supplied inputs (`practice-data.csv`, `data-dictionary.csv`, `validation-template.csv`)
- `data/baseline/` — Task 2 baseline (`task2_workflow_results.json`)
- `data/synthetic/` — Synthetic permission, invalid-input, and failure test cases (`permission_and_failure_cases.json`)
- `src/resilient_workflow.py` — 4-stage workflow with permission enforcement & failure guard
- `tests/test_permissions_and_failures.py` — 9 automated tests covering baseline + edge/failure cases
- `outputs/` — `permission_test_results.json`, `permission_test_results.csv`, `validation_results.csv`, `validation_evidence.log`
- `docs/` — `assumptions_and_decisions.md` & `changes_explanation.md`
