"""Tests for Postman collection import (converter + API upload + run)."""

import json
import os
import time

import pytest
from app.models.api_spec import ApiSpec
from app.models.endpoint import Endpoint
from app.models.project import Project
from app.models.test_case import TestCase
from app.services.postman_parser import convert_postman_collection, is_postman_collection
from app.services.spec_parser import parse_imported_spec, parse_spec
from sqlalchemy import select

SECRET = "super-secret-token-value-12345"

COLLECTION = {
    "info": {
        "_postman_id": "abc-123",
        "name": "Demo Collection",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "variable": [
        {"key": "baseUrl", "value": "http://localhost:8001"},
        {"key": "userId", "value": "7"},
    ],
    "item": [
        {
            "name": "Public",
            "item": [
                {
                    "name": "Health check",
                    "request": {
                        "method": "GET",
                        "header": [],
                        "url": {
                            "raw": "{{baseUrl}}/hello?source=postman",
                            "host": ["{{baseUrl}}"],
                            "path": ["hello"],
                        },
                    },
                    "response": [
                        {"name": "OK", "code": 200, "body": '{"message": "Hello, world"}'}
                    ],
                }
            ],
        },
        {
            "name": "Items",
            "item": [
                {
                    "name": "Get item",
                    "request": {
                        "method": "GET",
                        "header": [
                            {"key": "X-Api-Key", "value": SECRET},
                            {"key": "X-Trace", "value": "trace-1"},
                            {"key": "X-Disabled", "value": "nope", "disabled": True},
                        ],
                        "auth": {
                            "type": "bearer",
                            "bearer": [{"key": "token", "value": SECRET}],
                        },
                        "url": "{{baseUrl}}/items/:itemId?verbose=true",
                    },
                },
                {
                    "name": "Create item",
                    "request": {
                        "method": "POST",
                        "header": [{"key": "Content-Type", "value": "application/json"}],
                        "body": {
                            "mode": "raw",
                            "raw": json.dumps(
                                {
                                    "name": "Widget",
                                    "price": 9.5,
                                    "quantity": 2,
                                    "in_stock": True,
                                }
                            ),
                            "options": {"raw": {"language": "json"}},
                        },
                        "url": "{{baseUrl}}/items/{{userId}}",
                    },
                    "response": [{"name": "Created", "code": 201, "body": '{"created": true}'}],
                },
            ],
        },
    ],
}


def test_is_postman_collection_detection():
    assert is_postman_collection(COLLECTION) is True
    assert is_postman_collection({"openapi": "3.0.0", "info": {}, "paths": {}}) is False
    assert is_postman_collection({"info": {"name": "x"}}) is False
    assert is_postman_collection("not a dict") is False


def test_converter_flattens_and_templates_paths():
    doc = convert_postman_collection(COLLECTION)
    assert doc["openapi"] == "3.0.0"
    assert doc["info"]["title"] == "Demo Collection"
    assert set(doc["paths"]) == {"/hello", "/items/{itemId}", "/items/{userId}"}

    get_item = doc["paths"]["/items/{itemId}"]["get"]
    params = {(p["name"], p["in"]) for p in get_item["parameters"]}
    assert ("itemId", "path") in params
    assert ("verbose", "query") in params
    assert ("Authorization", "header") in params
    assert ("X-Api-Key", "header") in params
    assert ("X-Trace", "header") in params
    assert all(p["name"] != "X-Disabled" for p in get_item["parameters"])
    assert get_item["tags"] == ["Items"]

    hello = doc["paths"]["/hello"]["get"]
    assert hello["responses"]["200"]["content"]["application/json"]["schema"]["type"] == "object"

    create = doc["paths"]["/items/{userId}"]["post"]
    schema = create["requestBody"]["content"]["application/json"]["schema"]
    assert schema["type"] == "object"
    assert schema["properties"]["price"] == {"type": "number"}
    assert schema["properties"]["quantity"] == {"type": "integer"}
    assert schema["properties"]["in_stock"] == {"type": "boolean"}
    assert set(schema["required"]) == {"name", "price", "quantity", "in_stock"}
    # Saved 201 response becomes the expected success status.
    assert list(create["responses"]) == ["201"]


def test_converter_never_copies_secrets():
    doc = convert_postman_collection(COLLECTION)
    serialized = json.dumps(doc)
    assert SECRET not in serialized
    # Sensitive header parameters carry no example values at all.
    get_item = doc["paths"]["/items/{itemId}"]["get"]
    for param in get_item["parameters"]:
        if param["name"].lower() in ("authorization", "x-api-key"):
            assert "example" not in param["schema"]


def test_parse_imported_spec_postman_and_openapi():
    parsed, stored, fmt = parse_imported_spec(json.dumps(COLLECTION))
    assert fmt == "postman"
    # Stored canonical content re-parses as a plain OpenAPI document.
    reparsed = parse_spec(stored)
    assert {e["path"] for e in reparsed["endpoints"]} == {
        "/hello",
        "/items/{itemId}",
        "/items/{userId}",
    }
    assert len(parsed["endpoints"]) == 3

    parsed2, stored2, fmt2 = parse_imported_spec(
        "openapi: 3.0.0\ninfo:\n  title: T\n  version: '1'\npaths:\n"
        "  /a:\n    get:\n      responses:\n        '200':\n          description: OK\n"
    )
    assert fmt2 == "openapi"
    assert stored2.startswith("openapi:")
    assert len(parsed2["endpoints"]) == 1


def test_parse_imported_spec_errors():
    # Postman collection with no requests.
    empty = {"info": {"name": "Empty", "schema": "https://schema.getpostman.com/x"}, "item": []}
    with pytest.raises(ValueError, match="no runnable requests"):
        parse_imported_spec(json.dumps(empty))
    # Not an object at all.
    with pytest.raises(ValueError, match="JSON or YAML object"):
        parse_imported_spec("- just\n- a list\n")
    # Swagger 2.0 stays unsupported with a clear message.
    with pytest.raises(ValueError, match="Only OpenAPI 3"):
        parse_imported_spec("swagger: '2.0'\ninfo: {}\npaths: {}")


@pytest.mark.asyncio
async def test_upload_postman_collection_via_api(async_client, session):
    project = Project(name="Postman Project", base_url="http://localhost:8001", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={
            "file": (
                "demo.postman_collection.json",
                json.dumps(COLLECTION),
                "application/json",
            )
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["source_format"] == "postman"
    assert data["endpoints_parsed"] == 3
    assert data["test_cases_generated"] > 0

    # Original filename preserved; stored content is canonical OpenAPI.
    result = await session.execute(select(ApiSpec).where(ApiSpec.project_id == project.id))
    spec = result.scalar_one()
    assert spec.filename == "demo.postman_collection.json"
    assert SECRET not in spec.content
    parsed = parse_spec(spec.content)  # must not raise
    assert len(parsed["endpoints"]) == 3

    # Endpoints + generated test cases persisted; no secret anywhere.
    ep_result = await session.execute(select(Endpoint).where(Endpoint.project_id == project.id))
    assert {e.path for e in ep_result.scalars().all()} == {
        "/hello",
        "/items/{itemId}",
        "/items/{userId}",
    }
    tc_result = await session.execute(select(TestCase).where(TestCase.project_id == project.id))
    cases = list(tc_result.scalars().all())
    assert len(cases) > 0
    assert SECRET not in json.dumps([c.request_data for c in cases])

    # Identical re-upload dedups to 409 (hash of canonical content).
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={
            "file": (
                "demo.postman_collection.json",
                json.dumps(COLLECTION),
                "application/json",
            )
        },
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_upload_invalid_postman_errors(async_client, session):
    project = Project(name="Bad Postman Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    # Collection with no requests -> clear 400.
    empty = {"info": {"name": "Empty", "schema": "https://schema.getpostman.com/x"}, "item": []}
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("empty.postman_collection.json", json.dumps(empty), "application/json")},
    )
    assert resp.status_code == 400
    assert "no runnable requests" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_postman_collection_runs_against_demo(async_client, session):
    """E2E: import a small Postman collection, run it against the demo API."""
    import subprocess

    import httpx

    port = 18002
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DEMO_FIXED_MODE": "false"}
    proc = subprocess.Popen(
        [
            "python",
            "-m",
            "uvicorn",
            "app.demo.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            try:
                if httpx.get(f"{base_url}/hello", timeout=1.0).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)

        collection = {
            "info": {
                "name": "Demo Smoke",
                "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            },
            "item": [
                {
                    "name": "Hello",
                    "request": {"method": "GET", "url": "{{baseUrl}}/hello"},
                }
            ],
            "variable": [{"key": "baseUrl", "value": base_url}],
        }

        resp = await async_client.post(
            "/projects",
            json={"name": "Postman E2E", "base_url": base_url, "authorized": True},
        )
        assert resp.status_code == 201, resp.text
        project_id = resp.json()["id"]

        resp = await async_client.post(
            f"/projects/{project_id}/specs",
            files={
                "file": (
                    "smoke.postman_collection.json",
                    json.dumps(collection),
                    "application/json",
                )
            },
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["source_format"] == "postman"

        resp = await async_client.post("/runs", json={"project_id": project_id})
        assert resp.status_code == 202, resp.text
        run_id = resp.json()["run_id"]

        deadline = time.time() + 30
        detail = None
        while time.time() < deadline:
            resp = await async_client.get(f"/runs/{run_id}")
            detail = resp.json()
            if detail["status"] == "completed":
                break
            time.sleep(0.5)
        assert detail is not None and detail["status"] == "completed", detail
        assert detail["total"] > 0

        resp = await async_client.get(f"/runs/{run_id}/results")
        assert resp.status_code == 200
        assert len(resp.json()) == detail["total"]
        assert any(r["passed"] for r in resp.json())
    finally:
        proc.terminate()
        proc.wait(timeout=5)
