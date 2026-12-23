"""LLM-proposed RBAC role-permission matrices (Phase 7).

The LLM proposes expected permissions per (endpoint, role); a QA
engineer must review and approve the matrix before anything executes.
Unspecified permissions are always "unknown" — never guessed.
LLM output is validated against the actual spec endpoints: invented
endpoints are dropped, missing roles are filled as "unknown".

# SECURITY-REVIEW: sends endpoint metadata + QA role descriptions to an
LLM provider. Credentials are never included in prompts.
"""

import re
from typing import Any

from pydantic import BaseModel, Field

from app.core.redaction import sanitize_text

EXPECTED_VALUES = {"allow", "deny", "own_only", "unknown"}

_ALIASES = {
    "allowed": "allow",
    "denied": "deny",
    "own_profile_only": "own_only",
    "own_only": "own_only",
    "owner_only": "own_only",
    "owner": "own_only",
    "own": "own_only",
}

MATRIX_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["roles", "entries"],
    "properties": {
        "roles": {"type": "array"},
        "entries": {"type": "array"},
    },
}

_SYSTEM_PROMPT = (
    "You are a security test planner for API testing. Respond with JSON only. "
    "You must only use endpoints from the provided list — never invent endpoints. "
    "For each endpoint, decide the expected permission for every role using ONLY "
    "the QA role description. If the description does not specify a permission "
    'for a role on an endpoint, use "unknown" — never guess. Use "own_only" '
    "when a role may access only its own objects/profile. Your output is a "
    "proposed test plan for human review, not a security verdict."
)


class MatrixEntry(BaseModel):
    method: str
    path: str
    expected_by_role: dict[str, str] = Field(default_factory=dict)
    rationale: str = ""


class MatrixProposal(BaseModel):
    roles: list[str] = Field(default_factory=list)
    entries: list[MatrixEntry] = Field(default_factory=list)


def normalize_role(name: str) -> str:
    """Normalize a role name for matching against test identity names."""
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower()).strip("_")


def _normalize_expected(value: Any) -> str:
    normalized = re.sub(r"[\s\-]+", "_", str(value or "").strip().lower()).strip("_")
    normalized = _ALIASES.get(normalized, normalized)
    return normalized if normalized in EXPECTED_VALUES else "unknown"


def _merge_entries(
    entries: list[MatrixEntry],
    endpoint_keys: set[tuple[str, str]],
    roles: list[str],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Merge LLM entries per endpoint, dropping non-spec endpoints."""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in entries:
        key = (str(entry.method).upper(), str(entry.path))
        if key not in endpoint_keys:
            continue
        expected: dict[str, str] = {}
        for role_name, value in (entry.expected_by_role or {}).items():
            normalized_role = normalize_role(role_name)
            if not normalized_role:
                continue
            if normalized_role not in roles:
                roles.append(normalized_role)
            expected[normalized_role] = _normalize_expected(value)
        existing = merged.get(key)
        if existing is None:
            merged[key] = {
                "method": key[0],
                "path": key[1],
                "expected_by_role": expected,
                "rationale": sanitize_text(entry.rationale) or "",
            }
        else:
            existing["expected_by_role"].update(expected)
            if entry.rationale and not existing["rationale"]:
                existing["rationale"] = sanitize_text(entry.rationale) or ""
    return merged


def validate_matrix(raw: Any, endpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate/normalize a proposed matrix against real endpoints.

    - entries for endpoints not in the spec are dropped
    - roles are normalized; unknown role keys are collected as roles
    - missing (endpoint, role) cells become "unknown"
    - rationale text is sanitized
    """
    proposal = raw if isinstance(raw, MatrixProposal) else MatrixProposal.model_validate(raw)
    endpoint_keys = {
        (str(ep.get("method", "")).upper(), str(ep.get("path", ""))) for ep in endpoints
    }

    roles: list[str] = []
    for role in proposal.roles:
        normalized = normalize_role(role)
        if normalized and normalized not in roles:
            roles.append(normalized)

    merged = _merge_entries(proposal.entries, endpoint_keys, roles)

    entries = []
    for key in sorted(merged, key=lambda k: (k[1], k[0])):
        item = merged[key]
        item["expected_by_role"] = {
            role: item["expected_by_role"].get(role, "unknown") for role in roles
        }
        entries.append(item)
    return {"roles": roles, "entries": entries}


def _endpoint_summaries(endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summaries = []
    for ep in endpoints:
        params = []
        for p in ep.get("parameters") or []:
            if isinstance(p, dict):
                params.append(
                    {
                        "name": p.get("name"),
                        "in": p.get("location") or p.get("in"),
                        "required": bool(p.get("required")),
                    }
                )
        summaries.append(
            {
                "method": str(ep.get("method", "")).upper(),
                "path": ep.get("path", ""),
                "summary": sanitize_text(str(ep.get("summary") or "")) or "",
                "parameters": params,
                "has_request_body": ep.get("request_body_schema") is not None,
                "security": ep.get("security"),
            }
        )
    return summaries


class RbacMatrixService:
    """Propose RBAC matrices via the LLM gateway (proposals only)."""

    def __init__(self, gateway: Any):
        self.gateway = gateway

    async def propose(
        self,
        role_description: str,
        endpoints: list[dict[str, Any]],
        timeout: float | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        """Return a validated proposed matrix for the given endpoints."""
        from app.core.config import get_settings

        settings = get_settings()
        user_prompt = (
            "QA role description:\n"
            f"{role_description}\n\n"
            "API endpoints (use only these):\n"
            f"{_endpoint_summaries(endpoints)}\n\n"
            "Return JSON with shape: "
            '{"roles": ["role_name", ...], "entries": [{"method": "GET", '
            '"path": "/x", "expected_by_role": {"role_name": '
            '"allow|deny|own_only|unknown"}, "rationale": "..."}]}. '
            "Include an entry for every listed endpoint. "
            'Use "unknown" wherever the description is silent.'
        )
        result = await self.gateway.complete(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=MATRIX_JSON_SCHEMA,
            timeout=timeout if timeout is not None else float(settings.llm_timeout),
            max_retries=max_retries,
        )
        parsed = result.get("parsed")
        if not isinstance(parsed, dict):
            raise ValueError("LLM returned an invalid role-permission matrix")
        matrix = validate_matrix(parsed, endpoints)
        if not matrix["entries"]:
            raise ValueError("LLM matrix contained no entries matching the spec endpoints")
        return matrix
