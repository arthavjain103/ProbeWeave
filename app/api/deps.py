"""API dependencies."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db


async def get_session(session: AsyncSession = Depends(get_db)) -> AsyncSession:
    """Dependency alias for the DB session."""
    return session
