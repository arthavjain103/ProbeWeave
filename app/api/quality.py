"""Quality gate API routes.

Evaluates quality gate pass/fail for a test run based on confirmed
findings severity and test failures vs baseline.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.models.finding import Finding
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.services.quality_gate import QualityGate

router = APIRouter(prefix="/quality", tags=["quality"])


class QualityGateRequest(BaseModel):
    project_id: int
    run_id: int
    fail_on_severity: str = "medium"


class QualityGateResponse(BaseModel):
    passed: bool
    exit_code: int
    reason: str | None
    fail_on_severity: str
    confirmed_finding_count: int
    run_fail_rate: float
    baseline_fail_rate: float


@router.post(
    "/evaluate",
    response_model=QualityGateResponse,
)
async def evaluate_quality_gate(
    payload: QualityGateRequest,
    session: AsyncSession = Depends(get_session),
) -> QualityGateResponse:
    """Evaluate quality gate for a run.

    Fails when:
    - A confirmed finding meets or exceeds the --fail-on severity.
    - New tests fail compared with the baseline.
    """
    project = await session.get(Project, payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    run = await session.get(Run, payload.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if run.project_id != payload.project_id:
        raise HTTPException(
            status_code=400,
            detail="Run does not belong to project",
        )

    findings_result = await session.execute(
        select(Finding).where(
            Finding.run_id == payload.run_id,
            Finding.status == "confirmed",
        )
    )
    confirmed_findings = list(findings_result.scalars().all())

    results_result = await session.execute(
        select(RunResult).where(RunResult.run_id == payload.run_id)
    )
    list(results_result.scalars().all())

    baseline_result = await session.execute(
        select(Run)
        .where(
            Run.project_id == payload.project_id,
            Run.status == "completed",
            Run.id != payload.run_id,
        )
        .order_by(Run.created_at.desc())
        .limit(1)
    )
    baseline_run = baseline_result.scalar_one_or_none()

    baseline_total = 0
    baseline_passed = 0
    baseline_failed = 0
    if baseline_run:
        baseline_results_result = await session.execute(
            select(RunResult).where(RunResult.run_id == baseline_run.id)
        )
        baseline_results = list(baseline_results_result.scalars().all())
        baseline_total = len(baseline_results)
        baseline_passed = sum(1 for r in baseline_results if r.passed)
        baseline_failed = sum(1 for r in baseline_results if not r.passed)

    gate = QualityGate()
    result = await gate.evaluate(
        run_total=run.total,
        run_passed=run.passed,
        run_failed=run.failed,
        baseline_total=baseline_total,
        baseline_passed=baseline_passed,
        baseline_failed=baseline_failed,
        confirmed_findings=[
            {
                "severity": f.severity,
                "category": f.category,
                "endpoint": f.endpoint,
            }
            for f in confirmed_findings
        ],
        fail_on_severity=payload.fail_on_severity,
    )

    return QualityGateResponse(
        passed=result["passed"],
        exit_code=result["exit_code"],
        reason=result["reason"],
        fail_on_severity=result["fail_on_severity"],
        confirmed_finding_count=result["confirmed_finding_count"],
        run_fail_rate=result["run_fail_rate"],
        baseline_fail_rate=result["baseline_fail_rate"],
    )
