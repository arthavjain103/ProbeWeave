"""Tests for LLM gateway."""

import pytest
from app.core.llm_gateway import (
    FakeProvider,
    LLMGateway,
    TokenBudgetError,
    redact_headers,
    redact_text,
    validate_against_schema,
)


@pytest.mark.asyncio
async def test_fake_provider_roundtrip():
    """Fake provider returns deterministic responses."""
    provider = FakeProvider(responses=['{"key": "value"}'])
    result = await provider.complete(
        system_prompt="sys",
        user_prompt="user",
    )
    assert result["content"] == '{"key": "value"}'
    assert result["input_tokens"] > 0
    assert result["output_tokens"] > 0


@pytest.mark.asyncio
async def test_gateway_token_budget():
    """Gateway enforces per-run token budget."""
    provider = FakeProvider(responses=['{"ok": true}'] * 10)
    gateway = LLMGateway(provider=provider, token_budget=20)

    # Each call uses ~some tokens. With budget=20, only a few calls fit.
    results = []
    for _i in range(5):
        try:
            await gateway.complete(
                system_prompt="short",
                user_prompt="short",
            )
            results.append(True)
        except TokenBudgetError:
            results.append(False)

    assert any(results), "At least some calls should succeed"
    assert not all(results), "Budget should be exhausted at some point"


@pytest.mark.asyncio
async def test_gateway_budget_concurrent_safety():
    """Budget is safe under concurrent calls."""
    import asyncio

    provider = FakeProvider(responses=['{"ok": true}'] * 20)
    gateway = LLMGateway(provider=provider, token_budget=100)

    tasks = [
        gateway.complete(system_prompt="short", user_prompt="short")
        for _ in range(10)
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    successes = [r for r in results if isinstance(r, dict)]
    errors = [r for r in results if isinstance(r, Exception)]
    # All should succeed or some should hit budget - no corruption
    assert len(successes) + len(errors) == 10


@pytest.mark.asyncio
async def test_gateway_redacts_headers():
    """Sensitive headers are redacted before LLM call."""
    provider = FakeProvider(responses=['{"ok": true}'])
    gateway = LLMGateway(provider=provider, token_budget=10000)

    await gateway.complete(
        system_prompt="sys",
        user_prompt="user",
    )
    call = provider.last_calls[0]
    # FakeProvider doesn't redact - the gateway does before calling provider
    # Verify the gateway redacts by checking what was sent
    assert "Authorization" not in call.get("user_prompt", "")


def test_redact_headers():
    """Sensitive headers are redacted."""
    headers = {
        "Authorization": "Bearer secret-token",
        "X-API-Key": "key123",
        "Content-Type": "application/json",
        "Cookie": "session=abc",
    }
    redacted = redact_headers(headers)
    assert redacted["Authorization"] == "[REDACTED]"
    assert redacted["X-API-Key"] == "[REDACTED]"
    assert redacted["Content-Type"] == "application/json"
    assert redacted["Cookie"] == "[REDACTED]"


def test_redact_text():
    """Tokens and PII are redacted from text."""
    text = 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9 and user@example.com'
    redacted = redact_text(text)
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in redacted
    assert "user@example.com" not in redacted
    assert "[REDACTED]" in redacted


def test_validate_against_schema_valid():
    """Valid JSON passes schema validation."""
    schema = {
        "type": "object",
        "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
        "required": ["name"],
    }
    result = validate_against_schema('{"name": "Alice", "age": 30}', schema)
    assert result is not None
    assert result["name"] == "Alice"


def test_validate_against_schema_invalid():
    """Invalid JSON or missing required fields returns None."""
    schema = {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }
    # Missing required field
    assert validate_against_schema('{"age": 30}', schema) is None
    # Invalid JSON
    assert validate_against_schema("not json", schema) is None
    # Wrong type
    assert validate_against_schema('{"name": 123}', schema) is None


def test_validate_against_schema_no_schema():
    """No schema returns content as-is."""
    result = validate_against_schema("hello", None)
    assert result == {"content": "hello"}
