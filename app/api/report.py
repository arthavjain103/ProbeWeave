"""Report routes — HTML report for a run."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_session
from app.core.redaction import sanitize_text
from app.models.finding import Finding
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.models.test_case import TestCase
from app.services.reporter import build_html_report

router = APIRouter(prefix="/runs", tags=["report"])


@router.get("/{run_id}/report", response_class=HTMLResponse)
async def get_run_report(
    run_id: int,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """Return a simple HTML report for a run."""
    run = await session.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    project = await session.get(Project, run.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await session.execute(
        select(RunResult)
        .where(RunResult.run_id == run_id)
        .options(selectinload(RunResult.test_case).selectinload(TestCase.endpoint))
    )
    results = list(result.scalars().all())

    result_dicts = [
        {
            "endpoint": "",  # filled below if we join endpoint
            "method": (r.test_case.request_data or {}).get("method", "") if r.test_case else "",
            "category": r.category,
            "description": r.description,
            "expected_status": r.expected_status,
            "actual_status": r.actual_status,
            "passed": r.passed,
            "response_time_ms": r.response_time_ms,
            "error_details": r.error_details,
            "classification": r.classification,
        }
        for r in results
    ]

    # Enrich with endpoint path/method
    for r, rr in zip(result_dicts, results, strict=False):
        if rr.test_case and rr.test_case.endpoint:
            r["endpoint"] = rr.test_case.endpoint.path
            r["method"] = rr.test_case.endpoint.method

    # Build regression comparisons from result classifications
    regression_comparisons = [
        {
            "description": r["description"],
            "classification": r["classification"],
        }
        for r in result_dicts
        if r.get("classification")
    ]

    # Load security findings for this run (confirmed + unconfirmed)
    findings_result = await session.execute(select(Finding).where(Finding.run_id == run_id))
    findings = list(findings_result.scalars().all())

    finding_dicts = [
        {
            "category": f.category,
            "severity": f.severity,
            "endpoint": f.endpoint,
            "method": f.method,
            "status": f.status,
            "evidence": sanitize_text(f.evidence) if isinstance(f.evidence, str) else "",
            "reproduction_steps": sanitize_text(f.reproduction_steps) or "",
        }
        for f in findings
    ]

    # Load root causes from run results and findings
    root_causes: dict[str, str] = {}
    for r in results:
        if r.root_cause:
            key = f"test_{r.test_case_id}" if r.test_case_id else f"result_{r.id}"
            root_causes[key] = r.root_cause
    for f in findings:
        if f.root_cause:
            root_causes[f"finding_{f.fingerprint}"] = f.root_cause

    html = build_html_report(
        project_name=project.name,
        run_id=run.id,
        run_created_at=str(run.created_at),
        total=run.total,
        passed=run.passed,
        failed=run.failed,
        avg_response_time_ms=run.avg_response_time_ms,
        max_response_time_ms=run.max_response_time_ms,
        p95_response_time_ms=run.p95_response_time_ms,
        results=result_dicts,
        regression_comparisons=regression_comparisons,
        findings=finding_dicts,
        root_causes=root_causes,
    )
    return HTMLResponse(content=html)
