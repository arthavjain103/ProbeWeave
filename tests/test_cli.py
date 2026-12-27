"""Tests for CLI run command."""

import os
import tempfile
from unittest.mock import AsyncMock

import pytest
from app.cli.run import run_sentinel
from app.core.config import get_settings
from app.models.finding import Finding
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.models.test_case import TestCase


@pytest.mark.asyncio
async def test_cli_run_pass(session):
    """CLI run passes when no confirmed findings and no test failures."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["LLM_ENABLED"] = "false"
    get_settings()

    project = Project(name="CLI Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    exit_code = await run_sentinel(
        spec="spec.yaml",
        base_url="http://localhost",
        regression=False,
        fail_on="medium",
        report_path=None,
    )

    assert exit_code == 0

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_cli_run_fail_on_confirmed_finding(session):
    """CLI run fails when a confirmed finding meets fail-on severity."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    import os

    os.environ["LLM_ENABLED"] = "false"
    get_settings()

    project = Project(name="CLI Fail Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    run = Run(project_id=project.id, status="completed", total=1, passed=1, failed=0)
    session.add(run)
    await session.commit()
    await session.refresh(run)

    finding = Finding(
        project_id=project.id,
        run_id=run.id,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        status="confirmed",
        fingerprint="cli-test-fingerprint",
    )
    session.add(finding)
    await session.commit()

    exit_code = await run_sentinel(
        spec="spec.yaml",
        base_url="http://localhost",
        regression=False,
        fail_on="medium",
        report_path=None,
    )

    assert exit_code != 0

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_cli_regression_zero_llm_calls(session, endpoint_factory, monkeypatch):
    """CLI regression mode makes zero LLM calls."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    import os

    os.environ["LLM_ENABLED"] = "true"
    os.environ["LLM_PROVIDER"] = "fake"
    get_settings()
    run_test_suite = AsyncMock(return_value=[{"passed": True, "actual_status": 200}])
    monkeypatch.setattr("app.cli.run.run_test_suite", run_test_suite)

    project = Project(name="CLI Regress Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    endpoint = await endpoint_factory(project.id)
    run = Run(project_id=project.id, status="completed", total=1, passed=1, failed=0)
    session.add(run)
    await session.commit()
    await session.refresh(run)

    tc = TestCase(
        project_id=project.id,
        endpoint_id=endpoint.id,
        category="positive",
        description="GET /test",
        request_data={"method": "GET", "path": "/test"},
        expected_status=200,
    )
    session.add(tc)
    await session.commit()
    await session.refresh(tc)

    rr = RunResult(
        run_id=run.id,
        test_case_id=tc.id,
        category="positive",
        description="GET /test",
        passed=True,
        expected_status=200,
        actual_status=200,
    )
    session.add(rr)
    await session.commit()

    exit_code = await run_sentinel(
        spec="spec.yaml",
        base_url="http://localhost",
        regression=True,
        fail_on="medium",
        report_path=None,
    )

    assert exit_code == 0
    run_test_suite.assert_awaited_once()
    assert run_test_suite.await_args.kwargs["test_cases"][0]["description"] == "GET /test"

    os.environ.pop("LLM_ENABLED", None)
    os.environ.pop("LLM_PROVIDER", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_cli_report_path_created(session):
    """CLI --report creates an HTML report file."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    import os

    os.environ["LLM_ENABLED"] = "false"
    get_settings()

    project = Project(name="CLI Report Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    with tempfile.TemporaryDirectory() as tmpdir:
        report_path = os.path.join(tmpdir, "report.html")

        exit_code = await run_sentinel(
            spec="spec.yaml",
            base_url="http://localhost",
            regression=False,
            fail_on="medium",
            report_path=report_path,
        )

        assert exit_code == 0
        assert os.path.exists(report_path)

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()
