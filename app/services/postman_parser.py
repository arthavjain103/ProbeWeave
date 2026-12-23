"""Postman collection import.

Converts a Postman Collection v2.x document into a canonical OpenAPI
3.0 document so the existing parse/generate/run pipeline (spec_parser,
test_generator, spec_diff, runner) works unchanged on imported
collections. The converted document is what gets stored; callers keep
the original filename for display.

Security: credential values found in collection auth blocks, headers,
and variables are never copied into the converted spec — sensitive
parameters are emitted without example values.

# SECURITY-REVIEW: handles imported collections that may contain
credentials; conversion must never persist those values.
"""

import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from app.core.redaction import sanitize_text

_VAR_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.\- ]+?)\s*\}\}")
_COLON_PARAM_RE = re.compile(r"(?<![\w{]):([A-Za-z_][A-Za-z0-9_\-]*)")
_SLUG_RE = re.compile(r"[^A-Za-z0-9]+")
_HOST_SEGMENT_RE = re.compile(r"^(?=.*\.)[A-Za-z0-9\-:.]+$|^\{\{.*\}\}$|^localhost(:\d+)?$", re.I)

_SENSITIVE_MARKERS = (
    "token",
    "secret",
    "password",
    "passwd",
    "api-key",
    "apikey",
    "api_key",
    "authorization",
    "credential",
    "auth",
)

_SKIP_HEADERS = {
    "content-type",
    "content-length",
    "host",
    "accept",
    "user-agent",
    "connection",
    "accept-encoding",
}

_BASE_URL_KEYS = {"baseurl", "base_url", "apiurl", "api_url", "url", "host", "hostname"}

_VALID_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def is_postman_collection(doc: Any) -> bool:
    """Detect a Postman collection document (already parsed from JSON/YAML)."""
    if not isinstance(doc, dict):
        return False
    if "openapi" in doc or "swagger" in doc:
        return False
    info = doc.get("info")
    schema = ""
    if isinstance(info, dict):
        schema = str(info.get("schema", "")).lower()
    if "postman" in schema:
        return True
    return isinstance(info, dict) and isinstance(doc.get("item"), list)


def _is_sensitive_name(name: str) -> bool:
    lowered = name.lower()
    return any(marker in lowered for marker in _SENSITIVE_MARKERS)


def _sanitize_param_name(name: str) -> str:
    cleaned = _SLUG_RE.sub("_", name).strip("_")
    return cleaned or "param"


def _collection_variables(doc: dict[str, Any]) -> dict[str, Any]:
    variables: dict[str, Any] = {}
    for entry in doc.get("variable") or []:
        if not isinstance(entry, dict) or entry.get("disabled"):
            continue
        key = entry.get("key")
        if key:
            variables[str(key)] = entry.get("value")
    return variables


def _resolve_variables(value: Any, variables: dict[str, Any]) -> Any:
    """Resolve a whole-value {{variable}} reference when possible."""
    if isinstance(value, str):
        match = _VAR_RE.fullmatch(value.strip())
        if match and match.group(1).strip() in variables:
            resolved = variables[match.group(1).strip()]
            return resolved if isinstance(resolved, str) else value
    return value


# SECURITY-REVIEW: imported collections may contain credentials; values
# from auth/headers here are used only for parameter *names*, never copied.
def _auth_mode(auth: Any) -> str | None:
    if not isinstance(auth, dict):
        return None
    mode = auth.get("type") or auth.get("mode")
    if mode:
        return str(mode).lower()
    for candidate in ("bearer", "basic", "apikey", "oauth2"):
        if candidate in auth:
            return candidate
    return None


def _effective_auth(*candidates: Any) -> dict[str, Any] | None:
    """Nearest non-inherit auth wins; noauth clears inherited auth."""
    for auth in candidates:
        if not isinstance(auth, dict):
            continue
        mode = _auth_mode(auth)
        if mode == "noauth":
            return None
        if mode and mode != "inherit":
            return auth
    return None


def _flatten_items(
    items: Any,
    folders: tuple[str, ...],
    inherited_auth: Any,
    out: list[dict[str, Any]],
) -> None:
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        auth = _effective_auth(item.get("auth"), inherited_auth)
        if isinstance(item.get("item"), list):
            name = str(item.get("name") or "folder")
            _flatten_items(item["item"], folders + (name,), auth, out)
        elif "request" in item:
            out.append(
                {
                    "name": str(item.get("name") or ""),
                    "folders": folders,
                    "request": item.get("request"),
                    "auth": auth,
                    "responses": item.get("response") or [],
                }
            )


def _raw_url(request: dict[str, Any]) -> str:
    url = request.get("url")
    if isinstance(url, str):
        return url
    if isinstance(url, dict):
        if isinstance(url.get("raw"), str) and url["raw"]:
            return url["raw"]
        protocol = str(url.get("protocol") or "http")
        host = ".".join(str(h) for h in (url.get("host") or []))
        path = "/".join(str(p) for p in (url.get("path") or []))
        return f"{protocol}://{host}/{path}" if host else f"/{path}"
    return ""


def _split_path_query(raw: str) -> tuple[str, list[tuple[str, str]]]:
    raw = raw.split("#", 1)[0].strip()
    if "://" in raw or raw.startswith("//"):
        parts = urlsplit(raw if "://" in raw else f"http:{raw}")
        return parts.path or "/", parse_qsl(parts.query, keep_blank_values=True)
    if "?" in raw:
        path_part, query_part = raw.split("?", 1)
    else:
        path_part, query_part = raw, ""
    segments = path_part.split("/")
    # Drop a leading host segment (api.example.com/... or {{baseUrl}}/...).
    for idx, segment in enumerate(segments):
        if segment:
            if _HOST_SEGMENT_RE.match(segment):
                segments = segments[:idx] + segments[idx + 1 :]
            break
    path = "/" + "/".join(s for s in segments if s != "")
    return path, parse_qsl(query_part, keep_blank_values=True)


def _template_path(path: str) -> tuple[str, list[str]]:
    param_names: list[str] = []

    def _repl(match: re.Match) -> str:
        name = _sanitize_param_name(match.group(1))
        if name not in param_names:
            param_names.append(name)
        return "{" + name + "}"

    templated = _VAR_RE.sub(_repl, path)
    templated = _COLON_PARAM_RE.sub(_repl, templated)
    return templated, param_names


def _infer_schema(value: Any) -> dict[str, Any]:
    """Infer a JSON schema from an example value (types only, no values)."""
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if isinstance(value, list):
        return {"type": "array", "items": _infer_schema(value[0]) if value else {}}
    if isinstance(value, dict):
        return {
            "type": "object",
            "properties": {str(k): _infer_schema(v) for k, v in value.items()},
            "required": [str(k) for k in value.keys()],
        }
    return {"type": "string"}


def _form_body_schema(body: dict[str, Any], mode: str) -> dict[str, Any] | None:
    entries = body.get(mode) if isinstance(body.get(mode), list) else []
    properties: dict[str, Any] = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("disabled"):
            continue
        key = entry.get("key")
        if not key or (mode == "formdata" and entry.get("type") == "file"):
            continue
        properties[str(key)] = {"type": "string"}
    if not properties:
        return None
    return {"type": "object", "properties": properties, "required": list(properties)}


def _body_schema(request: dict[str, Any]) -> dict[str, Any] | None:
    body = request.get("body")
    if not isinstance(body, dict):
        return None
    mode = str(body.get("mode") or "").lower()
    if mode == "raw":
        raw = body.get("raw")
        if not isinstance(raw, str) or not raw.strip():
            return None
        try:
            return _infer_schema(json.loads(raw))
        except Exception:
            return {"type": "string"}
    if mode == "graphql":
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "variables": {"type": "object"},
            },
            "required": ["query"],
        }
    if mode in ("formdata", "urlencoded"):
        return _form_body_schema(body, mode)
    return None


def _responses_schema(saved: Any) -> dict[str, Any]:
    if not isinstance(saved, list) or not saved:
        return {"200": {"description": "OK"}}
    responses: dict[str, Any] = {}
    for entry in saved:
        if not isinstance(entry, dict):
            continue
        try:
            code_int = int(entry.get("code") or entry.get("status"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        key = str(code_int)
        if key in responses:
            continue
        description = sanitize_text(str(entry.get("name") or f"Response {code_int}")) or "OK"
        response: dict[str, Any] = {"description": description}
        raw_body = entry.get("body")
        if isinstance(raw_body, str) and raw_body.strip():
            try:
                response["content"] = {
                    "application/json": {"schema": _infer_schema(json.loads(raw_body))}
                }
            except Exception:
                pass
        responses[key] = response
    if not responses:
        return {"200": {"description": "OK"}}
    # Success codes first so the generator picks a sensible expected status.
    return dict(
        sorted(responses.items(), key=lambda kv: (0 if 200 <= int(kv[0]) < 300 else 1, int(kv[0])))
    )


def _param(name: str, location: str, schema: dict[str, Any], required: bool) -> dict[str, Any]:
    return {"name": name, "in": location, "required": required, "schema": schema}


def _path_parameters(names: list[str], url_obj: dict[str, Any]) -> list[dict[str, Any]]:
    values: dict[str, Any] = {}
    for pv in url_obj.get("pathVariable") or []:
        if isinstance(pv, dict) and pv.get("key"):
            values[_sanitize_param_name(str(pv["key"]))] = pv.get("value")
    params = []
    for name in names:
        example = values.get(name)
        schema = (
            {"type": "integer"}
            if isinstance(example, str) and example.isdigit()
            else {"type": "string"}
        )
        params.append(_param(name, "path", schema, True))
    return params


def _query_parameters(
    pairs: list[tuple[str, str]], variables: dict[str, Any]
) -> list[dict[str, Any]]:
    params = []
    for qname, qvalue in pairs:
        if not qname or qname.startswith(":"):
            continue
        schema: dict[str, Any] = {"type": "string"}
        resolved = _resolve_variables(qvalue, variables)
        if (
            isinstance(resolved, str)
            and resolved != qvalue
            and not _is_sensitive_name(qname)
            and "{{" not in resolved
        ):
            schema["example"] = resolved
        params.append(_param(qname, "query", schema, False))
    return params


def _header_parameters(request: dict[str, Any], variables: dict[str, Any]) -> list[dict[str, Any]]:
    params = []
    for header in request.get("header") or []:
        if not isinstance(header, dict) or header.get("disabled"):
            continue
        hname = str(header.get("key") or "")
        if not hname or hname.lower() in _SKIP_HEADERS:
            continue
        schema: dict[str, Any] = {"type": "string"}
        hvalue = header.get("value")
        if not _is_sensitive_name(hname) and isinstance(hvalue, str) and hvalue:
            resolved = _resolve_variables(hvalue, variables)
            if isinstance(resolved, str) and "{{" not in resolved:
                schema["example"] = sanitize_text(resolved)
        params.append(_param(hname, "header", schema, False))
    return params


# SECURITY-REVIEW: auth parameters carry names only, never token values.
def _auth_parameters(auth: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not auth:
        return []
    mode = _auth_mode(auth)
    if mode == "apikey":
        params = []
        entries = auth.get("apikey")
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            pname = str(entry.get("key") or "")
            if not pname:
                continue
            location = "query" if str(entry.get("in") or "").lower() == "query" else "header"
            params.append(_param(pname, location, {"type": "string"}, False))
        return params
    if mode in ("bearer", "basic", "oauth2", "digest", "ntlm", "hawk", "awsv4", "oauth1"):
        return [_param("Authorization", "header", {"type": "string"}, False)]
    return []


def _dedupe_parameters(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for group in groups:
        for param in group:
            key = (str(param["name"]).lower(), str(param["in"]))
            if key in seen:
                continue
            seen.add(key)
            out.append(param)
    return out


def _request_target(
    request: dict[str, Any],
) -> tuple[str, str, list[str], list[tuple[str, str]], dict[str, Any]] | None:
    """Return (method, path_template, path_params, query_pairs, url_obj)."""
    method = str(request.get("method") or "GET").upper()
    if method not in _VALID_METHODS:
        method = "GET"
    raw_url = _raw_url(request)
    if not raw_url:
        return None
    path, query_pairs = _split_path_query(raw_url)
    url_obj = request.get("url") if isinstance(request.get("url"), dict) else {}
    for q in url_obj.get("query") or []:
        if isinstance(q, dict) and not q.get("disabled") and q.get("key"):
            query_pairs.append((str(q["key"]), str(q.get("value") or "")))
    template, param_names = _template_path(path)
    return method, template, param_names, query_pairs, url_obj


def _operation_security(
    auth: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]] | None, dict[str, Any]]:
    """Build OpenAPI security requirement + schemes from Postman auth.

    Parameter names only — credential values are never included.
    """
    if not auth:
        return None, {}
    mode = _auth_mode(auth)
    if mode in ("bearer", "oauth2"):
        return [{"BearerAuth": []}], {"BearerAuth": {"type": "http", "scheme": "bearer"}}
    if mode == "basic":
        return [{"BasicAuth": []}], {"BasicAuth": {"type": "http", "scheme": "basic"}}
    if mode == "apikey":
        requirements: list[dict[str, Any]] = []
        schemes: dict[str, Any] = {}
        entries = auth.get("apikey")
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            pname = str(entry.get("key") or "")
            if not pname:
                continue
            scheme_name = _sanitize_param_name(pname)
            location = "query" if str(entry.get("in") or "").lower() == "query" else "header"
            requirements.append({scheme_name: []})
            schemes[scheme_name] = {"type": "apiKey", "name": pname, "in": location}
        return (requirements or None), schemes
    return None, {}


def _operation_for_entry(
    entry: dict[str, Any],
    variables: dict[str, Any],
    operation_ids: dict[str, int],
) -> tuple[str, str, dict[str, Any], dict[str, Any]] | None:
    request = entry["request"]
    if isinstance(request, str):
        request = {"method": "GET", "url": request}
    if not isinstance(request, dict):
        return None

    target = _request_target(request)
    if target is None:
        return None
    method, template, param_names, query_pairs, url_obj = target
    # Effective auth: request-level wins, then item/folder-level (entry).
    auth = _effective_auth(request.get("auth"), entry.get("auth"))
    parameters = _dedupe_parameters(
        _path_parameters(param_names, url_obj),
        _query_parameters(query_pairs, variables),
        _header_parameters(request, variables),
        _auth_parameters(auth),
    )

    summary = sanitize_text(entry["name"]) or ""
    slug_base = _SLUG_RE.sub("_", summary or f"{method} {template}").strip("_") or "operation"
    count = operation_ids.get(slug_base, 0) + 1
    operation_ids[slug_base] = count
    operation_id = slug_base if count == 1 else f"{slug_base}_{count}"

    operation: dict[str, Any] = {"operationId": operation_id}
    if summary:
        operation["summary"] = summary
    if entry["folders"]:
        operation["tags"] = [sanitize_text(f) or f for f in entry["folders"]]
    if parameters:
        operation["parameters"] = parameters
    body_schema = _body_schema(request)
    if body_schema is not None:
        operation["requestBody"] = {
            "required": True,
            "content": {"application/json": {"schema": body_schema}},
        }
    operation["responses"] = _responses_schema(entry.get("responses"))
    security_req, schemes = _operation_security(auth)
    if security_req:
        operation["security"] = security_req
    return template, method.lower(), operation, schemes


def _merge_operation(existing: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    merged = dict(existing)
    merged["parameters"] = _dedupe_parameters(
        list(merged.get("parameters") or []), list(new.get("parameters") or [])
    )
    if not merged["parameters"]:
        merged.pop("parameters", None)
    if "requestBody" not in merged and "requestBody" in new:
        merged["requestBody"] = new["requestBody"]
    if "security" not in merged and "security" in new:
        merged["security"] = new["security"]
    responses = dict(merged.get("responses") or {})
    for code, resp in (new.get("responses") or {}).items():
        responses.setdefault(code, resp)
    merged["responses"] = responses
    return merged


def _server_url(variables: dict[str, Any]) -> str | None:
    for key, value in variables.items():
        if key.lower() not in _BASE_URL_KEYS or not isinstance(value, str):
            continue
        if "{{" in value or _is_sensitive_name(key):
            continue
        parts = urlsplit(value)
        if parts.scheme in ("http", "https") and parts.hostname:
            netloc = parts.hostname
            if parts.port:
                netloc += f":{parts.port}"
            return f"{parts.scheme}://{netloc}{parts.path.rstrip('/')}"
    return None


def _collection_info(doc: dict[str, Any]) -> tuple[str, str, str]:
    """Extract (title, version, description) from collection info."""
    info = doc.get("info") if isinstance(doc.get("info"), dict) else {}
    title = sanitize_text(str(info.get("name") or "Postman Collection")) or "Postman Collection"
    version_raw = info.get("version")
    if isinstance(version_raw, dict):
        version = ".".join(str(version_raw.get(k, 0)) for k in ("major", "minor", "patch"))
    elif version_raw:
        version = str(version_raw)
    else:
        version = "1.0.0"
    description_raw = info.get("description")
    description = ""
    if isinstance(description_raw, str):
        description = sanitize_text(description_raw) or ""
    elif isinstance(description_raw, dict):
        description = sanitize_text(str(description_raw.get("content") or "")) or ""
    return title, version, description


def convert_postman_collection(doc: dict[str, Any]) -> dict[str, Any]:
    """Convert a Postman v2.x collection dict to an OpenAPI 3.0 document."""
    title, version, description = _collection_info(doc)

    variables = _collection_variables(doc)
    entries: list[dict[str, Any]] = []
    _flatten_items(doc.get("item"), (), doc.get("auth"), entries)

    paths: dict[str, Any] = {}
    operation_ids: dict[str, int] = {}
    all_schemes: dict[str, Any] = {}
    for entry in entries:
        converted = _operation_for_entry(entry, variables, operation_ids)
        if converted is None:
            continue
        path, method, operation, schemes = converted
        all_schemes.update(schemes)
        path_item = paths.setdefault(path, {})
        if method in path_item:
            path_item[method] = _merge_operation(path_item[method], operation)
        else:
            path_item[method] = operation

    openapi_doc: dict[str, Any] = {
        "openapi": "3.0.0",
        "info": {"title": title, "version": version},
        "paths": paths,
    }
    if description:
        openapi_doc["info"]["description"] = description
    if all_schemes:
        openapi_doc["components"] = {"securitySchemes": all_schemes}
    server = _server_url(variables)
    if server:
        openapi_doc["servers"] = [{"url": server}]
    return openapi_doc
