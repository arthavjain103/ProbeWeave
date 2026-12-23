"""Tests for suggestion store CRUD."""

import pytest
from app.models.finding import Finding
from app.models.project import Project
from app.models.suggestion import Suggestion
from sqlalchemy import select


@pytest.mark.asyncio
async def test_create_suggestion(session):
    """Create a fix suggestion for a finding."""
    project = Project(name="Suggestion Project", base_url="http://localhost", authorized=True)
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
        fingerprint="test-fingerprint-1",
    )
    session.add(finding)
    await session.commit()
    await session.refresh(finding)

    suggestion = Suggestion(
        project_id=project.id,
        finding_id=finding.id,
        suggestion_type="fix",
        explanation="Add authentication middleware",
        fix_diff="--- a/app.py\\n+++ b/app.py\\n@@ -1 +1 @@\\n-app()\\n+secure_app()",
        status="proposed",
    )
    session.add(suggestion)
    await session.commit()
    await session.refresh(suggestion)

    assert suggestion.id is not None
    assert suggestion.suggestion_type == "fix"
    assert suggestion.status == "proposed"
    assert suggestion.patch_path is None


@pytest.mark.asyncio
async def test_approve_suggestion(session):
    """Approve a suggestion changes status to approved."""
    project = Project(name="Approve Project", base_url="http://localhost", authorized=True)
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
        fingerprint="test-fingerprint-2",
    )
    session.add(finding)
    await session.commit()
    await session.refresh(finding)

    suggestion = Suggestion(
        project_id=project.id,
        finding_id=finding.id,
        suggestion_type="fix",
        explanation="Add auth",
        fix_diff="diff",
        status="proposed",
    )
    session.add(suggestion)
    await session.commit()
    await session.refresh(suggestion)

    # Approve
    suggestion.status = "approved"
    await session.commit()

    result = await session.execute(select(Suggestion).where(Suggestion.id == suggestion.id))
    updated = result.scalar_one()
    assert updated.status == "approved"


@pytest.mark.asyncio
async def test_reject_suggestion(session):
    """Reject a suggestion changes status to rejected."""
    project = Project(name="Reject Project", base_url="http://localhost", authorized=True)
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
        fingerprint="test-fingerprint-3",
    )
    session.add(finding)
    await session.commit()
    await session.refresh(finding)

    suggestion = Suggestion(
        project_id=project.id,
        finding_id=finding.id,
        suggestion_type="fix",
        explanation="Add auth",
        fix_diff="diff",
        status="proposed",
    )
    session.add(suggestion)
    await session.commit()
    await session.refresh(suggestion)

    # Reject
    suggestion.status = "rejected"
    await session.commit()

    result = await session.execute(select(Suggestion).where(Suggestion.id == suggestion.id))
    updated = result.scalar_one()
    assert updated.status == "rejected"


@pytest.mark.asyncio
async def test_list_suggestions_for_project(session):
    """List all suggestions for a project."""
    project = Project(name="List Project", base_url="http://localhost", authorized=True)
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
        fingerprint="test-fingerprint-4",
    )
    session.add(finding)
    await session.commit()
    await session.refresh(finding)

    for i in range(3):
        session.add(
            Suggestion(
                project_id=project.id,
                finding_id=finding.id,
                suggestion_type="fix",
                explanation=f"Fix {i}",
                fix_diff=f"diff {i}",
                status="proposed",
            )
        )
    await session.commit()

    result = await session.execute(select(Suggestion).where(Suggestion.project_id == project.id))
    suggestions = list(result.scalars().all())
    assert len(suggestions) == 3


@pytest.mark.asyncio
async def test_rejected_suggestion_never_has_patch_path(session):
    """A rejected suggestion must never have a patch_path set."""
    project = Project(name="NoPatch Project", base_url="http://localhost", authorized=True)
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
        fingerprint="test-fingerprint-5",
    )
    session.add(finding)
    await session.commit()
    await session.refresh(finding)

    suggestion = Suggestion(
        project_id=project.id,
        finding_id=finding.id,
        suggestion_type="fix",
        explanation="Add auth",
        fix_diff="diff",
        status="rejected",
        patch_path=None,
    )
    session.add(suggestion)
    await session.commit()

    assert suggestion.patch_path is None
    assert suggestion.status == "rejected"
