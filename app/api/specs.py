"""Spec upload routes.

Handles OpenAPI spec upload with:
- Content hash dedup (re-uploading identical content returns 409)
- Spec versioning (each new unique spec increments version)
- Change detection (diff against previous version)
- Test case reuse (unchanged endpoints keep reusable test cases;
  added/changed endpoints get regenerated test cases)
"""

import hashlib

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.models.api_spec import ApiSpec
from app.models.endpoint import Endpoint
from app.models.project import Project
from app.models.test_case import TestCase
from app.services.spec_diff import diff_specs
from app.services.spec_parser import parse_spec
from app.services.test_generator import generate_all

router = APIRouter(prefix="/projects", tags=["specs"])


class SpecDiffSummary(BaseModel):
    added: int = 0
    removed: int = 0
    changed: int = 0


class SpecUploadResponse(BaseModel):
    spec_id: int
    project_id: int
    version: int
    endpoints_parsed: int
    test_cases_generated: int
    test_cases_reused: int = 0
    diff: SpecDiffSummary


async def _read_and_parse_uploaded_file(
    file: UploadFile,
) -> tuple[str, dict]:
    """Read and parse an uploaded OpenAPI file.

    Returns (content, parsed_spec).
    """
    content_bytes = await file.read()
    try:
        content = content_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="File must be UTF-8 text") from exc

    try:
        parsed = parse_spec(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    return content, parsed


async def _check_spec_dedup(session: AsyncSession, project_id: int, content_hash: str) -> None:
    """Raise 409 if the same content hash already exists for the project."""
    existing = await session.execute(
        select(ApiSpec).where(
            ApiSpec.project_id == project_id,
            ApiSpec.content_hash == content_hash,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="This spec was already uploaded (identical content)",
        )


async def _determine_version_and_diff(
    session: AsyncSession,
    project_id: int,
    content: str,
    parsed: dict,
) -> tuple[int, int | None, dict, int | None]:
    """Determine the new version number, parent spec id, diff, and latest spec id."""
    latest_result = await session.execute(
        select(ApiSpec)
        .where(ApiSpec.project_id == project_id)
        .order_by(ApiSpec.version.desc())
        .limit(1)
    )
    latest_spec = latest_result.scalar_one_or_none()

    if latest_spec is None:
        return 1, None, {"added": [], "removed": [], "changed": []}, None

    new_version = latest_spec.version + 1
    parent_spec_id = latest_spec.id

    try:
        old_parsed = parse_spec(latest_spec.content)
    except ValueError:
        old_parsed = None

    diff = (
        diff_specs(old_parsed, parsed)
        if old_parsed is not None
        else {
            "added": [],
            "removed": [],
            "changed": [],
        }
    )
    return new_version, parent_spec_id, diff, latest_spec.id


async def _create_endpoints_and_test_cases(
    session: AsyncSession,
    project_id: int,
    api_spec: ApiSpec,
    parsed: dict,
    diff: dict,
    latest_spec_id: int | None,
) -> tuple[int, int, int]:
    """Create endpoints and test cases for the new spec version.

    Returns (endpoints_created, test_cases_generated, test_cases_reused).
    """
    changed_keys = {(ep["method"], ep["path"]) for ep in diff.get("changed", [])}
    added_keys = {(ep["method"], ep["path"]) for ep in diff.get("added", [])}
    removed_keys = {(ep["method"], ep["path"]) for ep in diff.get("removed", [])}
    is_first_upload = latest_spec_id is None

    # Build lookup of old endpoints for reuse
    old_endpoints_by_key: dict[tuple[str, str], Endpoint] = {}
    if latest_spec_id is not None:
        old_result = await session.execute(
            select(Endpoint).where(Endpoint.spec_id == latest_spec_id)
        )
        for old_ep in old_result.scalars().all():
            old_endpoints_by_key[(old_ep.method, old_ep.path)] = old_ep

    endpoints_created = 0
    test_cases_generated = 0
    test_cases_reused = 0

    for ep in parsed.get("endpoints", []):
        key = (ep["method"], ep["path"])
        is_added = key in added_keys
        is_changed = key in changed_keys
        is_unchanged = not is_first_upload and not (is_added or is_changed or key in removed_keys)

        endpoint = Endpoint(
            project_id=project_id,
            spec_id=api_spec.id,
            method=ep["method"],
            path=ep["path"],
            parameters=ep.get("parameters"),
            request_body_schema=ep.get("request_body_schema"),
            response_schemas=ep.get("response_schemas"),
            expected_status_codes=ep.get("expected_status_codes"),
        )
        session.add(endpoint)
        await session.flush()
        endpoints_created += 1

        if is_unchanged:
            old_ep = old_endpoints_by_key.get(key)
            if old_ep is not None:
                old_result = await session.execute(
                    select(TestCase).where(TestCase.endpoint_id == old_ep.id)
                )
                for old_tc in old_result.scalars().all():
                    session.add(
                        TestCase(
                            project_id=project_id,
                            endpoint_id=endpoint.id,
                            category=old_tc.category,
                            description=old_tc.description,
                            request_data=old_tc.request_data,
                            expected_status=old_tc.expected_status,
                            expected_schema=old_tc.expected_schema,
                            reusable=True,
                        )
                    )
                    test_cases_reused += 1
        else:
            for tc in generate_all(ep):
                session.add(
                    TestCase(
                        project_id=project_id,
                        endpoint_id=endpoint.id,
                        category=tc["category"],
                        description=tc["description"],
                        request_data=tc["request_data"],
                        expected_status=tc["expected_status"],
                        expected_schema=tc.get("expected_schema"),
                        reusable=True,
                    )
                )
                test_cases_generated += 1

    return endpoints_created, test_cases_generated, test_cases_reused


@router.post("/{project_id}/specs", response_model=SpecUploadResponse, status_code=201)
async def upload_spec(
    project_id: int,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> SpecUploadResponse:
    """Upload an OpenAPI file (JSON or YAML), validate it, parse endpoints,
    generate/reuse test cases, and store everything in PostgreSQL.
    """
    # Verify project exists
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Read and parse
    content, parsed = await _read_and_parse_uploaded_file(file)

    # Content hash dedup
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    await _check_spec_dedup(session, project_id, content_hash)

    # Version and diff
    new_version, parent_spec_id, diff, latest_spec_id = await _determine_version_and_diff(
        session, project_id, content, parsed
    )

    # Store the new spec
    api_spec = ApiSpec(
        project_id=project_id,
        filename=file.filename or "spec",
        content=content,
        content_hash=content_hash,
        version=new_version,
        parent_spec_id=parent_spec_id,
    )
    session.add(api_spec)
    await session.flush()

    # Endpoints and test cases
    (
        endpoints_created,
        test_cases_generated,
        test_cases_reused,
    ) = await _create_endpoints_and_test_cases(
        session, project_id, api_spec, parsed, diff, latest_spec_id
    )

    await session.commit()

    return SpecUploadResponse(
        spec_id=api_spec.id,
        project_id=project_id,
        version=new_version,
        endpoints_parsed=endpoints_created,
        test_cases_generated=test_cases_generated,
        test_cases_reused=test_cases_reused,
        diff=SpecDiffSummary(
            added=len(diff.get("added", [])),
            removed=len(diff.get("removed", [])),
            changed=len(diff.get("changed", [])),
        ),
    )
