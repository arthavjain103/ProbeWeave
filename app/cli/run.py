"""CLI run command implementation.

Reuses existing services (run_test_suite, quality gate) without
duplicating the testing engine.
"""

import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.security import require_host_allowed
from app.models.finding import Finding
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.models.test_case import TestCase
from app.services.quality_gate import QualityGate
from app.services.runner import run_test_suite

logger = logging.getLogger("api_sentinel.cli")


async def run_sentinel(
    spec: str,
    base_url: str,
    regression: bool = False,
    fail_on: str = "medium",
    report_path: str | None = None,
) -> int:
    """Run API Sentinel test suite and evaluate quality gate.

    Returns:
        Exit code: 0 = pass, non-zero = fail or error.
    """
    settings = get_settings()

    require_host_allowed(base_url)

    session_factory = get_session_factory()

    async with session_factory() as session:
        project = await _get_or_create_project(session, base_url)
        run = await _create_run(session, project)

        try:
            if regression:
                results = await _run_regression(session, project, base_url, settings)
            else:
                results = await _run_first_run(session, project, base_url, spec, settings)

            passed, failed = await _store_results(session, run, results)

            findings_result = await session.execute(
                select(Finding).where(
                    Finding.project_id == project.id,
                    Finding.status == "confirmed",
                )
            )
            confirmed_findings = list(findings_result.scalars().all())

            gate = QualityGate()
            gate_result = await gate.evaluate(
                run_total=len(results) if results else 0,
                run_passed=passed,
                run_failed=failed,
                baseline_total=0,
                baseline_passed=0,
                baseline_failed=0,
                confirmed_findings=[
                    {
                        "severity": finding.severity,
                        "category": finding.category,
                        "endpoint": finding.endpoint,
                    }
                    for finding in confirmed_findings
                ],
                fail_on_severity=fail_on,
            )

            run.status = "completed"
            run.total = len(results) if results else 0
            run.passed = passed
            run.failed = failed
            await session.commit()

            if report_path:
                _write_report(report_path, run, results)

            return gate_result["exit_code"]

        except Exception as exc:  # pragma: no cover - defensive
            logger.error("CLI run failed: %s", exc)
            run.status = "failed"
            await session.commit()
            return 1


async def _get_or_create_project(session: Any, base_url: str) -> Project:
    """Get existing project or create a new one."""
    from sqlalchemy import select

    result = await session.execute(select(Project).where(Project.base_url == base_url))
    project = result.scalar_one_or_none()
    if project is None:
        project = Project(
            name=f"CLI Project ({base_url})",
            base_url=base_url,
            authorized=True,
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
    return project


async def _create_run(session: Any, project: Project) -> Run:
    """Create a new run."""
    run = Run(project_id=project.id, status="running")
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return run


async def _run_regression(
    session: Any,
    project: Project,
    base_url: str,
    settings: Any,
) -> list[dict[str, Any]]:
    """Run regression mode - reuses stored test cases, zero LLM calls."""
    tc_result = await session.execute(select(TestCase).where(TestCase.project_id == project.id))
    test_cases = list(tc_result.scalars().all())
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
    if tc_dicts:
        return await run_test_suite(
            base_url=base_url,
            test_cases=tc_dicts,
            max_requests=settings.max_requests_per_run,
            timeout=float(settings.request_timeout),
            max_response_size=settings.max_response_size,
            max_concurrency=settings.max_concurrency,
        )
    return []


async def _run_first_run(
    session: Any,
    project: Project,
    base_url: str,
    spec: str,
    settings: Any,
) -> list[dict[str, Any]]:
    """Run first-run mode - generates test cases from spec."""
    from app.services.spec_parser import parse_imported_spec
    from app.services.test_generator import generate_all

    spec_path = Path(spec)
    if not spec_path.exists():
        logger.error("Spec file not found: %s", spec)
        return []

    spec_content = spec_path.read_text(encoding="utf-8")
    # Accepts OpenAPI files and Postman collections alike.
    parsed, _canonical, _fmt = parse_imported_spec(spec_content)

    test_cases_list = []
    for ep in parsed.get("endpoints", []):
        for tc in generate_all(ep):
            test_cases_list.append(tc)

    for tc in test_cases_list:
        session.add(
            TestCase(
                project_id=project.id,
                endpoint_id=0,
                category=tc["category"],
                description=tc["description"],
                request_data=tc["request_data"],
                expected_status=tc["expected_status"],
                expected_schema=tc.get("expected_schema"),
            )
        )
    await session.commit()

    tc_dicts = [
        {
            "category": tc["category"],
            "description": tc["description"],
            "request_data": tc["request_data"],
            "expected_status": tc["expected_status"],
            "expected_schema": tc.get("expected_schema"),
        }
        for tc in test_cases_list
    ]

    if tc_dicts:
        return await run_test_suite(
            base_url=base_url,
            test_cases=tc_dicts,
            max_requests=settings.max_requests_per_run,
            timeout=float(settings.request_timeout),
            max_response_size=settings.max_response_size,
            max_concurrency=settings.max_concurrency,
        )
    return []


async def _store_results(
    session: Any,
    run: Run,
    results: list[dict[str, Any]],
) -> tuple[int, int]:
    """Store run results in database. Returns (passed, failed)."""
    passed = 0
    failed = 0

    from sqlalchemy import select

    tc_result = await session.execute(select(TestCase).where(TestCase.project_id == run.project_id))
    test_cases = list(tc_result.scalars().all())

    for tc, result in zip(test_cases, results, strict=False):
        session.add(
            RunResult(
                run_id=run.id,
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
        )
        if result.get("passed"):
            passed += 1
        else:
            failed += 1

    return passed, failed


def _write_report(
    report_path: str,
    run: Run,
    results: list[dict[str, Any]],
) -> None:
    """Write HTML report to file."""
    from app.services.reporter import build_html_report

    html = build_html_report(
        project_name="CLI Project",
        run_id=run.id,
        run_created_at=str(run.created_at),
        total=run.total,
        passed=run.passed,
        failed=run.failed,
        avg_response_time_ms=run.avg_response_time_ms,
        max_response_time_ms=run.max_response_time_ms,
        p95_response_time_ms=run.p95_response_time_ms,
        results=results,
    )
    Path(report_path).write_text(html, encoding="utf-8")
    logger.info("HTML report written to %s", report_path)
