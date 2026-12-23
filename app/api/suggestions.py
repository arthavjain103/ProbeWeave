"""Fix suggestion API routes.

Endpoints for creating, listing, approving, rejecting, and exporting
fix suggestions. Nothing is applied, committed, or pushed automatically.

# SECURITY-REVIEW: handles fix suggestions and patch file paths.
"""

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.models.project import Project
from app.models.suggestion import Suggestion
from app.services.patch_exporter import PatchExporter
from app.services.suggestion_store import SuggestionStore

router = APIRouter(prefix="/projects", tags=["suggestions"])


class SuggestionCreate(BaseModel):
    finding_id: int | None = None
    suggestion_type: str = "fix"
    explanation: str
    fix_diff: str | None = None


class SuggestionOut(BaseModel):
    id: int
    project_id: int
    finding_id: int | None
    suggestion_type: str
    explanation: str
    fix_diff: str | None
    status: str
    patch_path: str | None
    code_context_hash: str | None
    created_at: str

    model_config = {"from_attributes": True}


@router.post(
    "/{project_id}/suggestions",
    response_model=SuggestionOut,
    status_code=201,
)
async def create_suggestion(
    project_id: int,
    payload: SuggestionCreate,
    session: AsyncSession = Depends(get_session),
) -> Suggestion:
    """Create a fix suggestion for a project."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    store = SuggestionStore()
    suggestion = await store.create(
        project_id=project_id,
        finding_id=payload.finding_id,
        suggestion_type=payload.suggestion_type,
        explanation=payload.explanation,
        fix_diff=payload.fix_diff,
    )
    return suggestion


@router.get(
    "/{project_id}/suggestions",
    response_model=list[SuggestionOut],
)
async def list_suggestions(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[Suggestion]:
    """List all suggestions for a project."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    store = SuggestionStore()
    return await store.list_for_project(project_id)


@router.post(
    "/suggestions/{suggestion_id}/approve",
    response_model=SuggestionOut,
)
async def approve_suggestion(
    suggestion_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> Suggestion:
    """Approve a fix suggestion (proposed -> approved)."""
    store = SuggestionStore()
    suggestion = await store.approve(suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return suggestion


@router.post(
    "/suggestions/{suggestion_id}/reject",
    response_model=SuggestionOut,
)
async def reject_suggestion(
    suggestion_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> Suggestion:
    """Reject a fix suggestion (proposed -> rejected)."""
    store = SuggestionStore()
    suggestion = await store.reject(suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return suggestion


@router.get(
    "/suggestions/{suggestion_id}/patch",
)
async def export_patch(
    suggestion_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Export an approved suggestion as a .patch file.

    Only approved suggestions can be exported. Rejected suggestions are
    never exported. The patch is written to disk but never applied to
    source code.
    """
    store = SuggestionStore()
    suggestion = await store.get(suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")

    if suggestion.status != "approved":
        raise HTTPException(
            status_code=400,
            detail=f"Suggestion {suggestion_id} is not approved (current: {suggestion.status})",
        )

    if suggestion.patch_path:
        return {
            "status": "already_exported",
            "patch_path": suggestion.patch_path,
        }

    exporter = PatchExporter(output_dir="./sentinel-output")
    result = await exporter.export(
        suggestion_id=suggestion.id,
        fix_diff=suggestion.fix_diff or "",
        status=suggestion.status,
    )

    await store.set_patch_path(suggestion_id, result["patch_path"])

    if suggestion.finding_id:
        await store.update_finding_suggestion_status(suggestion.finding_id, "approved")

    return {
        "status": result["status"],
        "patch_path": result["patch_path"],
    }


@router.get(
    "/suggestions/{suggestion_id}",
    response_model=SuggestionOut,
)
async def get_suggestion(
    suggestion_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> Suggestion:
    """Get a single suggestion by ID."""
    store = SuggestionStore()
    suggestion = await store.get(suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return suggestion
