# API Sentinel

API Sentinel is an OpenAPI-driven API testing platform that automatically reads your API specification, generates deterministic test cases, executes them against your API, and produces actionable reports — including security findings with replay verification.

## Why it exists

Manual API testing is slow, inconsistent, and easily overlooked. Teams ship endpoints without validating behavior, miss regressions between spec versions, and lack visibility into security gaps like broken authentication or object-level authorization (BOLA). API Sentinel automates this entire loop so you catch issues before production.

## What it does

| Capability | Description |
|------------|-------------|
| **Spec ingestion** | Upload OpenAPI 3.0 JSON/YAML or import a Postman collection; automatically parses endpoints, parameters, schemas, and security requirements |
| **Deterministic test generation** | Positive, negative, boundary, and response-check test cases — no LLM required |
| **Test execution** | Async HTTPX runner with safety guardrails (allowlist, GET-only by default, timeouts, response-size caps, concurrency limits) |
| **Regression & run history** | Compare runs, classify tests (still passing/failing, newly failing, newly fixed, flaky), track pass rates and P95 response times |
| **Security scanning** | Authentication, BOLA, function-level authorization, and missing-header checks with automatic replay verification |
| **AI RBAC testing** | Describe roles in plain language; the LLM proposes a role-permission matrix for QA approval, then deterministic probes verify actual access per role |
| **HTML reports** | Consolidated test results, security findings by severity, and spec-change summaries |

## What it reduces

- **Test authoring time**: From hours of manual test writing to seconds of spec upload
- **Regression detection**: Automatically compares runs and flags newly failing or flaky tests
- **Security review effort**: Replay-verified findings eliminate false positives; only confirmed issues reach your attention

## How it works

```
OpenAPI Spec / Postman Collection Upload
        ↓  (Postman collections canonicalize to OpenAPI)
Parse endpoints (+ security requirements) → Generate test cases → Execute via HTTPX → Store results
        ↓                                  ↓
Security checks ←──────────────── Compare with previous run ←── Report
        ↑                                          (regression + replay verification)
        └── RBAC: LLM proposes role-permission matrix → QA approves → dynamic probes execute
```

## Architecture

```mermaid
flowchart TD
    %% Users and external systems
    User((User / CI)):::external
    Dashboard[React Dashboard<br/>+ Nginx /api proxy]:::api
    TargetAPI((Target API / Demo API)):::external
    LLMProvider((LLM Provider<br/>OpenAI / Groq)):::external
    Postgres[(PostgreSQL)]:::db
    Redis[(Redis)]:::cache

    %% API Sentinel components
    API[FastAPI Application]:::api

    subgraph API Layer
        APIRoutes[API Routes<br/>Projects, Specs, Runs, Security, RBAC, Report]
        Auth[Admin Auth &<br/>CSRF Middleware]
    end

    subgraph Services Layer
        Parser[Spec Import<br/>OpenAPI 3.0 + Postman→OpenAPI]
        Generator[Test Generator<br/>Positive/Negative/Boundary]
        Runner[HTTPX Runner<br/>Safety Guardrails]
        SecurityChecks[Hardcoded Security Checks<br/>Auth, BOLA, Authz, Headers — demo/fallback]
        Matrix[RBAC Matrix Service<br/>LLM proposes, QA approves]
        DynChecks[Dynamic RBAC Checks<br/>Auth / Role / Ownership probes]
        Replay[Replay Verifier<br/>Confirmed / Flaky / Unconfirmed]
        Reporter[HTML Report Builder]
        Orchestrator[LangGraph Orchestrator<br/>LLM edge cases, triage, root cause]
    end

    subgraph Data Layer
        Models[SQLAlchemy Models<br/>Projects, Endpoints, TestCases, Runs, Findings, Identities, RBAC Plans]
        Alembic[Alembic Migrations]
    end

    %% Connections
    User --> Dashboard
    Dashboard -->|/api proxy| APIRoutes
    User -->|HTTP| APIRoutes
    APIRoutes --> Auth
    Auth --> Parser
    APIRoutes --> Matrix
    Matrix -.->|proposed matrix only| LLMProvider
    User -.->|QA edits & approves| Matrix
    Matrix -->|approved plan| DynChecks
    Parser --> Models
    Generator --> Models
    Runner --> TargetAPI
    Runner --> Models
    SecurityChecks --> TargetAPI
    DynChecks --> TargetAPI
    DynChecks --> Replay
    SecurityChecks --> Replay
    Replay --> Models
    Reporter --> Models
    Orchestrator -.->|LLM| LLMProvider
    Orchestrator -.->|LLM| Parser
    Orchestrator -.->|LLM| Runner
    Orchestrator -.->|LLM| SecurityChecks
    Orchestrator -.->|LLM| Reporter
    Models <--> Postgres
    Postgres <--> Redis

    classDef external fill:#f9f,stroke:#333,stroke-width:2px
    classDef api fill:#bbf,stroke:#333,stroke-width:2px
    classDef db fill:#bfb,stroke:#333,stroke-width:2px
    classDef cache fill:#ffb,stroke:#333,stroke-width:2px
```

### Architecture Layers

| Layer | Responsibility |
|-------|---------------|
| **Frontend** | React dashboard (landing page + login + projects/specs/runs/RBAC/findings/suggestions), served by Nginx which proxies `/api` to the backend |
| **API Layer** | FastAPI routes, single-admin session auth + CSRF middleware |
| **Services Layer** | Spec import (OpenAPI + Postman conversion), test generation, HTTPX execution, hardcoded demo security checks, dynamic RBAC checks from QA-approved matrices, replay verification, HTML reporting, optional LangGraph/LLM analysis |
| **Data Layer** | SQLAlchemy 2.0 models, Alembic migrations, PostgreSQL storage, Redis caching |

### Data Flow

1. **Spec Upload** — User uploads an OpenAPI 3.0 JSON/YAML file — or a Postman collection, canonicalized to OpenAPI — via `POST /projects/{id}/specs`
2. **Parsing** — `SpecImporter` extracts endpoints, parameters, request/response schemas, and per-operation security requirements
3. **Test Generation** — `TestGenerator` creates deterministic positive, negative, boundary, and response-check cases
4. **Execution** — `Runner` executes tests via HTTPX with safety guardrails (allowlist, GET-only, timeouts, size caps)
5. **Security Checks** — Hardcoded demo/fallback checks (auth, BOLA, function-level authorization, headers) with replay verification
6. **RBAC Testing** — QA describes roles in natural language; the LLM *proposes* a role-permission matrix (unknowns stay unknown); QA edits and approves it; deterministic auth/role/ownership probes execute with each role's credentials and are replay-verified into findings (role, expected, actual)
7. **Reporting** — `Reporter` builds an HTML report with test results, security findings, and root cause analysis; the dashboard shows runs, regressions, findings, and fix suggestions


## Quick start

```bash
pip install -e ".[test]"
cp .env.example .env
# Edit .env: set ADMIN_PASSWORD, SESSION_SECRET, ENCRYPTION_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Or with Docker Compose (backend + dashboard + Postgres + Redis):

```bash
cp .env.example .env
# Edit .env: set ADMIN_PASSWORD, SESSION_SECRET, ENCRYPTION_KEY
docker compose up --build
# Dashboard: http://localhost:3000 (log in with ADMIN_PASSWORD)
# API: http://localhost:8000
```

### Web dashboard (Phase 6)

A minimal SaaS dashboard (React + Vite + Tailwind + TanStack Query)
lives in `/frontend`, fronted by a public landing page at `/`.
Pages: Login, Projects, API Specs, Test Runs
(with run detail + regression compare), Security Findings, and Fix
Suggestions (approve/reject; patches are exported, never applied).

Local frontend development (backend on :8000, Vite proxy on :5173):

```bash
cd frontend
npm install
npm run dev
```

Single-admin login: set `ADMIN_PASSWORD` and `SESSION_SECRET` in
`.env` (the API fails closed with 503 when either is unset). Sessions
are stateless signed HttpOnly cookies with CSRF protection on
state-changing requests. See `CLAUDE.md` (Phase 6 section) for
architecture, env vars, and auth limitations.

Then:

```bash
pytest              # run the test suite
ruff check app tests
```

## Stack

Python 3.12 · FastAPI · SQLAlchemy 2.0 + Alembic · PostgreSQL · HTTPX · pytest · Ruff · LangGraph (LLM orchestration)

## Security

- GET-only by default; non-GET methods require explicit opt-in
- Host allowlist (default: localhost only)
- Credentials encrypted at rest (Fernet)
- Security findings verified by replay before reporting
- No LLM calls by default; LLM features are opt-in via feature flags

## License

MIT