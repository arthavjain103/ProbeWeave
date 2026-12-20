# API Sentinel

## Purpose
API Sentinel reads an OpenAPI spec, generates deterministic test cases,
runs them against an API, and produces a report. Phase 1 MVP covers spec
upload, parsing, positive/negative/response-check generation, an HTTPX
execution engine with safety limits, an HTML report, a demo API, and CI.
Phase 2 adds boundary test generation, spec versioning and change
detection, regression runs, and run history.

## Stack
- Python 3.12
- FastAPI (async)
- Pydantic v2
- PostgreSQL + SQLAlchemy 2.0 (async) + Alembic
- Redis (wired in Docker only; reserved for Phase 2)
- HTTPX (execution engine)
- pytest + pytest-asyncio
- Ruff (lint + format)
- Docker Compose

## Folder layout
```
/app
  main.py           # FastAPI app factory, /health, lifespan
  /api
    deps.py         # get_session dependency
    projects.py     # POST/GET /projects
    specs.py        # POST /projects/{id}/specs (upload + parse + generate)
    runs.py         # POST /runs (background execution)
    report.py       # GET /runs/{id}/report (HTML)
  /core
    config.py       # Pydantic v2 Settings from env
    database.py     # async engine/session/Base, get_db dependency
    security.py     # host allowlist, GET-only, SECURITY-REVIEW markers
  /models
    base.py         # IntPK, CreatedAt, UpdatedAt annotations
    user.py         # placeholder user
    project.py      # name, base_url
    api_spec.py     # raw uploaded spec + content_hash + version + parent_spec_id
    endpoint.py     # parsed endpoint + JSON columns (params, schemas)
    test_case.py    # generated test case
    run.py          # test run summary
    run_result.py   # per-test result (+ regression classification)
  /services
    spec_parser.py  # OpenAPI 3.0 JSON/YAML -> endpoints
    test_generator.py  # deterministic positive/negative/response_check/boundary
    boundary_generator.py  # boundary test generation (strings/numbers/arrays/enums)
    runner.py       # HTTPX execution with safety guardrails
    reporter.py     # HTML report builder (regression section, spec changes, P95)
    spec_diff.py    # spec version diffing (added/removed/changed endpoints)
    runs.py         # regression run execution + classification (no separate regress.py)
  /demo
    main.py         # demo FastAPI app (GET/POST endpoints for tests)
/tests              # pytest tests
/migrations         # Alembic migrations
/docs               # API reference
```

## Run commands

### Local development
```bash
# Install dependencies
pip install -e ".[test]"

# Copy env config
cp .env.example .env
# Edit .env if needed (DATABASE_URL must point to a running Postgres)

# Run migrations
alembic upgrade head

# Start the API
uvicorn app.main:app --reload --port 8000
```

### Docker Compose (one command)
```bash
docker compose up --build
# API at http://localhost:8000
# Postgres at localhost:5432
# Redis at localhost:6379
```

### Run tests
```bash
pytest
# or with asyncio mode
pytest -v
```

### Lint / format
```bash
ruff check app tests
ruff format --check app tests
ruff format app tests
```

## Coding conventions
- Small, type-hinted functions. Comments only where non-obvious.
- Proper `async`/`await` with FastAPI and HTTPX.
- Pydantic v2 (`model_config`, `Field`, `BaseModel`).
- SQLAlchemy 2.0 style (`Mapped`, `mapped_column`, `select()`).
- Ruff line length 100, double quotes, 4-space indent.
- No hardcoded secrets; all config via env vars / `.env`.
- `.env.example` has no real secrets.

## Security rules
1. **GET only by default** — non-GET methods require `ALLOW_NON_GET_METHODS=true`.
2. **Host allowlist** — `ALLOWED_HOSTS` (default `localhost,127.0.0.1`). Any
   `base_url` whose host is not in the list is refused.
3. **`follow_redirects=False`** on all HTTPX calls.
4. **Per-request timeout, response-size cap, per-run request cap,
   bounded concurrency** — enforced in `runner.py`.
5. **Every function that fetches a user-supplied URL** must be tagged with
   `# SECURITY-REVIEW: fetches user-supplied URL` so `grep SECURITY-REVIEW`
   finds all review points before enabling scanning of untrusted targets.
6. No new dependency without telling the team why.

## Workflow
1. Plan first: file-by-file plan, wait for OK before writing code.
2. Tests first, then code.
3. Small incremental changes; run `ruff check` + `pytest` after each.
4. Phase 2 is complete — do not start Phase 3 (security checks) without
   approval.
5. Later rule: every security finding must be verified by replay before
   it is reported as confirmed.

## What is NOT in scope (Phase 2)
Real auth, billing, frontend, LLM calls, LangGraph, agents, security
scanning / injection probes, BOLA, authorization checks. These are Phase 3+.
