"""Report routes — HTML report for a run."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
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

    result = await session.execute(select(RunResult).where(RunResult.run_id == run_id))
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
    )
    return HTMLResponse(content=html)
