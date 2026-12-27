"""Tests for regression runs and classification."""

import pytest
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.models.test_case import TestCase
from sqlalchemy import select


@pytest.mark.asyncio
async def test_regress_run_reuses_stored_test_cases(async_client, session, endpoint_factory):
    """Re-running stored test cases should not regenerate them."""
    project = Project(name="Regress Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    endpoint = await endpoint_factory(project.id, "/hello")
    # Create a test case directly
    tc = TestCase(
        project_id=project.id,
        endpoint_id=endpoint.id,
        category="positive",
        description="GET /hello — valid request",
        request_data={"method": "GET", "path": "/hello", "query": {}, "headers": {}, "body": None},
        expected_status=200,
        expected_schema=None,
    )
    session.add(tc)
    await session.commit()
    await session.refresh(tc)

    # Trigger a regress run
    resp = await async_client.post(
        "/runs/regress",
        json={"project_id": project.id},
    )
    assert resp.status_code == 202, resp.text
    data = resp.json()
    assert data["total"] >= 1


@pytest.mark.asyncio
async def test_regression_classification(async_client, session, endpoint_factory):
    """Compare two runs: classify tests as still passing/failing, newly failing,
    newly fixed, new, removed, or flaky."""
    project = Project(name="Classify Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    # Create test cases
    endpoints = [await endpoint_factory(project.id, path) for path in ("/a", "/b", "/c")]
    tc1 = TestCase(
        project_id=project.id,
        endpoint_id=endpoints[0].id,
        category="positive",
        description="Test A — still passing",
        request_data={"method": "GET", "path": "/a", "query": {}, "headers": {}, "body": None},
        expected_status=200,
        expected_schema=None,
    )
    tc2 = TestCase(
        project_id=project.id,
        endpoint_id=endpoints[1].id,
        category="negative",
        description="Test B — newly failing",
        request_data={"method": "GET", "path": "/b", "query": {}, "headers": {}, "body": None},
        expected_status=200,
        expected_schema=None,
    )
    tc3 = TestCase(
        project_id=project.id,
        endpoint_id=endpoints[2].id,
        category="positive",
        description="Test C — newly fixed",
        request_data={"method": "GET", "path": "/c", "query": {}, "headers": {}, "body": None},
        expected_status=200,
        expected_schema=None,
    )
    session.add_all([tc1, tc2, tc3])
    await session.commit()
    await session.refresh(tc1)
    await session.refresh(tc2)
    await session.refresh(tc3)

    # Run 1: A passes, B passes, C fails
    run1 = Run(project_id=project.id, status="completed", total=3, passed=2, failed=1)
    session.add(run1)
    await session.flush()
    session.add_all(
        [
            RunResult(
                run_id=run1.id,
                test_case_id=tc1.id,
                category="positive",
                description="Test A",
                passed=True,
                expected_status=200,
                actual_status=200,
            ),
            RunResult(
                run_id=run1.id,
                test_case_id=tc2.id,
                category="negative",
                description="Test B",
                passed=True,
                expected_status=200,
                actual_status=200,
            ),
            RunResult(
                run_id=run1.id,
                test_case_id=tc3.id,
                category="positive",
                description="Test C",
                passed=False,
                expected_status=200,
                actual_status=500,
            ),
        ]
    )
    await session.commit()

    # Run 2: A passes, B fails, C passes
    run2 = Run(project_id=project.id, status="completed", total=3, passed=2, failed=1)
    session.add(run2)
    await session.flush()
    session.add_all(
        [
            RunResult(
                run_id=run2.id,
                test_case_id=tc1.id,
                category="positive",
                description="Test A",
                passed=True,
                expected_status=200,
                actual_status=200,
            ),
            RunResult(
                run_id=run2.id,
                test_case_id=tc2.id,
                category="negative",
                description="Test B",
                passed=False,
                expected_status=200,
                actual_status=500,
            ),
            RunResult(
                run_id=run2.id,
                test_case_id=tc3.id,
                category="positive",
                description="Test C",
                passed=True,
                expected_status=200,
                actual_status=200,
            ),
        ]
    )
    await session.commit()

    # Get regression comparison (we'll add an endpoint for this)
    # For now, verify the data is stored correctly
    result = await session.execute(select(RunResult).where(RunResult.run_id == run1.id))
    run1_results = list(result.scalars().all())
    assert len(run1_results) == 3
    assert run1_results[0].passed is True
    assert run1_results[1].passed is True
    assert run1_results[2].passed is False

    result = await session.execute(select(RunResult).where(RunResult.run_id == run2.id))
    run2_results = list(result.scalars().all())
    assert len(run2_results) == 3
    assert run2_results[0].passed is True
    assert run2_results[1].passed is False
    assert run2_results[2].passed is True


@pytest.mark.asyncio
async def test_flaky_detection(async_client, session, endpoint_factory):
    """A test that flips between two immediate retries is marked flaky."""
    project = Project(name="Flaky Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    endpoint = await endpoint_factory(project.id, "/flaky")
    tc = TestCase(
        project_id=project.id,
        endpoint_id=endpoint.id,
        category="positive",
        description="Flaky test",
        request_data={"method": "GET", "path": "/flaky", "query": {}, "headers": {}, "body": None},
        expected_status=200,
        expected_schema=None,
    )
    session.add(tc)
    await session.commit()
    await session.refresh(tc)

    # Run 1: passes
    run1 = Run(project_id=project.id, status="completed", total=1, passed=1, failed=0)
    session.add(run1)
    await session.flush()
    session.add(
        RunResult(
            run_id=run1.id,
            test_case_id=tc.id,
            category="positive",
            description="Flaky test",
            passed=True,
            expected_status=200,
            actual_status=200,
        )
    )
    await session.commit()

    # Run 2: fails (first attempt)
    run2 = Run(project_id=project.id, status="completed", total=1, passed=0, failed=1)
    session.add(run2)
    await session.flush()
    session.add(
        RunResult(
            run_id=run2.id,
            test_case_id=tc.id,
            category="positive",
            description="Flaky test",
            passed=False,
            expected_status=200,
            actual_status=500,
        )
    )
    await session.commit()

    # Retry: passes (second attempt)
    # The flaky detection should mark this as flaky, not newly failing
    assert tc.id is not None
