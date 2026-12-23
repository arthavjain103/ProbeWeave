# API Sentinel

## Purpose
API Sentinel reads an OpenAPI spec, generates deterministic test cases,
runs them against an API, and produces a report. Phase 1 MVP covers spec
upload, parsing, positive/negative/response-check generation, an HTTPX
execution engine with safety limits, an HTML report, a demo API, and CI.
Phase 2 adds boundary test generation, spec versioning and change
detection, regression runs, and run history. Phase 3 adds security checks
(authentication, BOLA, function-level authorization, missing headers)
with replay verification, encrypted test identities, and an authorized
project model. Phase 4 adds LangGraph orchestration and LLM-powered
analysis (optional, behind feature flags).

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
- cryptography (Fernet symmetric encryption for credential storage)
- langgraph (state graph orchestration for LLM-powered analysis)
- psycopg[pool] (Postgres connection pooling for LangGraph checkpointer)

## Folder layout
```
/app
  main.py           # FastAPI app factory, /health, lifespan
  /api
    deps.py         # get_session dependency
    identities.py   # POST/GET/DELETE /projects/{id}/identities
    projects.py     # POST/GET /projects (authorized flag)
    report.py       # GET /runs/{id}/report (HTML, incl. security section)
    runs.py         # POST /runs, POST /runs/regress, GET /runs/{id}/compare
    security.py     # POST /security/scan, GET /security/findings
    specs.py        # POST /projects/{id}/specs (upload + parse + generate)
  /core
    config.py       # Pydantic v2 Settings (incl. ENCRYPTION_KEY, DEMO_FIXED_MODE)
    database.py     # async engine/session/Base, get_db dependency
    encryption.py   # Fernet encrypt/decrypt for credentials
    security.py     # host allowlist, GET-only, SECURITY-REVIEW markers
  /models
    base.py         # IntPK, CreatedAt, UpdatedAt annotations
    user.py         # placeholder user
    project.py      # name, base_url, authorized
    api_spec.py     # raw uploaded spec + content_hash + version + parent_spec_id
    endpoint.py     # parsed endpoint + JSON columns (params, schemas)
    test_case.py    # generated test case
    test_identity.py# named test identity + encrypted credential
    run.py          # test run summary
    run_result.py   # per-test result (+ regression classification)
    finding.py      # security finding (category, severity, status, fingerprint)
  /services
    spec_parser.py  # OpenAPI 3.0 JSON/YAML -> endpoints
    test_generator.py  # deterministic positive/negative/response_check/boundary
    boundary_generator.py  # boundary test generation (strings/numbers/arrays/enums)
    runner.py       # HTTPX execution with safety guardrails
    reporter.py     # HTML report builder (incl. security findings section)
    spec_diff.py    # spec version diffing (added/removed/changed endpoints)
    runs.py         # regression run execution + classification
    security_checks.py  # base SecurityCheck + AuthCheck
    bola_check.py   # BOLA check
    authz_check.py  # function-level authorization check
    headers_check.py  # missing security headers check
    replay.py       # candidate -> confirmed/unconfirmed/flaky replay verification
  /demo
    main.py         # demo API (vulnerable + fixed mode via DEMO_FIXED_MODE)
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
# Edit .env if needed (DATABASE_URL, ENCRYPTION_KEY, etc.)

# Generate an encryption key:
# python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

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
6. **Every function that handles credentials** must be tagged with
   `# SECURITY-REVIEW: handles credentials`. Credentials are encrypted at
   rest (Fernet, key from `ENCRYPTION_KEY` env var), never logged, never
   printed, never included in API responses or reports.
7. **Security checks only run against authorized projects** — the project
   must have `authorized: true` and its host must be on the allowlist.
8. No new dependency without telling the team why.

## Workflow
1. Plan first: file-by-file plan, wait for OK before writing code.
2. Tests first, then code.
3. Small incremental changes; run `ruff check` + `pytest` after each.
4. Phase 3 is complete — do not start Phase 4 (LangGraph orchestration
   and LLM-powered analysis) without approval.
5. Later rule: every security finding must be verified by replay before
   it is reported as confirmed.

## What is NOT in scope (Phase 3)
LLM calls, LangGraph, agents, injection or XSS probes, ZAP, load
testing, frontend, billing.

## Replay verification rule
Every security check first produces a "candidate" finding. The candidate
is replayed (same request re-run, up to 2 times). It becomes "confirmed"
only if it reproduces every time. Otherwise it is "unconfirmed" or
"flaky". Only confirmed findings appear in the main report.