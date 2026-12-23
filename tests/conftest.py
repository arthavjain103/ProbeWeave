"""Pytest configuration and fixtures.

Uses an in-memory SQLite database (aiosqlite) so tests run without a
running PostgreSQL. Set DATABASE_URL to a real Postgres to test against
PostgreSQL instead.
"""

import asyncio
import os
from typing import AsyncGenerator

import pytest
from app.core.database import Base
from app.main import create_app

# Import all models so Base.metadata is populated for create_all().
from app.models import (  # noqa: F401
    api_spec,
    endpoint,
    finding,
    project,
    run,
    run_result,
    test_case,
    test_identity,
    user,
)
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# Force an in-memory SQLite database for tests unless DATABASE_URL is set.
# Use a file-based database so all engine connections share the same data.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_api_sentinel.db")


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def engine():
    """Create the test engine and schema once per session.

    Sets the module-level engine so that the app's get_db() dependency
    shares the same in-memory database as the session fixture.
    """
    import app.core.database as db_mod

    db_mod._engine = None
    db_mod._session_factory = None

    eng = create_async_engine(os.environ["DATABASE_URL"], echo=False)
    db_mod._engine = eng
    db_mod._session_factory = None  # force rebuild from eng

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()
    db_mod._engine = None
    db_mod._session_factory = None
    # Clean up test database file
    try:
        os.remove("test_api_sentinel.db")
    except OSError:
        pass


@pytest.fixture
async def session(engine) -> AsyncGenerator[AsyncSession, None]:
    """Provide a database session with transaction rollback after each test."""
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
        await session.rollback()
        # Clean up all data after each test to prevent cross-test contamination
        from app.models import (
            api_spec,
            endpoint,
            finding,
            project,
            run,
            run_result,
            suggestion,
            test_case,
            test_identity,
            user,
        )
        from sqlalchemy import delete

        for model in [
            suggestion.Suggestion,
            finding.Finding,
            run_result.RunResult,
            test_case.TestCase,
            run.Run,
            endpoint.Endpoint,
            api_spec.ApiSpec,
            project.Project,
            test_identity.TestIdentity,
            user.User,
        ]:
            await session.execute(delete(model))
        await session.commit()


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Async HTTPX client against the FastAPI app.

    The app's get_db() dependency uses the same module-level engine set
    by the engine fixture, so HTTP requests hit the same in-memory DB.
    """
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client
