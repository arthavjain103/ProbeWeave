"""Fix suggestion API routes.

Endpoints for creating, listing, approving, rejecting, and exporting
fix suggestions. Nothing is applied, committed, or pushed automatically.

# SECURITY-REVIEW: handles fix suggestions and patch file paths.
"""

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.params import (
    PaginationParams,
    apply_pagination,
    count_total,
    set_total_count,
    validate_sort,
)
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


def _to_out(suggestion: Suggestion) -> SuggestionOut:
    return SuggestionOut(
        id=suggestion.id,
        project_id=suggestion.project_id,
        finding_id=suggestion.finding_id,
        suggestion_type=suggestion.suggestion_type,
        explanation=suggestion.explanation,
        fix_diff=suggestion.fix_diff,
        status=suggestion.status,
        patch_path=suggestion.patch_path,
        code_context_hash=suggestion.code_context_hash,
        created_at=str(suggestion.created_at) if suggestion.created_at else "",
    )


@router.post(
    "/{project_id}/suggestions",
    response_model=SuggestionOut,
    status_code=201,
)
async def create_suggestion(
    project_id: int,
    payload: SuggestionCreate,
    session: AsyncSession = Depends(get_session),
) -> SuggestionOut:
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
    return _to_out(suggestion)


@router.get(
    "/{project_id}/suggestions",
    response_model=list[SuggestionOut],
)
async def list_suggestions(
    response: Response,
    project_id: int,
    status: str | None = Query(default=None, max_length=50),
    sort: str | None = Query(default=None, max_length=50),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> list[SuggestionOut]:
    """List suggestions for a project (optionally filtered/paginated)."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    sort_field = validate_sort(sort, {"created_at", "status"}, "created_at")
    # Query directly (same pattern as other list endpoints) so filtering,
    # sorting and pagination can be applied without duplicating store logic.
    from sqlalchemy import select

    stmt = select(Suggestion).where(Suggestion.project_id == project_id)
    if status:
        stmt = stmt.where(Suggestion.status == status)
    total = await count_total(session, stmt)
    set_total_count(response, total)
    if sort_field == "status":
        stmt = stmt.order_by(Suggestion.status.asc(), Suggestion.created_at.desc())
    else:
        stmt = stmt.order_by(Suggestion.created_at.desc(), Suggestion.id.desc())
    stmt = apply_pagination(stmt, pagination)
    result = await session.execute(stmt)
    items: list[SuggestionOut] = []
    for s in result.scalars().all():
        items.append(
            SuggestionOut(
                id=s.id,
                project_id=s.project_id,
                finding_id=s.finding_id,
                suggestion_type=s.suggestion_type,
                explanation=s.explanation,
                fix_diff=s.fix_diff,
                status=s.status,
                patch_path=s.patch_path,
                code_context_hash=s.code_context_hash,
                created_at=str(s.created_at) if s.created_at else "",
            )
        )
    return items


@router.post(
    "/suggestions/{suggestion_id}/approve",
    response_model=SuggestionOut,
)
async def approve_suggestion(
    suggestion_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> SuggestionOut:
    """Approve a fix suggestion (proposed -> approved)."""
    store = SuggestionStore()
    try:
        suggestion = await store.approve(suggestion_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return _to_out(suggestion)


@router.post(
    "/suggestions/{suggestion_id}/reject",
    response_model=SuggestionOut,
)
async def reject_suggestion(
    suggestion_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> SuggestionOut:
    """Reject a fix suggestion (proposed -> rejected)."""
    store = SuggestionStore()
    try:
        suggestion = await store.reject(suggestion_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return _to_out(suggestion)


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
    try:
        result = await exporter.export(
            suggestion_id=suggestion.id,
            fix_diff=suggestion.fix_diff or "",
            status=suggestion.status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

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
) -> SuggestionOut:
    """Get a single suggestion by ID."""
    store = SuggestionStore()
    suggestion = await store.get(suggestion_id)
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return _to_out(suggestion)
