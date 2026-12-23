"""Dynamic, OpenAPI-driven RBAC security checks (Phase 7).

Generates authentication, role-authorization, and ownership probes
from the spec endpoints plus an *approved* RBAC matrix, executes them
with the corresponding test-identity credentials, and emits candidate
findings. Candidates are confirmed only by deterministic replay —
the LLM's matrix is a test plan, never a verdict.

# SECURITY-REVIEW: fetches user-supplied URLs with role credentials;
callers must enforce project authorization + host allowlist first.
Credentials are used only for live requests, never stored in evidence.
"""

import hashlib
import re
from typing import Any

from app.core.redaction import sanitize_evidence
from app.services.rbac_matrix import normalize_role
from app.services.replay import replay_check
from app.services.security_checks import _redact_headers
from app.services.test_generator import generate_positive

CATEGORY_AUTH = "Broken Authentication"
CATEGORY_AUTHZ = "Broken Function Level Authorization"
CATEGORY_BOLA = "Broken Object Level Authorization"

_SENSITIVE_HEADER_NAMES = {"x-api-key", "api-key", "apikey", "cookie"}


def _fingerprint(category: str, endpoint: str, method: str, subject: str) -> str:
    raw = f"{category}:{endpoint}:{method.upper()}:{subject}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _auth_apply(identity: dict[str, Any], headers: dict[str, Any], query: dict[str, Any]) -> None:
    """Apply an identity's credential to headers/query (in place)."""
    credential = identity.get("credential") or ""
    auth_type = str(identity.get("auth_type") or "bearer").lower()
    if auth_type == "api_key_header":
        headers["X-API-Key"] = credential
    elif auth_type == "api_key_query":
        query["api_key"] = credential
    else:  # bearer (default)
        headers["Authorization"] = f"Bearer {credential}"


def _resolved_request(endpoint: dict[str, Any]) -> dict[str, Any]:
    """Build a valid request for an endpoint via the existing generator."""
    cases = generate_positive(endpoint)
    request_data = dict(cases[0]["request_data"]) if cases else {}
    path = str(request_data.get("path") or endpoint.get("path") or "/")
    # The generator resolves integer path params to 0; probe object id 1
    # instead so ownership/allow probes target a plausible object.
    for param in endpoint.get("parameters") or []:
        if not isinstance(param, dict):
            continue
        schema = param.get("schema") or {}
        if param.get("location") == "path" and schema.get("type") == "integer":
            path = re.sub(r"(?<=/)0(?=/|$)", "1", path, count=1)
    request_data["path"] = path
    request_data["query"] = dict(request_data.get("query") or {})
    request_data["headers"] = dict(request_data.get("headers") or {})
    return request_data


def _is_protected(endpoint: dict[str, Any], entry: dict[str, Any] | None) -> bool:
    if endpoint.get("security"):
        return True
    if entry:
        return any(
            v in ("deny", "own_only") for v in (entry.get("expected_by_role") or {}).values()
        )
    return False


def _make_probe(
    *,
    kind: str,
    method: str,
    template: str,
    request_data: dict[str, Any],
    role: str | None,
    identity: dict[str, Any] | None,
    expected: str,
) -> dict[str, Any]:
    headers = dict(request_data.get("headers") or {})
    query = dict(request_data.get("query") or {})
    if identity is not None:
        _auth_apply(identity, headers, query)
    return {
        "kind": kind,
        "method": method,
        "template": template,
        "path": str(request_data.get("path") or template),
        "query": query,
        "headers": headers,
        "body": request_data.get("body"),
        "role": role,
        "identity_name": identity.get("name") if identity else None,
        "expected": expected,
    }


def _ownership_roles(
    template: str,
    roles: list[str],
    expected_by_role: dict[str, Any],
    identity_by_role: dict[str, Any],
    skipped: dict[str, int],
) -> tuple[str, str] | None:
    """Return the (owner, other) own-only roles to probe, if applicable."""
    if "{" not in template:
        return None
    own_roles = [r for r in roles if expected_by_role.get(r) == "own_only"]
    if len(own_roles) == 1:
        skipped["ownership_single"] += 1
        return None
    if len(own_roles) < 2:
        return None
    if identity_by_role.get(own_roles[0]) is None or identity_by_role.get(own_roles[1]) is None:
        skipped["missing_identity"] += 1
        return None
    skipped["ownership_single"] += max(0, len(own_roles) - 2)
    return own_roles[0], own_roles[1]


def _endpoint_probes(
    endpoint: dict[str, Any],
    entry: dict[str, Any] | None,
    roles: list[str],
    identity_by_role: dict[str, Any],
    allow_non_get: bool,
    skipped: dict[str, int],
) -> list[dict[str, Any]]:
    method = str(endpoint.get("method", "GET")).upper()
    template = str(endpoint.get("path", ""))
    request_data = _resolved_request(endpoint)
    probes: list[dict[str, Any]] = []

    def add(kind: str, role: str | None, identity: Any, expected: str) -> None:
        probes.append(
            _make_probe(
                kind=kind,
                method=method,
                template=template,
                request_data=request_data,
                role=role,
                identity=identity,
                expected=expected,
            )
        )

    if _is_protected(endpoint, entry):
        add("auth", None, None, "unauthenticated_denied")
    if entry is None:
        return probes

    expected_by_role = entry.get("expected_by_role") or {}
    has_path_param = "{" in template
    ownership = _ownership_roles(template, roles, expected_by_role, identity_by_role, skipped)
    if ownership is not None:
        owner_role, other_role = ownership
        add("ownership_owner", owner_role, identity_by_role.get(owner_role), "own_only")
        add("ownership_other", other_role, identity_by_role.get(other_role), "deny_other_object")

    _role_probes(
        add=add,
        roles=roles,
        expected_by_role=expected_by_role,
        has_path_param=has_path_param,
        method=method,
        identity_by_role=identity_by_role,
        allow_non_get=allow_non_get,
        skipped=skipped,
    )
    return probes


def _role_probes(
    *,
    add: Any,
    roles: list[str],
    expected_by_role: dict[str, Any],
    has_path_param: bool,
    method: str,
    identity_by_role: dict[str, Any],
    allow_non_get: bool,
    skipped: dict[str, int],
) -> None:
    for role in roles:
        expected = expected_by_role.get(role, "unknown")
        if expected == "unknown":
            skipped["unknown"] += 1
            continue
        if expected == "own_only":
            if not has_path_param:
                expected = "allow"  # own profile-style endpoint, no object id
            else:
                continue  # handled (or skipped) by ownership probing above
        identity = identity_by_role.get(role)
        if identity is None:
            skipped["missing_identity"] += 1
            continue
        if method != "GET" and expected == "allow" and not allow_non_get:
            skipped["non_get"] += 1
            continue
        add("role", role, identity, expected)


def build_probes(
    endpoints: list[dict[str, Any]],
    matrix: dict[str, Any],
    identities: list[dict[str, Any]],
    allow_non_get: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Generate probes from endpoints + approved matrix (no HTTP calls).

    Returns (probes, skip_counts). Probe dicts carry live credentials
    internally and must never be serialized into evidence/reports.
    """
    identity_by_role = {
        normalize_role(str(i.get("name", ""))): i for i in identities if i.get("name")
    }
    entries_by_key = {
        (str(e.get("method", "")).upper(), str(e.get("path", ""))): e
        for e in matrix.get("entries") or []
        if isinstance(e, dict)
    }
    roles = [normalize_role(r) for r in matrix.get("roles") or []]
    skipped = {"unknown": 0, "missing_identity": 0, "non_get": 0, "ownership_single": 0}

    probes: list[dict[str, Any]] = []
    for endpoint in endpoints:
        key = (str(endpoint.get("method", "GET")).upper(), str(endpoint.get("path", "")))
        probes.extend(
            _endpoint_probes(
                endpoint,
                entries_by_key.get(key),
                roles,
                identity_by_role,
                allow_non_get,
                skipped,
            )
        )
    return probes, skipped


def _response_body(resp: Any) -> Any:
    try:
        return resp.json()
    except Exception:
        return resp.text[:500]


def _evidence(probe: dict[str, Any], resp: Any, base_url: str) -> dict[str, Any]:
    headers = dict(probe["headers"])
    if "Authorization" in headers:
        headers["Authorization"] = "[REDACTED]"
    for name in list(headers):
        if name.lower() in _SENSITIVE_HEADER_NAMES:
            headers[name] = "[REDACTED]"
    evidence = {
        "role": probe["role"],
        "identity": probe["identity_name"],
        "expected": probe["expected"],
        "actual_status": resp.status_code,
        "request": {
            "method": probe["method"],
            "url": base_url.rstrip("/") + probe["path"],
            "headers": _redact_headers(headers),
        },
        "response": {
            "status_code": resp.status_code,
            "headers": _redact_headers(dict(resp.headers)),
            "body": _response_body(resp),
        },
    }
    return sanitize_evidence(evidence)


def _candidate(
    probe: dict[str, Any],
    resp: Any,
    base_url: str,
    category: str,
    severity: str,
    steps: str,
) -> dict[str, Any]:
    subject = probe["role"] or "unauthenticated"
    return {
        "category": category,
        "severity": severity,
        "endpoint": probe["template"],
        "method": probe["method"],
        "evidence": _evidence(probe, resp, base_url),
        "reproduction_steps": steps,
        "fingerprint": _fingerprint(category, probe["template"], probe["method"], subject),
        "_probe": probe,
        "_actual_status": resp.status_code,
    }


def _evaluate(probe: dict[str, Any], resp: Any, base_url: str) -> dict[str, Any] | None:
    """Return a candidate finding dict if actual != expected, else None."""
    status = resp.status_code
    kind = probe["kind"]
    role = probe["role"] or "unauthenticated"

    if kind == "auth":
        if 200 <= status < 300:
            return _candidate(
                probe,
                resp,
                base_url,
                CATEGORY_AUTH,
                "high",
                f"1. Send {probe['method']} {probe['template']} with no credentials.\n"
                f"2. Observe {status} (expected 401/403).",
            )
        return None

    if kind == "role":
        expected = probe["expected"]
        if expected == "deny" and 200 <= status < 300:
            return _candidate(
                probe,
                resp,
                base_url,
                CATEGORY_AUTHZ,
                "high",
                f"1. Authenticate as role '{role}'.\n"
                f"2. {probe['method']} {probe['template']}.\n"
                f"3. Observe {status} (expected 403). Privilege escalation.",
            )
        if expected == "allow" and status in (401, 403):
            return _candidate(
                probe,
                resp,
                base_url,
                CATEGORY_AUTHZ,
                "medium",
                f"1. Authenticate as role '{role}' (expected allow).\n"
                f"2. {probe['method']} {probe['template']}.\n"
                f"3. Observe {status} (expected 2xx). Authorization mismatch.",
            )
        return None

    if kind == "ownership_other":
        if 200 <= status < 300:
            return _candidate(
                probe,
                resp,
                base_url,
                CATEGORY_BOLA,
                "critical",
                f"1. Object belongs to another identity.\n"
                f"2. Authenticate as role '{role}' and {probe['method']} {probe['template']}.\n"
                f"3. Observe {status} with the other identity's object (expected 403/404). BOLA.",
            )
        return None

    return None  # ownership_owner sanity probe never produces a finding


async def _send(client: Any, base_url: str, probe: dict[str, Any], timeout: float) -> Any:
    return await client.request(
        method=probe["method"],
        url=base_url.rstrip("/") + probe["path"],
        params=probe["query"] or None,
        headers=probe["headers"] or None,
        json=probe["body"],
        timeout=timeout,
        follow_redirects=False,
    )


async def _reproduces(
    client: Any, base_url: str, candidate: dict[str, Any], timeout: float
) -> bool:
    probe = candidate["_probe"]
    try:
        resp = await _send(client, base_url, probe, timeout)
    except Exception:
        return False
    actual = candidate["_actual_status"]
    if candidate["category"] == CATEGORY_AUTHZ and probe["expected"] == "allow":
        return resp.status_code in (401, 403) and resp.status_code == actual
    return 200 <= resp.status_code < 300


async def execute_rbac_probes(
    *,
    base_url: str,
    endpoints: list[dict[str, Any]],
    matrix: dict[str, Any],
    identities: list[dict[str, Any]],
    client: Any,
    allow_non_get: bool = False,
    timeout: float = 10.0,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Execute approved-matrix probes; return (candidates, summary).

    Each candidate gains "status": confirmed|unconfirmed|flaky from
    deterministic replay. Internal "_probe" data (with credentials)
    is attached for replay and must be stripped before persistence.
    """
    probes, skipped = build_probes(endpoints, matrix, identities, allow_non_get)
    candidates: list[dict[str, Any]] = []
    sent = 0
    for probe in probes:
        try:
            resp = await _send(client, base_url, probe, timeout)
        except Exception:
            continue
        sent += 1
        candidate = _evaluate(probe, resp, base_url)
        if candidate is None:
            continue

        async def _check(c=candidate) -> bool:
            return await _reproduces(client, base_url, c, timeout)

        candidate["status"] = await replay_check(_check)
        candidates.append(candidate)

    summary = {
        "probes_sent": sent,
        "skipped_unknown": skipped["unknown"],
        "skipped_missing_identity": skipped["missing_identity"],
        "skipped_non_get": skipped["non_get"],
        "skipped_ownership_single": skipped["ownership_single"],
        "candidates": len(candidates),
        "confirmed": sum(1 for c in candidates if c["status"] == "confirmed"),
        "unconfirmed": sum(1 for c in candidates if c["status"] == "unconfirmed"),
        "flaky": sum(1 for c in candidates if c["status"] == "flaky"),
    }
    return candidates, summary
