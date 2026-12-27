"""Phase 6 tests: run listing/detail/results, regression, end-to-end flow."""

import os
import time

import pytest
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.models.test_case import TestCase


def _spec_yaml() -> str:
    return """
openapi: 3.0.0
info:
  title: Demo
  version: 1.0.0
paths:
  /hello:
    get:
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema:
                type: object
                properties:
                  message:
                    type: string
"""


@pytest.mark.asyncio
async def test_run_detail_and_results(async_client, session, endpoint_factory):
    project = Project(name="Run Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    endpoint = await endpoint_factory(project.id, "/hello")
    tc = TestCase(
        project_id=project.id,
        endpoint_id=endpoint.id,
        category="positive",
        description="GET /hello — valid request",
        request_data={"method": "GET", "path": "/hello"},
        expected_status=200,
    )
    session.add(tc)
    await session.commit()
    await session.refresh(tc)

    run = Run(
        project_id=project.id,
        status="completed",
        total=2,
        passed=1,
        failed=1,
        avg_response_time_ms=50.0,
        p95_response_time_ms=90.0,
    )
    session.add(run)
    await session.flush()
    session.add_all(
        [
            RunResult(
                run_id=run.id,
                test_case_id=tc.id,
                category="positive",
                description="GET /hello ok",
                passed=True,
                expected_status=200,
                actual_status=200,
                response_time_ms=12.5,
            ),
            RunResult(
                run_id=run.id,
                test_case_id=tc.id,
                category="negative",
                description="GET /hello bad",
                passed=False,
                expected_status=400,
                actual_status=200,
                response_time_ms=20.0,
                error_details="Expected status 400, got 200",
            ),
        ]
    )
    await session.commit()
    await session.refresh(run)

    resp = await async_client.get(f"/runs/{run.id}")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "completed"
    assert data["pass_rate"] == 50.0
    assert data["project_name"] == "Run Project"

    resp = await async_client.get(f"/runs/{run.id}/results")
    assert resp.status_code == 200
    assert len(resp.json()) == 2
    assert resp.headers["x-total-count"] == "2"
    # Raw response bodies are never exposed.
    assert "actual_body" not in resp.json()[0]

    resp = await async_client.get(f"/runs/{run.id}/results?passed=false")
    assert len(resp.json()) == 1
    assert resp.json()[0]["passed"] is False

    resp = await async_client.get(f"/runs/{run.id}/results?category=negative")
    assert len(resp.json()) == 1

    resp = await async_client.get(f"/runs/{run.id}/results?limit=0")
    assert resp.status_code == 422

    resp = await async_client.get("/runs/99999")
    assert resp.status_code == 404
    resp = await async_client.get("/runs/99999/results")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_project_runs_filter_and_pagination(async_client, session):
    project = Project(name="Runs Filter Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    session.add_all(
        [
            Run(project_id=project.id, status="completed", total=1, passed=1, failed=0),
            Run(project_id=project.id, status="failed", total=1, passed=0, failed=1),
        ]
    )
    await session.commit()

    resp = await async_client.get(f"/projects/{project.id}/runs?status=failed")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["status"] == "failed"

    resp = await async_client.get(f"/projects/{project.id}/runs?limit=1")
    assert len(resp.json()) == 1
    assert resp.headers["x-total-count"] == "2"

    resp = await async_client.get(f"/projects/{project.id}/runs?sort=bogus")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_regression_compare_dashboard(async_client, session, endpoint_factory):
    """Regression results are visible through the compare endpoint."""
    project = Project(name="Compare Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    endpoint = await endpoint_factory(project.id, "/a")
    tc = TestCase(
        project_id=project.id,
        endpoint_id=endpoint.id,
        category="positive",
        description="GET /a",
        request_data={"method": "GET", "path": "/a"},
        expected_status=200,
    )
    session.add(tc)
    await session.commit()
    await session.refresh(tc)

    run1 = Run(project_id=project.id, status="completed", total=1, passed=1, failed=0)
    session.add(run1)
    await session.flush()
    session.add(
        RunResult(
            run_id=run1.id,
            test_case_id=tc.id,
            category="positive",
            description="GET /a",
            passed=True,
            expected_status=200,
            actual_status=200,
        )
    )
    run2 = Run(project_id=project.id, status="completed", total=1, passed=0, failed=1)
    session.add(run2)
    await session.flush()
    session.add(
        RunResult(
            run_id=run2.id,
            test_case_id=tc.id,
            category="positive",
            description="GET /a",
            passed=False,
            expected_status=200,
            actual_status=500,
        )
    )
    await session.commit()

    resp = await async_client.get(f"/runs/{run2.id}/compare")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["prev_run_id"] == run1.id
    assert data["comparisons"][0]["classification"] == "newly failing"


@pytest.mark.asyncio
async def test_e2e_create_upload_run_report(async_client, session):
    """Full dashboard flow: project -> upload spec -> run -> results/report.

    Runs against the demo app served in-process via a local uvicorn-free
    approach: use the demo ASGI app as the target by pointing the
    project at a demo server started on a free localhost port.
    """
    import subprocess

    import httpx

    port = 18001
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DEMO_FIXED_MODE": "false"}
    proc = subprocess.Popen(
        [
            "python",
            "-m",
            "uvicorn",
            "app.demo.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            try:
                if httpx.get(f"{base_url}/hello", timeout=1.0).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)

        # 1. Create project
        resp = await async_client.post(
            "/projects",
            json={"name": "E2E Dashboard Project", "base_url": base_url, "authorized": True},
        )
        assert resp.status_code == 201, resp.text
        project_id = resp.json()["id"]

        # 2. Upload spec (only GET /hello to keep the run fast/deterministic)
        resp = await async_client.post(
            f"/projects/{project_id}/specs",
            files={"file": ("spec.yaml", _spec_yaml(), "application/yaml")},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["test_cases_generated"] > 0

        # 3. Start run
        resp = await async_client.post("/runs", json={"project_id": project_id})
        assert resp.status_code == 202, resp.text
        run_id = resp.json()["run_id"]

        # 4. Poll until completed (background task) — result via dashboard APIs
        deadline = time.time() + 30
        detail = None
        while time.time() < deadline:
            resp = await async_client.get(f"/runs/{run_id}")
            assert resp.status_code == 200
            detail = resp.json()
            if detail["status"] == "completed":
                break
            time.sleep(0.5)
        assert detail is not None and detail["status"] == "completed", detail
        assert detail["total"] > 0

        # 5. Results + HTML report
        resp = await async_client.get(f"/runs/{run_id}/results")
        assert resp.status_code == 200
        assert len(resp.json()) == detail["total"]

        resp = await async_client.get(f"/runs/{run_id}/report")
        assert resp.status_code == 200
        assert "text/html" in resp.headers.get("content-type", "")
    finally:
        proc.terminate()
        proc.wait(timeout=5)
