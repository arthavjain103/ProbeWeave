"""Deterministic test case generation.

Generates test cases from parsed OpenAPI endpoints. Categories are
registered in CATEGORIES so new categories can be added later without
touching the runner or the API layer.

Categories:
    positive        - valid request built from the schema
    negative        - missing required params, wrong types, malformed body
    response_check  - expected status code and response JSON schema
    boundary        - values at or just beyond schema limits
"""

from typing import Any

from app.services.boundary_generator import generate_boundary


def generate_positive(endpoint: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate a positive (valid) test case for an endpoint."""
    params = endpoint.get("parameters", []) or []
    path = endpoint["path"]
    method = endpoint["method"]

    # Build path params: replace {param} with a placeholder value
    path_params = [p for p in params if p.get("location") == "path"]
    resolved_path = path
    request_params: dict[str, Any] = {}
    for p in path_params:
        name = p.get("name", "")
        schema = p.get("schema", {}) or {}
        resolved_path = resolved_path.replace("{" + name + "}", str(_example_value(schema)))
        request_params[name] = _example_value(schema)

    # Query params
    query_params = [p for p in params if p.get("location") == "query"]
    query: dict[str, Any] = {}
    for p in query_params:
        name = p.get("name", "")
        schema = p.get("schema", {}) or {}
        query[name] = _example_value(schema)

    # Header params
    header_params = [p for p in params if p.get("location") == "header"]
    headers: dict[str, Any] = {}
    for p in header_params:
        name = p.get("name", "")
        schema = p.get("schema", {}) or {}
        headers[name] = str(_example_value(schema))

    # Body
    body_schema = endpoint.get("request_body_schema")
    body: dict[str, Any] | None = None
    if body_schema:
        body = _example_object(body_schema)

    expected_status = (endpoint.get("expected_status_codes") or [200])[0]

    return [
        {
            "category": "positive",
            "description": f"{method} {path} — valid request",
            "request_data": {
                "method": method,
                "path": resolved_path,
                "query": query,
                "headers": headers,
                "body": body,
            },
            "expected_status": expected_status,
            "expected_schema": endpoint.get("response_schemas", {}).get(str(expected_status)),
        }
    ]


def generate_negative(endpoint: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate negative test cases: missing required, wrong type, malformed body."""
    cases: list[dict[str, Any]] = []
    params = endpoint.get("parameters", []) or []
    path = endpoint["path"]
    method = endpoint["method"]

    # Negative: missing required params
    required_params = [p for p in params if p.get("required")]
    for p in required_params[:3]:  # cap to avoid combinatorial explosion
        name = p.get("name", "")
        location = p.get("location", "query")
        cases.append(
            {
                "category": "negative",
                "description": (
                    f"{method} {path} — missing required {location} parameter '{name}'"
                ),
                "request_data": {
                    "method": method,
                    "path": path,
                    "query": {name: "present-but-will-be-omitted"} if location == "query" else {},
                    "headers": {name: "present-but-will-be-omitted"}
                    if location == "header"
                    else {},
                    "body": None,
                },
                "expected_status": 400,
                "expected_schema": None,
            }
        )

    # Negative: wrong type for a query param
    for p in params[:3]:
        name = p.get("name", "")
        location = p.get("location", "query")
        if location != "query":
            continue
        schema = p.get("schema", {}) or {}
        schema_type = schema.get("type", "string")
        wrong_value = _wrong_type_value(schema_type)
        cases.append(
            {
                "category": "negative",
                "description": (f"{method} {path} — wrong type for query parameter '{name}'"),
                "request_data": {
                    "method": method,
                    "path": path,
                    "query": {name: wrong_value},
                    "headers": {},
                    "body": None,
                },
                "expected_status": 400,
                "expected_schema": None,
            }
        )
        break  # one wrong-type case is enough

    # Negative: malformed body
    body_schema = endpoint.get("request_body_schema")
    if body_schema:
        cases.append(
            {
                "category": "negative",
                "description": f"{method} {path} — malformed request body",
                "request_data": {
                    "method": method,
                    "path": path,
                    "query": {},
                    "headers": {},
                    "body": {"__malformed__": True},
                },
                "expected_status": 400,
                "expected_schema": None,
            }
        )

    return cases


def generate_response_check(endpoint: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate a response-check test case (status + schema validation).

    This reuses the positive request but emphasizes response validation.
    """
    positive = generate_positive(endpoint)
    if not positive:
        return []
    case = dict(positive[0])
    case["category"] = "response_check"
    case["description"] = (
        f"{endpoint['method']} {endpoint['path']} — response status and schema check"
    )
    return [case]


def generate_all(endpoint: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate all test cases for an endpoint across all categories."""
    cases: list[dict[str, Any]] = []
    cases.extend(generate_positive(endpoint))
    cases.extend(generate_negative(endpoint))
    cases.extend(generate_response_check(endpoint))
    cases.extend(generate_boundary(endpoint))
    return cases


# --- helpers ---


def _example_value(schema: dict[str, Any]) -> Any:
    """Return an example value for a JSON schema."""
    schema_type = schema.get("type", "string")
    if schema_type == "integer":
        return schema.get("minimum", 0) or 0
    if schema_type == "number":
        return float(schema.get("minimum", 0.0) or 0.0)
    if schema_type == "boolean":
        return True
    if schema_type == "array":
        return []
    if schema_type == "object":
        return {}
    # string default
    enum = schema.get("enum")
    if enum:
        return enum[0]
    return "example"


def _wrong_type_value(schema_type: str) -> Any:
    """Return a value of the wrong type for negative testing."""
    if schema_type == "integer":
        return "not-an-integer"
    if schema_type == "number":
        return "not-a-number"
    if schema_type == "boolean":
        return "not-a-boolean"
    if schema_type == "array":
        return "not-an-array"
    if schema_type == "object":
        return "not-an-object"
    return 12345  # wrong type for a string


def _example_object(schema: dict[str, Any]) -> dict[str, Any]:
    """Build an example object from a JSON schema."""
    if not isinstance(schema, dict):
        return {}
    properties = schema.get("properties", {}) or {}
    required = schema.get("required", []) or []
    obj: dict[str, Any] = {}
    for prop_name, prop_schema in properties.items():
        if prop_name in required:
            obj[prop_name] = _example_value(prop_schema or {})
    return obj


# --- category registry ---

CATEGORIES: dict[str, callable] = {
    "positive": generate_positive,
    "negative": generate_negative,
    "response_check": generate_response_check,
    "boundary": generate_boundary,
}

__all__ = [
    "generate_all",
    "generate_positive",
    "generate_negative",
    "generate_response_check",
    "generate_boundary",
    "CATEGORIES",
]
