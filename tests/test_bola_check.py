"""Tests for BolaCheck security check."""

import importlib
import os

import pytest
from app.services.bola_check import BolaCheck
from httpx import ASGITransport, AsyncClient


def _demo_client(fixed_mode: bool) -> AsyncClient:
    os.environ["DEMO_FIXED_MODE"] = "true" if fixed_mode else "false"
    import app.demo.main as demo

    importlib.reload(demo)
    transport = ASGITransport(app=demo.app)
    return AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.asyncio
async def test_bola_check_detects_bola_vulnerable():
    """In vulnerable mode, user_b can read user_a's item → candidate."""
    async with _demo_client(fixed_mode=False) as client:
        check = BolaCheck()
        identities = [
            {"name": "user_a", "auth_type": "bearer", "credential": "demo-token-user-a"},
            {"name": "user_b", "auth_type": "bearer", "credential": "demo-token-user-b"},
        ]
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=identities,
            client=client,
        )
        assert len(candidates) >= 1
        c = candidates[0]
        assert c["category"] == "Broken Object Level Authorization"
        assert c["severity"] == "critical"
        assert c["endpoint"] == "/items/1"
        evidence_str = str(c["evidence"])
        # Real token values must not appear in evidence
        assert "demo-token-user-a" not in evidence_str
        assert "demo-token-user-b" not in evidence_str
        # Redacted marker should appear instead
        assert "[REDACTED]" in evidence_str or "[redacted]" in evidence_str


@pytest.mark.asyncio
async def test_bola_check_no_findings_fixed():
    """In fixed mode, ownership check prevents BOLA → no candidates."""
    async with _demo_client(fixed_mode=True) as client:
        check = BolaCheck()
        identities = [
            {"name": "user_a", "auth_type": "bearer", "credential": "demo-token-user-a"},
            {"name": "user_b", "auth_type": "bearer", "credential": "demo-token-user-b"},
        ]
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=identities,
            client=client,
        )
        assert len(candidates) == 0


@pytest.mark.asyncio
async def test_bola_check_insufficient_identities():
    """With fewer than 2 identities, no BOLA candidates."""
    async with _demo_client(fixed_mode=False) as client:
        check = BolaCheck()
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=[
                {
                    "name": "user_a",
                    "auth_type": "bearer",
                    "credential": "demo-token-user-a",
                }
            ],
            client=client,
        )
        assert len(candidates) == 0
