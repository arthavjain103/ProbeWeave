"""RBAC test plan routes (Phase 7).

LLM proposes a role-permission matrix (always "proposed"); a QA
engineer edits/approves it; execution runs deterministic probes via
``dynamic_security_checks`` and replay-verifies candidates before
storing findings. The LLM never confirms vulnerabilities.

# SECURITY-REVIEW: orchestrates security probes with role credentials
(decrypted server-side only, never returned).
"""

import json

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.params import (
    PaginationParams,
    apply_pagination,
    count_total,
    set_total_count,
)
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.encryption import decrypt_value
from app.core.llm_gateway import (
    FakeProvider,
    GroqProvider,
    LLMError,
    LLMGateway,
    OpenAIProvider,
    TokenBudgetError,
)
from app.core.security import require_host_allowed
from app.models.api_spec import ApiSpec
from app.models.endpoint import Endpoint
from app.models.finding import Finding
from app.models.project import Project
from app.models.rbac_test_plan import RbacTestPlan
from app.models.run import Run
from app.models.test_identity import TestIdentity
from app.services.dynamic_security_checks import execute_rbac_probes
from app.services.rbac_matrix import RbacMatrixService, validate_matrix

router = APIRouter(tags=["rbac"])


class PlanCreate(BaseModel):
    role_description: str = Field(..., min_length=10, max_length=4000)
    spec_id: int | None = Field(default=None, gt=0)


class MatrixUpdate(BaseModel):
    matrix: dict


class PlanOut(BaseModel):
    id: int
    project_id: int
    spec_id: int | None
    role_description: str
    matrix: dict
    status: str
    llm_model: str | None
    created_at: str | None
    updated_at: str | None


class ExecuteResponse(BaseModel):
    plan_id: int
    run_id: int
    probes_sent: int
    skipped_unknown: int
    skipped_missing_identity: int
    skipped_non_get: int
    skipped_ownership_single: int
    candidates: int
    confirmed: int
    unconfirmed: int
    flaky: int


def _build_gateway() -> LLMGateway:
    """Create an LLM gateway from settings (same selection as Phase 4)."""
    settings = get_settings()
    if settings.llm_provider == "groq":
        provider: object = GroqProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            base_url=settings.llm_base_url,
        )
    elif settings.llm_provider == "openai":
        provider = OpenAIProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            base_url=settings.llm_base_url,
        )
    else:
        provider = FakeProvider()
    return LLMGateway(provider=provider, token_budget=settings.llm_token_budget)  # type: ignore[arg-type]


def _parse_matrix(raw: object) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _plan_out(plan: RbacTestPlan) -> PlanOut:
    return PlanOut(
        id=plan.id,
        project_id=plan.project_id,
        spec_id=plan.spec_id,
        role_description=plan.role_description,
        matrix=_parse_matrix(plan.matrix),
        status=plan.status,
        llm_model=plan.llm_model,
        created_at=str(plan.created_at) if plan.created_at else None,
        updated_at=str(plan.updated_at) if plan.updated_at else None,
    )


async def _load_endpoints(
    session: AsyncSession, project_id: int, spec_id: int | None
) -> tuple[ApiSpec, list[dict]]:
    """Resolve a spec (explicit or latest) and its endpoint dicts."""
    if spec_id is not None:
        spec = await session.get(ApiSpec, spec_id)
        if spec is None or spec.project_id != project_id:
            raise HTTPException(status_code=404, detail="Spec not found")
    else:
        result = await session.execute(
            select(ApiSpec)
            .where(ApiSpec.project_id == project_id)
            .order_by(ApiSpec.version.desc())
            .limit(1)
        )
        spec = result.scalar_one_or_none()
        if spec is None:
            raise HTTPException(
                status_code=400,
                detail="No spec uploaded for this project yet",
            )
    ep_result = await session.execute(
        select(Endpoint).where(Endpoint.spec_id == spec.id).order_by(Endpoint.path, Endpoint.method)
    )
    endpoints = [
        {
            "method": ep.method,
            "path": ep.path,
            "summary": "",
            "parameters": ep.parameters or [],
            "request_body_schema": ep.request_body_schema,
            "response_schemas": ep.response_schemas or {},
            "expected_status_codes": ep.expected_status_codes or [200],
            "security": ep.security,
        }
        for ep in ep_result.scalars().all()
    ]
    return spec, endpoints


async def _get_plan(session: AsyncSession, plan_id: int) -> RbacTestPlan:
    plan = await session.get(RbacTestPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="RBAC test plan not found")
    return plan


@router.post("/projects/{project_id}/rbac/plans", response_model=PlanOut, status_code=201)
async def create_rbac_plan(
    payload: PlanCreate,
    project_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> PlanOut:
    """Ask the LLM to propose a role-permission matrix (always proposed)."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    settings = get_settings()
    if not (settings.llm_enabled and settings.llm_rbac_matrix):
        raise HTTPException(
            status_code=503,
            detail=("RBAC matrix generation requires LLM_ENABLED=true and LLM_RBAC_MATRIX=true"),
        )

    spec, endpoints = await _load_endpoints(session, project_id, payload.spec_id)
    if not endpoints:
        raise HTTPException(
            status_code=400,
            detail="Spec contains no endpoints to build a matrix from",
        )

    service = RbacMatrixService(_build_gateway())
    try:
        matrix = await service.propose(payload.role_description, endpoints)
    except TokenBudgetError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from None
    except LLMError as exc:
        raise HTTPException(status_code=502, detail="LLM provider unavailable") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None

    plan = RbacTestPlan(
        project_id=project_id,
        spec_id=spec.id,
        role_description=payload.role_description,
        matrix=json.dumps(matrix),
        status="proposed",
        llm_model=settings.llm_model,
    )
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return _plan_out(plan)


@router.get("/projects/{project_id}/rbac/plans", response_model=list[PlanOut])
async def list_rbac_plans(
    response: Response,
    project_id: int = Path(..., gt=0),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> list[PlanOut]:
    """List RBAC test plans for a project (newest first)."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    stmt = select(RbacTestPlan).where(RbacTestPlan.project_id == project_id)
    total = await count_total(session, stmt)
    set_total_count(response, total)
    stmt = stmt.order_by(RbacTestPlan.created_at.desc(), RbacTestPlan.id.desc())
    stmt = apply_pagination(stmt, pagination)
    result = await session.execute(stmt)
    return [_plan_out(p) for p in result.scalars().all()]


@router.get("/rbac/plans/{plan_id}", response_model=PlanOut)
async def get_rbac_plan(
    plan_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> PlanOut:
    """Get one RBAC test plan with its matrix."""
    return _plan_out(await _get_plan(session, plan_id))


@router.put("/rbac/plans/{plan_id}/matrix", response_model=PlanOut)
async def update_rbac_matrix(
    payload: MatrixUpdate,
    plan_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> PlanOut:
    """QA edits to a proposed matrix (validated against spec endpoints)."""
    plan = await _get_plan(session, plan_id)
    if plan.status != "proposed":
        raise HTTPException(
            status_code=409,
            detail=f"Plan is {plan.status}; only proposed plans can be edited",
        )
    _spec, endpoints = await _load_endpoints(session, plan.project_id, plan.spec_id)
    try:
        matrix = validate_matrix(payload.matrix, endpoints)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid matrix: {exc}") from None
    plan.matrix = json.dumps(matrix)
    await session.commit()
    await session.refresh(plan)
    return _plan_out(plan)


async def _transition(session: AsyncSession, plan_id: int, target: str) -> PlanOut:
    plan = await _get_plan(session, plan_id)
    if plan.status != "proposed":
        raise HTTPException(
            status_code=409,
            detail=f"Plan is {plan.status}; only proposed plans can change state",
        )
    plan.status = target
    await session.commit()
    await session.refresh(plan)
    return _plan_out(plan)


@router.post("/rbac/plans/{plan_id}/approve", response_model=PlanOut)
async def approve_rbac_plan(
    plan_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> PlanOut:
    """QA approval: proposed -> approved (required before execution)."""
    return await _transition(session, plan_id, "approved")


@router.post("/rbac/plans/{plan_id}/reject", response_model=PlanOut)
async def reject_rbac_plan(
    plan_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> PlanOut:
    """QA rejection: proposed -> rejected."""
    return await _transition(session, plan_id, "rejected")


@router.post("/rbac/plans/{plan_id}/execute", response_model=ExecuteResponse)
async def execute_rbac_plan(
    plan_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> ExecuteResponse:
    """Execute an approved plan's probes and store replay-verified findings.

    Requires an authorized project and an allowlisted host. Deterministic
    probes + replay decide confirmation; the LLM matrix is only the plan.
    """
    plan = await _get_plan(session, plan_id)
    if plan.status != "approved":
        raise HTTPException(
            status_code=409,
            detail=f"Plan is {plan.status}; only approved plans can be executed",
        )
    project = await session.get(Project, plan.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.authorized:
        raise HTTPException(
            status_code=403,
            detail="Project is not authorized for security checks",
        )
    try:
        require_host_allowed(project.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None

    _spec, endpoints = await _load_endpoints(session, plan.project_id, plan.spec_id)
    matrix = _parse_matrix(plan.matrix)

    # SECURITY-REVIEW: handles credentials (decrypted for live probes only).
    id_result = await session.execute(
        select(TestIdentity).where(TestIdentity.project_id == plan.project_id)
    )
    identities = [
        {
            "id": i.id,
            "name": i.name,
            "auth_type": i.auth_type,
            "credential": decrypt_value(i.credential_encrypted),
        }
        for i in id_result.scalars().all()
    ]

    settings = get_settings()
    run = Run(project_id=plan.project_id, status="running")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    limits = httpx.Limits(max_connections=settings.max_concurrency)
    async with httpx.AsyncClient(limits=limits) as client:
        candidates, summary = await execute_rbac_probes(
            base_url=project.base_url,
            endpoints=endpoints,
            matrix=matrix,
            identities=identities,
            client=client,
            allow_non_get=settings.allow_non_get_methods,
            timeout=float(settings.request_timeout),
        )

    session_factory = get_session_factory()
    async with session_factory() as db:
        existing_result = await db.execute(
            select(Finding).where(Finding.project_id == plan.project_id)
        )
        existing_by_fp = {f.fingerprint: f for f in existing_result.scalars().all()}
        for candidate in candidates:
            # Strip internal replay data (contains live credentials).
            candidate.pop("_probe", None)
            candidate.pop("_actual_status", None)
            evidence_text = json.dumps(candidate.get("evidence"), default=str)
            existing = existing_by_fp.get(candidate["fingerprint"])
            if existing:
                existing.status = candidate["status"]
                existing.severity = candidate["severity"]
                existing.evidence = evidence_text
                existing.reproduction_steps = candidate.get("reproduction_steps")
                existing.run_id = run.id
            else:
                db.add(
                    Finding(
                        project_id=plan.project_id,
                        run_id=run.id,
                        category=candidate["category"],
                        severity=candidate["severity"],
                        endpoint=candidate["endpoint"],
                        method=candidate["method"],
                        evidence=evidence_text,
                        reproduction_steps=candidate.get("reproduction_steps"),
                        status=candidate["status"],
                        fingerprint=candidate["fingerprint"],
                    )
                )
        run_row = await db.get(Run, run.id)
        if run_row:
            run_row.status = "completed"
            run_row.total = summary["probes_sent"]
            run_row.passed = summary["probes_sent"] - summary["candidates"]
            run_row.failed = summary["candidates"]
        plan_row = await db.get(RbacTestPlan, plan.id)
        if plan_row:
            plan_row.status = "executed"
        await db.commit()

    return ExecuteResponse(
        plan_id=plan.id,
        run_id=run.id,
        probes_sent=summary["probes_sent"],
        skipped_unknown=summary["skipped_unknown"],
        skipped_missing_identity=summary["skipped_missing_identity"],
        skipped_non_get=summary["skipped_non_get"],
        skipped_ownership_single=summary["skipped_ownership_single"],
        candidates=summary["candidates"],
        confirmed=summary["confirmed"],
        unconfirmed=summary["unconfirmed"],
        flaky=summary["flaky"],
    )
