"""End-to-end test against the demo API.

Flow:
  1. Create a project whose base_url is http://localhost (allowed by default).
  2. Fetch the demo FastAPI app's OpenAPI spec via ASGITransport.
  3. Parse it, store endpoints + generated test cases.
  4. Run the suite with POST explicitly enabled (ALLOW_NON_GET_METHODS=true).
  5. Assert results are stored.
"""

import hashlib
import os

import pytest
from app.core.config import get_settings
from app.core.database import Base, get_session_factory
from app.demo.main import app as demo_app
from app.models import test_case as test_case_module
from app.models.api_spec import ApiSpec
from app.models.endpoint import Endpoint
from app.models.project import Project
from app.models.run import Run
from app.models.run_result import RunResult
from app.services.runner import run_test_suite
from app.services.spec_parser import parse_spec
from app.services.test_generator import generate_all
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_e2e_demo_api_run():
    # Ensure settings allow non-GET methods (POST on /items) and localhost
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["ALLOW_NON_GET_METHODS"] = "true"
    settings = get_settings()

    eng = create_async_engine(settings.database_url, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Point the module-level engine/session at our test engine
    import app.core.database as db_mod

    db_mod._engine = eng
    db_mod._session_factory = get_session_factory()

    session_factory = get_session_factory()
    async with session_factory() as session:
        # 1. Create project
        project = Project(name="Demo Project", base_url="http://localhost")
        session.add(project)
        await session.commit()
        await session.refresh(project)

        # 2. Fetch demo OpenAPI spec via ASGITransport (no real network)
        transport = ASGITransport(app=demo_app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/openapi.json")
            assert resp.status_code == 200
            spec_content = resp.text

        # 3. Parse spec
        parsed = parse_spec(spec_content)
        assert len(parsed["endpoints"]) >= 4

        # 4. Store spec, endpoints, and generated test cases
        content_hash = hashlib.sha256(spec_content.encode()).hexdigest()
        api_spec = ApiSpec(
            project_id=project.id,
            filename="demo.json",
            content=spec_content,
            content_hash=content_hash,
        )
        session.add(api_spec)
        await session.flush()

        for ep in parsed["endpoints"]:
            endpoint = Endpoint(
                project_id=project.id,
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

            for tc in generate_all(ep):
                session.add(
                    test_case_module.TestCase(
                        project_id=project.id,
                        endpoint_id=endpoint.id,
                        category=tc["category"],
                        description=tc["description"],
                        request_data=tc["request_data"],
                        expected_status=tc["expected_status"],
                        expected_schema=tc.get("expected_schema"),
                    )
                )

        await session.commit()

        # 5. Load test cases and run against demo API
        result = await session.execute(
            select(test_case_module.TestCase).where(
                test_case_module.TestCase.project_id == project.id
            )
        )
        test_cases = list(result.scalars().all())
        assert len(test_cases) > 0

        tc_dicts = [
            {
                "category": tc.category,
                "description": tc.description,
                "request_data": tc.request_data or {},
                "expected_status": tc.expected_status,
                "expected_schema": tc.expected_schema,
            }
            for tc in test_cases
        ]

        results = await run_test_suite(
            base_url="http://localhost",
            test_cases=tc_dicts,
            max_requests=settings.max_requests_per_run,
            timeout=float(settings.request_timeout),
            max_response_size=settings.max_response_size,
            max_concurrency=settings.max_concurrency,
        )

        # 6. Persist results
        run = Run(project_id=project.id, status="completed", total=len(test_cases))
        session.add(run)
        await session.flush()

        passed = failed = 0
        for tc, res in zip(test_cases, results, strict=False):
            session.add(
                RunResult(
                    run_id=run.id,
                    test_case_id=tc.id,
                    category=tc.category,
                    description=tc.description,
                    passed=res.get("passed", False),
                    expected_status=tc.expected_status,
                    actual_status=res.get("actual_status"),
                    expected_schema=tc.expected_schema,
                    actual_body=res.get("actual_body"),
                    response_time_ms=res.get("response_time_ms"),
                    error_details=res.get("error_details"),
                )
            )
            if res.get("passed"):
                passed += 1
            else:
                failed += 1

        run.passed = passed
        run.failed = failed
        await session.commit()

        # 7. Assertions
        assert run.total == len(test_cases)
        rr_result = await session.execute(select(RunResult).where(RunResult.run_id == run.id))
        run_results = list(rr_result.scalars().all())
        assert len(run_results) == len(test_cases)

    await eng.dispose()

    # Restore env
    os.environ.pop("ALLOW_NON_GET_METHODS", None)
    cfg.get_settings.cache_clear()
