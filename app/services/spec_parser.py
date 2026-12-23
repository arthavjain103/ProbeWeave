"""OpenAPI spec parser.

Parses an OpenAPI 3.0 JSON/YAML document into endpoint records:
method, path, parameters (path/query/header), request body schema,
response schemas, and expected status codes.
"""

import json
from typing import Any

import yaml

from app.services.postman_parser import convert_postman_collection, is_postman_collection


def parse_spec(content: str) -> dict[str, Any]:
    """Parse an OpenAPI spec string (JSON or YAML) into a normalized dict.

    Returns a dict with keys:
        openapi: str
        info: dict
        servers: list
        endpoints: list[dict]  -- one per (method, path) combination
    """
    try:
        spec = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid OpenAPI spec (JSON/YAML): {exc}") from exc

    if not isinstance(spec, dict):
        raise ValueError("OpenAPI spec must be a JSON object")

    if spec.get("openapi", "").split(".")[0] != "3":
        raise ValueError("Only OpenAPI 3.x specs are supported")

    info = spec.get("info", {})
    servers = spec.get("servers", [])
    paths = spec.get("paths", {})

    endpoints: list[dict[str, Any]] = []
    for path_str, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        # Path-level parameters apply to all operations under this path
        path_params = path_item.get("parameters", []) or []
        for method, operation in path_item.items():
            if method.lower() not in {
                "get",
                "post",
                "put",
                "patch",
                "delete",
                "head",
                "options",
                "trace",
            }:
                continue
            if not isinstance(operation, dict):
                continue
            endpoints.append(
                _parse_operation(method, path_str, operation, path_params, spec.get("security"))
            )

    return {
        "openapi": spec.get("openapi", ""),
        "info": info,
        "servers": servers,
        "endpoints": endpoints,
    }


def parse_imported_spec(content: str) -> tuple[dict[str, Any], str, str]:
    """Parse an uploaded OpenAPI *or* Postman collection document.

    Returns (parsed_spec, canonical_content, source_format) where
    source_format is "openapi" or "postman". For Postman collections
    the canonical content is the converted OpenAPI JSON document, so
    downstream versioning/diffing works unchanged. Raises ValueError
    with a user-facing message on invalid input.
    """
    try:
        doc = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid OpenAPI/Postman file (JSON/YAML): {exc}") from exc

    if not isinstance(doc, dict):
        raise ValueError("Uploaded file must be a JSON or YAML object")

    if is_postman_collection(doc):
        converted = convert_postman_collection(doc)
        stored_content = json.dumps(converted, indent=2, ensure_ascii=False)
        parsed = parse_spec(stored_content)
        if not parsed.get("endpoints"):
            raise ValueError("Postman collection contains no runnable requests")
        return parsed, stored_content, "postman"

    return parse_spec(content), content, "openapi"


def _parse_operation(
    method: str,
    path_str: str,
    operation: dict[str, Any],
    path_params: list[dict[str, Any]],
    global_security: Any = None,
) -> dict[str, Any]:
    """Parse a single OpenAPI operation into an endpoint dict."""
    parameters = operation.get("parameters", []) or []
    # Merge path-level and operation-level parameters (operation-level wins)
    merged_params = {_param_key(p): p for p in path_params}
    for p in parameters:
        merged_params[_param_key(p)] = p
    param_list = list(merged_params.values())

    # Request body schema
    request_body_schema = None
    request_body = operation.get("requestBody")
    if isinstance(request_body, dict):
        content = request_body.get("content", {}) or {}
        json_media = content.get("application/json")
        if isinstance(json_media, dict):
            request_body_schema = json_media.get("schema")

    # Response schemas and expected status codes
    responses = operation.get("responses", {}) or {}
    response_schemas: dict[str, dict[str, Any]] = {}
    expected_status_codes: list[int] = []
    for status_code, response in responses.items():
        if not isinstance(response, dict):
            continue
        expected_status_codes.append(int(status_code))
        content = response.get("content", {}) or {}
        json_media = content.get("application/json")
        if isinstance(json_media, dict):
            response_schemas[str(status_code)] = json_media.get("schema")

    # Normalize parameters into {name, location, required, schema}
    normalized_params: list[dict[str, Any]] = []
    for p in param_list:
        if not isinstance(p, dict):
            continue
        schema = p.get("schema", {}) or {}
        normalized_params.append(
            {
                "name": p.get("name"),
                "location": p.get("in", "query"),  # path | query | header | cookie
                "required": p.get("required", False),
                "schema": schema,
            }
        )

    # Default expected status: first documented status, else 200
    if not expected_status_codes:
        expected_status_codes = [200]

    security = _operation_security(operation, global_security)

    return {
        "method": method.upper(),
        "path": path_str,
        "summary": operation.get("summary", ""),
        "description": operation.get("description", ""),
        "parameters": normalized_params,
        "request_body_schema": request_body_schema,
        "response_schemas": response_schemas,
        "expected_status_codes": expected_status_codes,
        "security": security,
    }


def _operation_security(operation: dict[str, Any], global_security: Any) -> list | None:
    """Operation-level security wins, else global, else None."""
    security = operation.get("security")
    if isinstance(security, list):
        return security
    return global_security if isinstance(global_security, list) else None


def _param_key(param: dict[str, Any]) -> str:
    """Unique key for a parameter: location:name."""
    return f"{param.get('in', 'query')}:{param.get('name')}"
