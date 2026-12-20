"""Tests for AuthzCheck security check."""

import importlib
import os

import pytest
from app.services.authz_check import AuthzCheck
from httpx import ASGITransport, AsyncClient


def _demo_client(fixed_mode: bool) -> AsyncClient:
    os.environ["DEMO_FIXED_MODE"] = "true" if fixed_mode else "false"
    import app.demo.main as demo

    importlib.reload(demo)
    transport = ASGITransport(app=demo.app)
    return AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.asyncio
async def test_authz_check_detects_admin_access_vulnerable():
    """In vulnerable mode, normal user can access /admin/users → candidate."""
    async with _demo_client(fixed_mode=False) as client:
        check = AuthzCheck()
        identities = [
            {"name": "user_a", "auth_type": "bearer", "credential": "demo-token-user-a"},
        ]
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=identities,
            client=client,
        )
        assert len(candidates) >= 1
        c = candidates[0]
        assert c["category"] == "Broken Function Level Authorization"
        assert c["severity"] == "high"
        assert c["endpoint"] == "/admin/users"
        evidence_str = str(c["evidence"])
        assert "demo-token-user-a" not in evidence_str
        assert "[REDACTED]" in evidence_str or "[redacted]" in evidence_str


@pytest.mark.asyncio
async def test_authz_check_no_findings_fixed():
    """In fixed mode, admin endpoint requires admin role → no candidates."""
    async with _demo_client(fixed_mode=True) as client:
        check = AuthzCheck()
        identities = [
            {"name": "user_a", "auth_type": "bearer", "credential": "demo-token-user-a"},
        ]
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=identities,
            client=client,
        )
        assert len(candidates) == 0


@pytest.mark.asyncio
async def test_authz_check_no_identities():
    """With no identities, no authz candidates."""
    async with _demo_client(fixed_mode=False) as client:
        check = AuthzCheck()
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=[],
            client=client,
        )
        assert len(candidates) == 0
