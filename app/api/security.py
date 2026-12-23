"""Security scan routes.

Runs security checks against an authorized project, replay-verifies
candidates, and stores findings. Refuses to run if the project is not
authorized or its host is not on the allowlist.

# SECURITY-REVIEW: orchestrates security scans that fetch user-supplied URLs
(runner.run_test_case is the single fetch point).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.params import (
    PaginationParams,
    apply_pagination,
    count_total,
    set_total_count,
    validate_sort,
)
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.encryption import decrypt_value
from app.core.redaction import parse_and_sanitize_evidence, sanitize_text
from app.core.security import require_host_allowed
from app.models.finding import Finding
from app.models.project import Project
from app.models.run import Run
from app.models.test_identity import TestIdentity
from app.services.authz_check import AuthzCheck
from app.services.bola_check import BolaCheck
from app.services.headers_check import HeadersCheck
from app.services.security_checks import AuthCheck

router = APIRouter(prefix="/security", tags=["security"])

# Registered security checks (modular, new checks can be added).
CHECKS = [
    AuthCheck(),
    BolaCheck(),
    AuthzCheck(),
    HeadersCheck(),
]


class SecurityScanResponse(BaseModel):
    project_id: int
    candidates: int
    confirmed: int
    unconfirmed: int
    flaky: int
    findings: list[dict]


class FindingOut(BaseModel):
    id: int
    category: str
    severity: str
    endpoint: str
    method: str
    status: str
    fingerprint: str
    created_at: str
    suggestion_status: str | None = None

    model_config = {"from_attributes": True}


class FindingDetail(FindingOut):
    evidence: Any = None
    reproduction_steps: str | None = None
    root_cause: str | None = None
    run_id: int | None = None
    project_id: int | None = None


def _identity_dict(identity: TestIdentity) -> dict:
    """Return identity dict with decrypted credential (never logged/returned)."""
    return {
        "id": identity.id,
        "name": identity.name,
        "auth_type": identity.auth_type,
        "credential": decrypt_value(identity.credential_encrypted),
    }


@router.post("/scan", response_model=SecurityScanResponse, status_code=202)
async def security_scan(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> SecurityScanResponse:
    """Run security checks against an authorized project.

    Refuses if project is not authorized or host not on allowlist.
    """
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not project.authorized:
        raise HTTPException(
            status_code=403,
            detail="Project is not authorized for security checks",
        )

    # Safety: host allowlist
    require_host_allowed(project.base_url)

    # Load identities
    result = await session.execute(
        select(TestIdentity).where(TestIdentity.project_id == project_id)
    )
    identities = list(result.scalars().all())
    identity_dicts = [_identity_dict(i) for i in identities]

    settings = get_settings()
    session_factory = get_session_factory()

    # Create a run to associate findings with
    run = Run(project_id=project_id, status="running")
    session.add(run)
    await session.commit()
    await session.refresh(run)

    # Run checks
    import httpx

    all_candidates: list[dict] = []
    limits = httpx.Limits(max_connections=settings.max_concurrency)

    async with httpx.AsyncClient(limits=limits) as client:
        for check in CHECKS:
            try:
                candidates = await check.run_check(
                    project_id=project_id,
                    base_url=project.base_url,
                    identities=identity_dicts,
                    client=client,
                )
                all_candidates.extend(candidates)
            except Exception:
                continue

    # Replay-verify each candidate and store findings
    confirmed_count = 0
    unconfirmed_count = 0
    flaky_count = 0

    async with session_factory() as db:
        existing_result = await db.execute(select(Finding).where(Finding.project_id == project_id))
        existing_by_fp = {f.fingerprint: f for f in existing_result.scalars().all()}

        for candidate in all_candidates:
            status = await _replay_candidate(candidate)

            if status == "confirmed":
                confirmed_count += 1
            elif status == "flaky":
                flaky_count += 1
            else:
                unconfirmed_count += 1

            fingerprint = candidate["fingerprint"]
            existing = existing_by_fp.get(fingerprint)

            if existing:
                existing.status = status
                existing.severity = candidate["severity"]
                existing.evidence = str(candidate.get("evidence"))
                existing.reproduction_steps = candidate.get("reproduction_steps")
                existing.run_id = run.id
            else:
                finding = Finding(
                    project_id=project_id,
                    run_id=run.id,
                    category=candidate["category"],
                    severity=candidate["severity"],
                    endpoint=candidate["endpoint"],
                    method=candidate["method"],
                    evidence=str(candidate.get("evidence")),
                    reproduction_steps=candidate.get("reproduction_steps"),
                    status=status,
                    fingerprint=fingerprint,
                )
                db.add(finding)

        run = await db.get(Run, run.id)
        if run:
            run.status = "completed"
            await db.commit()

    return SecurityScanResponse(
        project_id=project_id,
        candidates=len(all_candidates),
        confirmed=confirmed_count,
        unconfirmed=unconfirmed_count,
        flaky=flaky_count,
        findings=[],
    )


async def _replay_candidate(candidate: dict) -> str:
    """Re-run the candidate's request up to 2 times to verify it reproduces.

    Returns: "confirmed" | "unconfirmed" | "flaky"
    """
    import httpx

    ev = candidate.get("evidence", {})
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
                    method=method,
                    url=url,
                    headers=headers,
                    follow_redirects=False,
                )
                if candidate["category"] == "Security Misconfiguration":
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


FINDING_SORT_FIELDS = {"created_at", "severity", "status"}
_SEVERITY_ORDER = case(
    (Finding.severity == "critical", 0),
    (Finding.severity == "high", 1),
    (Finding.severity == "medium", 2),
    (Finding.severity == "low", 3),
    else_=4,
)
_STATUS_FIRST = case(
    (Finding.status == "confirmed", 0),
    (Finding.status == "unconfirmed", 1),
    (Finding.status == "flaky", 2),
    else_=3,
)


@router.get("/findings", response_model=list[FindingOut])
async def list_findings(
    response: Response,
    project_id: int,
    status: str | None = Query(default=None, max_length=50),
    severity: str | None = Query(default=None, max_length=50),
    category: str | None = Query(default=None, max_length=100),
    sort: str | None = Query(default=None, max_length=50),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> list[FindingOut]:
    """List findings for a project: confirmed first, then unconfirmed."""
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    sort_field = validate_sort(sort, FINDING_SORT_FIELDS, "created_at")
    stmt = select(Finding).where(Finding.project_id == project_id)
    if status:
        stmt = stmt.where(Finding.status == status)
    if severity:
        stmt = stmt.where(Finding.severity == severity)
    if category:
        stmt = stmt.where(Finding.category == category)
    total = await count_total(session, stmt)
    set_total_count(response, total)

    if sort_field == "severity":
        stmt = stmt.order_by(_STATUS_FIRST.asc(), _SEVERITY_ORDER.asc(), Finding.created_at.desc())
    elif sort_field == "status":
        stmt = stmt.order_by(_STATUS_FIRST.asc(), Finding.created_at.desc())
    else:
        stmt = stmt.order_by(_STATUS_FIRST.asc(), _SEVERITY_ORDER.asc(), Finding.created_at.desc())
    stmt = stmt.order_by(Finding.id.desc())
    stmt = apply_pagination(stmt, pagination)
    result = await session.execute(stmt)
    return [
        FindingOut(
            id=f.id,
            category=f.category,
            severity=f.severity,
            endpoint=f.endpoint,
            method=f.method,
            status=f.status,
            fingerprint=f.fingerprint,
            created_at=str(f.created_at) if f.created_at else "",
            suggestion_status=f.suggestion_status,
        )
        for f in result.scalars().all()
    ]


@router.get("/findings/{finding_id}", response_model=FindingDetail)
async def get_finding(
    finding_id: int = Path(..., gt=0),
    session: AsyncSession = Depends(get_session),
) -> FindingDetail:
    """Get one finding with redacted evidence and reproduction steps."""
    finding = await session.get(Finding, finding_id)
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")
    return FindingDetail(
        id=finding.id,
        category=finding.category,
        severity=finding.severity,
        endpoint=finding.endpoint,
        method=finding.method,
        status=finding.status,
        fingerprint=finding.fingerprint,
        created_at=str(finding.created_at) if finding.created_at else "",
        suggestion_status=finding.suggestion_status,
        evidence=parse_and_sanitize_evidence(finding.evidence),
        reproduction_steps=sanitize_text(finding.reproduction_steps),
        root_cause=sanitize_text(finding.root_cause),
        run_id=finding.run_id,
        project_id=finding.project_id,
    )
