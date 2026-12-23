# API Sentinel API Reference

## Base URL
`http://localhost:8000` (via the dashboard: `http://localhost:3000/api`)

## Authentication (Phase 6)
All endpoints except `GET /health`, `POST /auth/login`, and
`GET /auth/me` require a valid admin session cookie. Set
`ADMIN_PASSWORD` and `SESSION_SECRET` in `.env` (fails closed with
`503` when unset).

- `POST /auth/login` — body `{"password": "..."}`. On success sets the
  HttpOnly `sentinel_session` cookie and returns
  `{"authenticated": true, "csrf_token": "..."}`. Wrong password → `401`.
- `GET /auth/me` — returns current session state (never secrets).
- `POST /auth/logout` — clears the cookie (requires CSRF header).
- State-changing requests (POST/PUT/PATCH/DELETE) must send the
  `X-CSRF-Token` header returned at login; otherwise `403`.
  Unauthenticated requests return `401`.

List endpoints accept optional `limit` (1–200) and `offset` (≥0) query
params and return an `X-Total-Count` header. Omitting pagination
returns the full filtered list (Phase 1–5 behavior).

## Endpoints

### GET /health
Health check. Returns `{"status": "ok"}`.

### POST /projects
Create a project.

**Body:**
```json
{
  "name": "string",
  "base_url": "string",
  "authorized": false
}
```

### GET /projects
List all projects. Optional query params: `search`, `authorized`,
`sort` (`created_at` | `name`), `limit`, `offset`.

### GET /projects/{project_id}
Project details plus summary counts (`specs_count`, `runs_count`,
`confirmed_findings_count`, `suggestions_count`).

### POST /projects/{project_id}/specs
Upload an OpenAPI spec (JSON or YAML) **or a Postman collection**
(Postman Collection v2.x JSON export). Postman collections are
converted to a canonical OpenAPI document (nested folders flattened,
`:param`/`{{param}}` templated, raw/form bodies schematized, saved
responses reused) and then flow through the same pipeline. Credential
values in collection auth/headers/variables are never stored.
Response includes `source_format` (`"openapi"` | `"postman"`).

**Body:** multipart/form-data with `file` field. Empty files and files
over `MAX_SPEC_UPLOAD_BYTES` (default 2 MiB) return `400`; invalid
specs/collections return `400`; identical re-uploads return `409`.

**Response:**
```json
{
  "spec_id": 1,
  "project_id": 1,
  "version": 1,
  "endpoints_parsed": 4,
  "test_cases_generated": 10,
  "test_cases_reused": 0,
  "diff": {"added": 4, "removed": 0, "changed": 0},
  "source_format": "postman"
}
```

### GET /projects/{project_id}/specs
List uploaded spec versions (newest first) with endpoints/test-case
counts. Raw spec content is never returned.

### GET /projects/{project_id}/specs/{spec_id}
One spec version with parsed endpoint summaries and its diff against
the previous version.

### POST /runs
Trigger a test run for a project.

**Body:**
```json
{
  "project_id": 1,
  "allow_non_get": false
}
```

### POST /runs/regress
Re-run stored test cases and classify results vs the previous run.

### GET /runs/{run_id}
Run summary (status, pass rate, total/passed/failed, avg/max/P95
response times).

### GET /runs/{run_id}/results
Individual test results. Optional filters: `passed`, `category`,
`classification`; plus `limit`/`offset`. Raw response bodies are
never included.

### GET /runs/{run_id}/compare
Regression comparison with the previous completed run.

### GET /projects/{project_id}/runs
Run history. Optional filters: `status`, `sort`
(`created_at` | `avg_response_time_ms`), `limit`, `offset`.

### POST /security/scan?project_id={id}
Run replay-verified security checks (authorized projects only).

### GET /security/findings?project_id={id}
List findings: confirmed first, then unconfirmed/flaky. Optional
filters: `status`, `severity`, `category`; plus pagination.

### GET /security/findings/{finding_id}
Finding detail with redacted evidence and reproduction steps.

### POST /projects/{project_id}/suggestions
Create a fix suggestion. `GET` lists them (optional `status` filter
and pagination). `POST /projects/suggestions/{id}/approve|reject`
drives the Phase 5 workflow (invalid transitions → `409`);
`GET /projects/suggestions/{id}/patch` exports an approved patch
(never applied automatically).

### POST /quality/evaluate
Evaluate the quality gate for a run.

## RBAC Testing (Phase 7)

Requires `LLM_ENABLED=true` and `LLM_RBAC_MATRIX=true` (otherwise
`503`). The LLM only *proposes* a matrix; nothing executes until a
QA engineer approves it. Role credentials are test identities whose
names match role names (created via the identities API).

- `POST /projects/{id}/rbac/plans` — body `{"role_description": "...", "spec_id": null}`.
  Returns a `proposed` plan: `{id, project_id, spec_id, role_description,
  matrix: {roles, entries: [{method, path, expected_by_role, rationale}]},
  status, llm_model, ...}`. Expected values:
  `allow | deny | own_only | unknown`.
- `GET /projects/{id}/rbac/plans` — list (pagination supported).
- `GET /rbac/plans/{id}` — plan detail.
- `PUT /rbac/plans/{id}/matrix` — QA edits while `proposed`
  (body `{"matrix": {...}}`, validated against spec endpoints).
- `POST /rbac/plans/{id}/approve` | `/reject` — state transitions
  (invalid transitions → `409`).
- `POST /rbac/plans/{id}/execute` — approved plans only; authorized
  project + allowlisted host required. Runs deterministic auth/role/
  ownership probes, replay-verifies candidates, stores findings, and
  returns `{plan_id, run_id, probes_sent, skipped_unknown,
  skipped_missing_identity, skipped_non_get, skipped_ownership_single,
  candidates, confirmed, unconfirmed, flaky}`. Findings appear in
  `GET /security/findings` with role/expected/actual evidence.

### GET /runs/{run_id}/report
Returns an HTML test report for a run.

## Safety
- Only `GET` requests are sent by default. Set `ALLOW_NON_GET_METHODS=true`
  to enable other methods.
- Target hosts are restricted to `ALLOWED_HOSTS` (default: localhost only).
- `follow_redirects=False`, per-request timeout, response-size cap,
  per-run request cap, and bounded concurrency are enforced.
