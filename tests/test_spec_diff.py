"""Tests for spec versioning, content hash dedup, and change detection."""

from app.services.spec_diff import diff_specs


def make_spec(endpoints):
    """Build a minimal parsed-spec dict with endpoints."""
    return {"endpoints": endpoints}


def make_endpoint(method, path, parameters=None, response_schemas=None):
    return {
        "method": method,
        "path": path,
        "parameters": parameters or [],
        "response_schemas": response_schemas or {},
        "expected_status_codes": [200],
    }


def test_diff_no_changes():
    """Identical specs produce no added/removed/changed endpoints."""
    old = make_spec(
        [
            make_endpoint("GET", "/items"),
            make_endpoint("POST", "/items"),
        ]
    )
    new = make_spec(
        [
            make_endpoint("GET", "/items"),
            make_endpoint("POST", "/items"),
        ]
    )
    diff = diff_specs(old, new)
    assert diff["added"] == []
    assert diff["removed"] == []
    assert diff["changed"] == []


def test_diff_added_endpoint():
    diff = diff_specs(
        make_spec([make_endpoint("GET", "/items")]),
        make_spec([make_endpoint("GET", "/items"), make_endpoint("GET", "/orders")]),
    )
    assert len(diff["added"]) == 1
    assert diff["added"][0]["method"] == "GET"
    assert diff["added"][0]["path"] == "/orders"
    assert diff["removed"] == []
    assert diff["changed"] == []


def test_diff_removed_endpoint():
    diff = diff_specs(
        make_spec([make_endpoint("GET", "/items"), make_endpoint("GET", "/orders")]),
        make_spec([make_endpoint("GET", "/items")]),
    )
    assert len(diff["removed"]) == 1
    assert diff["removed"][0]["path"] == "/orders"
    assert diff["added"] == []
    assert diff["changed"] == []


def test_diff_changed_parameters():
    old = make_spec(
        [
            make_endpoint(
                "GET",
                "/items",
                parameters=[{"name": "q", "location": "query", "required": False}],
            )
        ]
    )
    new = make_spec(
        [
            make_endpoint(
                "GET",
                "/items",
                parameters=[
                    {"name": "q", "location": "query", "required": False},
                    {"name": "limit", "location": "query", "required": True},
                ],
            )
        ]
    )
    diff = diff_specs(old, new)
    assert len(diff["changed"]) == 1
    assert diff["changed"][0]["path"] == "/items"
    assert diff["added"] == []
    assert diff["removed"] == []


def test_diff_changed_response_schema():
    old = make_spec([make_endpoint("GET", "/items", response_schemas={"200": {"type": "object"}})])
    new = make_spec([make_endpoint("GET", "/items", response_schemas={"200": {"type": "array"}})])
    diff = diff_specs(old, new)
    assert len(diff["changed"]) == 1


def test_diff_same_endpoint_different_method_is_added_and_removed():
    """GET /items and POST /items are different endpoints."""
    diff = diff_specs(
        make_spec([make_endpoint("GET", "/items")]),
        make_spec([make_endpoint("POST", "/items")]),
    )
    assert len(diff["removed"]) == 1
    assert diff["removed"][0]["method"] == "GET"
    assert len(diff["added"]) == 1
    assert diff["added"][0]["method"] == "POST"
