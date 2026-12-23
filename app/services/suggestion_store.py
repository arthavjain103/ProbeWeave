"""Suggestion store CRUD operations.

Manages the lifecycle of fix suggestions:
    proposed -> approved -> exported as .patch
    proposed -> rejected

LLM never decides finding confirmation or severity — it only generates
explanations and unified diff fixes. Approval is always a human action.

# SECURITY-REVIEW: handles fix suggestions and patch file paths.
"""

import logging

from sqlalchemy import select

from app.core.database import get_session_factory
from app.models.finding import Finding
from app.models.suggestion import Suggestion

logger = logging.getLogger("api_sentinel.suggestion_store")


class SuggestionStore:
    """CRUD operations for fix suggestions."""

    async def create(
        self,
        project_id: int,
        finding_id: int | None,
        suggestion_type: str,
        explanation: str,
        fix_diff: str | None,
    ) -> Suggestion:
        """Create a new fix suggestion in proposed status."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            suggestion = Suggestion(
                project_id=project_id,
                finding_id=finding_id,
                suggestion_type=suggestion_type,
                explanation=explanation,
                fix_diff=fix_diff,
                status="proposed",
            )
            session.add(suggestion)
            await session.commit()
            await session.refresh(suggestion)
            logger.info(
                "Created suggestion %s for project %s (status: proposed)",
                suggestion.id,
                project_id,
            )
            return suggestion

    async def get(self, suggestion_id: int) -> Suggestion | None:
        """Get a suggestion by ID."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(select(Suggestion).where(Suggestion.id == suggestion_id))
            return result.scalar_one_or_none()

    async def list_for_project(self, project_id: int) -> list[Suggestion]:
        """List all suggestions for a project."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(
                select(Suggestion).where(Suggestion.project_id == project_id)
            )
            return list(result.scalars().all())

    async def list_for_finding(self, finding_id: int) -> list[Suggestion]:
        """List all suggestions for a finding."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(
                select(Suggestion).where(Suggestion.finding_id == finding_id)
            )
            return list(result.scalars().all())

    async def approve(self, suggestion_id: int) -> Suggestion | None:
        """Approve a suggestion (status: proposed -> approved)."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(select(Suggestion).where(Suggestion.id == suggestion_id))
            suggestion = result.scalar_one_or_none()
            if suggestion is None:
                return None
            if suggestion.status != "proposed":
                raise ValueError(
                    f"Suggestion {suggestion_id} is not in 'proposed' state "
                    f"(current: {suggestion.status})"
                )
            suggestion.status = "approved"
            await session.commit()
            await session.refresh(suggestion)
            logger.info("Approved suggestion %s", suggestion.id)
            return suggestion

    async def reject(self, suggestion_id: int) -> Suggestion | None:
        """Reject a suggestion (status: proposed -> rejected)."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(select(Suggestion).where(Suggestion.id == suggestion_id))
            suggestion = result.scalar_one_or_none()
            if suggestion is None:
                return None
            if suggestion.status != "proposed":
                raise ValueError(
                    f"Suggestion {suggestion_id} is not in 'proposed' state "
                    f"(current: {suggestion.status})"
                )
            suggestion.status = "rejected"
            await session.commit()
            await session.refresh(suggestion)
            logger.info("Rejected suggestion %s", suggestion.id)
            return suggestion

    async def set_patch_path(self, suggestion_id: int, patch_path: str) -> Suggestion | None:
        """Set the patch_path on an approved suggestion."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(select(Suggestion).where(Suggestion.id == suggestion_id))
            suggestion = result.scalar_one_or_none()
            if suggestion is None:
                return None
            if suggestion.status != "approved":
                raise ValueError(
                    f"Suggestion {suggestion_id} is not 'approved' (current: {suggestion.status})"
                )
            suggestion.patch_path = patch_path
            await session.commit()
            await session.refresh(suggestion)
            return suggestion

    async def update_finding_suggestion_status(self, finding_id: int, status: str) -> None:
        """Update the suggestion_status on a finding."""
        session_factory = get_session_factory()
        async with session_factory() as session:
            result = await session.execute(select(Finding).where(Finding.id == finding_id))
            finding = result.scalar_one_or_none()
            if finding is not None:
                finding.suggestion_status = status
                await session.commit()
