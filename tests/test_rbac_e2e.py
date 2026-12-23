"""End-to-end RBAC flow against the demo API (Phase 7).

Flow: upload spec -> LLM proposes matrix (fake) -> QA approves ->
execute -> replay-confirmed findings with role/expected/actual
evidence and no credentials anywhere. Runs in vulnerable and fixed
demo modes.
"""

import json
import os
import subprocess
import time
from contextlib import contextmanager

import app.core.config as cfg
import httpx
import pytest
from app.core.llm_gateway import FakeProvider, LLMGateway
from cryptography.fernet import Fernet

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


def _matrix(include_items: bool) -> dict:
    entries = [
        {
            "method": "GET",
            "path": "/admin/users",
            "expected_by_role": {"admin": "allow", "manager": "deny", "user": "deny"},
        },
        {
            "method": "GET",
            "path": "/profile",
            "expected_by_role": {"admin": "allow", "manager": "allow", "user": "allow"},
        },
    ]
    if include_items:
        entries.append(
            {
                "method": "GET",
                "path": "/items/{item_id}",
                "expected_by_role": {
                    "admin": "allow",
                    "manager": "own_only",
                    "user": "own_only",
                },
            }
        )
    return {"roles": ["admin", "manager", "user"], "entries": entries}


@contextmanager
def _demo_server(port: int, fixed: bool):
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DEMO_FIXED_MODE": "true" if fixed else "false"}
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
        yield base_url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.fixture
def rbac_env(monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_RBAC_MATRIX", "true")
    monkeypatch.setenv("ALLOWED_HOSTS", "localhost,127.0.0.1")
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    cfg.get_settings.cache_clear()
    yield
    cfg.get_settings.cache_clear()


async def _run_flow(async_client, base_url: str, include_items: bool) -> dict:
    """Full flow; returns execute summary. Caller wraps with monkeypatched gateway."""
    resp = await async_client.post(
        "/projects",
        json={"name": "RBAC E2E", "base_url": base_url, "authorized": True},
    )
    assert resp.status_code == 201, resp.text
    project_id = resp.json()["id"]

    for name, token in [
        ("admin", "demo-token-admin"),
        ("manager", "demo-token-user-b"),
        ("user", "demo-token-user-a"),
    ]:
        resp = await async_client.post(
            f"/projects/{project_id}/identities",
            json={"name": name, "auth_type": "bearer", "credential": token},
        )
        assert resp.status_code == 201, resp.text

    resp = await async_client.post(
        f"/projects/{project_id}/specs",
        files={"file": ("spec.yaml", SPEC_YAML, "application/yaml")},
    )
    assert resp.status_code == 201, resp.text

    resp = await async_client.post(
        f"/projects/{project_id}/rbac/plans",
        json={
            "role_description": (
                "Admins manage everything. Managers and regular users cannot "
                "use admin endpoints. Managers and users can only access "
                "their own items."
            )
        },
    )
    assert resp.status_code == 201, resp.text
    plan_id = resp.json()["id"]
    assert resp.json()["status"] == "proposed"

    resp = await async_client.post(f"/rbac/plans/{plan_id}/approve")
    assert resp.status_code == 200, resp.text

    resp = await async_client.post(f"/rbac/plans/{plan_id}/execute")
    assert resp.status_code == 200, resp.text
    summary = resp.json()
    summary["_project_id"] = project_id
    summary["_plan_id"] = plan_id
    return summary


@pytest.mark.asyncio
async def test_rbac_e2e_vulnerable_confirms_findings(async_client, session, rbac_env, monkeypatch):
    monkeypatch.setattr(
        "app.api.rbac._build_gateway",
        lambda: LLMGateway(
            provider=FakeProvider(responses=[json.dumps(_matrix(include_items=True))]),
            token_budget=100000,
        ),
    )
    with _demo_server(18003, fixed=False) as base_url:
        summary = await _run_flow(async_client, base_url, include_items=True)

    assert summary["confirmed"] >= 3, summary

    resp = await async_client.get(f"/security/findings?project_id={summary['_project_id']}")
    assert resp.status_code == 200
    findings = resp.json()
    categories = {f["category"] for f in findings if f["status"] == "confirmed"}
    assert "Broken Authentication" in categories
    assert "Broken Function Level Authorization" in categories
    assert "Broken Object Level Authorization" in categories
    # No credential material anywhere in findings output.
    assert "demo-token" not in resp.text

    # Detail evidence carries role/expected/actual and stays redacted.
    bola = next(f for f in findings if f["category"] == "Broken Object Level Authorization")
    resp = await async_client.get(f"/security/findings/{bola['id']}")
    assert resp.status_code == 200, resp.text
    evidence = resp.json()["evidence"]
    assert evidence["expected"] == "deny_other_object"
    assert evidence["role"] in ("manager", "user")
    assert evidence["actual_status"] == 200
    assert "demo-token" not in resp.text

    # Plan ends in executed state.
    resp = await async_client.get(f"/rbac/plans/{summary['_plan_id']}")
    assert resp.json()["status"] == "executed"


@pytest.mark.asyncio
async def test_rbac_e2e_fixed_mode_no_findings(async_client, session, rbac_env, monkeypatch):
    monkeypatch.setattr(
        "app.api.rbac._build_gateway",
        lambda: LLMGateway(
            provider=FakeProvider(responses=[json.dumps(_matrix(include_items=False))]),
            token_budget=100000,
        ),
    )
    with _demo_server(18004, fixed=True) as base_url:
        summary = await _run_flow(async_client, base_url, include_items=False)

    assert summary["candidates"] == 0, summary
    assert summary["confirmed"] == 0
