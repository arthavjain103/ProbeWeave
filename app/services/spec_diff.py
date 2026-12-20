"""Spec change detection.

Diffs two parsed OpenAPI specs (as produced by spec_parser.parse_spec)
and classifies endpoints as added, removed, or changed.
"""

from typing import Any


def diff_specs(
    old_spec: dict[str, Any], new_spec: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Diff two parsed specs.

    Returns a dict with keys:
        added:   endpoints in new but not old
        removed: endpoints in old but not new
        changed: endpoints in both but with different parameters or schemas

    Endpoints are identified by (method, path).
    """
    old_endpoints = old_spec.get("endpoints", []) or []
    new_endpoints = new_spec.get("endpoints", []) or []

    old_index = {(ep["method"], ep["path"]): ep for ep in old_endpoints}
    new_index = {(ep["method"], ep["path"]): ep for ep in new_endpoints}

    added = []
    removed = []
    changed = []

    for key, new_ep in new_index.items():
        if key not in old_index:
            added.append(new_ep)

    for key, old_ep in old_index.items():
        if key not in new_index:
            removed.append(old_ep)
        else:
            new_ep = new_index[key]
            if _endpoints_differ(old_ep, new_ep):
                changed.append(new_ep)

    return {"added": added, "removed": removed, "changed": changed}


def _endpoints_differ(old_ep: dict[str, Any], new_ep: dict[str, Any]) -> bool:
    """Return True if parameters or response schemas changed."""
    if _normalize_params(old_ep.get("parameters")) != _normalize_params(new_ep.get("parameters")):
        return True
    if _normalize_schemas(old_ep.get("response_schemas")) != _normalize_schemas(
        new_ep.get("response_schemas")
    ):
        return True
    if old_ep.get("request_body_schema") != new_ep.get("request_body_schema"):
        return True
    if old_ep.get("expected_status_codes") != new_ep.get("expected_status_codes"):
        return True
    return False


def _normalize_params(params: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not params:
        return []
    normalized = []
    for p in params:
        normalized.append(
            {
                "name": p.get("name"),
                "location": p.get("location"),
                "required": p.get("required", False),
                "schema": p.get("schema", {}),
            }
        )
    # Sort so order doesn't matter
    normalized.sort(key=lambda p: (p["location"] or "", p["name"] or ""))
    return normalized


def _normalize_schemas(schemas: dict[str, Any] | None) -> dict[str, Any]:
    if not schemas:
        return {}
    return {str(k): v for k, v in sorted(schemas.items())}
