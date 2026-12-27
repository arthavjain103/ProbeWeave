"""LLM gateway for API Sentinel Phase 4.

Provider interface with Groq and OpenAI support, plus a fake provider for
tests. Per-run token budget, timeouts, retries, token and cost logging.
All LLM calls are gated by settings.llm_enabled — when False, zero LLM
calls are made.

# SECURITY-REVIEW: handles LLM calls and credentials (API keys).
"""

import json
import logging
import re
from abc import ABC, abstractmethod
from typing import Any

logger = logging.getLogger("api_sentinel.llm")

# OWASP API Security Top 10 category names used for classification.
OWASP_API_TOP10 = [
    "Broken Object Level Authorization",
    "Broken Authentication",
    "Broken Function Level Authorization",
    "Unrestricted Resource Consumption",
    "Broken Function Level Authorization",
    "Server Side Request Forgery",
    "Security Misconfiguration",
    "Improper Inventory Management",
    "Unsafe Consumption of APIs",
]


class LLMError(Exception):
    """Raised when an LLM call fails after retries."""


class TokenBudgetError(Exception):
    """Raised when the per-run token budget is exhausted."""


class BaseLLMProvider(ABC):
    """Abstract LLM provider interface."""

    @abstractmethod
    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        """Complete a chat completion.

        Returns a dict with keys:
            content: str  — the raw text response
            parsed: dict | None  — schema-validated JSON, or None if invalid
            input_tokens: int
            output_tokens: int
            cost_usd: float
        """
        ...


class FakeProvider(BaseLLMProvider):
    """Fake LLM provider for tests. Returns deterministic responses."""

    def __init__(self, responses: list[str] | None = None):
        self.responses = responses or []
        self.call_count = 0
        self.last_calls: list[dict[str, Any]] = []

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        self.call_count += 1
        idx = min(self.call_count - 1, len(self.responses) - 1) if self.responses else 0
        content = self.responses[idx] if self.responses else "{}"

        self.last_calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "schema": schema,
                "timeout": timeout,
                "max_retries": max_retries,
            }
        )

        # Estimate tokens (rough: 4 chars per token)
        input_tokens = len((system_prompt + user_prompt)) // 4
        output_tokens = len(content) // 4

        parsed = None
        if schema:
            try:
                parsed = json.loads(content)
            except Exception:
                parsed = None

        return {
            "content": content,
            "parsed": parsed,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": 0.0,
        }


class GroqProvider(BaseLLMProvider):
    """Groq LLM provider."""

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url or "https://api.groq.com/openai/v1"

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        import httpx

        url = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 1000,
        }
        if schema:
            payload["response_format"] = {"type": "json_object"}

        last_error: Exception | None = None
        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout or 30.0) as client:
                    resp = await client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    break
            except Exception as exc:
                last_error = exc
                if attempt < max_retries:
                    await _sleep(0.5 * (attempt + 1))
                    continue
                raise LLMError(
                    f"Groq API call failed after {max_retries + 1} attempts"
                ) from last_error

        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        cost_usd = _calculate_cost(self.model, input_tokens, output_tokens)

        parsed = None
        if schema:
            try:
                parsed = json.loads(content)
            except Exception:
                parsed = None

        return {
            "content": content,
            "parsed": parsed,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
        }


class OpenAIProvider(BaseLLMProvider):
    """OpenAI LLM provider."""

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url or "https://api.openai.com/v1"

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        import httpx

        url = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 1000,
        }
        if schema:
            payload["response_format"] = {"type": "json_object"}

        last_error: Exception | None = None
        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout or 30.0) as client:
                    resp = await client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    break
            except Exception as exc:
                last_error = exc
                if attempt < max_retries:
                    await _sleep(0.5 * (attempt + 1))
                    continue
                raise LLMError(
                    f"OpenAI API call failed after {max_retries + 1} attempts"
                ) from last_error

        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        cost_usd = _calculate_cost(self.model, input_tokens, output_tokens)

        parsed = None
        if schema:
            try:
                parsed = json.loads(content)
            except Exception:
                parsed = None

        return {
            "content": content,
            "parsed": parsed,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
        }


# --- helpers ---


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


# Model-specific pricing (per 1K tokens). Approximate, USD.
_MODEL_PRICING: dict[str, dict[str, float]] = {
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "gpt-4o": {"input": 0.005, "output": 0.015},
    "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
    "mixtral-8x7b-32768": {"input": 0.00024, "output": 0.00024},
    "llama-3.1-8b-instant": {"input": 0.00005, "output": 0.0001},
}


def _calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Calculate cost in USD for a model-specific token count."""
    pricing = _MODEL_PRICING.get(model, {"input": 0.001, "output": 0.002})
    return (input_tokens / 1000.0) * pricing["input"] + (output_tokens / 1000.0) * pricing["output"]


# Sensitive header names to redact before any LLM call.
_SENSITIVE_HEADERS = {"authorization", "x-api-key", "cookie", "set-cookie"}


def redact_headers(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Redact sensitive headers before sending data to an LLM."""
    if not headers:
        return {}
    redacted: dict[str, Any] = {}
    for key, value in headers.items():
        if key.lower() in _SENSITIVE_HEADERS:
            redacted[key] = "[REDACTED]"
        else:
            redacted[key] = value
    return redacted


def redact_text(text: str) -> str:
    """Redact potential tokens and personal data from text before LLM calls."""
    if not text:
        return ""
    # Redact bearer tokens
    text = re.sub(r"Bearer\s+[A-Za-z0-9\-\._~+/]+=*", "Bearer [REDACTED]", text)
    # Redact API keys assigned with an equals sign, including quoted values.
    text = re.sub(
        r"""((?:api[_-]?key|apikey)\s*=\s*["']?)[A-Za-z0-9\-\._~+/]+(["']?)""",
        r"\1[REDACTED]\2",
        text,
        flags=re.IGNORECASE,
    )
    # Redact API key patterns
    text = re.sub(
        r'(api[_-]?key|apikey)[\'"\\s:]+[A-Za-z0-9\-\._~+/]+',
        r"\1=[REDACTED]",
        text,
        flags=re.IGNORECASE,
    )
    # Redact long hex strings (likely tokens/hashes)
    text = re.sub(r"\b[0-9a-fA-F]{32,}\b", "[REDACTED]", text)
    # Redact email addresses
    text = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[REDACTED]", text)
    return text


def validate_against_schema(content: str, schema: dict[str, Any] | None) -> dict[str, Any] | None:
    """Validate LLM content against a JSON schema. Returns parsed dict or None."""
    if schema is None:
        return {"content": content}
    try:
        parsed = json.loads(content)
    except Exception:
        return None
    if not isinstance(parsed, dict):
        return None
    if not _has_required_fields(parsed, schema):
        return None
    if not _check_property_types(parsed, schema):
        return None
    return parsed


def _has_required_fields(parsed: dict[str, Any], schema: dict[str, Any]) -> bool:
    required = schema.get("required", []) or []
    for field in required:
        if field not in parsed:
            return False
    return True


def _check_property_types(parsed: dict[str, Any], schema: dict[str, Any]) -> bool:
    properties = schema.get("properties", {}) or {}
    for field, prop_schema in properties.items():
        if field in parsed:
            expected_type = prop_schema.get("type")
            if not _type_matches(parsed[field], expected_type):
                return False
    return True


def _type_matches(value: Any, expected_type: str | None) -> bool:
    if not expected_type:
        return True
    type_map = {
        "string": str,
        "integer": int,
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    expected = type_map.get(expected_type)
    if expected is None:
        return True
    return isinstance(value, expected)


# --- gateway ---


class LLMGateway:
    """Gateway that enforces token budget, retries, and safety rules."""

    def __init__(self, provider: BaseLLMProvider, token_budget: int = 5000):
        self.provider = provider
        self.token_budget = token_budget
        self._used_tokens = 0
        self._total_cost = 0.0
        self._call_count = 0
        self._lock = None  # set lazily when first used in async context

    @property
    def lock(self):
        if self._lock is None:
            import asyncio

            self._lock = asyncio.Lock()
        return self._lock

    @property
    def remaining_budget(self) -> int:
        return max(0, self.token_budget - self._used_tokens)

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        timeout: float | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        """Complete an LLM call with budget enforcement and redaction.

        Redacts sensitive data before sending to the LLM.
        Validates output against schema; invalid output is dropped.
        """
        # Redact sensitive data from prompts
        safe_system = redact_text(system_prompt)
        safe_user = redact_text(user_prompt)

        async with self.lock:
            if self._used_tokens >= self.token_budget:
                raise TokenBudgetError(
                    f"Token budget exhausted: {self._used_tokens}/{self.token_budget}"
                )

            result = await self.provider.complete(
                system_prompt=safe_system,
                user_prompt=safe_user,
                schema=schema,
                timeout=timeout,
                max_retries=max_retries,
            )

            input_tokens = result.get("input_tokens", 0)
            output_tokens = result.get("output_tokens", 0)
            total_tokens = input_tokens + output_tokens

            if self._used_tokens + total_tokens > self.token_budget:
                # Budget would be exceeded — drop this call
                logger.warning(
                    "Token budget would be exceeded (%d + %d > %d), dropping LLM call",
                    self._used_tokens,
                    total_tokens,
                    self.token_budget,
                )
                raise TokenBudgetError(
                    "Token budget would be exceeded: "
                    f"{self._used_tokens} + {total_tokens} > {self.token_budget}"
                )

            self._used_tokens += total_tokens
            self._total_cost += result.get("cost_usd", 0.0)
            self._call_count += 1

        # Log token usage
        logger.info(
            "LLM call #%d: %d in + %d out = %d tokens, $%.4f cost, budget remaining %d",
            self._call_count,
            input_tokens,
            output_tokens,
            total_tokens,
            result.get("cost_usd", 0.0),
            self.remaining_budget,
        )

        # Validate against schema
        parsed = validate_against_schema(result.get("content", ""), schema)
        result["schema_valid"] = parsed is not None
        result["parsed"] = parsed

        return result
