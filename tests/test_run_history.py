"""Tests for run history endpoint."""

import pytest
from app.models.project import Project
from app.models.run import Run


@pytest.mark.asyncio
async def test_list_project_runs(async_client, session):
    """Listing runs returns time, totals, pass rate, avg and P95 response time."""
    project = Project(name="History Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    # Create some runs
    run1 = Run(
        project_id=project.id,
        status="completed",
        total=10,
        passed=7,
        failed=3,
        avg_response_time_ms=120.5,
        max_response_time_ms=250.0,
        p95_response_time_ms=200.0,
    )
    run2 = Run(
        project_id=project.id,
        status="completed",
        total=5,
        passed=4,
        failed=1,
        avg_response_time_ms=80.0,
        max_response_time_ms=150.0,
        p95_response_time_ms=130.0,
    )
    session.add_all([run1, run2])
    await session.commit()

    resp = await async_client.get(f"/projects/{project.id}/runs")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data) == 2
    assert data[0]["total"] == 10
    assert data[0]["pass_rate"] == 70.0
    assert data[0]["p95_response_time_ms"] == 200.0
    assert data[1]["total"] == 5
    assert data[1]["pass_rate"] == 80.0
    assert data[1]["p95_response_time_ms"] == 130.0


@pytest.mark.asyncio
async def test_list_project_runs_not_found(async_client):
    """Listing runs for a nonexistent project returns 404."""
    resp = await async_client.get("/projects/99999/runs")
    assert resp.status_code == 404
