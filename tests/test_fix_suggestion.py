"""Tests for fix suggestion generation via LLM gateway."""

import json

import pytest
from app.core.config import get_settings
from app.core.llm_gateway import FakeProvider, LLMGateway
from app.services.fix_suggestion import FixSuggestionService

FIX_DIFF = (
    "--- a/app/main.py\n"
    "+++ b/app/main.py\n"
    "@@ -1,3 +1,5 @@\n"
    "+from fastapi import Depends\n"
    "+from app.core.security import require_auth\n"
    "\n"
    ' @app.get("/profile")\n'
    "+async def profile(current_user: dict = Depends(require_auth)):\n"
    '     return {"user": current_user}'
)


def _make_fix_response(explanation: str, fix_diff: str) -> str:
    """Build a JSON response string for FakeProvider."""
    return json.dumps({"explanation": explanation, "fix_diff": fix_diff})


@pytest.mark.asyncio
async def test_fix_suggestion_generates_explanation_and_diff():
    """Fix suggestion generates explanation and unified diff via LLM."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    import os

    os.environ["LLM_ENABLED"] = "true"
    get_settings()

    provider = FakeProvider(
        responses=[
            _make_fix_response(
                "Missing auth check on /profile. Add dependency injection.",
                FIX_DIFF,
            )
        ]
    )
    gateway = LLMGateway(provider=provider, token_budget=10000)

    service = FixSuggestionService(gateway)
    result = await service.generate_suggestion(
        finding_id=1,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        evidence='{"response": {"status_code": 200}}',
        reproduction_steps="1. GET /profile without auth header",
        code_context='@app.get("/profile")\\n    return {"user": "anonymous"}',
    )

    assert result is not None
    assert result["suggestion_type"] == "fix"
    assert "Missing auth" in result["explanation"]
    assert result["fix_diff"] is not None
    assert "@@ -1,3 +1,5 @@" in result["fix_diff"]

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_fix_suggestion_disabled_without_llm_flag():
    """Fix suggestion returns None when LLM is disabled."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    import os

    os.environ["LLM_ENABLED"] = "false"
    get_settings()

    provider = FakeProvider(responses=[json.dumps({"explanation": "fix", "fix_diff": "diff"})])
    gateway = LLMGateway(provider=provider, token_budget=10000)

    service = FixSuggestionService(gateway)
    result = await service.generate_suggestion(
        finding_id=1,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        evidence='{"response": {"status_code": 200}}',
        reproduction_steps="1. GET /profile without auth",
        code_context='@app.get("/profile")',
    )

    assert result is None

    os.environ.pop("LLM_ENABLED", None)
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_fix_suggestion_invalid_llm_output_dropped():
    """Invalid LLM output is dropped (returns None)."""
    provider = FakeProvider(responses=["not valid json"])
    gateway = LLMGateway(provider=provider, token_budget=10000)

    service = FixSuggestionService(gateway)
    result = await service.generate_suggestion(
        finding_id=1,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        evidence='{"response": {"status_code": 200}}',
        reproduction_steps="1. GET /profile without auth",
        code_context='@app.get("/profile")',
    )

    assert result is None


@pytest.mark.asyncio
async def test_fix_suggestion_redacts_credentials(monkeypatch):
    """Credentials in code context are redacted before LLM call."""
    import app.core.config as cfg

    monkeypatch.setenv("LLM_ENABLED", "true")
    cfg.get_settings.cache_clear()

    provider = FakeProvider(
        responses=[json.dumps({"explanation": "Fix applied", "fix_diff": "diff"})]
    )
    gateway = LLMGateway(provider=provider, token_budget=10000)

    service = FixSuggestionService(gateway)
    await service.generate_suggestion(
        finding_id=1,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        evidence='{"response": {"status_code": 200}}',
        reproduction_steps="1. GET /profile without auth",
        code_context='api_key = "sk-live-1234567890abcdef"',
    )

    last_call = provider.last_calls[-1]
    user_prompt = last_call["user_prompt"]
    assert "sk-live-1234567890abcdef" not in user_prompt
    assert "[REDACTED]" in user_prompt
    cfg.get_settings.cache_clear()
