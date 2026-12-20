"""Test identity routes.

CRUD for named test identities (e.g. "user_a", "user_b", "admin") with
encrypted credentials. Credentials are never returned in responses.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.encryption import encrypt_value
from app.models.project import Project
from app.models.test_identity import TestIdentity

router = APIRouter(prefix="/projects", tags=["identities"])


class IdentityCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    # bearer | api_key_header | api_key_query
    auth_type: str = Field(..., min_length=1, max_length=50)
    credential: str = Field(..., min_length=1)


class IdentityOut(BaseModel):
    id: int
    name: str
    auth_type: str

    model_config = {"from_attributes": True}


@router.post(
    "/{project_id}/identities",
    response_model=IdentityOut,
    status_code=201,
)
async def create_identity(
    project_id: int,
    payload: IdentityCreate,
    session: AsyncSession = Depends(get_session),
) -> TestIdentity:
    """Create a test identity. Credential is encrypted at rest."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    existing = await session.execute(
        select(TestIdentity).where(
            TestIdentity.project_id == project_id,
            TestIdentity.name == payload.name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail=f"Identity '{payload.name}' already exists for this project",
        )

    identity = TestIdentity(
        project_id=project_id,
        name=payload.name,
        auth_type=payload.auth_type,
        credential_encrypted=encrypt_value(payload.credential),
    )
    session.add(identity)
    await session.commit()
    await session.refresh(identity)
    return identity


@router.get("/{project_id}/identities", response_model=list[IdentityOut])
async def list_identities(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[TestIdentity]:
    """List test identities for a project (credentials not included)."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    result = await session.execute(
        select(TestIdentity).where(TestIdentity.project_id == project_id)
    )
    return list(result.scalars().all())


@router.delete("/{project_id}/identities/{identity_id}", status_code=204)
async def delete_identity(
    project_id: int,
    identity_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a test identity."""
    result = await session.execute(
        select(TestIdentity).where(
            TestIdentity.id == identity_id,
            TestIdentity.project_id == project_id,
        )
    )
    identity = result.scalar_one_or_none()
    if not identity:
        raise HTTPException(status_code=404, detail="Identity not found")
    await session.delete(identity)
    await session.commit()
