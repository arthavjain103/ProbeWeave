"""Execution engine: runs test cases against an API using HTTPX.

Safety guardrails are enforced before any request is made:
  - Host allowlist (default localhost only)
  - GET-only by default; non-GET needs explicit opt-in
  - follow_redirects=False
  - Per-request timeout, response-size cap, per-run request cap
  - Bounded concurrency via asyncio.Semaphore

Every function that fetches a user-supplied URL is tagged with
# SECURITY-REVIEW.
"""

import asyncio
import time
from typing import Any

import httpx

from app.core.security import (
    require_host_allowed,
    require_method_allowed,
)


class RunnerError(Exception):
    """Raised when a run cannot proceed due to safety or configuration."""


async def run_test_case(
    client: httpx.AsyncClient,
    base_url: str,
    test_case: dict[str, Any],
    semaphore: asyncio.Semaphore,
    timeout: float,
    max_response_size: int,
) -> dict[str, Any]:
    """Execute a single test case and return a result dict.

    This is the only function that performs an HTTP request to a
    user-supplied target. It enforces all safety limits.

    # SECURITY-REVIEW: fetches user-supplied URL (base_url + path)
    """
    async with semaphore:
        request_data = test_case.get("request_data", {})
        method = request_data.get("method", "GET")
        path = request_data.get("path", "/")
        query = request_data.get("query") or {}
        headers = request_data.get("headers") or {}
        body = request_data.get("body")

        # Enforce allowlist before any network call
        require_host_allowed(base_url)
        # Enforce GET-only unless opted in
        require_method_allowed(method)

        url = base_url.rstrip("/") + path
        start = time.monotonic()
        try:
            resp = await client.request(
                method=method,
                url=url,
                params=query,
                headers=headers,
                json=body,
                timeout=timeout,
                follow_redirects=False,
            )
            elapsed_ms = (time.monotonic() - start) * 1000

            # Response-size cap
            body_bytes = await resp.aread()
            if len(body_bytes) > max_response_size:
                return {
                    "passed": False,
                    "actual_status": resp.status_code,
                    "actual_body": None,
                    "response_time_ms": round(elapsed_ms, 2),
                    "error_details": (
                        f"Response size {len(body_bytes)} bytes exceeds cap "
                        f"{max_response_size} bytes"
                    ),
                }

            actual_body: Any = None
            try:
                actual_body = resp.json()
            except Exception:
                actual_body = resp.text[:500]

            expected_status = test_case.get("expected_status", 200)
            expected_schema = test_case.get("expected_schema")

            passed = _check_response(
                resp.status_code, actual_body, expected_status, expected_schema
            )

            return {
                "passed": passed,
                "actual_status": resp.status_code,
                "actual_body": actual_body,
                "response_time_ms": round(elapsed_ms, 2),
                "error_details": None
                if passed
                else (f"Expected status {expected_status}, got {resp.status_code}"),
            }

        except httpx.TimeoutException as exc:
            elapsed_ms = (time.monotonic() - start) * 1000
            return {
                "passed": False,
                "actual_status": None,
                "actual_body": None,
                "response_time_ms": round(elapsed_ms, 2),
                "error_details": f"Request timed out: {exc}",
            }
        except httpx.RequestError as exc:
            elapsed_ms = (time.monotonic() - start) * 1000
            return {
                "passed": False,
                "actual_status": None,
                "actual_body": None,
                "response_time_ms": round(elapsed_ms, 2),
                "error_details": f"Request error: {exc}",
            }


def _check_response(
    actual_status: int,
    actual_body: Any,
    expected_status: int,
    expected_schema: dict[str, Any] | None,
) -> bool:
    """Check status code and (optionally) response JSON schema."""
    if actual_status != expected_status:
        return False
    if expected_schema is not None and not _schema_matches(actual_body, expected_schema):
        return False
    return True


def _schema_matches(actual: Any, schema: dict[str, Any]) -> bool:
    """Very small JSON-schema subset check: type, required, properties, enum.

    Intentionally limited — keeps Phase 1 simple. Can be replaced with
    a proper jsonschema library later.
    """
    if actual is None:
        return False
    if not _check_schema_type(actual, schema):
        return False
    if "enum" in schema and actual not in schema["enum"]:
        return False
    schema_type = schema.get("type")
    if schema_type == "object":
        return _check_object_schema(actual, schema)
    if schema_type == "array":
        return _check_array_schema(actual, schema)
    return True


def _check_schema_type(actual: Any, schema: dict[str, Any]) -> bool:
    schema_type = schema.get("type")
    if not schema_type:
        return True
    return _check_type(actual, schema_type)


def _check_object_schema(actual: Any, schema: dict[str, Any]) -> bool:
    if not isinstance(actual, dict):
        return False
    for key in schema.get("required", []) or []:
        if key not in actual:
            return False
    for key, sub_schema in (schema.get("properties", {}) or {}).items():
        if key in actual and not _schema_matches(actual[key], sub_schema):
            return False
    return True


def _check_array_schema(actual: Any, schema: dict[str, Any]) -> bool:
    if not isinstance(actual, list):
        return False
    items_schema = schema.get("items")
    if items_schema is None:
        return True
    return all(_schema_matches(item, items_schema) for item in actual)


def _check_type(actual: Any, schema_type: str) -> bool:
    if schema_type == "string":
        return isinstance(actual, str)
    if schema_type == "integer":
        return isinstance(actual, int) and not isinstance(actual, bool)
    if schema_type == "number":
        return isinstance(actual, (int, float)) and not isinstance(actual, bool)
    if schema_type == "boolean":
        return isinstance(actual, bool)
    if schema_type == "array":
        return isinstance(actual, list)
    if schema_type == "object":
        return isinstance(actual, dict)
    return True


async def run_test_suite(
    base_url: str,
    test_cases: list[dict[str, Any]],
    max_requests: int = 1000,
    timeout: float = 10.0,
    max_response_size: int = 1_048_576,
    max_concurrency: int = 10,
) -> list[dict[str, Any]]:
    """Run a list of test cases against base_url.

    Returns a list of result dicts (one per test case), in the same order.
    Enforces the request-count cap.
    """
    # Safety: refuse disallowed hosts up front (fail fast)
    require_host_allowed(base_url)

    if len(test_cases) > max_requests:
        raise RunnerError(f"Test case count {len(test_cases)} exceeds max_requests {max_requests}")

    semaphore = asyncio.Semaphore(max_concurrency)
    limits = httpx.Limits(max_connections=max_concurrency)

    results: list[dict[str, Any] | None] = [None] * len(test_cases)

    async with httpx.AsyncClient(limits=limits) as client:
        tasks = [
            run_test_case(
                client=client,
                base_url=base_url,
                test_case=tc,
                semaphore=semaphore,
                timeout=timeout,
                max_response_size=max_response_size,
            )
            for tc in test_cases
        ]
        completed = await asyncio.gather(*tasks)

    for i, result in enumerate(completed):
        results[i] = result

    return results  # type: ignore[return-value]
