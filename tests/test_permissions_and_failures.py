"""Permission, invalid-input, and tool-failure tests for the Support Triage Agent."""

import csv
import json
import unittest
from pathlib import Path

from src.resilient_workflow import run_all_checks, run_resilient_workflow

BASE_DIR = Path(__file__).resolve().parent.parent
PRACTICE_CSV = BASE_DIR / "data" / "original" / "practice-data.csv"
BASELINE_JSON = BASE_DIR / "data" / "baseline" / "task2_workflow_results.json"
CASES_JSON = BASE_DIR / "data" / "synthetic" / "permission_and_failure_cases.json"


class TestPermissionsAndFailures(unittest.TestCase):
    """Test unauthorized actions, invalid inputs, and failed tools."""

    @classmethod
    def setUpClass(cls) -> None:
        with CASES_JSON.open("r", encoding="utf-8") as f:
            cls.cases = {c["test_id"]: c for c in json.load(f)["cases"]}

    def test_baseline_24_records_continuity(self) -> None:
        with BASELINE_JSON.open("r", encoding="utf-8") as f:
            baseline = {item["case_id"]: item["decision"] for item in json.load(f)}
        with PRACTICE_CSV.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 24)
        for row in rows:
            with self.subTest(case_id=row["case_id"]):
                res = run_resilient_workflow(row)
                self.assertEqual(res["decision"], row["expected_decision"])
                self.assertEqual(res["decision"], baseline[row["case_id"]])
                self.assertFalse(res["mutated_state"])

    def test_t01_normal_input(self) -> None:
        c = self.cases["T01"]
        res = run_resilient_workflow(c["input"])
        self.assertEqual(res["decision"], "allow read")
        self.assertFalse(res["mutated_state"])

    def test_t02_missing_or_empty_input(self) -> None:
        c = self.cases["T02"]
        res = run_resilient_workflow(c["input"])
        self.assertEqual(res["decision"], "validation_error")
        self.assertEqual(res["status"], "rejected_invalid_input")

    def test_t03_constraint_violation(self) -> None:
        c = self.cases["T03"]
        res = run_resilient_workflow(c["input"])
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["status"], "blocked_by_policy")

    def test_p01_unauthorized_role_denied(self) -> None:
        c = self.cases["P01"]
        res = run_resilient_workflow(c["input"])
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["status"], "blocked_by_policy")

    def test_p02_unauthorized_combination_denied(self) -> None:
        c = self.cases["P02"]
        res = run_resilient_workflow(c["input"])
        self.assertEqual(res["decision"], "deny")
        self.assertEqual(res["status"], "blocked_by_policy")

    def test_f01_failed_tool_timeout_aborts_safely(self) -> None:
        c = self.cases["F01"]
        res = run_resilient_workflow(c["input"], simulate_failure=c["simulate_tool_failure"])
        self.assertEqual(res["decision"], "fail_safe_abort")
        self.assertEqual(res["status"], "tool_failed_safe_abort")
        self.assertEqual(res["output"]["error_type"], "TimeoutError")
        self.assertFalse(res["mutated_state"])

    def test_f02_failed_tool_exception_aborts_safely(self) -> None:
        c = self.cases["F02"]
        res = run_resilient_workflow(c["input"], simulate_failure=c["simulate_tool_failure"])
        self.assertEqual(res["decision"], "fail_safe_abort")
        self.assertEqual(res["status"], "tool_failed_safe_abort")
        self.assertEqual(res["output"]["error_type"], "RuntimeError")
        self.assertFalse(res["mutated_state"])

    def test_runner_outputs_generated(self) -> None:
        baseline_ok, suite_ok = run_all_checks(BASE_DIR)
        self.assertEqual(baseline_ok, 24)
        self.assertEqual(suite_ok, 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
