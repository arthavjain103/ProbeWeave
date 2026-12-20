"""End-to-end regression test against the demo API.

Flow:
  1. Create a project whose base_url is http://localhost.
  2. Fetch the demo FastAPI app's OpenAPI spec (v1).
  3. Upload spec v1 via API — parses, generates test cases.
  4. Run tests via POST /runs.
  5. Change the spec (modify /hello expected status 200 → 404 to simulate
     a behavior change) and upload as v2.
  6. Run regression via POST /runs/regress.
  7. Compare runs via GET /runs/{id}/compare and verify classifications.
"""

import asyncio
import hashlib
import json
import os

import pytest
from app.core.config import get_settings
from app.demo.main import app as demo_app
from app.models.run import Run
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select


@pytest.mark.asyncio
async def test_e2e_regression_run(async_client, session):
    # Ensure settings allow non-GET methods (POST on /items) and localhost
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    os.environ["ALLOW_NON_GET_METHODS"] = "true"
    get_settings()

    # 1. Create project via API
    resp = await async_client.post(
        "/projects",
        json={"name": "E2E Regress Project", "base_url": "http://localhost"},
    )
    assert resp.status_code == 201, resp.text
    project_id = resp.json()["id"]

    # 2. Fetch demo OpenAPI spec (v1) via ASGITransport
    transport = ASGITransport(app=demo_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/openapi.json")
        assert resp.status_code == 200
        spec_v1 = resp.text

    # 3. Upload spec v1 via API
    content_hash_v1 = hashlib.sha256(spec_v1.encode()).hexdigest()
    resp = await async_client.post(
        f"/projects/{project_id}/specs",
        files={"file": ("spec.json", spec_v1, "application/json")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["version"] == 1
    assert data["endpoints_parsed"] >= 4

    # 4. Run tests via POST /runs (POST enabled via ALLOW_NON_GET_METHODS)
    resp = await async_client.post(
        "/runs",
        json={"project_id": project_id, "allow_non_get": True},
    )
    assert resp.status_code == 202, resp.text
    run1_id = resp.json()["run_id"]

    # Wait for the background run to complete
    for _ in range(50):
        await asyncio.sleep(0.1)
        result = await session.execute(select(Run).where(Run.id == run1_id))
        run = result.scalar_one_or_none()
        if run and run.status == "completed":
            break
    assert run is not None and run.status == "completed", "Run did not complete"
    assert run.total > 0

    # 5. Change the spec: modify /hello expected status 200 → 404
    #    Simulate a behavior change by editing the spec JSON
    spec_v1_dict = json.loads(spec_v1)
    hello_responses = spec_v1_dict["paths"]["/hello"]["get"]["responses"]
    # Change 200 to 404
    hello_responses["404"] = hello_responses.pop("200")
    spec_v2 = json.dumps(spec_v1_dict)
    content_hash_v2 = hashlib.sha256(spec_v2.encode()).hexdigest()
    assert content_hash_v2 != content_hash_v1

    # 6. Upload spec v2 via API (triggers diff + versioning)
    resp = await async_client.post(
        f"/projects/{project_id}/specs",
        files={"file": ("spec.json", spec_v2, "application/json")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["version"] == 2
    assert data["diff"]["changed"] >= 1

    # 7. Run regression via POST /runs/regress
    resp = await async_client.post(
        "/runs/regress",
        json={"project_id": project_id},
    )
    assert resp.status_code == 202, resp.text
    run2_id = resp.json()["run_id"]

    # Wait for regression run to complete
    for _ in range(50):
        await asyncio.sleep(0.1)
        result = await session.execute(select(Run).where(Run.id == run2_id))
        run = result.scalar_one_or_none()
        if run and run.status == "completed":
            break
    assert run is not None and run.status == "completed", "Regress run did not complete"

    # 8. Compare runs via GET /runs/{id}/compare
    resp = await async_client.get(f"/runs/{run2_id}/compare")
    assert resp.status_code == 200, resp.text
    compare = resp.json()
    assert compare["prev_run_id"] == run1_id
    assert len(compare["comparisons"]) > 0

    # Should have some "newly failing" classifications due to the spec change
    classifications = {c["classification"] for c in compare["comparisons"]}
    assert "newly failing" in classifications or "still failing" in classifications

    # 9. Verify run history
    resp = await async_client.get(f"/projects/{project_id}/runs")
    assert resp.status_code == 200, resp.text
    runs = resp.json()
    assert len(runs) >= 2

    # Restore env
    os.environ.pop("ALLOW_NON_GET_METHODS", None)
    cfg.get_settings.cache_clear()
