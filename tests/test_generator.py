"""Tests for deterministic test case generation."""

from app.services.test_generator import (
    CATEGORIES,
    generate_all,
    generate_negative,
    generate_positive,
    generate_response_check,
)


def make_endpoint(
    method="GET",
    path="/items/{item_id}",
    parameters=None,
    request_body_schema=None,
    response_schemas=None,
    expected_status_codes=None,
):
    return {
        "method": method,
        "path": path,
        "parameters": parameters or [],
        "request_body_schema": request_body_schema,
        "response_schemas": response_schemas or {},
        "expected_status_codes": expected_status_codes or [200],
    }


def test_generate_positive_get_no_params():
    ep = make_endpoint(method="GET", path="/hello")
    cases = generate_positive(ep)
    assert len(cases) == 1
    c = cases[0]
    assert c["category"] == "positive"
    assert c["request_data"]["method"] == "GET"
    assert c["request_data"]["path"] == "/hello"
    assert c["expected_status"] == 200


def test_generate_positive_path_param():
    ep = make_endpoint(
        method="GET",
        path="/items/{item_id}",
        parameters=[
            {"name": "item_id", "location": "path", "required": True, "schema": {"type": "integer"}}
        ],
    )
    cases = generate_positive(ep)
    assert len(cases) == 1
    c = cases[0]
    assert c["request_data"]["path"] == "/items/0"
    assert c["request_data"]["query"] == {}
    assert c["request_data"]["headers"] == {}


def test_generate_positive_query_param():
    ep = make_endpoint(
        method="GET",
        path="/search",
        parameters=[
            {"name": "q", "location": "query", "required": False, "schema": {"type": "string"}}
        ],
    )
    cases = generate_positive(ep)
    c = cases[0]
    assert c["request_data"]["query"] == {"q": "example"}


def test_generate_positive_with_body():
    ep = make_endpoint(
        method="POST",
        path="/items",
        request_body_schema={
            "type": "object",
            "properties": {"name": {"type": "string"}, "price": {"type": "number"}},
            "required": ["name"],
        },
    )
    cases = generate_positive(ep)
    c = cases[0]
    assert c["request_data"]["body"] == {"name": "example"}


def test_generate_negative_missing_required():
    ep = make_endpoint(
        method="GET",
        path="/items/{item_id}",
        parameters=[
            {"name": "item_id", "location": "path", "required": True, "schema": {"type": "integer"}}
        ],
    )
    cases = generate_negative(ep)
    missing = [c for c in cases if "missing" in c["description"]]
    assert len(missing) >= 1
    assert all(c["category"] == "negative" for c in missing)
    assert all(c["expected_status"] == 400 for c in missing)


def test_generate_negative_wrong_type():
    ep = make_endpoint(
        method="GET",
        path="/search",
        parameters=[
            {"name": "limit", "location": "query", "required": False, "schema": {"type": "integer"}}
        ],
    )
    cases = generate_negative(ep)
    wrong_type = [c for c in cases if "wrong type" in c["description"]]
    assert len(wrong_type) >= 1


def test_generate_negative_malformed_body():
    ep = make_endpoint(
        method="POST",
        path="/items",
        request_body_schema={"type": "object", "properties": {"name": {"type": "string"}}},
    )
    cases = generate_negative(ep)
    malformed = [c for c in cases if "malformed" in c["description"]]
    assert len(malformed) == 1
    assert malformed[0]["request_data"]["body"] == {"__malformed__": True}


def test_generate_response_check():
    ep = make_endpoint(method="GET", path="/hello")
    cases = generate_response_check(ep)
    assert len(cases) == 1
    assert cases[0]["category"] == "response_check"
    assert "response status and schema" in cases[0]["description"]


def test_generate_all_combines_categories():
    ep = make_endpoint(
        method="GET",
        path="/items/{item_id}",
        parameters=[
            {"name": "item_id", "location": "path", "required": True, "schema": {"type": "integer"}}
        ],
    )
    cases = generate_all(ep)
    categories = {c["category"] for c in cases}
    assert categories == {"positive", "negative", "response_check"}


def test_category_registry():
    assert "positive" in CATEGORIES
    assert "negative" in CATEGORIES
    assert "response_check" in CATEGORIES
    assert callable(CATEGORIES["positive"])
