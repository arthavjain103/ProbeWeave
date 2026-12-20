"""Project routes."""

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.models.project import Project
from app.models.run import Run

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    base_url: str = Field(..., min_length=1, max_length=500)
    authorized: bool = Field(default=False)


class ProjectOut(BaseModel):
    id: int
    name: str
    base_url: str
    authorized: bool

    model_config = {"from_attributes": True}


class RunHistoryItem(BaseModel):
    id: int
    status: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    avg_response_time_ms: float | None
    p95_response_time_ms: float | None
    created_at: str

    model_config = {"from_attributes": True}


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(
    payload: ProjectCreate,
    session: AsyncSession = Depends(get_session),
) -> Project:
    """Create a new project."""
    project = Project(name=payload.name, base_url=payload.base_url)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    session: AsyncSession = Depends(get_session),
) -> list[Project]:
    """List all projects."""
    result = await session.execute(select(Project))
    return list(result.scalars().all())


@router.get("/{project_id}/runs", response_model=list[RunHistoryItem])
async def list_project_runs(
    project_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> list[RunHistoryItem]:
    """List runs of a project with time, totals, pass rate,
    average and P95 response time."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await session.execute(
        select(Run).where(Run.project_id == project_id).order_by(Run.created_at.desc())
    )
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
                p95_response_time_ms=run.p95_response_time_ms,
                created_at=str(run.created_at),
            )
        )
    return items
