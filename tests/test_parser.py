"""Tests for the OpenAPI spec parser."""

import pytest
from app.services.spec_parser import parse_spec

MINIMAL_SPEC = """
openapi: 3.0.0
info:
  title: Demo
  version: 1.0.0
paths:
  /hello:
    get:
      summary: Say hello
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema:
                type: object
                properties:
                  message:
                    type: string
                required:
                  - message
  /items/{item_id}:
    get:
      summary: Get an item
      parameters:
        - in: path
          name: item_id
          required: true
          schema:
            type: integer
      responses:
        '200':
          description: OK
  /search:
    get:
      summary: Search
      parameters:
        - in: query
          name: q
          required: false
          schema:
            type: string
        - in: query
          name: limit
          required: false
          schema:
            type: integer
            default: 10
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema:
                type: object
                properties:
                  results:
                    type: array
        '400':
          description: Bad request
  /items:
    post:
      summary: Create an item
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                name:
                  type: string
                price:
                  type: number
              required:
                - name
      responses:
        '201':
          description: Created
"""


def test_parse_spec_returns_endpoints():
    parsed = parse_spec(MINIMAL_SPEC)
    assert parsed["openapi"].startswith("3.")
    methods_paths = {(e["method"], e["path"]) for e in parsed["endpoints"]}
    assert ("GET", "/hello") in methods_paths
    assert ("GET", "/items/{item_id}") in methods_paths
    assert ("GET", "/search") in methods_paths
    assert ("POST", "/items") in methods_paths


def test_parse_spec_path_parameters():
    parsed = parse_spec(MINIMAL_SPEC)
    ep = next(e for e in parsed["endpoints"] if e["path"] == "/items/{item_id}")
    path_params = [p for p in ep["parameters"] if p["location"] == "path"]
    assert len(path_params) == 1
    assert path_params[0]["name"] == "item_id"
    assert path_params[0]["required"] is True
    assert path_params[0]["schema"]["type"] == "integer"


def test_parse_spec_query_parameters():
    parsed = parse_spec(MINIMAL_SPEC)
    ep = next(e for e in parsed["endpoints"] if e["path"] == "/search")
    query_params = [p for p in ep["parameters"] if p["location"] == "query"]
    names = {p["name"] for p in query_params}
    assert names == {"q", "limit"}
    q = next(p for p in query_params if p["name"] == "q")
    assert q["required"] is False


def test_parse_spec_request_body():
    parsed = parse_spec(MINIMAL_SPEC)
    ep = next(e for e in parsed["endpoints"] if e["method"] == "POST")
    assert ep["request_body_schema"] is not None
    assert ep["request_body_schema"]["type"] == "object"
    assert "name" in ep["request_body_schema"]["required"]


def test_parse_spec_response_schemas():
    parsed = parse_spec(MINIMAL_SPEC)
    ep = next(e for e in parsed["endpoints"] if e["path"] == "/search")
    assert "200" in ep["response_schemas"]
    assert 200 in ep["expected_status_codes"]
    assert 400 in ep["expected_status_codes"]


def test_parse_spec_invalid_yaml():
    with pytest.raises(ValueError, match="Invalid OpenAPI spec"):
        parse_spec("this is: not: valid: yaml: [")


def test_parse_spec_not_openapi3():
    with pytest.raises(ValueError, match="Only OpenAPI 3.x"):
        parse_spec("swagger: '2.0'\ninfo: {}\npaths: {}")
