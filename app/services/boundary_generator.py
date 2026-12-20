"""Boundary test case generation.

Deterministic, schema-driven boundary values. Only generates a case when
the schema actually defines the bound.

Categories:
    boundary  - values at or just beyond schema limits
"""

from typing import Any


def generate_boundary(endpoint: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate boundary test cases for an endpoint.

    Covers parameters (path/query/header) and request body properties.
    Only emits a case when the schema defines the relevant bound.
    """
    cases: list[dict[str, Any]] = []
    method = endpoint["method"]
    path = endpoint["path"]

    for param in endpoint.get("parameters", []) or []:
        cases.extend(_boundary_for_param(method, path, param))

    body_schema = endpoint.get("request_body_schema")
    if isinstance(body_schema, dict):
        cases.extend(_boundary_for_body(method, path, body_schema))

    return cases


# --- per-parameter boundary ---


def _boundary_for_param(method: str, path: str, param: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate boundary cases for a single parameter."""
    schema = param.get("schema", {}) or {}
    schema_type = schema.get("type", "string")
    name = param.get("name", "")
    location = param.get("location", "query")

    cases: list[dict[str, Any]] = []

    if schema_type == "string":
        cases.extend(_string_boundary(method, path, name, location, schema))
    elif schema_type in ("integer", "number"):
        cases.extend(_number_boundary(method, path, name, location, schema))
    elif schema_type == "array":
        cases.extend(_array_boundary(method, path, name, location, schema))

    if "enum" in schema:
        cases.append(_enum_case(method, path, name, location, schema))

    return cases


def _string_boundary(
    method: str, path: str, name: str, location: str, schema: dict[str, Any]
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    min_len = schema.get("minLength")
    max_len = schema.get("maxLength")

    if min_len is not None:
        # Empty string (below minLength) — only if minLength > 0
        if min_len > 0:
            cases.append(
                _case(
                    method,
                    path,
                    name,
                    location,
                    "",
                    (
                        f"{method} {path} — boundary: empty string for '{name}' "
                        f"(below minLength {min_len})"
                    ),
                    400,
                )
            )
        # minLength value
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                "x" * min_len,
                f"{method} {path} — boundary: minLength {min_len} for '{name}'",
                200,
            )
        )

    if max_len is not None:
        # maxLength value
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                "x" * max_len,
                f"{method} {path} — boundary: maxLength {max_len} for '{name}'",
                200,
            )
        )
        # maxLength + 1 (over max)
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                "x" * (max_len + 1),
                f"{method} {path} — boundary: maxLength+1 for '{name}'",
                400,
            )
        )

    return cases


def _number_boundary(
    method: str, path: str, name: str, location: str, schema: dict[str, Any]
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    minimum = schema.get("minimum")
    maximum = schema.get("maximum")

    if minimum is not None:
        # minimum value
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                minimum,
                f"{method} {path} — boundary: minimum {minimum} for '{name}'",
                200,
            )
        )
        # just below minimum
        below = _just_below(minimum)
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                below,
                f"{method} {path} — boundary: below minimum for '{name}'",
                400,
            )
        )

    if maximum is not None:
        # maximum value
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                maximum,
                f"{method} {path} — boundary: maximum {maximum} for '{name}'",
                200,
            )
        )
        # just above maximum
        above = _just_above(maximum)
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                above,
                f"{method} {path} — boundary: above maximum for '{name}'",
                400,
            )
        )

    return cases


def _array_boundary(
    method: str, path: str, name: str, location: str, schema: dict[str, Any]
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    min_items = schema.get("minItems")
    max_items = schema.get("maxItems")

    if min_items is not None:
        # empty array (below minItems)
        if min_items > 0:
            cases.append(
                _case(
                    method,
                    path,
                    name,
                    location,
                    [],
                    (
                        f"{method} {path} — boundary: empty array for '{name}' "
                        f"(below minItems {min_items})"
                    ),
                    400,
                )
            )
        # minItems
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                ["item"] * min_items,
                f"{method} {path} — boundary: minItems {min_items} for '{name}'",
                200,
            )
        )

    if max_items is not None:
        # maxItems
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                ["item"] * max_items,
                f"{method} {path} — boundary: maxItems {max_items} for '{name}'",
                200,
            )
        )
        # maxItems + 1
        cases.append(
            _case(
                method,
                path,
                name,
                location,
                ["item"] * (max_items + 1),
                f"{method} {path} — boundary: maxItems+1 for '{name}'",
                400,
            )
        )

    return cases


def _enum_case(
    method: str, path: str, name: str, location: str, schema: dict[str, Any]
) -> dict[str, Any]:
    enum = schema.get("enum", [])
    valid = enum[0] if enum else None
    return _case(
        method,
        path,
        name,
        location,
        valid,
        f"{method} {path} — boundary: enum valid value for '{name}'",
        200,
    )


# --- request body boundary ---


def _boundary_for_body(method: str, path: str, schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate boundary cases for request body schema properties."""
    cases: list[dict[str, Any]] = []
    properties = schema.get("properties", {}) or {}
    required = schema.get("required", []) or []

    for prop_name, prop_schema in properties.items():
        if not isinstance(prop_schema, dict):
            continue
        prop_type = prop_schema.get("type", "string")

        if prop_type == "string":
            cases.extend(_string_boundary_body(method, path, prop_name, prop_schema, required))
        elif prop_type in ("integer", "number"):
            cases.extend(_number_boundary_body(method, path, prop_name, prop_schema, required))
        elif prop_type == "array":
            cases.extend(_array_boundary_body(method, path, prop_name, prop_schema, required))

        if "enum" in prop_schema:
            cases.append(_enum_case_body(method, path, prop_name, prop_schema, required))

    return cases


def _string_boundary_body(
    method: str, path: str, name: str, schema: dict[str, Any], required: list[str]
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    min_len = schema.get("minLength")
    max_len = schema.get("maxLength")

    if min_len is not None and min_len > 0:
        cases.append(
            _body_case(
                method,
                path,
                name,
                "",
                (
                    f"{method} {path} — boundary: empty body field '{name}' "
                    f"(below minLength {min_len})"
                ),
                400,
                required,
            )
        )
    if min_len is not None:
        cases.append(
            _body_case(
                method,
                path,
                name,
                "x" * min_len,
                f"{method} {path} — boundary: minLength {min_len} for body field '{name}'",
                200,
                required,
            )
        )
    if max_len is not None:
        cases.append(
            _body_case(
                method,
                path,
                name,
                "x" * max_len,
                f"{method} {path} — boundary: maxLength {max_len} for body field '{name}'",
                200,
                required,
            )
        )
        cases.append(
            _body_case(
                method,
                path,
                name,
                "x" * (max_len + 1),
                f"{method} {path} — boundary: maxLength+1 for body field '{name}'",
                400,
                required,
            )
        )
    return cases


def _number_boundary_body(
    method: str, path: str, name: str, schema: dict[str, Any], required: list[str]
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    minimum = schema.get("minimum")
    maximum = schema.get("maximum")

    if minimum is not None:
        cases.append(
            _body_case(
                method,
                path,
                name,
                minimum,
                f"{method} {path} — boundary: minimum {minimum} for body field '{name}'",
                200,
                required,
            )
        )
        cases.append(
            _body_case(
                method,
                path,
                name,
                _just_below(minimum),
                f"{method} {path} — boundary: below minimum for body field '{name}'",
                400,
                required,
            )
        )
    if maximum is not None:
        cases.append(
            _body_case(
                method,
                path,
                name,
                maximum,
                f"{method} {path} — boundary: maximum {maximum} for body field '{name}'",
                200,
                required,
            )
        )
        cases.append(
            _body_case(
                method,
                path,
                name,
                _just_above(maximum),
                f"{method} {path} — boundary: above maximum for body field '{name}'",
                400,
                required,
            )
        )
    return cases


def _array_boundary_body(
    method: str, path: str, name: str, schema: dict[str, Any], required: list[str]
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    min_items = schema.get("minItems")
    max_items = schema.get("maxItems")

    if min_items is not None and min_items > 0:
        cases.append(
            _body_case(
                method,
                path,
                name,
                [],
                (
                    f"{method} {path} — boundary: empty body array '{name}' "
                    f"(below minItems {min_items})"
                ),
                400,
                required,
            )
        )
    if min_items is not None:
        cases.append(
            _body_case(
                method,
                path,
                name,
                ["item"] * min_items,
                f"{method} {path} — boundary: minItems {min_items} for body array '{name}'",
                200,
                required,
            )
        )
    if max_items is not None:
        cases.append(
            _body_case(
                method,
                path,
                name,
                ["item"] * max_items,
                f"{method} {path} — boundary: maxItems {max_items} for body array '{name}'",
                200,
                required,
            )
        )
        cases.append(
            _body_case(
                method,
                path,
                name,
                ["item"] * (max_items + 1),
                f"{method} {path} — boundary: maxItems+1 for body array '{name}'",
                400,
                required,
            )
        )
    return cases


def _enum_case_body(
    method: str, path: str, name: str, schema: dict[str, Any], required: list[str]
) -> dict[str, Any]:
    enum = schema.get("enum", [])
    valid = enum[0] if enum else None
    return _body_case(
        method,
        path,
        name,
        valid,
        f"{method} {path} — boundary: enum valid value for body field '{name}'",
        200,
        required,
    )


# --- helpers ---


def _case(
    method: str,
    path: str,
    name: str,
    location: str,
    value: Any,
    description: str,
    expected_status: int,
) -> dict[str, Any]:
    request_data: dict[str, Any] = {
        "method": method,
        "path": path,
        "query": {},
        "headers": {},
        "body": None,
    }
    if location == "query":
        request_data["query"] = {name: value}
    elif location == "header":
        request_data["headers"] = {name: str(value)}
    elif location == "path":
        request_data["path"] = path.replace("{" + name + "}", str(value))
    return {
        "category": "boundary",
        "description": description,
        "request_data": request_data,
        "expected_status": expected_status,
        "expected_schema": None,
    }


def _body_case(
    method: str,
    path: str,
    name: str,
    value: Any,
    description: str,
    expected_status: int,
    required: list[str],
) -> dict[str, Any]:
    body: dict[str, Any] = {}
    if name in required:
        body[name] = value
    return {
        "category": "boundary",
        "description": description,
        "request_data": {
            "method": method,
            "path": path,
            "query": {},
            "headers": {},
            "body": body or None,
        },
        "expected_status": expected_status,
        "expected_schema": None,
    }


def _just_below(value: Any) -> Any:
    """Return a value just below the given numeric bound."""
    if isinstance(value, float) or isinstance(value, int):
        if isinstance(value, float):
            return value - 0.1
        return value - 1
    return value


def _just_above(value: Any) -> Any:
    """Return a value just above the given numeric bound."""
    if isinstance(value, float) or isinstance(value, int):
        if isinstance(value, float):
            return value + 0.1
        return value + 1
    return value


# --- category registry ---

CATEGORIES: dict[str, callable] = {
    "boundary": generate_boundary,
}

__all__ = ["generate_boundary", "CATEGORIES"]
