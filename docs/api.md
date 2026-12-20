# API Sentinel API Reference

## Base URL
`http://localhost:8000`

## Endpoints

### GET /health
Health check. Returns `{"status": "ok"}`.

### POST /projects
Create a project.

**Body:**
```json
{
  "name": "string",
  "base_url": "string"
}
```

### GET /projects
List all projects.

### POST /projects/{project_id}/specs
Upload an OpenAPI spec (JSON or YAML). Parses endpoints, generates test
cases, and stores them in PostgreSQL.

**Body:** multipart/form-data with `file` field.

**Response:**
```json
{
  "spec_id": 1,
  "project_id": 1,
  "endpoints_parsed": 4,
  "test_cases_generated": 10
}
```

### POST /runs
Trigger a test run for a project.

**Body:**
```json
{
  "project_id": 1,
  "allow_non_get": false
}
```

### GET /runs/{run_id}/report
Returns an HTML test report for a run.

## Safety
- Only `GET` requests are sent by default. Set `ALLOW_NON_GET_METHODS=true`
  to enable other methods.
- Target hosts are restricted to `ALLOWED_HOSTS` (default: localhost only).
- `follow_redirects=False`, per-request timeout, response-size cap,
  per-run request cap, and bounded concurrency are enforced.
