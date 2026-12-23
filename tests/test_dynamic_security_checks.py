"""Tests for dynamic RBAC probe generation + execution (Phase 7)."""

import importlib
import os

import pytest
from app.services.dynamic_security_checks import build_probes, execute_rbac_probes
from httpx import ASGITransport, AsyncClient

ENDPOINTS = [
    {
        "method": "GET",
        "path": "/admin/users",
        "parameters": [],
        "request_body_schema": None,
        "security": [{"BearerAuth": []}],
    },
    {
        "method": "GET",
        "path": "/items/{item_id}",
        "parameters": [
            {"name": "item_id", "location": "path", "required": True, "schema": {"type": "integer"}}
        ],
        "request_body_schema": None,
        "security": [{"BearerAuth": []}],
    },
    {
        "method": "POST",
        "path": "/users",
        "parameters": [],
        "request_body_schema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
        "security": [{"BearerAuth": []}],
    },
    {
        "method": "GET",
        "path": "/public",
        "parameters": [],
        "request_body_schema": None,
        "security": None,
    },
]

MATRIX = {
    "roles": ["admin", "manager", "user", "auditor"],
    "entries": [
        {
            "method": "GET",
            "path": "/admin/users",
            "expected_by_role": {
                "admin": "allow",
                "manager": "deny",
                "user": "deny",
                "auditor": "deny",
            },
        },
        {
            "method": "GET",
            "path": "/items/{item_id}",
            "expected_by_role": {
                "admin": "allow",
                "manager": "own_only",
                "user": "own_only",
                "auditor": "unknown",
            },
        },
        {
            "method": "POST",
            "path": "/users",
            "expected_by_role": {
                "admin": "allow",
                "manager": "unknown",
                "user": "deny",
                "auditor": "unknown",
            },
        },
    ],
}

IDENTITIES = [
    {"name": "admin", "auth_type": "bearer", "credential": "tok-admin"},
    {"name": "manager", "auth_type": "bearer", "credential": "tok-manager"},
    {"name": "user", "auth_type": "bearer", "credential": "tok-user"},
    # auditor intentionally has no identity configured
]


def test_build_probes_generates_expected_probes():
    probes, skipped = build_probes(ENDPOINTS, MATRIX, IDENTITIES, allow_non_get=False)

    auth_probes = [p for p in probes if p["kind"] == "auth"]
    assert {p["template"] for p in auth_probes} == {"/admin/users", "/items/{item_id}", "/users"}

    role_probes = {
        (p["role"], p["method"], p["template"]): p for p in probes if p["kind"] == "role"
    }
    assert role_probes[("admin", "GET", "/admin/users")]["expected"] == "allow"
    assert role_probes[("manager", "GET", "/admin/users")]["expected"] == "deny"
    assert role_probes[("user", "GET", "/admin/users")]["expected"] == "deny"
    # POST deny probe runs despite non-GET (approved-plan policy).
    assert role_probes[("user", "POST", "/users")]["expected"] == "deny"
    # POST allow probe skipped without allow_non_get.
    assert ("admin", "POST", "/users") not in role_probes
    assert role_probes[("admin", "GET", "/items/{item_id}")]["path"] == "/items/1"

    ownership = [p for p in probes if p["kind"].startswith("ownership")]
    assert {(p["kind"], p["role"]) for p in ownership} == {
        ("ownership_owner", "manager"),
        ("ownership_other", "user"),
    }

    # Credentials applied to role probes.
    assert role_probes[("manager", "GET", "/admin/users")]["headers"]["Authorization"] == (
        "Bearer tok-manager"
    )

    assert skipped == {
        "unknown": 3,
        "missing_identity": 1,
        "non_get": 1,
        "ownership_single": 0,
    }


def test_build_probes_allow_non_get_includes_allow_probe():
    probes, skipped = build_probes(ENDPOINTS, MATRIX, IDENTITIES, allow_non_get=True)
    assert any(
        p["kind"] == "role" and p["role"] == "admin" and p["method"] == "POST" for p in probes
    )
    assert skipped["non_get"] == 0


def _demo_client(fixed_mode: bool) -> AsyncClient:
    os.environ["DEMO_FIXED_MODE"] = "true" if fixed_mode else "false"
    import app.demo.main as demo

    importlib.reload(demo)
    return AsyncClient(transport=ASGITransport(app=demo.app), base_url="http://testserver")


@pytest.mark.asyncio
async def test_execute_detects_privilege_escalation_vulnerable():
    endpoints = [
        {
            "method": "GET",
            "path": "/admin/users",
            "parameters": [],
            "request_body_schema": None,
            "security": [{"BearerAuth": []}],
        }
    ]
    matrix = {
        "roles": ["admin", "user"],
        "entries": [
            {
                "method": "GET",
                "path": "/admin/users",
                "expected_by_role": {"admin": "allow", "user": "deny"},
            }
        ],
    }
    identities = [
        {"name": "admin", "auth_type": "bearer", "credential": "demo-token-admin"},
        {"name": "user", "auth_type": "bearer", "credential": "demo-token-user-a"},
    ]
    async with _demo_client(fixed_mode=False) as client:
        candidates, summary = await execute_rbac_probes(
            base_url="http://testserver",
            endpoints=endpoints,
            matrix=matrix,
            identities=identities,
            client=client,
        )
    categories = {(c["category"], c["evidence"]["role"]) for c in candidates}
    # Unauthenticated + denied-role access both succeed on the vulnerable demo.
    assert ("Broken Authentication", None) in categories
    assert ("Broken Function Level Authorization", "user") in categories
    assert summary["confirmed"] >= 2
    for candidate in candidates:
        assert candidate["status"] == "confirmed"
        assert "demo-token" not in str(candidate["evidence"])


@pytest.mark.asyncio
async def test_execute_no_findings_when_fixed():
    endpoints = [
        {
            "method": "GET",
            "path": "/admin/users",
            "parameters": [],
            "request_body_schema": None,
            "security": [{"BearerAuth": []}],
        }
    ]
    matrix = {
        "roles": ["admin", "user"],
        "entries": [
            {
                "method": "GET",
                "path": "/admin/users",
                "expected_by_role": {"admin": "allow", "user": "deny"},
            }
        ],
    }
    identities = [
        {"name": "admin", "auth_type": "bearer", "credential": "demo-token-admin"},
        {"name": "user", "auth_type": "bearer", "credential": "demo-token-user-a"},
    ]
    async with _demo_client(fixed_mode=True) as client:
        candidates, summary = await execute_rbac_probes(
            base_url="http://testserver",
            endpoints=endpoints,
            matrix=matrix,
            identities=identities,
            client=client,
        )
    assert candidates == []
    assert summary["confirmed"] == 0
