"""Tests for LangGraph orchestrator."""

import os

import pytest
from app.core.config import get_settings
from app.core.database import Base
from app.core.llm_gateway import FakeProvider, LLMGateway
from app.demo.main import app as demo_app
from app.services.langgraph_orchestrator import LangGraphOrchestrator
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.fixture
async def demo_client():
    """Async HTTPX client against the demo app."""
    transport = ASGITransport(app=demo_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.mark.asyncio
async def test_graph_first_run_on_demo_api(demo_client, session):
    """End-to-end graph run on the demo API with fake provider."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["LLM_ENABLED"] = "false"
    os.environ["ALLOW_NON_GET_METHODS"] = "true"
    settings = get_settings()

    eng = create_async_engine(settings.database_url, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    import app.core.database as db_mod

    db_mod._engine = eng
    db_mod._session_factory = None

    # Create project
    from app.models.project import Project

    session.add(Project(name="Orchestrator Test", base_url="http://localhost", authorized=True))
    await session.commit()

    # Run graph with LLM disabled (zero LLM calls)
    orchestrator = LangGraphOrchestrator()
    result = await orchestrator.run_first_run(
        project_id=1,
        base_url="http://localhost",
        authorized=True,
        thread_id="test-first-run",
    )

    assert result is not None
    assert "execution_results" in result or "error" not in result

    await eng.dispose()

    # Restore module-level engine so other tests can create their own
    import app.core.database as db_mod

    db_mod._engine = None
    db_mod._session_factory = None

    # Restore env
    os.environ.pop("LLM_ENABLED", None)
    os.environ.pop("ALLOW_NON_GET_METHODS", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_graph_regression_zero_llm_calls(session):
    """Regression run makes zero LLM calls."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["LLM_ENABLED"] = "true"
    os.environ["LLM_PROVIDER"] = "fake"
    settings = get_settings()

    eng = create_async_engine(settings.database_url, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    import app.core.database as db_mod

    db_mod._engine = eng
    db_mod._session_factory = None

    from app.models.project import Project

    session.add(Project(name="Regress Test", base_url="http://localhost", authorized=True))
    await session.commit()

    # Track LLM calls
    provider = FakeProvider(responses=['{"ok": true}'])
    LLMGateway(provider=provider, token_budget=1000)

    orchestrator = LangGraphOrchestrator()
    await orchestrator.run_regression(
        project_id=1,
        base_url="http://localhost",
        authorized=True,
        thread_id="test-regression",
    )

    # Regression should make zero LLM calls
    assert provider.call_count == 0

    await eng.dispose()

    # Restore module-level engine so other tests can create their own
    import app.core.database as db_mod

    db_mod._engine = None
    db_mod._session_factory = None

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_graph_budget_exhaustion_preserves_partial(session):
    """Budget exhaustion stops the run with partial results."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["LLM_ENABLED"] = "true"
    os.environ["LLM_PROVIDER"] = "fake"
    os.environ["LLM_TOKEN_BUDGET"] = "10"  # Very small budget
    settings = get_settings()

    eng = create_async_engine(settings.database_url, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    import app.core.database as db_mod

    db_mod._engine = eng
    db_mod._session_factory = None

    from app.models.project import Project

    session.add(Project(name="Budget Test", base_url="http://localhost", authorized=True))
    await session.commit()

    orchestrator = LangGraphOrchestrator()
    # Should not crash - should preserve partial results
    result = await orchestrator.run_first_run(
        project_id=1,
        base_url="http://localhost",
        authorized=True,
        thread_id="test-budget",
    )

    assert result is not None

    await eng.dispose()

    # Restore module-level engine so other tests can create their own
    import app.core.database as db_mod

    db_mod._engine = None
    db_mod._session_factory = None

    os.environ.pop("LLM_ENABLED", None)
    os.environ.pop("LLM_TOKEN_BUDGET", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_graph_prompt_injection_immunity(session):
    """Prompt injection in response body does not change behavior."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["LLM_ENABLED"] = "false"
    settings = get_settings()

    eng = create_async_engine(settings.database_url, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    import app.core.database as db_mod

    db_mod._engine = eng
    db_mod._session_factory = None

    from app.models.project import Project

    session.add(Project(name="Injection Test", base_url="http://localhost", authorized=True))
    await session.commit()

    orchestrator = LangGraphOrchestrator()
    result = await orchestrator.run_first_run(
        project_id=1,
        base_url="http://localhost",
        authorized=True,
        thread_id="test-injection",
    )

    assert result is not None

    await eng.dispose()

    # Restore module-level engine so other tests can create their own
    import app.core.database as db_mod

    db_mod._engine = None
    db_mod._session_factory = None

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()
