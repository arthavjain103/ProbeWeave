"""Tests for the HTTPX execution engine (runner) with mocked transport."""

import pytest
from app.services import runner


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text
        self._body = str(json_data or {}).encode()

    async def aread(self):
        return self._body

    def json(self):
        return self._json


class FakeClient:
    """Captures requests and returns canned responses."""

    def __init__(self, response=None):
        self.response = response or FakeResponse()
        self.calls = []

    async def request(
        self,
        method,
        url,
        params=None,
        headers=None,
        json=None,
        timeout=None,
        follow_redirects=False,
    ):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": params,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "follow_redirects": follow_redirects,
            }
        )
        return self.response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_runner_monkeypatched_client(monkeypatch):
    fake = FakeClient(FakeResponse(200, {"message": "Hello, world"}))
    monkeypatch.setattr(runner.httpx, "AsyncClient", lambda *a, **k: fake)

    results = await runner.run_test_suite(
        base_url="http://localhost:8000",
        test_cases=[
            {
                "category": "positive",
                "description": "GET /hello",
                "request_data": {
                    "method": "GET",
                    "path": "/hello",
                    "query": {},
                    "headers": {},
                    "body": None,
                },
                "expected_status": 200,
                "expected_schema": None,
            }
        ],
        max_requests=1000,
        timeout=10.0,
        max_response_size=1_048_576,
        max_concurrency=10,
    )

    assert len(results) == 1
    assert results[0]["passed"] is True
    assert results[0]["actual_status"] == 200
    assert fake.calls[0]["follow_redirects"] is False
    assert fake.calls[0]["method"] == "GET"


@pytest.mark.asyncio
async def test_runner_wrong_status_fails(monkeypatch):
    fake = FakeClient(FakeResponse(500, {"error": "internal"}))
    monkeypatch.setattr(runner.httpx, "AsyncClient", lambda *a, **k: fake)

    results = await runner.run_test_suite(
        base_url="http://localhost:8000",
        test_cases=[
            {
                "category": "positive",
                "description": "GET /hello",
                "request_data": {
                    "method": "GET",
                    "path": "/hello",
                    "query": {},
                    "headers": {},
                    "body": None,
                },
                "expected_status": 200,
                "expected_schema": None,
            }
        ],
    )
    assert results[0]["passed"] is False
    assert results[0]["actual_status"] == 500


@pytest.mark.asyncio
async def test_runner_schema_mismatch_fails(monkeypatch):
    fake = FakeClient(FakeResponse(200, {"message": 123}))  # message should be string
    monkeypatch.setattr(runner.httpx, "AsyncClient", lambda *a, **k: fake)

    results = await runner.run_test_suite(
        base_url="http://localhost:8000",
        test_cases=[
            {
                "category": "response_check",
                "description": "GET /hello schema check",
                "request_data": {
                    "method": "GET",
                    "path": "/hello",
                    "query": {},
                    "headers": {},
                    "body": None,
                },
                "expected_status": 200,
                "expected_schema": {
                    "type": "object",
                    "properties": {"message": {"type": "string"}},
                    "required": ["message"],
                },
            }
        ],
    )
    assert results[0]["passed"] is False


@pytest.mark.asyncio
async def test_runner_host_refused():
    with pytest.raises(ValueError, match="Host not allowed"):
        await runner.run_test_suite(
            base_url="https://evil.example.com/",
            test_cases=[
                {
                    "category": "positive",
                    "description": "x",
                    "request_data": {
                        "method": "GET",
                        "path": "/",
                        "query": {},
                        "headers": {},
                        "body": None,
                    },
                    "expected_status": 200,
                    "expected_schema": None,
                }
            ],
        )


@pytest.mark.asyncio
async def test_runner_post_refused_without_optin(monkeypatch):
    """POST should be refused by require_method_allowed when not opted in."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    import os

    os.environ["ALLOW_NON_GET_METHODS"] = "false"

    # Monkeypatch the client so no real HTTP is attempted
    fake = FakeClient()
    monkeypatch.setattr(runner.httpx, "AsyncClient", lambda *a, **k: fake)

    with pytest.raises(ValueError, match="not allowed"):
        await runner.run_test_suite(
            base_url="http://localhost:8000",
            test_cases=[
                {
                    "category": "positive",
                    "description": "POST /items",
                    "request_data": {
                        "method": "POST",
                        "path": "/items",
                        "query": {},
                        "headers": {},
                        "body": {},
                    },
                    "expected_status": 201,
                    "expected_schema": None,
                }
            ],
        )

    # Restore
    os.environ.pop("ALLOW_NON_GET_METHODS", None)
    cfg.get_settings.cache_clear()
