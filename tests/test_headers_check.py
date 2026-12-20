"""Tests for HeadersCheck security check."""

import importlib
import os

import pytest
from app.services.headers_check import HeadersCheck
from httpx import ASGITransport, AsyncClient


def _demo_client(fixed_mode: bool) -> AsyncClient:
    os.environ["DEMO_FIXED_MODE"] = "true" if fixed_mode else "false"
    import app.demo.main as demo

    importlib.reload(demo)
    transport = ASGITransport(app=demo.app)
    return AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.asyncio
async def test_headers_check_detects_missing_vulnerable():
    """In vulnerable mode, security headers are missing → candidate."""
    async with _demo_client(fixed_mode=False) as client:
        check = HeadersCheck()
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=[],
            client=client,
        )
        assert len(candidates) >= 1
        c = candidates[0]
        assert c["category"] == "Security Misconfiguration"
        assert c["severity"] == "low"
        assert c["endpoint"] == "/hello"
        evidence = c["evidence"]
        assert "missing_headers" in evidence["response"]
        assert len(evidence["response"]["missing_headers"]) > 0


@pytest.mark.asyncio
async def test_headers_check_no_findings_fixed():
    """In fixed mode, security headers are present → no candidates."""
    async with _demo_client(fixed_mode=True) as client:
        check = HeadersCheck()
        candidates = await check.run_check(
            project_id=1,
            base_url="http://testserver",
            identities=[],
            client=client,
        )
        assert len(candidates) == 0
