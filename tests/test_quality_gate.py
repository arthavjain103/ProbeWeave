"""Tests for quality gate evaluation."""

import pytest
from app.services.quality_gate import QualityGate


@pytest.mark.asyncio
async def test_quality_gate_pass_when_no_confirmed_findings():
    """Quality gate passes when there are no confirmed findings."""
    gate = QualityGate()

    result = await gate.evaluate(
        run_total=10,
        run_passed=10,
        run_failed=0,
        baseline_total=10,
        baseline_passed=10,
        baseline_failed=0,
        confirmed_findings=[],
        fail_on_severity="medium",
    )

    assert result["passed"] is True
    assert result["exit_code"] == 0
    assert result["reason"] is None


@pytest.mark.asyncio
async def test_quality_gate_fail_when_confirmed_finding_exceeds_severity():
    """Quality gate fails when a confirmed finding meets/exceeds --fail-on severity."""
    gate = QualityGate()

    result = await gate.evaluate(
        run_total=10,
        run_passed=10,
        run_failed=0,
        baseline_total=10,
        baseline_passed=10,
        baseline_failed=0,
        confirmed_findings=[
            {"severity": "high", "category": "Broken Authentication", "endpoint": "/profile"},
        ],
        fail_on_severity="medium",
    )

    assert result["passed"] is False
    assert result["exit_code"] != 0
    assert "high" in result["reason"].lower()
    assert "medium" in result["reason"].lower()


@pytest.mark.asyncio
async def test_quality_gate_pass_when_finding_below_threshold():
    """Quality gate passes when confirmed finding is below --fail-on severity."""
    gate = QualityGate()

    result = await gate.evaluate(
        run_total=10,
        run_passed=10,
        run_failed=0,
        baseline_total=10,
        baseline_passed=10,
        baseline_failed=0,
        confirmed_findings=[
            {"severity": "low", "category": "Security Misconfiguration", "endpoint": "/hello"},
        ],
        fail_on_severity="medium",
    )

    assert result["passed"] is True
    assert result["exit_code"] == 0


@pytest.mark.asyncio
async def test_quality_gate_fail_when_new_tests_fail_vs_baseline():
    """Quality gate fails when new tests fail compared to baseline."""
    gate = QualityGate()

    result = await gate.evaluate(
        run_total=10,
        run_passed=8,
        run_failed=2,
        baseline_total=10,
        baseline_passed=10,
        baseline_failed=0,
        confirmed_findings=[],
        fail_on_severity="critical",
    )

    assert result["passed"] is False
    assert result["exit_code"] != 0
    assert "test" in result["reason"].lower()
    assert "fail" in result["reason"].lower()


@pytest.mark.asyncio
async def test_quality_gate_severity_ordering():
    """Severity ordering: low < medium < high < critical."""
    gate = QualityGate()

    result = await gate.evaluate(
        run_total=1,
        run_passed=1,
        run_failed=0,
        baseline_total=1,
        baseline_passed=1,
        baseline_failed=0,
        confirmed_findings=[{"severity": "critical", "category": "X", "endpoint": "/y"}],
        fail_on_severity="critical",
    )
    assert result["passed"] is False

    result = await gate.evaluate(
        run_total=1,
        run_passed=1,
        run_failed=0,
        baseline_total=1,
        baseline_passed=1,
        baseline_failed=0,
        confirmed_findings=[{"severity": "low", "category": "X", "endpoint": "/y"}],
        fail_on_severity="high",
    )
    assert result["passed"] is True


@pytest.mark.asyncio
async def test_quality_gate_unknown_severity_raises():
    """Unknown severity raises ValueError."""
    gate = QualityGate()

    with pytest.raises(ValueError, match="unknown|invalid"):
        await gate.evaluate(
            run_total=1,
            run_passed=1,
            run_failed=0,
            baseline_total=1,
            baseline_passed=1,
            baseline_failed=0,
            confirmed_findings=[{"severity": "unknown", "category": "X", "endpoint": "/y"}],
            fail_on_severity="medium",
        )


@pytest.mark.asyncio
async def test_quality_gate_combined_failure():
    """Quality gate fails for both findings and test failures."""
    gate = QualityGate()

    result = await gate.evaluate(
        run_total=10,
        run_passed=5,
        run_failed=5,
        baseline_total=10,
        baseline_passed=10,
        baseline_failed=0,
        confirmed_findings=[
            {"severity": "high", "category": "BOLA", "endpoint": "/items/1"},
        ],
        fail_on_severity="medium",
    )

    assert result["passed"] is False
    assert result["exit_code"] != 0
    assert "high" in result["reason"].lower()
    assert "test" in result["reason"].lower()
