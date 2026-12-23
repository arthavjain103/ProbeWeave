"""Tests for RBAC plan API: proposal, approval gate, execution (Phase 7)."""

import json

import app.core.config as cfg
import pytest
from app.core.llm_gateway import FakeProvider, LLMGateway
from app.models.project import Project

SPEC_YAML = """
openapi: 3.0.0
info:
  title: Demo
  version: 1.0.0
paths:
  /admin/users:
    get:
      security:
        - BearerAuth: []
      responses:
        '200':
          description: OK
  /profile:
    get:
      security:
        - BearerAuth: []
      responses:
        '200':
          description: OK
  /items/{item_id}:
    get:
      security:
        - BearerAuth: []
      parameters:
        - name: item_id
          in: path
          required: true
          schema:
            type: integer
      responses:
        '200':
          description: OK
        '404':
          description: Not found
components:
  securitySchemes:
    BearerAuth:
      type: http
      scheme: bearer
"""

MATRIX = {
    "roles": ["admin", "manager", "user"],
    "entries": [
        {
            "method": "GET",
            "path": "/admin/users",
            "expected_by_role": {"admin": "allow", "manager": "deny", "user": "deny"},
            "rationale": "admin only",
        },
        {
            "method": "GET",
            "path": "/items/{item_id}",
            "expected_by_role": {"admin": "allow", "manager": "own_only", "user": "own_only"},
        },
        {
            "method": "GET",
            "path": "/profile",
            "expected_by_role": {"admin": "allow", "manager": "allow", "user": "allow"},
        },
        {
            "method": "GET",
            "path": "/invented",
            "expected_by_role": {"admin": "allow"},
        },
    ],
}


@pytest.fixture
def rbac_llm(monkeypatch):
    """Enable RBAC LLM flags and inject a fake gateway with a canned matrix."""
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_RBAC_MATRIX", "true")
    monkeypatch.setenv("ALLOWED_HOSTS", "localhost,127.0.0.1")
    cfg.get_settings.cache_clear()
    monkeypatch.setattr(
        "app.api.rbac._build_gateway",
        lambda: LLMGateway(
            provider=FakeProvider(responses=[json.dumps(MATRIX)]),
            token_budget=100000,
        ),
    )
    yield
    cfg.get_settings.cache_clear()


async def _project_with_spec(async_client, session, authorized=True):
    project = Project(name="RBAC Project", base_url="http://localhost:8001", authorized=authorized)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", SPEC_YAML, "application/yaml")},
    )
    assert resp.status_code == 201, resp.text
    return project


@pytest.mark.asyncio
async def test_create_plan_proposed_and_validated(async_client, session, rbac_llm):
    project = await _project_with_spec(async_client, session)
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans",
        json={"role_description": "Admins manage everything. Managers cannot use admin endpoints."},
    )
    assert resp.status_code == 201, resp.text
    plan = resp.json()
    assert plan["status"] == "proposed"
    assert plan["matrix"]["roles"] == ["admin", "manager", "user"]
    paths = {e["path"] for e in plan["matrix"]["entries"]}
    assert paths == {"/admin/users", "/items/{item_id}", "/profile"}


@pytest.mark.asyncio
async def test_create_plan_llm_disabled_503(async_client, session, monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_RBAC_MATRIX", "false")
    cfg.get_settings.cache_clear()
    try:
        project = await _project_with_spec(async_client, session)
        resp = await async_client.post(
            f"/projects/{project.id}/rbac/plans",
            json={"role_description": "Admins can do everything in the system."},
        )
        assert resp.status_code == 503
    finally:
        cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_approval_gate_and_transitions(async_client, session, rbac_llm):
    project = await _project_with_spec(async_client, session)
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans",
        json={"role_description": "Admins manage everything. Users see own items only."},
    )
    plan_id = resp.json()["id"]

    # Execute before approval -> 409.
    resp = await async_client.post(f"/rbac/plans/{plan_id}/execute")
    assert resp.status_code == 409

    # Approve -> 200; second approve -> 409.
    resp = await async_client.post(f"/rbac/plans/{plan_id}/approve")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"
    resp = await async_client.post(f"/rbac/plans/{plan_id}/approve")
    assert resp.status_code == 409

    # Editing an approved plan -> 409.
    resp = await async_client.put(
        f"/rbac/plans/{plan_id}/matrix", json={"matrix": {"roles": [], "entries": []}}
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_edit_matrix_while_proposed(async_client, session, rbac_llm):
    project = await _project_with_spec(async_client, session)
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans",
        json={"role_description": "Admins manage everything. Users see own items only."},
    )
    plan_id = resp.json()["id"]

    edited = {
        "roles": ["admin", "user"],
        "entries": [
            {
                "method": "GET",
                "path": "/admin/users",
                "expected_by_role": {"admin": "allow", "user": "allow"},
            }
        ],
    }
    resp = await async_client.put(f"/rbac/plans/{plan_id}/matrix", json={"matrix": edited})
    assert resp.status_code == 200, resp.text
    matrix = resp.json()["matrix"]
    assert matrix["roles"] == ["admin", "user"]
    assert matrix["entries"][0]["expected_by_role"] == {"admin": "allow", "user": "allow"}


@pytest.mark.asyncio
async def test_reject_flow(async_client, session, rbac_llm):
    project = await _project_with_spec(async_client, session)
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans",
        json={"role_description": "Admins manage everything. Users see own items only."},
    )
    plan_id = resp.json()["id"]
    resp = await async_client.post(f"/rbac/plans/{plan_id}/reject")
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    resp = await async_client.post(f"/rbac/plans/{plan_id}/execute")
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_execute_requires_authorized_project(async_client, session, rbac_llm):
    project = await _project_with_spec(async_client, session, authorized=False)
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans",
        json={"role_description": "Admins manage everything. Users see own items only."},
    )
    plan_id = resp.json()["id"]
    resp = await async_client.post(f"/rbac/plans/{plan_id}/approve")
    assert resp.status_code == 200
    resp = await async_client.post(f"/rbac/plans/{plan_id}/execute")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_and_get_plans(async_client, session, rbac_llm):
    project = await _project_with_spec(async_client, session)
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans",
        json={"role_description": "Admins manage everything. Users see own items only."},
    )
    plan_id = resp.json()["id"]

    resp = await async_client.get(f"/projects/{project.id}/rbac/plans")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.headers["x-total-count"] == "1"

    resp = await async_client.get(f"/rbac/plans/{plan_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == plan_id

    resp = await async_client.get("/rbac/plans/99999")
    assert resp.status_code == 404

    # Short descriptions are rejected.
    resp = await async_client.post(
        f"/projects/{project.id}/rbac/plans", json={"role_description": "short"}
    )
    assert resp.status_code == 422
