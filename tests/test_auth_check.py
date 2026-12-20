"""Tests for AuthCheck security check."""

import importlib
import os

import pytest
from app.services.security_checks import AuthCheck
from httpx import ASGITransport, AsyncClient


def _demo_client(fixed_mode: bool) -> AsyncClient:
    """Create an ASGITransport client against the demo app in the given mode."""
    os.environ["DEMO_FIXED_MODE"] = "true" if fixed_mode else "false"
    import app.demo.main as demo

    importlib.reload(demo)
    transport = ASGITransport(app=demo.app)
    return AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.asyncio
async def test_auth_check_detects_missing_auth_vulnerable():
    """In vulnerable mode, /profile returns 2xx without auth → candidate."""
    async with _demo_client(fixed_mode=False) as client:
        check = AuthCheck()
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=[],
            client=client,
        )
        # /profile should be accessible without auth in vulnerable mode
        profile_candidates = [c for c in candidates if c["endpoint"] == "/profile"]
        assert len(profile_candidates) >= 1
        assert profile_candidates[0]["category"] == "Broken Authentication"
        assert profile_candidates[0]["severity"] == "high"
        assert "credential" not in str(profile_candidates[0]["evidence"]).lower()
        assert "authorization" not in str(profile_candidates[0]["evidence"]).lower()


@pytest.mark.asyncio
async def test_auth_check_no_findings_fixed():
    """In fixed mode, /profile requires auth → no candidates."""
    async with _demo_client(fixed_mode=True) as client:
        check = AuthCheck()
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=[],
            client=client,
        )
        profile_candidates = [c for c in candidates if c["endpoint"] == "/profile"]
        assert len(profile_candidates) == 0
