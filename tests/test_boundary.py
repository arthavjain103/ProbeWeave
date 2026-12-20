"""Tests for boundary test case generation."""

from app.services.boundary_generator import CATEGORIES as BOUNDARY_CATEGORIES
from app.services.boundary_generator import generate_boundary


def make_param(
    name: str,
    location: str = "query",
    required: bool = False,
    schema: dict | None = None,
) -> dict:
    return {
        "name": name,
        "location": location,
        "required": required,
        "schema": schema or {},
    }


def make_endpoint(
    method: str = "GET",
    path: str = "/items",
    parameters: list[dict] | None = None,
    request_body_schema: dict | None = None,
) -> dict:
    return {
        "method": method,
        "path": path,
        "parameters": parameters or [],
        "request_body_schema": request_body_schema,
        "response_schemas": {},
        "expected_status_codes": [200],
    }


def test_boundary_string_min_length():
    """minLength generates empty (below min) and minLength (at min)."""
    ep = make_endpoint(
        parameters=[make_param("name", "query", False, {"type": "string", "minLength": 3})]
    )
    cases = generate_boundary(ep)
    string_cases = [c for c in cases if "string" in c["description"].lower()]
    # empty string (below minLength) and minLength value
    descriptions = {c["description"] for c in string_cases}
    assert any("empty" in d.lower() for d in descriptions)
    assert any("minLength" in d for d in descriptions)


def test_boundary_string_max_length():
    """maxLength generates maxLength and maxLength+1 (over max)."""
    ep = make_endpoint(
        parameters=[make_param("name", "query", False, {"type": "string", "maxLength": 5})]
    )
    cases = generate_boundary(ep)
    descriptions = {c["description"] for c in cases}
    assert any("maxLength" in d for d in descriptions)
    assert any("maxLength+1" in d or "above max" in d.lower() for d in descriptions)


def test_boundary_string_empty_when_no_bounds():
    """A string schema with no length bounds produces no boundary case."""
    ep = make_endpoint(parameters=[make_param("name", "query", False, {"type": "string"})])
    cases = generate_boundary(ep)
    assert cases == []


def test_boundary_number_minimum():
    """minimum generates minimum and just below minimum."""
    ep = make_endpoint(
        parameters=[make_param("age", "query", False, {"type": "integer", "minimum": 18})]
    )
    cases = generate_boundary(ep)
    descriptions = {c["description"] for c in cases}
    assert any("minimum" in d for d in descriptions)
    assert any("below" in d.lower() for d in descriptions)


def test_boundary_number_maximum():
    """maximum generates maximum and just above maximum."""
    ep = make_endpoint(
        parameters=[make_param("score", "query", False, {"type": "number", "maximum": 100})]
    )
    cases = generate_boundary(ep)
    descriptions = {c["description"] for c in cases}
    assert any("maximum" in d for d in descriptions)
    assert any("above" in d.lower() for d in descriptions)


def test_boundary_number_no_bounds():
    """A number schema with no bounds produces no boundary case."""
    ep = make_endpoint(parameters=[make_param("x", "query", False, {"type": "number"})])
    cases = generate_boundary(ep)
    assert cases == []


def test_boundary_array_min_items():
    """minItems generates empty (below min) and minItems."""
    ep = make_endpoint(
        parameters=[make_param("tags", "query", False, {"type": "array", "minItems": 2})]
    )
    cases = generate_boundary(ep)
    descriptions = {c["description"] for c in cases}
    assert any("empty" in d.lower() or "minItems" in d for d in descriptions)


def test_boundary_array_max_items():
    """maxItems generates maxItems and maxItems+1."""
    ep = make_endpoint(
        parameters=[make_param("tags", "query", False, {"type": "array", "maxItems": 3})]
    )
    cases = generate_boundary(ep)
    descriptions = {c["description"] for c in cases}
    assert any("maxItems" in d for d in descriptions)
    assert any("maxItems+1" in d or "above max" in d.lower() for d in descriptions)


def test_boundary_enum():
    """Enum generates one valid and one invalid value."""
    ep = make_endpoint(
        parameters=[make_param("status", "query", False, {"type": "string", "enum": ["a", "b"]})]
    )
    cases = generate_boundary(ep)
    descriptions = {c["description"] for c in cases}
    assert any("enum" in d.lower() for d in descriptions)
    # valid and invalid values should appear in request_data
    values = {c["request_data"].get("query", {}).get("status") for c in cases}
    assert "a" in values or "b" in values


def test_boundary_body_schema():
    """Boundary applies to request body schema properties too."""
    ep = make_endpoint(
        method="POST",
        request_body_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "minLength": 1, "maxLength": 10},
                "age": {"type": "integer", "minimum": 0, "maximum": 120},
            },
            "required": ["name"],
        },
    )
    cases = generate_boundary(ep)
    assert len(cases) > 0


def test_boundary_category_registered():
    """boundary is registered in the CATEGORIES registry."""
    assert "boundary" in BOUNDARY_CATEGORIES
    assert callable(BOUNDARY_CATEGORIES["boundary"])
