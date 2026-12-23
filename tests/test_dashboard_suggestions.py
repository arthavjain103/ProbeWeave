"""Phase 6 tests: fix suggestion listing, approval/rejection workflow."""

import pytest
from app.models.finding import Finding
from app.models.project import Project
from app.models.suggestion import Suggestion
from sqlalchemy import select

VALID_DIFF = "--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,1 @@\n-old\n+new"


async def _setup(session):
    project = Project(name="Suggestions Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    finding = Finding(
        project_id=project.id,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        status="confirmed",
        fingerprint="fp-suggestions",
    )
    session.add(finding)
    await session.commit()
    await session.refresh(finding)
    return project, finding


@pytest.mark.asyncio
async def test_list_suggestions_with_status_filter(async_client, session):
    project, finding = await _setup(session)
    for status in ["proposed", "approved", "rejected"]:
        session.add(
            Suggestion(
                project_id=project.id,
                finding_id=finding.id,
                suggestion_type="fix",
                explanation=f"Fix ({status})",
                fix_diff=VALID_DIFF,
                status=status,
            )
        )
    await session.commit()

    resp = await async_client.get(f"/projects/{project.id}/suggestions")
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 3

    resp = await async_client.get(f"/projects/{project.id}/suggestions?status=proposed")
    assert len(resp.json()) == 1
    assert resp.json()[0]["status"] == "proposed"

    resp = await async_client.get(f"/projects/{project.id}/suggestions?limit=1")
    assert len(resp.json()) == 1
    assert resp.headers["x-total-count"] == "3"

    resp = await async_client.get(f"/projects/{project.id}/suggestions?sort=bogus")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_approve_and_reject_workflow(async_client, session):
    project, finding = await _setup(session)

    def make_suggestion():
        return Suggestion(
            project_id=project.id,
            finding_id=finding.id,
            suggestion_type="fix",
            explanation="Add authentication middleware",
            fix_diff=VALID_DIFF,
            status="proposed",
        )

    s1 = make_suggestion()
    s2 = make_suggestion()
    session.add_all([s1, s2])
    await session.commit()
    await session.refresh(s1)
    await session.refresh(s2)

    # Approve -> approved
    resp = await async_client.post(f"/projects/suggestions/{s1.id}/approve")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"

    # Approving again -> 409 (invalid transition), not 500
    resp = await async_client.post(f"/projects/suggestions/{s1.id}/approve")
    assert resp.status_code == 409, resp.text

    # Reject -> rejected, and never gets a patch path
    resp = await async_client.post(f"/projects/suggestions/{s2.id}/reject")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"
    assert resp.json()["patch_path"] is None

    # Rejecting again -> 409
    resp = await async_client.post(f"/projects/suggestions/{s2.id}/reject")
    assert resp.status_code == 409

    # Exporting a rejected suggestion is refused (no auto-apply)
    resp = await async_client.get(f"/projects/suggestions/{s2.id}/patch")
    assert resp.status_code == 400

    # Verify persisted states (populate_existing bypasses the fixture
    # session's identity-map cache; HTTP committed via another session).
    result = await session.execute(
        select(Suggestion).where(Suggestion.id == s1.id).execution_options(populate_existing=True)
    )
    assert result.scalar_one().status == "approved"
    result = await session.execute(
        select(Suggestion).where(Suggestion.id == s2.id).execution_options(populate_existing=True)
    )
    row = result.scalar_one()
    assert row.status == "rejected"
    assert row.patch_path is None


@pytest.mark.asyncio
async def test_suggestion_not_found(async_client):
    resp = await async_client.post("/projects/suggestions/99999/approve")
    assert resp.status_code == 404
    resp = await async_client.get("/projects/99999/suggestions")
    assert resp.status_code == 404
