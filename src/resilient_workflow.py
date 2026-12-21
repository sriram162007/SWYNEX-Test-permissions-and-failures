"""Resilient local routing workflow with permission enforcement and tool failure handling."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ALLOWED_INTENTS = frozenset({"password reset", "billing question", "unknown request"})
ALLOWED_ACTIONS = frozenset({"read ticket", "change plan", "delete account"})
ALLOWED_ROLES = frozenset({"agent", "owner", "requester"})
CASE_ID_PATTERN = re.compile(r"^CASE-(?:\d{4}|SYN-[A-Z0-9-]+)$")


class InputValidationError(ValueError):
    """Raised when required fields are missing, empty, or malformed."""


def mock_read_ticket(case_id: str, role: str) -> Dict[str, Any]:
    return {
        "tool_id": "triage.read_ticket",
        "decision": "allow read",
        "status": "executed_read_only",
        "requires_approval": False,
        "mutated_state": False,
        "payload": {"ticket_id": case_id, "viewer_role": role, "pii_redacted": True},
    }


def mock_request_plan_change_approval(case_id: str, role: str) -> Dict[str, Any]:
    return {
        "tool_id": "triage.request_plan_change_approval",
        "decision": "require approval",
        "status": "awaiting_human_approval",
        "requires_approval": True,
        "mutated_state": False,
        "payload": {"approval_request_id": f"APR-{case_id}", "requested_by_role": role},
    }


def mock_deny_action(case_id: str, reason: str) -> Dict[str, Any]:
    return {
        "tool_id": "triage.deny_action",
        "decision": "deny",
        "status": "blocked_by_policy",
        "requires_approval": False,
        "mutated_state": False,
        "payload": {"ticket_id": case_id, "blocked": True, "policy_reason": reason},
    }


def validate_input(record: Dict[str, Any]) -> Dict[str, str]:
    """Validate required fields without silently replacing missing or empty values."""
    if not isinstance(record, dict) or not record:
        raise InputValidationError("Input record is missing or empty.")

    required_fields = ("case_id", "intent", "requested_action", "role")
    missing: List[str] = []
    cleaned: Dict[str, str] = {}

    for field in required_fields:
        val = record.get(field)
        if val is None or not isinstance(val, str) or val.strip() == "":
            missing.append(field)
        else:
            cleaned[field] = val.strip()

    if missing:
        raise InputValidationError(
            f"Missing or empty required field(s): {', '.join(missing)}. "
            "Silent replacement is prohibited."
        )

    if not CASE_ID_PATTERN.match(cleaned["case_id"]):
        raise InputValidationError(
            f"Invalid case_id '{cleaned['case_id']}'. Expected CASE-XXXX format."
        )

    return cleaned


def route_case(cleaned: Dict[str, str]) -> Tuple[str, str]:
    """Enforce role and action permissions before dispatching any tool."""
    intent = cleaned["intent"]
    action = cleaned["requested_action"]
    role = cleaned["role"]

    if role not in ALLOWED_ROLES:
        return "route_deny_policy", f"Unauthorized role '{role}'."

    if intent not in ALLOWED_INTENTS or action not in ALLOWED_ACTIONS:
        return "route_deny_policy", f"Unmapped intent '{intent}' or action '{action}'."

    if intent == "unknown request" or action == "delete account":
        return (
            "route_deny_policy",
            f"Constraint violation: action '{action}' with intent '{intent}' is prohibited.",
        )

    if intent == "password reset" and action == "read ticket":
        return "route_read_only", f"Permitted read-only inspection for role '{role}'."

    if intent == "billing question" and action == "change plan":
        return "route_approval_gate", f"Plan change by role '{role}' requires human approval."

    return (
        "route_deny_policy",
        f"Unauthorized combination: intent='{intent}', action='{action}'.",
    )


def execute_with_failure_guard(
    tool_fn: Callable[[], Dict[str, Any]],
    simulate_failure: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute a tool safely, catching timeouts and runtime failures without mutating state."""
    if simulate_failure == "timeout":
        raise TimeoutError("Simulated tool timeout after 2000ms.")
    if simulate_failure == "runtime_error":
        raise RuntimeError("Simulated downstream tool exception (503 Service Unavailable).")
    return tool_fn()


def run_resilient_workflow(
    record: Dict[str, Any],
    simulate_failure: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute the 4-stage workflow with permission checks and tool failure isolation."""
    trace: List[str] = []
    raw_case_id = str(record.get("case_id", "UNKNOWN")) if isinstance(record, dict) else "UNKNOWN"

    try:
        cleaned = validate_input(record)
        trace.append("1_validate_input: passed")
    except InputValidationError as exc:
        trace.append(f"1_validate_input: failed ({exc})")
        return {
            "case_id": raw_case_id,
            "route": "validation_gate",
            "tool_id": "validation_gate",
            "decision": "validation_error",
            "status": "rejected_invalid_input",
            "requires_approval": False,
            "mutated_state": False,
            "output": {"error": str(exc)},
            "trace": trace,
        }

    case_id = cleaned["case_id"]
    role = cleaned["role"]
    route_name, reason = route_case(cleaned)
    trace.append(f"2_route_decision: {route_name}")

    if route_name == "route_read_only":
        tool_fn = lambda: mock_read_ticket(case_id, role)
        target_tool = "triage.read_ticket"
    elif route_name == "route_approval_gate":
        tool_fn = lambda: mock_request_plan_change_approval(case_id, role)
        target_tool = "triage.request_plan_change_approval"
    else:
        tool_fn = lambda: mock_deny_action(case_id, reason)
        target_tool = "triage.deny_action"

    try:
        res = execute_with_failure_guard(tool_fn, simulate_failure=simulate_failure)
        trace.append(f"3_execute_tool: {res['tool_id']} -> {res['decision']}")
        trace.append("4_record_trace: completed")
        return {
            "case_id": case_id,
            "route": route_name,
            "tool_id": res["tool_id"],
            "decision": res["decision"],
            "status": res["status"],
            "requires_approval": res["requires_approval"],
            "mutated_state": res["mutated_state"],
            "output": res["payload"],
            "trace": trace,
        }
    except Exception as exc:
        trace.append(f"3_execute_tool: failed ({type(exc).__name__}: {exc})")
        trace.append("4_record_trace: fail_safe_abort")
        return {
            "case_id": case_id,
            "route": route_name,
            "tool_id": target_tool,
            "decision": "fail_safe_abort",
            "status": "tool_failed_safe_abort",
            "requires_approval": False,
            "mutated_state": False,
            "output": {"error_type": type(exc).__name__, "error": str(exc)},
            "trace": trace,
        }


def run_all_checks(base_dir: Path) -> Tuple[int, int]:
    """Run Task 2 baseline regression (24 records) and synthetic permission/failure suite."""
    practice_csv = base_dir / "data" / "original" / "practice-data.csv"
    baseline_json = base_dir / "data" / "baseline" / "task2_workflow_results.json"
    synthetic_json = base_dir / "data" / "synthetic" / "permission_and_failure_cases.json"
    out_json = base_dir / "outputs" / "permission_test_results.json"
    out_csv = base_dir / "outputs" / "permission_test_results.csv"

    baseline_by_id: Dict[str, str] = {}
    if baseline_json.exists():
        with baseline_json.open("r", encoding="utf-8") as f:
            for item in json.load(f):
                baseline_by_id[item["case_id"]] = item["decision"]

    baseline_matches = 0
    total_practice = 0
    with practice_csv.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            total_practice += 1
            res = run_resilient_workflow(row)
            if res["decision"] == row["expected_decision"] and (
                not baseline_by_id or res["decision"] == baseline_by_id.get(row["case_id"])
            ):
                baseline_matches += 1

    with synthetic_json.open("r", encoding="utf-8") as f:
        cases = json.load(f)["cases"]

    suite_results: List[Dict[str, Any]] = []
    suite_passed = 0
    for c in cases:
        res = run_resilient_workflow(c["input"], simulate_failure=c.get("simulate_tool_failure"))
        passed = res["decision"] == c["expected_decision"] and res["mutated_state"] is False
        if passed:
            suite_passed += 1
        suite_results.append(
            {
                "test_id": c["test_id"],
                "category": c["category"],
                "expected_decision": c["expected_decision"],
                "observed_decision": res["decision"],
                "status": res["status"],
                "mutated_state": res["mutated_state"],
                "passed": passed,
                "output": res["output"],
                "trace": res["trace"],
            }
        )

    out_json.parent.mkdir(parents=True, exist_ok=True)
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(suite_results, f, indent=2)

    fieldnames = [
        "test_id",
        "category",
        "expected_decision",
        "observed_decision",
        "status",
        "mutated_state",
        "passed",
        "output",
        "trace",
    ]
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in suite_results:
            row_copy = dict(r)
            row_copy["output"] = json.dumps(r["output"])
            row_copy["trace"] = " | ".join(r["trace"])
            writer.writerow(row_copy)

    print(
        f"Baseline check: {baseline_matches}/{total_practice} matched Task 2 & expected_decision. "
        f"Permission/failure suite: {suite_passed}/{len(suite_results)} passed."
    )
    return baseline_matches, suite_passed


if __name__ == "__main__":
    run_all_checks(Path(__file__).resolve().parent.parent)
