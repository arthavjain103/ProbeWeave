"""Tests for the LLM RBAC matrix service + spec security parsing (Phase 7)."""

import json

import pytest
from app.core.llm_gateway import FakeProvider, LLMGateway
from app.services.rbac_matrix import RbacMatrixService, normalize_role, validate_matrix
from app.services.spec_parser import parse_spec

ENDPOINTS = [
    {"method": "GET", "path": "/users", "parameters": [], "security": [{"BearerAuth": []}]},
    {"method": "POST", "path": "/users", "parameters": []},
    {"method": "DELETE", "path": "/users/{id}", "parameters": []},
    {"method": "GET", "path": "/users/{id}", "parameters": []},
]


def test_validate_matrix_drops_invented_and_fills_unknown():
    raw = {
        "roles": ["Admin", "Manager", "Regular User"],
        "entries": [
            {
                "method": "get",
                "path": "/users",
                "expected_by_role": {"Admin": "allow", "Manager": "allowed"},
                "rationale": "listed as viewable",
            },
            {
                "method": "DELETE",
                "path": "/users/{id}",
                "expected_by_role": {"admin": "allow", "manager": "denied", "regular user": "deny"},
            },
            {
                "method": "GET",
                "path": "/users/{id}",
                "expected_by_role": {
                    "admin": "allow",
                    "manager": "allow",
                    "regular user": "own profile only",
                },
            },
            {
                "method": "GET",
                "path": "/does-not-exist",
                "expected_by_role": {"admin": "allow"},
            },
        ],
    }
    matrix = validate_matrix(raw, ENDPOINTS)
    assert matrix["roles"] == ["admin", "manager", "regular_user"]
    paths = {(e["method"], e["path"]) for e in matrix["entries"]}
    assert paths == {("GET", "/users"), ("DELETE", "/users/{id}"), ("GET", "/users/{id}")}
    by_key = {(e["method"], e["path"]): e for e in matrix["entries"]}
    # Regular user unspecified for GET /users -> unknown, never guessed.
    assert by_key[("GET", "/users")]["expected_by_role"] == {
        "admin": "allow",
        "manager": "allow",
        "regular_user": "unknown",
    }
    # Aliases normalized.
    assert by_key[("DELETE", "/users/{id}")]["expected_by_role"]["manager"] == "deny"
    assert by_key[("GET", "/users/{id}")]["expected_by_role"]["regular_user"] == "own_only"


def test_normalize_role():
    assert normalize_role("Regular User") == "regular_user"
    assert normalize_role("  Admin ") == "admin"
    assert normalize_role("team-lead") == "team_lead"


@pytest.mark.asyncio
async def test_service_proposes_matrix_with_fake_llm():
    proposal = {
        "roles": ["admin", "user"],
        "entries": [
            {
                "method": "POST",
                "path": "/users",
                "expected_by_role": {"admin": "allow"},
                "rationale": "Bearer abcdefghijklmnopqrstuvwxyz0123456789 admin only",
            },
            {"method": "GET", "path": "/nope", "expected_by_role": {"admin": "allow"}},
        ],
    }
    gateway = LLMGateway(
        provider=FakeProvider(responses=[json.dumps(proposal)]), token_budget=100000
    )
    service = RbacMatrixService(gateway)
    matrix = await service.propose("Admins can create users.", ENDPOINTS)
    assert matrix["roles"] == ["admin", "user"]
    assert len(matrix["entries"]) == 1
    entry = matrix["entries"][0]
    assert entry["expected_by_role"] == {"admin": "allow", "user": "unknown"}
    # Rationale tokens are redacted before storage.
    assert "abcdefghijklmnopqrstuvwxyz0123456789" not in entry["rationale"]


@pytest.mark.asyncio
async def test_service_rejects_invalid_llm_output():
    gateway = LLMGateway(provider=FakeProvider(responses=["{}"]), token_budget=100000)
    service = RbacMatrixService(gateway)
    with pytest.raises(ValueError, match="invalid"):
        await service.propose("Admins can create users.", ENDPOINTS)


def test_parse_spec_captures_security_requirements():
    spec = """
openapi: 3.0.0
info:
  title: T
  version: '1'
security:
  - BearerAuth: []
paths:
  /protected:
    get:
      responses:
        '200':
          description: OK
  /public:
    get:
      security: []
      responses:
        '200':
          description: OK
  /own:
    get:
      security:
        - ApiKeyAuth: []
      responses:
        '200':
          description: OK
"""
    parsed = parse_spec(spec)
    by_path = {e["path"]: e for e in parsed["endpoints"]}
    assert by_path["/protected"]["security"] == [{"BearerAuth": []}]
    assert by_path["/public"]["security"] == []
    assert by_path["/own"]["security"] == [{"ApiKeyAuth": []}]
