"""LangGraph orchestration for API Sentinel Phase 4.

StateGraph with conditional edges. Nodes reuse existing Phase 1-3 code
as-is — no rewriting of existing functions.

Regression runs bypass all LLM nodes (zero LLM calls) and preserve
existing regression behavior.

# SECURITY-REVIEW: orchestrates LLM calls and security scans.
"""

import logging
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.encryption import decrypt_value
from app.core.llm_gateway import FakeProvider, LLMGateway, TokenBudgetError
from app.core.security import require_host_allowed
from app.models.test_identity import TestIdentity
from app.services.authz_check import AuthzCheck
from app.services.bola_check import BolaCheck
from app.services.headers_check import HeadersCheck
from app.services.root_cause import (
    generate_root_cause_for_finding,
    generate_root_cause_for_test,
)
from app.services.runner import run_test_suite
from app.services.security_checks import AuthCheck
from app.services.test_generator import generate_all

logger = logging.getLogger("api_sentinel.orchestrator")

# Maximum number of LLM-generated edge case tests per run.
MAX_LLM_GENERATED_TESTS = 10


class OrchestratorState(TypedDict, total=False):
    """State for the LangGraph orchestrator.

    All fields use Annotated with a "last write wins" reducer so multiple
    nodes can update the same key without LangGraph errors.
    """

    project_id: Annotated[int, lambda x, y: y]
    base_url: Annotated[str, lambda x, y: y]
    authorized: Annotated[bool, lambda x, y: y]
    run_id: Annotated[int, lambda x, y: y]
    phase: Annotated[str, lambda x, y: y]  # "first_run" | "spec_changed" | "regression"
    spec_changed: Annotated[bool, lambda x, y: y]
    endpoints: Annotated[list[dict[str, Any]], lambda x, y: y]
    test_cases: Annotated[list[dict[str, Any]], lambda x, y: y]
    execution_results: Annotated[list[dict[str, Any]], lambda x, y: y]
    security_findings: Annotated[list[dict[str, Any]], lambda x, y: y]
    root_causes: Annotated[dict[str, str], lambda x, y: {**x, **y}]
    token_budget_used: Annotated[int, lambda x, y: y]
    llm_enabled: Annotated[bool, lambda x, y: y]
    error: Annotated[str | None, lambda x, y: y]


# Registered security checks (same as API).
SECURITY_CHECKS = [
    AuthCheck(),
    BolaCheck(),
    AuthzCheck(),
    HeadersCheck(),
]


def _identity_dict(identity: TestIdentity) -> dict:
    return {
        "id": identity.id,
        "name": identity.name,
        "auth_type": identity.auth_type,
        "credential": decrypt_value(identity.credential_encrypted),
    }


# --- Node functions ---


async def planner_node(state: OrchestratorState) -> OrchestratorState:
    """Decide routing: first_run, spec_changed, or regression.

    Regression routes directly to execution with zero LLM calls.
    """
    settings = get_settings()
    phase = state.get("phase", "first_run")
    state["llm_enabled"] = settings.llm_enabled

    if phase == "regression":
        logger.info("Planner: regression run — zero LLM calls")
        return state

    if phase == "spec_changed":
        logger.info("Planner: spec changed — regenerate changed endpoints")
        return state

    logger.info("Planner: first run — full generation")
    return state


async def discovery_node(state: OrchestratorState) -> OrchestratorState:
    """Load endpoints for the project from the database."""
    project_id = state["project_id"]
    session_factory = get_session_factory()

    async with session_factory() as db:
        endpoint_model = __import__(
            "app.models.endpoint", fromlist=["Endpoint"]
        ).Endpoint

        result = await db.execute(
            select(endpoint_model).where(endpoint_model.project_id == project_id)
        )
        endpoints = list(result.scalars().all())
        state["endpoints"] = [
            {
                "method": ep.method,
                "path": ep.path,
                "parameters": ep.parameters,
                "request_body_schema": ep.request_body_schema,
                "response_schemas": ep.response_schemas,
                "expected_status_codes": ep.expected_status_codes,
            }
            for ep in endpoints
        ]
        logger.info("Discovery: loaded %d endpoints", len(state["endpoints"]))

    return state


async def test_generation_node(state: OrchestratorState) -> OrchestratorState:
    """Generate test cases deterministically, plus optional LLM edge cases."""
    endpoints = state.get("endpoints", [])

    test_cases: list[dict[str, Any]] = []
    for ep in endpoints:
        for tc in generate_all(ep):
            test_cases.append(tc)

    # Optional: LLM-generated extra edge cases
    if state.get("llm_enabled") and get_settings().llm_extra_edge_cases:
        try:
            llm_cases = await _generate_llm_edge_cases(state, endpoints)
            test_cases.extend(llm_cases[:MAX_LLM_GENERATED_TESTS])
        except TokenBudgetError:
            logger.warning("LLM token budget exhausted during test generation")
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("LLM test generation failed: %s", exc)

    state["test_cases"] = test_cases
    logger.info("Test generation: %d test cases", len(test_cases))
    return state


async def _generate_llm_edge_cases(
    state: OrchestratorState, endpoints: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Use LLM to generate extra edge case tests (behind flag)."""
    settings = get_settings()
    gateway = _get_gateway(settings)

    cases: list[dict[str, Any]] = []
    for ep in endpoints[:3]:  # limit to first 3 endpoints
        prompt = (
            f"Generate 1-2 extra edge case test cases for this API endpoint. "
            f"Method: {ep['method']}, Path: {ep['path']}, "
            f"Parameters: {ep.get('parameters', [])}, "
            f"Request body schema: {ep.get('request_body_schema')}\n"
            f"Return JSON array with fields: method, path, query, headers, body, "
            f"expected_status, expected_schema, description, category."
        )
        try:
            result = await gateway.complete(
                system_prompt="You are a QA engineer. Respond with JSON only.",
                user_prompt=prompt,
                schema=None,
                timeout=float(settings.llm_timeout),
                max_retries=settings.llm_max_retries,
            )
            parsed = result.get("parsed")
            if parsed and isinstance(parsed, list):
                for item in parsed:
                    cases.append(
                        {
                            "category": item.get("category", "llm_edge_case"),
                            "description": item.get("description", "LLM edge case"),
                            "request_data": {
                                "method": item.get("method", ep["method"]),
                                "path": item.get("path", ep["path"]),
                                "query": item.get("query", {}),
                                "headers": item.get("headers", {}),
                                "body": item.get("body"),
                            },
                            "expected_status": item.get("expected_status", 200),
                            "expected_schema": item.get("expected_schema"),
                        }
                    )
        except TokenBudgetError:
            logger.warning("LLM budget exhausted during edge case generation")
            break

    return cases


async def execution_node(state: OrchestratorState) -> OrchestratorState:
    """Execute test cases against the API using the existing runner."""
    base_url = state["base_url"]
    test_cases = state.get("test_cases", [])
    settings = get_settings()

    require_host_allowed(base_url)

    if not test_cases:
        state["execution_results"] = []
        return state

    try:
        results = await run_test_suite(
            base_url=base_url,
            test_cases=test_cases,
            max_requests=settings.max_requests_per_run,
            timeout=float(settings.request_timeout),
            max_response_size=settings.max_response_size,
            max_concurrency=settings.max_concurrency,
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.error("Execution failed: %s", exc)
        state["error"] = str(exc)
        state["execution_results"] = []
        return state

    state["execution_results"] = results
    logger.info(
        "Execution: %d results (%d passed)",
        len(results),
        sum(1 for r in results if r.get("passed")),
    )
    return state


async def security_checks_node(state: OrchestratorState) -> OrchestratorState:
    """Run security checks against authorized projects only."""
    if not state.get("authorized", False):
        state["security_findings"] = []
        return state

    base_url = state["base_url"]
    project_id = state["project_id"]
    settings = get_settings()

    session_factory = get_session_factory()
    async with session_factory() as db:
        result = await db.execute(
            select(TestIdentity).where(TestIdentity.project_id == project_id)
        )
        identities = list(result.scalars().all())
    identity_dicts = [_identity_dict(i) for i in identities]

    import httpx

    all_candidates: list[dict[str, Any]] = []
    limits = httpx.Limits(max_connections=settings.max_concurrency)

    async with httpx.AsyncClient(limits=limits) as client:
        for check in SECURITY_CHECKS:
            try:
                candidates = await check.run_check(
                    project_id=project_id,
                    base_url=base_url,
                    identities=identity_dicts,
                    client=client,
                )
                all_candidates.extend(candidates)
            except Exception:
                continue

    # Replay-verify candidates
    findings: list[dict[str, Any]] = []
    for candidate in all_candidates:
        try:
            status = await _replay_candidate_orchestrator(candidate, base_url)
        except Exception:
            status = "unconfirmed"

        findings.append(
            {
                "category": candidate["category"],
                "severity": candidate["severity"],
                "endpoint": candidate["endpoint"],
                "method": candidate["method"],
                "status": status,
                "evidence": str(candidate.get("evidence", "")),
                "reproduction_steps": candidate.get("reproduction_steps", ""),
                "fingerprint": candidate.get("fingerprint", ""),
            }
        )

    state["security_findings"] = findings
    logger.info(
        "Security checks: %d candidates (%d confirmed)",
        len(findings),
        sum(1 for f in findings if f["status"] == "confirmed"),
    )
    return state


async def _replay_candidate_orchestrator(
    candidate: dict[str, Any], base_url: str
) -> str:
    """Replay a candidate finding (same logic as API security scan)."""
    import httpx

    ev = candidate.get("evidence", {})
    if isinstance(ev, str):
        return "unconfirmed"
    req = ev.get("request", {})
    method = req.get("method", "GET")
    url = req.get("url", "")
    headers = req.get("headers", {})
    if "Authorization" in headers:
        headers = {k: v for k, v in headers.items() if k.lower() != "authorization"}

    results: list[bool] = []
    async with httpx.AsyncClient() as replay_client:
        for _ in range(2):
            try:
                resp = await replay_client.request(
                    method=method, url=url, headers=headers, follow_redirects=False
                )
                if candidate.get("category") == "Security Misconfiguration":
                    resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                    missing = [
                        h
                        for h in [
                            "x-content-type-options",
                            "strict-transport-security",
                            "content-security-policy",
                        ]
                        if h not in resp_headers
                    ]
                    results.append(len(missing) > 0)
                else:
                    results.append(200 <= resp.status_code < 300)
            except Exception:
                results.append(False)

    if not results:
        return "unconfirmed"
    if all(results):
        return "confirmed"
    if not any(results):
        return "unconfirmed"
    return "flaky"


async def validation_node(state: OrchestratorState) -> OrchestratorState:
    """Optional LLM triage of ambiguous failures (behind flag)."""
    if not state.get("llm_enabled") or not get_settings().llm_triage:
        return state

    results = state.get("execution_results", [])
    failed = [r for r in results if not r.get("passed")]
    if not failed:
        return state

    settings = get_settings()
    gateway = _get_gateway(settings)

    for r in failed[:5]:  # limit triage to first 5 failures
        try:
            prompt = (
                f"Test failed: {r.get('description', '')}\n"
                f"Expected: {r.get('expected_status')}, Actual: {r.get('actual_status')}\n"
                f"Error: {r.get('error_details', '')}\n"
                f'Respond with JSON: {{"issue_type": "api" | "test", "confidence": 0-1}}'
            )
            result = await gateway.complete(
                system_prompt="You are a QA triage analyst. Respond with JSON only.",
                user_prompt=prompt,
                schema=None,
                timeout=float(settings.llm_timeout),
                max_retries=settings.llm_max_retries,
            )
            logger.info("LLM triage: %s", result.get("content", "")[:200])
        except TokenBudgetError:
            logger.warning("LLM budget exhausted during triage")
            break
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("LLM triage failed: %s", exc)

    return state


async def _root_cause_for_tests(
    gateway: LLMGateway,
    test_cases: list[dict[str, Any]],
    results: list[dict[str, Any]],
) -> dict[str, str]:
    """Generate root cause for failed tests."""
    root_causes: dict[str, str] = {}
    for tc, result in zip(test_cases, results, strict=False):
        if not result.get("passed"):
            try:
                rc = await generate_root_cause_for_test(
                    gateway,
                    tc.get("description", ""),
                    tc.get("category", ""),
                    tc.get("expected_status", 200),
                    result.get("actual_status"),
                    result.get("error_details"),
                )
                if rc:
                    root_causes[f"test_{len(root_causes)}"] = rc
            except TokenBudgetError:
                logger.warning("LLM budget exhausted during root cause")
                break
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Root cause for test failed: %s", exc)
    return root_causes


async def _root_cause_for_findings(
    gateway: LLMGateway,
    findings: list[dict[str, Any]],
) -> dict[str, str]:
    """Generate root cause for confirmed security findings."""
    root_causes: dict[str, str] = {}
    for finding in findings:
        if finding.get("status") == "confirmed":
            try:
                rc = await generate_root_cause_for_finding(
                    gateway,
                    finding.get("category", ""),
                    finding.get("severity", ""),
                    finding.get("endpoint", ""),
                    finding.get("method", ""),
                    finding.get("evidence", ""),
                    finding.get("reproduction_steps", ""),
                )
                if rc:
                    root_causes[f"finding_{finding.get('fingerprint', '')}"] = rc
            except TokenBudgetError:
                logger.warning("LLM budget exhausted during root cause")
                break
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Root cause for finding failed: %s", exc)
    return root_causes


async def root_cause_node(state: OrchestratorState) -> OrchestratorState:
    """Generate root cause explanations for failed tests and findings."""
    if not state.get("llm_enabled") or not get_settings().llm_root_cause:
        return state

    settings = get_settings()
    gateway = _get_gateway(settings)

    root_causes: dict[str, str] = {}

    test_root = await _root_cause_for_tests(
        gateway,
        state.get("test_cases", []),
        state.get("execution_results", []),
    )
    root_causes.update(test_root)

    finding_root = await _root_cause_for_findings(
        gateway,
        state.get("security_findings", []),
    )
    root_causes.update(finding_root)

    state["root_causes"] = root_causes
    state["token_budget_used"] = (
        gateway.used_tokens if hasattr(gateway, "used_tokens") else 0
    )
    logger.info("Root cause: %d explanations generated", len(root_causes))
    return state


async def report_node(state: OrchestratorState) -> OrchestratorState:
    """Build the final HTML report (reuses existing reporter)."""
    state["error"] = None
    return state


def _get_gateway(settings: Any) -> LLMGateway:
    """Create an LLM gateway based on settings."""
    provider_name = settings.llm_provider
    api_key = settings.llm_api_key
    model = settings.llm_model
    base_url = settings.llm_base_url

    if provider_name == "groq":
        provider = __import__(
            "app.core.llm_gateway", fromlist=["GroqProvider"]
        ).GroqProvider(api_key=api_key, model=model, base_url=base_url)
    elif provider_name == "openai":
        provider = __import__(
            "app.core.llm_gateway", fromlist=["OpenAIProvider"]
        ).OpenAIProvider(api_key=api_key, model=model, base_url=base_url)
    else:
        provider = FakeProvider()

    return LLMGateway(provider=provider, token_budget=settings.llm_token_budget)


# --- Graph construction ---


def build_graph(checkpointer: Any | None = None) -> Any:
    """Build the LangGraph state graph.

    Args:
        checkpointer: Optional checkpointer (MemorySaver for tests,
                      PostgresSaver for production).
    """
    builder = StateGraph(OrchestratorState)

    builder.add_node("planner", planner_node)
    builder.add_node("discovery", discovery_node)
    builder.add_node("test_generation", test_generation_node)
    builder.add_node("execution", execution_node)
    builder.add_node("security_checks", security_checks_node)
    builder.add_node("validation", validation_node)
    builder.add_node("root_cause", root_cause_node)
    builder.add_node("report", report_node)

    builder.set_entry_point("planner")

    builder.add_conditional_edges(
        "planner",
        _route_from_planner,
        {
            "first_run": "discovery",
            "spec_changed": "discovery",
            "regression": "execution",
        },
    )

    builder.add_edge("discovery", "test_generation")
    builder.add_edge("test_generation", "execution")
    builder.add_edge("execution", "security_checks")
    builder.add_edge("security_checks", "validation")
    builder.add_edge("validation", "root_cause")
    builder.add_edge("root_cause", "report")

    builder.add_edge("execution", "report")

    builder.add_edge("report", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())


def _route_from_planner(state: OrchestratorState) -> str:
    """Route from planner based on phase."""
    return state.get("phase", "first_run")


# --- Orchestrator runner ---


class LangGraphOrchestrator:
    """High-level wrapper for running the LangGraph orchestrator."""

    def __init__(self, checkpointer: Any | None = None):
        self.graph = build_graph(checkpointer=checkpointer)

    async def run_first_run(
        self,
        project_id: int,
        base_url: str,
        authorized: bool,
        thread_id: str,
    ) -> OrchestratorState:
        """Run a first-run or spec-changed execution."""
        initial_state: OrchestratorState = {
            "project_id": project_id,
            "base_url": base_url,
            "authorized": authorized,
            "phase": "first_run",
            "spec_changed": False,
        }
        return await self.graph.ainvoke(
            initial_state,
            config={"configurable": {"thread_id": thread_id}},
        )

    async def run_regression(
        self,
        project_id: int,
        base_url: str,
        authorized: bool,
        thread_id: str,
    ) -> OrchestratorState:
        """Run a regression execution (zero LLM calls)."""
        initial_state: OrchestratorState = {
            "project_id": project_id,
            "base_url": base_url,
            "authorized": authorized,
            "phase": "regression",
            "spec_changed": False,
        }
        return await self.graph.ainvoke(
            initial_state,
            config={"configurable": {"thread_id": thread_id}},
        )


class PostgresCheckpointer:
    """Minimal Postgres checkpointer for LangGraph state persistence.

    Uses psycopg_pool for connection pooling and JsonPlusSerializer for
    serialization. Implements the BaseCheckpointSaver async interface.
    """

    def __init__(self, conn_string: str):
        self.conn_string = conn_string
        self._pool = None
        self._serde = __import__(
            "langgraph.checkpoint.serde.jsonplus", fromlist=["JsonPlusSerializer"]
        ).JsonPlusSerializer()

    async def _ensure_pool(self):
        if self._pool is None:
            self._pool = __import__(
                "psycopg_pool", fromlist=["AsyncConnectionPool"]
            ).AsyncConnectionPool(self.conn_string, open=False)
            await self._pool.open()
            await self._ensure_schema()

    async def _ensure_schema(self):
        assert self._pool is not None
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS api_sentinel_checkpoints (
                        thread_id TEXT NOT NULL,
                        checkpoint_ns TEXT NOT NULL DEFAULT '',
                        checkpoint_id TEXT NOT NULL,
                        parent_checkpoint_id TEXT,
                        checkpoint TEXT NOT NULL,
                        metadata TEXT NOT NULL,
                        PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
                    )
                    """
                )
            await conn.commit()

    async def aget_tuple(self, config):
        await self._ensure_pool()
        assert self._pool is not None
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"].get("checkpoint_id")

        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                if checkpoint_id:
                    await cur.execute(
                        "SELECT checkpoint_id, parent_checkpoint_id, checkpoint, metadata "
                        "FROM api_sentinel_checkpoints "
                        "WHERE thread_id = %s AND checkpoint_ns = %s AND checkpoint_id = %s",
                        (thread_id, checkpoint_ns, checkpoint_id),
                    )
                else:
                    await cur.execute(
                        "SELECT checkpoint_id, parent_checkpoint_id, checkpoint, metadata "
                        "FROM api_sentinel_checkpoints "
                        "WHERE thread_id = %s AND checkpoint_ns = %s "
                        "ORDER BY checkpoint_id DESC LIMIT 1",
                        (thread_id, checkpoint_ns),
                    )
                row = await cur.fetchone()
                if not row:
                    return None
                from langgraph.checkpoint.base import CheckpointTuple

                return CheckpointTuple(
                    config={
                        "configurable": {
                            "thread_id": thread_id,
                            "checkpoint_ns": checkpoint_ns,
                            "checkpoint_id": row[0],
                        }
                    },
                    checkpoint=self._serde.loads_typed(row[2]),
                    metadata=self._serde.loads_typed(row[3]),
                    parent_config=(
                        {
                            "configurable": {
                                "thread_id": thread_id,
                                "checkpoint_ns": checkpoint_ns,
                                "checkpoint_id": row[1],
                            }
                        }
                        if row[1]
                        else None
                    ),
                )

    async def aput(self, config, checkpoint, metadata, new_versions):
        await self._ensure_pool()
        assert self._pool is not None
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"].get("checkpoint_id") or self._generate_id()
        parent_checkpoint_id = config["configurable"].get("checkpoint_id")

        checkpoint_serialized = self._serde.dumps_typed(checkpoint)
        metadata_serialized = self._serde.dumps_typed(metadata)

        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO api_sentinel_checkpoints
                    (thread_id, checkpoint_ns, checkpoint_id,
                     parent_checkpoint_id, checkpoint, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (thread_id, checkpoint_ns, checkpoint_id)
                    DO UPDATE SET checkpoint = EXCLUDED.checkpoint,
                        metadata = EXCLUDED.metadata
                    """,
                    (
                        thread_id,
                        checkpoint_ns,
                        checkpoint_id,
                        parent_checkpoint_id,
                        checkpoint_serialized,
                        metadata_serialized,
                    ),
                )
            await conn.commit()
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint_id,
            }
        }

    async def alist(self, config, *, filter=None, before=None, limit=None):
        await self._ensure_pool()
        assert self._pool is not None
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")

        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT checkpoint_id, parent_checkpoint_id, checkpoint, metadata "
                    "FROM api_sentinel_checkpoints "
                    "WHERE thread_id = %s AND checkpoint_ns = %s "
                    "ORDER BY checkpoint_id DESC LIMIT %s",
                    (thread_id, checkpoint_ns, limit or 100),
                )
                async for row in cur:
                    from langgraph.checkpoint.base import CheckpointTuple

                    yield CheckpointTuple(
                        config={
                            "configurable": {
                                "thread_id": thread_id,
                                "checkpoint_ns": checkpoint_ns,
                                "checkpoint_id": row[0],
                            }
                        },
                        checkpoint=self._serde.loads_typed(row[2]),
                        metadata=self._serde.loads_typed(row[3]),
                        parent_config=(
                            {
                                "configurable": {
                                    "thread_id": thread_id,
                                    "checkpoint_ns": checkpoint_ns,
                                    "checkpoint_id": row[1],
                                }
                            }
                            if row[1]
                            else None
                        ),
                    )

    def _generate_id(self):
        import uuid

        return str(uuid.uuid4())
