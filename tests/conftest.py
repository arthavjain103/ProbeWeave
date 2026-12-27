"""Pytest configuration and fixtures.

Uses an in-memory SQLite database (aiosqlite) so tests run without a
running PostgreSQL. Set DATABASE_URL to a real Postgres to test against
PostgreSQL instead.
"""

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
    rbac_test_plan,
    run,
    run_result,
    suggestion,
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

# Isolate tests from any developer .env file (e.g. one created for
# Docker): settings must come from process env only, otherwise tests
# that unset a variable (auth fail-closed, encryption no-key) would
# silently fall back to .env values.
from app.core.config import Settings as _Settings

_Settings.model_config["env_file"] = ""

# Phase 6: deterministic test admin credentials so the default
# async_client fixture can authenticate (login + CSRF) like the real
# dashboard does. Tests may override via env before importing fixtures.
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret-for-tests-only")
os.environ.setdefault("ENCRYPTION_KEY", "")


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
        # SQLite test file may predate the current models (it is tracked
        # in git); recreate schema so new columns/tables always exist.
        # Never drop tables on a real Postgres URL.
        if "sqlite" in os.environ["DATABASE_URL"]:
            await conn.run_sync(Base.metadata.drop_all)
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
            rbac_test_plan,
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
            rbac_test_plan.RbacTestPlan,
            finding.Finding,
            run_result.RunResult,
            test_case.TestCase,
            run.Run,
            endpoint.Endpoint,
            api_spec.ApiSpec,
            test_identity.TestIdentity,
            project.Project,
            user.User,
        ]:
            await session.execute(delete(model))
        await session.commit()


@pytest.fixture
def endpoint_factory(session):
    """Create a persisted endpoint for tests that add test cases directly."""
    from app.models.api_spec import ApiSpec
    from app.models.endpoint import Endpoint

    async def create(project_id: int, path: str = "/test") -> Endpoint:
        spec_row = ApiSpec(project_id=project_id, filename="test.yaml", content="{}")
        session.add(spec_row)
        await session.flush()

        endpoint_row = Endpoint(
            project_id=project_id,
            spec_id=spec_row.id,
            method="GET",
            path=path,
        )
        session.add(endpoint_row)
        await session.flush()
        return endpoint_row

    return create


TEST_ADMIN_PASSWORD = "test-admin-password"


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Authenticated HTTPX client against the FastAPI app.

    Logs in with the test admin password so the session cookie and
    CSRF header are set, mirroring the real dashboard. The app's
    get_db() dependency uses the same module-level engine set by the
    engine fixture, so HTTP requests hit the same in-memory DB.
    """
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.post("/auth/login", json={"password": TEST_ADMIN_PASSWORD})
        assert resp.status_code == 200, resp.text
        client.headers["X-CSRF-Token"] = resp.json()["csrf_token"]
        yield client


@pytest.fixture
async def unauthenticated_client() -> AsyncGenerator[AsyncClient, None]:
    """HTTPX client with no session cookie (for auth tests)."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client
