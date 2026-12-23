"""Tests for root cause generation."""

import os

import pytest
from app.core.config import get_settings
from app.core.llm_gateway import FakeProvider, LLMGateway
from app.services.root_cause import (
    generate_root_cause_for_finding,
    generate_root_cause_for_test,
)


@pytest.fixture(autouse=True)
def _enable_root_cause():
    """Enable LLM_ROOT_CAUSE for all tests in this file."""
    os.environ["LLM_ROOT_CAUSE"] = "true"
    get_settings.cache_clear()
    yield
    os.environ.pop("LLM_ROOT_CAUSE", None)
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_root_cause_for_test():
    """Root cause generation for a failed test."""
    provider = FakeProvider(
        responses=['{"root_cause": "Test failed due to wrong status code"}']
    )
    gateway = LLMGateway(provider=provider, token_budget=10000)

    rc = await generate_root_cause_for_test(
        gateway,
        description="GET /items/1 should return 200",
        category="positive",
        expected_status=200,
        actual_status=500,
        error_details="Expected status 200, got 500",
    )
    assert rc is not None
    assert "wrong status code" in rc


@pytest.mark.asyncio
async def test_root_cause_for_finding():
    """Root cause generation for a security finding."""
    provider = FakeProvider(
        responses=[
            '{"root_cause": "Missing authentication check on protected endpoint"}'
        ]
    )
    gateway = LLMGateway(provider=provider, token_budget=10000)

    rc = await generate_root_cause_for_finding(
        gateway,
        category="Broken Authentication",
        severity="high",
        endpoint="/profile",
        method="GET",
        evidence='{"response": {"status_code": 200}}',
        reproduction_steps="1. GET /profile without auth",
    )
    assert rc is not None
    assert "authentication" in rc.lower()


@pytest.mark.asyncio
async def test_root_cause_disabled():
    """Root cause returns None when LLM_ROOT_CAUSE is false."""
    os.environ.pop("LLM_ROOT_CAUSE", None)
    get_settings.cache_clear()

    provider = FakeProvider(responses=['{"root_cause": "should not be called"}'])
    gateway = LLMGateway(provider=provider, token_budget=10000)

    rc = await generate_root_cause_for_test(
        gateway,
        description="test",
        category="positive",
        expected_status=200,
        actual_status=500,
        error_details="error",
    )
    assert rc is None


@pytest.mark.asyncio
async def test_root_cause_invalid_output_dropped():
    """Invalid LLM output is dropped (returns None)."""
    provider = FakeProvider(responses=["not valid json"])
    gateway = LLMGateway(provider=provider, token_budget=10000)

    rc = await generate_root_cause_for_test(
        gateway,
        description="test",
        category="positive",
        expected_status=200,
        actual_status=500,
        error_details="error",
    )
    assert rc is None


@pytest.mark.asyncio
async def test_root_cause_html_escaped():
    """Root cause text is HTML-escaped."""
    provider = FakeProvider(
        responses=['{"root_cause": "<script>alert(\\\"xss\\\")</script>"}']
    )
    gateway = LLMGateway(provider=provider, token_budget=10000)

    rc = await generate_root_cause_for_test(
        gateway,
        description="test",
        category="positive",
        expected_status=200,
        actual_status=500,
        error_details="error",
    )
    assert rc is not None
    # HTML should be escaped: < becomes &lt;, > becomes &gt;
    assert "&lt;script&gt;" in rc
    assert "<script" not in rc
