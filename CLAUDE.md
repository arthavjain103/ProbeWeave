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
analysis (optional, behind feature flags). Phase 5 adds deterministic
fix suggestions (LLM-generated, human-approved, exported as .patch files
only — never applied automatically) and a quality gate. Phase 6 adds a
minimal SaaS web dashboard (React/Vite/Tailwind/TanStack Query) behind a
single-admin login; Phase 1–5 backend behavior is unchanged.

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
- React 18 + Vite 6 + TypeScript (frontend, /frontend)
- Tailwind CSS v4 (via @tailwindcss/vite), TanStack Query v5, react-router-dom v6
- Inter Variable font (self-hosted via @fontsource-variable/inter)
- page-mascot (MIT) — TV sprite mascot on the landing page preview corner (sheets in frontend/public/mascots/)
- Nginx (frontend container; serves SPA and proxies /api to the backend)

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
    specs.py        # POST /projects/{id}/specs (OpenAPI/Postman upload + parse + generate)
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
    postman_parser.py # Postman v2.x collection -> canonical OpenAPI converter (secrets never copied)
  /demo
    main.py         # demo API (vulnerable + fixed mode via DEMO_FIXED_MODE)
  /api (Phase 6 additions)
    auth.py         # POST /auth/login, GET /auth/me, POST /auth/logout
    params.py       # shared pagination (limit/offset, X-Total-Count) + sort validation
  /core (Phase 6 additions)
    auth.py         # signed-session + CSRF helpers (stdlib only)
    redaction.py    # recursive evidence sanitization for API/report output
/frontend            # React dashboard (see Phase 6 section below)
  src/lib           # api.ts (fetch wrapper + CSRF), types.ts, format.ts
  src/auth          # AuthProvider, RequireAuth route guard
  src/context       # ProjectContext (selected project, localStorage)
  src/hooks         # useProjects/useSpecs/useRuns/useFindings/useSuggestions
  src/components    # ui.tsx (Button/Input/Badge/Table helpers/Modal), AppLayout, DiffView
  src/pages         # Landing (/), Login, Projects, Specs, Runs, RunDetail, Findings, Suggestions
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
cp .env.example .env
# Edit .env: set ADMIN_PASSWORD, SESSION_SECRET, ENCRYPTION_KEY (required)
docker compose up --build
# Dashboard at http://localhost:3000
# API at http://localhost:8000
# Postgres at localhost:5432
# Redis at localhost:6379
```

### Frontend development (no Docker)
```bash
# Terminal 1: backend
uvicorn app.main:app --reload --port 8000
# Terminal 2: frontend (Vite proxies /api -> http://localhost:8000)
cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build      # type-check + production build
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
9. **Dashboard auth (Phase 6)** — all non-public APIs require the admin
   session cookie; state-changing requests require `X-CSRF-Token`.
   `ADMIN_PASSWORD`/`SESSION_SECRET` come from env only, are never
   logged/returned, and fail closed (503) when unset. Finding evidence
   must pass through `app/core/redaction.py` before leaving the API.

## Phase 6 — Minimal SaaS Web Dashboard

### Architecture
- Frontend (`/frontend`): React + Vite + TypeScript + Tailwind CSS v4 +
  TanStack Query. No component library. Light theme only: warm
  off-white background, white surfaces, charcoal text, one blue accent,
  Inter font. Pages: Login, Projects, API Specs, Test Runs (+ run
  detail with results/regression compare), Security Findings, Fix
  Suggestions.
- Frontend calls backend via same-origin `/api/*`. In dev, Vite proxies
  `/api` to `http://localhost:8000` stripping the prefix. In Docker,
  Nginx (frontend container) serves the SPA and proxies `/api/` to
  `http://api:8000/`. No CORS needed.
- Backend routes are unchanged (no `/api` prefix on the FastAPI app).
  New read endpoints only: `GET /projects/{id}`,
  `GET /projects/{id}/specs(+ /{spec_id})`, `GET /runs/{id}`,
  `GET /runs/{id}/results`, `GET /security/findings/{id}`.
  Existing list endpoints gained optional `limit`/`offset`
  (with `X-Total-Count`), filters, and allowlisted sorts; omitting
  pagination preserves Phase 1–5 responses.

### Admin login & backend protection
- Single password from `ADMIN_PASSWORD` env var; `SESSION_SECRET` signs
  stateless session tokens (HMAC-SHA256, stdlib only). Fail closed:
  if either is unset, login and protected APIs return `503`.
- `POST /auth/login` → HttpOnly `SameSite=Lax` cookie
  (`sentinel_session`, `Secure` via `SESSION_COOKIE_SECURE`) + CSRF
  token in the JSON body. `GET /auth/me` restores session state after
  refresh (frontend keeps the CSRF token in memory only).
  `POST /auth/logout` clears the cookie.
- Middleware in `app/main.py` protects every route except `/health`,
  `/auth/login`, `/auth/me` (and OPTIONS). Unsafe methods
  (POST/PUT/PATCH/DELETE) additionally require a matching
  `X-CSRF-Token` header. The password/secret are never logged or
  returned. CLI is unaffected (runs against services/DB, not HTTP).
- Finding evidence returned by the API and embedded in HTML reports is
  passed through `app/core/redaction.py` (recursive key + bearer/token
  pattern redaction). Test-identity credentials are never exposed by
  the dashboard (no identity UI).

### Environment variables (Phase 6)
- `ADMIN_PASSWORD` — dashboard password (required, no default).
- `SESSION_SECRET` — HMAC signing secret (required, no default).
- `SESSION_COOKIE_SECURE=false` — set `true` behind HTTPS.
- `SESSION_MAX_AGE_SECONDS=28800` — session lifetime (8h default).
- `SESSION_COOKIE_NAME=sentinel_session`.
- `MAX_SPEC_UPLOAD_BYTES=2097152` — spec upload size cap.

### Auth limitations (temporary single-admin system)
- One shared password, no usernames/roles/multi-tenancy, no password
  reset, MFA, lockout, rate limiting, or audit log.
- Stateless signed cookies cannot be revoked server-side before expiry;
  logout only clears the browser cookie.
- HTTPS must be terminated externally; set `SESSION_COOKIE_SECURE=true`
  in production. This is not a replacement for full identity/auth.

### Testing (Phase 6 additions)
- `tests/test_auth.py` — login success/failure, 503 when unconfigured,
  protected routes, CSRF enforcement, tampered cookie, logout.
- `tests/test_dashboard_projects_specs.py` — project CRUD/list/detail,
  spec upload validation errors, spec list/detail + diff.
- `tests/test_dashboard_runs.py` — run detail/results, filters,
  regression compare, full E2E (create → upload → run → results/report).
- `tests/test_dashboard_findings.py` — confirmed-first ordering,
  filters/pagination, evidence redaction on detail.
- `tests/test_dashboard_suggestions.py` — approve/reject workflow,
  invalid transitions return 409, rejected never gets a patch path.
- `tests/conftest.py` logs the default `async_client` in (cookie +
  CSRF) so Phase 1–5 tests are unchanged; `unauthenticated_client`
  fixture covers auth tests.
- Frontend: `cd frontend && npm ci && npm run build` (also in CI).

## Phase 7 — Dynamic RBAC Security Testing

### Flow
1. QA describes roles/permissions in natural language (dashboard
   **RBAC Testing** page or `POST /projects/{id}/rbac/plans`).
2. LLM proposes a role-permission matrix (`rbac_matrix.py`) — always
   `proposed`, validated against real spec endpoints, unspecified
   permissions = `unknown` (never guessed). Requires
   `LLM_ENABLED=true` **and** `LLM_RBAC_MATRIX=true` (503 otherwise).
3. QA edits (`PUT /rbac/plans/{id}/matrix`) and approves/rejects.
4. `POST /rbac/plans/{id}/execute` (approved plans only, authorized
   project + host allowlist) runs deterministic probes
   (`dynamic_security_checks.py`): auth probes for protected
   endpoints, per-role allow/deny probes using the identity whose
   name matches the role, and ownership (BOLA) probes when ≥2
   identities are `own_only` on an object endpoint. Non-GET deny
   probes run after approval; non-GET allow probes additionally
   require `ALLOW_NON_GET_METHODS=true`.
5. Candidates are replay-verified (`services/replay.py`) and stored
   as findings with role/expected/actual evidence (redacted).
   The LLM never confirms vulnerabilities.

### Files
- `app/services/rbac_matrix.py` — prompt + Pydantic validation of LLM matrix
- `app/services/dynamic_security_checks.py` — probe generation/execution (reuses `generate_positive`, replay)
- `app/models/rbac_test_plan.py`, `migrations/versions/0007_rbac.py` — plan table + `endpoints.security` column
- `app/api/rbac.py` — plan CRUD/transition/execute endpoints
- `app/services/spec_parser.py` — per-operation `security` captured (global fallback);
  Postman converter emits bearer/basic/api-key security requirements
- Hardcoded Phase 3 checks remain registered as demo/fallback in
  `POST /security/scan`; dynamic RBAC execution is separate/opt-in.

### Tests
`tests/test_rbac_matrix.py`, `tests/test_dynamic_security_checks.py`,
`tests/test_rbac_api.py`, `tests/test_rbac_e2e.py` (demo vulnerable +
fixed modes). Note: conftest recreates the SQLite test schema each
run (tracked stale DB file) and disables `.env` file loading so tests
are isolated from a developer's local `.env`.

## Workflow
1. Plan first: file-by-file plan, wait for OK before writing code.
2. Tests first, then code.
3. Small incremental changes; run `ruff check` + `pytest` after each.
4. Phases 1–7 are complete — do not start the next phase without approval.
5. Later rule: every security finding must be verified by replay before
   it is reported as confirmed.

## What is NOT in scope (Phase 3, historical)
LLM calls, LangGraph, agents, injection or XSS probes, ZAP, load
testing, billing. (Frontend arrived in Phase 6; billing/multi-tenancy
remain out of scope.)

## Replay verification rule
Every security check first produces a "candidate" finding. The candidate
is replayed (same request re-run, up to 2 times). It becomes "confirmed"
only if it reproduces every time. Otherwise it is "unconfirmed" or
"flaky". Only confirmed findings appear in the main report.