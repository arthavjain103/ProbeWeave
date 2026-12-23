"""Run routes — trigger test execution, regression runs, run history."""

import asyncio
import time

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_session
from app.api.params import (
    PaginationParams,
    apply_pagination,
    count_total,
    set_total_count,
)
from app.core.config import get_settings
from app.core.security import require_host_allowed, require_method_allowed
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.models.test_case import TestCase
from app.services.runner import run_test_case, run_test_suite

router = APIRouter(prefix="/runs", tags=["runs"])


class RunCreate(BaseModel):
    project_id: int = Field(..., gt=0)
    # When true, non-GET methods are allowed for this run.
    allow_non_get: bool = Field(default=False)


class RunResponse(BaseModel):
    run_id: int
    status: str
    total: int
    passed: int
    failed: int

    model_config = {"from_attributes": True}


class RunRegressResponse(BaseModel):
    run_id: int
    status: str
    total: int
    passed: int
    failed: int
    flaky: int = 0

    model_config = {"from_attributes": True}


class RunHistoryItem(BaseModel):
    id: int
    status: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    avg_response_time_ms: float | None
    p95_response_time_ms: float | None
    created_at: str

    model_config = {"from_attributes": True}


class RunCompareItem(BaseModel):
    test_case_id: int
    description: str
    category: str
    classification: (
        str  # still passing, still failing, newly failing, newly fixed, new, removed, flaky
    )
    prev_passed: bool | None
    curr_passed: bool
    prev_response_time_ms: float | None
    curr_response_time_ms: float | None


class RunCompareResponse(BaseModel):
    run_id: int
    prev_run_id: int | None
    comparisons: list[RunCompareItem]


@router.post("", response_model=RunResponse, status_code=202)
async def create_run(
    payload: RunCreate,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
) -> RunResponse:
    """Trigger a test run for a project.

    Runs are executed in the background. Safety limits (allowlist,
    GET-only default, timeouts, caps, concurrency) come from env vars.
    """
    project = await session.get(Project, payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Safety: check base_url allowlist
    require_host_allowed(project.base_url)

    # Safety: if non-GET test cases exist and not opted in, refuse
    if not payload.allow_non_get:
        result = await session.execute(
            select(TestCase).where(
                TestCase.project_id == project.id,
            )
        )
        for tc in result.scalars().all():
            method = (tc.request_data or {}).get("method", "GET")
            if method.upper() != "GET":
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Test case {tc.id} uses method {method}. "
                        "Set allow_non_get=true to enable non-GET runs."
                    ),
                )

    run = Run(project_id=project.id, status="running")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    background.add_task(_execute_run, run.id, project.id)

    return RunResponse(
        run_id=run.id,
        status="running",
        total=0,
        passed=0,
        failed=0,
    )


class RegressRunCreate(BaseModel):
    project_id: int = Field(..., gt=0)


@router.post("/regress", response_model=RunRegressResponse, status_code=202)
async def regress_run(
    payload: RegressRunCreate,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
) -> RunRegressResponse:
    """Re-run the stored test cases of a project without regenerating them.

    Compares with the previous run and classifies each test case
    (still passing, still failing, newly failing, newly fixed, new,
    removed, flaky). A test that flips on an immediate retry is marked
    "flaky" instead of "newly failing" (max 1 retry).
    """
    project_id = payload.project_id
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Safety: check base_url allowlist
    require_host_allowed(project.base_url)

    # Load all stored test cases
    result = await session.execute(select(TestCase).where(TestCase.project_id == project_id))
    test_cases = list(result.scalars().all())

    if not test_cases:
        run = Run(project_id=project_id, status="completed", total=0, passed=0, failed=0)
        session.add(run)
        await session.commit()
        await session.refresh(run)
        return RunRegressResponse(
            run_id=run.id, status="completed", total=0, passed=0, failed=0, flaky=0
        )

    # Find the previous completed run for classification
    prev_result = await session.execute(
        select(Run)
        .where(Run.project_id == project_id, Run.status == "completed")
        .order_by(Run.created_at.desc())
        .limit(1)
    )
    prev_run = prev_result.scalar_one_or_none()

    run = Run(project_id=project_id, status="running")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    background.add_task(
        _execute_regress_run, run.id, project_id, test_cases, prev_run.id if prev_run else None
    )

    return RunRegressResponse(
        run_id=run.id,
        status="running",
        total=len(test_cases),
        passed=0,
        failed=0,
        flaky=0,
    )


@router.get("/{run_id}/compare", response_model=RunCompareResponse)
async def compare_run(
    run_id: int,
    session: AsyncSession = Depends(get_session),
) -> RunCompareResponse:
    """Compare a run with the previous run of the same project and
    classify each test case.
    """
    run = await session.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    # Find previous completed run
    prev_result = await session.execute(
        select(Run)
        .where(
            Run.project_id == run.project_id,
            Run.status == "completed",
            Run.id != run_id,
        )
        .order_by(Run.created_at.desc())
        .limit(1)
    )
    prev_run = prev_result.scalar_one_or_none()

    # Load current run results
    curr_result = await session.execute(select(RunResult).where(RunResult.run_id == run_id))
    curr_results = {r.test_case_id: r for r in curr_result.scalars().all()}

    # Load previous run results
    prev_results: dict[int, RunResult] = {}
    if prev_run:
        prev_result = await session.execute(
            select(RunResult).where(RunResult.run_id == prev_run.id)
        )
        prev_results = {r.test_case_id: r for r in prev_result.scalars().all()}

    # Load all test cases for descriptions
    tc_result = await session.execute(select(TestCase).where(TestCase.project_id == run.project_id))
    test_cases = {tc.id: tc for tc in tc_result.scalars().all()}

    comparisons: list[RunCompareItem] = []
    all_tc_ids = set(curr_results.keys()) | set(prev_results.keys())

    for tc_id in all_tc_ids:
        tc = test_cases.get(tc_id)
        curr = curr_results.get(tc_id)
        prev = prev_results.get(tc_id)

        curr_passed = curr.passed if curr else False
        prev_passed = prev.passed if prev else None

        classification = _classify_comparison(curr, prev, curr_passed, prev_passed)

        # Override with stored classification if available (from regress run)
        if curr and curr.classification:
            classification = curr.classification

        comparisons.append(
            RunCompareItem(
                test_case_id=tc_id,
                description=tc.description if tc else "",
                category=tc.category if tc else "",
                classification=classification,
                prev_passed=prev_passed,
                curr_passed=curr_passed,
                prev_response_time_ms=prev.response_time_ms if prev else None,
                curr_response_time_ms=curr.response_time_ms if curr else None,
            )
        )

    comparisons.sort(key=lambda c: c.description)

    return RunCompareResponse(
        run_id=run_id,
        prev_run_id=prev_run.id if prev_run else None,
        comparisons=comparisons,
    )


class RunDetail(BaseModel):
    id: int
    project_id: int
    project_name: str
    status: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    avg_response_time_ms: float | None
    max_response_time_ms: float | None
    p95_response_time_ms: float | None
    created_at: str
    updated_at: str | None


class RunResultOut(BaseModel):
    id: int
    test_case_id: int
    category: str
    description: str
    method: str
    endpoint: str
    classification: str | None
    passed: bool
    expected_status: int
    actual_status: int | None
    response_time_ms: float | None
    error_details: str | None
    root_cause: str | None


@router.get("/{run_id}", response_model=RunDetail)
async def get_run(
    run_id: int,
    session: AsyncSession = Depends(get_session),
) -> RunDetail:
    """Get a single run summary."""
    run = await session.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    project = await session.get(Project, run.project_id)
    pass_rate = (run.passed / run.total * 100) if run.total else 0.0
    return RunDetail(
        id=run.id,
        project_id=run.project_id,
        project_name=project.name if project else "",
        status=run.status,
        total=run.total,
        passed=run.passed,
        failed=run.failed,
        pass_rate=round(pass_rate, 1),
        avg_response_time_ms=run.avg_response_time_ms,
        max_response_time_ms=run.max_response_time_ms,
        p95_response_time_ms=run.p95_response_time_ms,
        created_at=str(run.created_at) if run.created_at else "",
        updated_at=str(run.updated_at) if run.updated_at else None,
    )


@router.get("/{run_id}/results", response_model=list[RunResultOut])
async def list_run_results(
    response: Response,
    run_id: int,
    passed: bool | None = Query(default=None),
    category: str | None = Query(default=None, max_length=50),
    classification: str | None = Query(default=None, max_length=50),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> list[RunResultOut]:
    """List individual test results for a run (no raw response bodies)."""
    run = await session.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    stmt = select(RunResult).where(RunResult.run_id == run_id)
    if passed is not None:
        stmt = stmt.where(RunResult.passed == passed)
    if category:
        stmt = stmt.where(RunResult.category == category)
    if classification:
        stmt = stmt.where(RunResult.classification == classification)
    total = await count_total(session, stmt)
    set_total_count(response, total)
    stmt = stmt.order_by(RunResult.id.asc())
    stmt = apply_pagination(stmt, pagination)
    stmt = stmt.options(selectinload(RunResult.test_case).selectinload(TestCase.endpoint))
    result = await session.execute(stmt)
    out: list[RunResultOut] = []
    for r in result.scalars().all():
        method = ""
        endpoint = ""
        tc = r.test_case
        if tc is not None:
            method = str((tc.request_data or {}).get("method", "") or "")
            if tc.endpoint is not None:
                endpoint = tc.endpoint.path
                method = tc.endpoint.method or method
        out.append(
            RunResultOut(
                id=r.id,
                test_case_id=r.test_case_id,
                category=r.category,
                description=r.description,
                method=method,
                endpoint=endpoint,
                classification=r.classification,
                passed=r.passed,
                expected_status=r.expected_status,
                actual_status=r.actual_status,
                response_time_ms=r.response_time_ms,
                error_details=r.error_details,
                root_cause=r.root_cause,
            )
        )
    return out


# --- history endpoint is on the projects router ---


async def _execute_run(run_id: int, project_id: int) -> None:
    """Background task: execute all test cases for a project run."""
    from app.core.database import get_session_factory

    settings = get_settings()
    session_factory = get_session_factory()

    async with session_factory() as db:
        project = await db.get(Project, project_id)
        if not project:
            return

        result = await db.execute(select(TestCase).where(TestCase.project_id == project_id))
        test_cases = list(result.scalars().all())

        if not test_cases:
            run = await db.get(Run, run_id)
            if run:
                run.status = "completed"
                run.total = 0
                run.passed = 0
                run.failed = 0
                await db.commit()
            return

        tc_dicts = [
            {
                "category": tc.category,
                "description": tc.description,
                "request_data": tc.request_data or {},
                "expected_status": tc.expected_status,
                "expected_schema": tc.expected_schema,
            }
            for tc in test_cases
        ]

        try:
            results = await run_test_suite(
                base_url=project.base_url,
                test_cases=tc_dicts,
                max_requests=settings.max_requests_per_run,
                timeout=float(settings.request_timeout),
                max_response_size=settings.max_response_size,
                max_concurrency=settings.max_concurrency,
            )
        except Exception:
            run = await db.get(Run, run_id)
            if run:
                run.status = "failed"
                await db.commit()
            return

        passed = 0
        failed = 0
        response_times: list[float] = []

        for tc, result in zip(test_cases, results, strict=False):
            run_result = RunResult(
                run_id=run_id,
                test_case_id=tc.id,
                category=tc.category,
                description=tc.description,
                passed=result.get("passed", False),
                expected_status=tc.expected_status,
                actual_status=result.get("actual_status"),
                expected_schema=tc.expected_schema,
                actual_body=result.get("actual_body"),
                response_time_ms=result.get("response_time_ms"),
                error_details=result.get("error_details"),
            )
            db.add(run_result)
            if result.get("passed"):
                passed += 1
            else:
                failed += 1
            if result.get("response_time_ms") is not None:
                response_times.append(result["response_time_ms"])

        total = len(test_cases)
        avg_rt = sum(response_times) / len(response_times) if response_times else None
        max_rt = max(response_times) if response_times else None
        p95_rt = _p95(response_times) if response_times else None

        run = await db.get(Run, run_id)
        if run:
            run.status = "completed"
            run.total = total
            run.passed = passed
            run.failed = failed
            run.avg_response_time_ms = avg_rt
            run.max_response_time_ms = max_rt
            run.p95_response_time_ms = p95_rt
            await db.commit()


async def _execute_regress_run(
    run_id: int, project_id: int, test_cases: list[TestCase], prev_run_id: int | None
) -> None:
    """Background task: re-run stored test cases with regression classification."""
    from app.core.database import get_session_factory

    settings = get_settings()
    session_factory = get_session_factory()

    # Load previous run results for classification + flaky detection
    prev_results: dict[int, RunResult] = {}
    if prev_run_id:
        async with session_factory() as db:
            prev_result = await db.execute(select(RunResult).where(RunResult.run_id == prev_run_id))
            prev_results = {r.test_case_id: r for r in prev_result.scalars().all()}

    # Build test case dicts
    tc_dicts = [
        {
            "category": tc.category,
            "description": tc.description,
            "request_data": tc.request_data or {},
            "expected_status": tc.expected_status,
            "expected_schema": tc.expected_schema,
        }
        for tc in test_cases
    ]

    async with session_factory() as db:
        project = await db.get(Project, project_id)
        if not project:
            run = await db.get(Run, run_id)
            if run:
                run.status = "failed"
                await db.commit()
            return

        semaphore = asyncio.Semaphore(settings.max_concurrency)
        limits = httpx.Limits(max_connections=settings.max_concurrency)

        passed = 0
        failed = 0
        flaky = 0
        response_times: list[float] = []

        async with httpx.AsyncClient(limits=limits) as client:
            for tc, tc_dict in zip(test_cases, tc_dicts, strict=False):
                start = time.monotonic()
                result, classification, was_flaky = await _execute_single_case(
                    client=client,
                    project=project,
                    tc=tc,
                    tc_dict=tc_dict,
                    prev_was_passed=prev_results.get(tc.id),
                    semaphore=semaphore,
                    timeout=float(settings.request_timeout),
                    max_response_size=settings.max_response_size,
                )
                if was_flaky:
                    flaky += 1

                elapsed_ms = (time.monotonic() - start) * 1000
                if result.get("response_time_ms") is None:
                    result["response_time_ms"] = round(elapsed_ms, 2)

                run_result = RunResult(
                    run_id=run_id,
                    test_case_id=tc.id,
                    category=tc.category,
                    description=tc.description,
                    classification=classification,
                    passed=result.get("passed", False),
                    expected_status=tc.expected_status,
                    actual_status=result.get("actual_status"),
                    expected_schema=tc.expected_schema,
                    actual_body=result.get("actual_body"),
                    response_time_ms=result.get("response_time_ms"),
                    error_details=result.get("error_details"),
                )
                db.add(run_result)

                if result.get("passed"):
                    passed += 1
                else:
                    failed += 1
                if result.get("response_time_ms") is not None:
                    response_times.append(result["response_time_ms"])

        total = len(test_cases)
        avg_rt = sum(response_times) / len(response_times) if response_times else None
        max_rt = max(response_times) if response_times else None
        p95_rt = _p95(response_times) if response_times else None

        run = await db.get(Run, run_id)
        if run:
            run.status = "completed"
            run.total = total
            run.passed = passed
            run.failed = failed
            run.avg_response_time_ms = avg_rt
            run.max_response_time_ms = max_rt
            run.p95_response_time_ms = p95_rt
            await db.commit()


def _classify(curr_passed: bool, prev_passed: bool | None) -> str:
    """Classify a test result by comparing with the previous run."""
    if prev_passed is None:
        return "new"
    if curr_passed and prev_passed:
        return "still passing"
    if not curr_passed and not prev_passed:
        return "still failing"
    if curr_passed and not prev_passed:
        return "newly fixed"
    return "newly failing"


def _classify_comparison(
    curr: RunResult | None,
    prev: RunResult | None,
    curr_passed: bool,
    prev_passed: bool | None,
) -> str:
    """Classify a comparison between current and previous run results."""
    if curr is None:
        return "removed"
    if prev is None:
        return "new"
    return _classify(curr_passed, prev_passed)


def _p95(values: list[float]) -> float | None:
    """Return the P95 of a list of response times."""
    if not values:
        return None
    sorted_vals = sorted(values)
    rank = int(0.95 * len(sorted_vals))
    idx = min(rank, len(sorted_vals) - 1)
    return sorted_vals[idx]


async def _execute_single_case(
    client: httpx.AsyncClient,
    project: Project,
    tc: TestCase,
    tc_dict: dict,
    prev_was_passed: bool | None,
    semaphore: asyncio.Semaphore,
    timeout: float,
    max_response_size: int,
) -> tuple[dict, str, bool]:
    """Execute a single test case with safety checks, flaky retry, and classification.

    Returns (result_dict, classification, was_flaky).
    """
    # Safety checks per test case
    require_host_allowed(project.base_url)
    require_method_allowed((tc_dict["request_data"] or {}).get("method", "GET"))

    try:
        result = await run_test_case(
            client=client,
            base_url=project.base_url,
            test_case=tc_dict,
            semaphore=semaphore,
            timeout=timeout,
            max_response_size=max_response_size,
        )
    except Exception as exc:  # pragma: no cover - defensive
        result = {
            "passed": False,
            "actual_status": None,
            "actual_body": None,
            "response_time_ms": None,
            "error_details": str(exc),
        }

    # Classify, then flaky retry if needed
    classification = _classify(result.get("passed", False), prev_was_passed)
    was_flaky = False
    if not result.get("passed") and prev_was_passed is True:
        retry = await run_test_case(
            client=client,
            base_url=project.base_url,
            test_case=tc_dict,
            semaphore=semaphore,
            timeout=timeout,
            max_response_size=max_response_size,
        )
        if retry.get("passed"):
            result = retry
            classification = "flaky"
            was_flaky = True

    return result, classification, was_flaky
