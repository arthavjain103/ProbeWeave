"""Quality gate evaluation for CLI runs.

Evaluates whether a test run passes the quality gate based on:
- Confirmed findings severity vs --fail-on threshold
- Test failures compared to baseline

Exit codes: 0 = pass, non-zero = fail or execution error.

# SECURITY-REVIEW: handles severity classification and quality decisions.
"""

import logging
from typing import Any

logger = logging.getLogger("api_sentinel.quality_gate")

SEVERITY_ORDER = {
    "low": 0,
    "medium": 1,
    "high": 2,
    "critical": 3,
}


class QualityGate:
    """Evaluates quality gate pass/fail for a test run."""

    def __init__(self):
        self.severity_order = SEVERITY_ORDER

    async def evaluate(
        self,
        run_total: int,
        run_passed: int,
        run_failed: int,
        baseline_total: int,
        baseline_passed: int,
        baseline_failed: int,
        confirmed_findings: list[dict[str, Any]],
        fail_on_severity: str,
    ) -> dict[str, Any]:
        """Evaluate quality gate for a run.

        Args:
            run_total: Total tests in current run.
            run_passed: Passed tests in current run.
            run_failed: Failed tests in current run.
            baseline_total: Total tests in baseline run.
            baseline_passed: Passed tests in baseline run.
            baseline_failed: Failed tests in baseline run.
            confirmed_findings: List of confirmed finding dicts with
                'severity' key.
            fail_on_severity: Minimum severity that triggers failure
                (low, medium, high, critical).

        Returns:
            dict with keys: passed (bool), exit_code (int), reason (str|None)
        """
        fail_on_severity = fail_on_severity.lower()
        if fail_on_severity not in self.severity_order:
            raise ValueError(
                f"Unknown severity: {fail_on_severity}. Valid: {list(self.severity_order.keys())}"
            )

        fail_threshold = self.severity_order[fail_on_severity]
        reasons: list[str] = []

        # Check confirmed findings against severity threshold
        for finding in confirmed_findings:
            finding_severity = finding.get("severity", "low").lower()
            if finding_severity not in self.severity_order:
                raise ValueError(f"Unknown finding severity: {finding_severity}")
            if self.severity_order[finding_severity] >= fail_threshold:
                reasons.append(
                    f"confirmed {finding_severity} finding "
                    f"({finding.get('category', 'unknown')}) at "
                    f"{finding.get('endpoint', 'unknown')} "
                    f"meets/exceeds fail-on threshold {fail_on_severity}"
                )

        # Check test failures vs baseline
        run_fail_rate = run_failed / run_total if run_total else 0
        baseline_fail_rate = baseline_failed / baseline_total if baseline_total else 0
        if run_failed > baseline_failed:
            reasons.append(
                f"{run_failed} test(s) failed in current run vs "
                f"{baseline_failed} in baseline "
                f"(fail rate {run_fail_rate:.1%} vs {baseline_fail_rate:.1%})"
            )

        passed = len(reasons) == 0
        exit_code = 0 if passed else 1

        return {
            "passed": passed,
            "exit_code": exit_code,
            "reason": "; ".join(reasons) if reasons else None,
            "fail_on_severity": fail_on_severity,
            "fail_threshold": fail_threshold,
            "confirmed_finding_count": len(confirmed_findings),
            "run_fail_rate": run_fail_rate,
            "baseline_fail_rate": baseline_fail_rate,
        }
