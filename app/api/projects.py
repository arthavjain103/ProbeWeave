"""Project routes."""

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.params import (
    PaginationParams,
    apply_pagination,
    count_total,
    set_total_count,
    validate_sort,
)
from app.models.api_spec import ApiSpec
from app.models.finding import Finding
from app.models.project import Project
from app.models.run import Run
from app.models.suggestion import Suggestion

router = APIRouter(prefix="/projects", tags=["projects"])

PROJECT_SORT_FIELDS = {"created_at", "name"}


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    base_url: str = Field(..., min_length=1, max_length=500)
    authorized: bool = Field(default=False)


class ProjectOut(BaseModel):
    id: int
    name: str
    base_url: str
    authorized: bool
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


class ProjectDetail(ProjectOut):
    specs_count: int = 0
    runs_count: int = 0
    confirmed_findings_count: int = 0
    suggestions_count: int = 0


class RunHistoryItem(BaseModel):
    id: int
    status: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    avg_response_time_ms: float | None
    max_response_time_ms: float | None = None
    p95_response_time_ms: float | None
    created_at: str

    model_config = {"from_attributes": True}


def _project_out(project: Project) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        name=project.name,
        base_url=project.base_url,
        authorized=project.authorized,
        created_at=str(project.created_at) if project.created_at else None,
        updated_at=str(project.updated_at) if project.updated_at else None,
    )


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(
    payload: ProjectCreate,
    session: AsyncSession = Depends(get_session),
) -> ProjectOut:
    """Create a new project."""
    project = Project(
        name=payload.name,
        base_url=payload.base_url,
        authorized=payload.authorized,
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return _project_out(project)


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    response: Response,
    search: str | None = Query(default=None, max_length=200),
    authorized: bool | None = Query(default=None),
    sort: str | None = Query(default=None, max_length=50),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectOut]:
    """List projects with optional search/authorized filters and sorting."""
    sort_field = validate_sort(sort, PROJECT_SORT_FIELDS, "created_at")
    stmt = select(Project)
    if search:
        stmt = stmt.where(Project.name.ilike(f"%{search}%"))
    if authorized is not None:
        stmt = stmt.where(Project.authorized == authorized)
    total = await count_total(session, stmt)
    set_total_count(response, total)
    if sort_field == "name":
        stmt = stmt.order_by(Project.name.asc(), Project.id.asc())
    else:
        stmt = stmt.order_by(Project.created_at.desc(), Project.id.desc())
    stmt = apply_pagination(stmt, pagination)
    result = await session.execute(stmt)
    return [_project_out(p) for p in result.scalars().all()]


@router.get("/{project_id}", response_model=ProjectDetail)
async def get_project(
    project_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> ProjectDetail:
    """Get one project with summary counts."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    async def _count(model, *where):
        stmt = select(func.count()).select_from(model)
        for condition in where:
            stmt = stmt.where(condition)
        return int((await session.execute(stmt)).scalar_one())

    return ProjectDetail(
        id=project.id,
        name=project.name,
        base_url=project.base_url,
        authorized=project.authorized,
        created_at=str(project.created_at) if project.created_at else None,
        updated_at=str(project.updated_at) if project.updated_at else None,
        specs_count=await _count(ApiSpec, ApiSpec.project_id == project_id),
        runs_count=await _count(Run, Run.project_id == project_id),
        confirmed_findings_count=await _count(
            Finding, Finding.project_id == project_id, Finding.status == "confirmed"
        ),
        suggestions_count=await _count(Suggestion, Suggestion.project_id == project_id),
    )


@router.get("/{project_id}/runs", response_model=list[RunHistoryItem])
async def list_project_runs(
    response: Response,
    project_id: int = Path(..., gt=0),
    status: str | None = Query(default=None, max_length=50),
    sort: str | None = Query(default=None, max_length=50),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> list[RunHistoryItem]:
    """List runs of a project with time, totals, pass rate,
    average and P95 response time."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    sort_field = validate_sort(sort, {"created_at", "avg_response_time_ms"}, "created_at")
    stmt = select(Run).where(Run.project_id == project_id)
    if status:
        stmt = stmt.where(Run.status == status)
    total = await count_total(session, stmt)
    set_total_count(response, total)
    if sort_field == "avg_response_time_ms":
        stmt = stmt.order_by(Run.avg_response_time_ms.desc(), Run.id.asc())
    else:
        # created_at desc preserves Phase 2 history ordering; id asc is the
        # legacy tie-break for runs sharing a timestamp.
        stmt = stmt.order_by(Run.created_at.desc(), Run.id.asc())
    stmt = apply_pagination(stmt, pagination)
    result = await session.execute(stmt)
    runs = list(result.scalars().all())

    items: list[RunHistoryItem] = []
    for run in runs:
        pass_rate = (run.passed / run.total * 100) if run.total else 0.0
        items.append(
            RunHistoryItem(
                id=run.id,
                status=run.status,
                total=run.total,
                passed=run.passed,
                failed=run.failed,
                pass_rate=round(pass_rate, 1),
                avg_response_time_ms=run.avg_response_time_ms,
                max_response_time_ms=run.max_response_time_ms,
                p95_response_time_ms=run.p95_response_time_ms,
                created_at=str(run.created_at),
            )
        )
    return items
