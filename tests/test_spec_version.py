"""Tests for spec upload: content hash dedup, versioning, diff, and test reuse."""

import pytest
from app.models.api_spec import ApiSpec
from app.models.endpoint import Endpoint
from app.models.project import Project
from app.models.test_case import TestCase
from sqlalchemy import select


@pytest.mark.asyncio
async def test_upload_same_spec_twice_returns_409(async_client, session):
    """Re-uploading identical spec content must not create duplicates."""
    project = Project(name="Dedup Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    spec_content = """
openapi: 3.0.0
info:
  title: Test
  version: 1.0.0
paths:
  /hello:
    get:
      responses:
        '200':
          description: OK
"""

    # First upload
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", spec_content, "application/yaml")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["endpoints_parsed"] == 1
    assert data["test_cases_generated"] > 0

    # Second upload of same content → 409
    resp2 = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", spec_content, "application/yaml")},
    )
    assert resp2.status_code == 409, resp2.text

    # Only one spec row should exist
    result = await session.execute(select(ApiSpec).where(ApiSpec.project_id == project.id))
    specs = list(result.scalars().all())
    assert len(specs) == 1
    assert specs[0].version == 1


@pytest.mark.asyncio
async def test_upload_new_spec_version_increments(async_client, session):
    """Uploading a modified spec creates a new version with diff."""
    project = Project(name="Version Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    spec_v1 = """
openapi: 3.0.0
info:
  title: Test
  version: 1.0.0
paths:
  /hello:
    get:
      responses:
        '200':
          description: OK
"""

    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", spec_v1, "application/yaml")},
    )
    assert resp.status_code == 201

    spec_v2 = """
openapi: 3.0.0
info:
  title: Test
  version: 1.0.0
paths:
  /hello:
    get:
      responses:
        '200':
          description: OK
  /world:
    get:
      responses:
        '200':
          description: OK
"""

    resp2 = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", spec_v2, "application/yaml")},
    )
    assert resp2.status_code == 201, resp2.text
    data = resp2.json()
    assert data["endpoints_parsed"] == 2
    assert data["version"] == 2
    assert data["diff"]["added"] == 1

    # Check spec versions for this project
    result = await session.execute(select(ApiSpec).where(ApiSpec.project_id == project.id))
    specs = list(result.scalars().all())
    versions = {s.version for s in specs}
    assert versions == {1, 2}

    # Check endpoints exist for both paths
    result = await session.execute(select(Endpoint).where(Endpoint.project_id == project.id))
    endpoints = list(result.scalars().all())
    paths = {ep.path for ep in endpoints}
    assert "/hello" in paths
    assert "/world" in paths


@pytest.mark.asyncio
async def test_unchanged_tests_are_reusable(async_client, session):
    """Test cases for unchanged endpoints should be marked reusable."""
    project = Project(name="Reuse Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    spec_v1 = """
openapi: 3.0.0
info:
  title: Test
  version: 1.0.0
paths:
  /hello:
    get:
      responses:
        '200':
          description: OK
"""

    await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", spec_v1, "application/yaml")},
    )

    # All v1 test cases should be reusable initially
    result = await session.execute(select(TestCase).where(TestCase.project_id == project.id))
    v1_cases = list(result.scalars().all())
    assert all(c.reusable for c in v1_cases)

    spec_v2 = """
openapi: 3.0.0
info:
  title: Test
  version: 1.0.0
paths:
  /hello:
    get:
      responses:
        '200':
          description: OK
  /world:
    get:
      responses:
        '200':
          description: OK
"""

    await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", spec_v2, "application/yaml")},
    )

    # /hello tests should still be reusable; /world tests are new
    result = await session.execute(select(TestCase).where(TestCase.project_id == project.id))
    all_cases = list(result.scalars().all())
    hello_cases = [c for c in all_cases if "/hello" in c.description]
    world_cases = [c for c in all_cases if "/world" in c.description]
    assert all(c.reusable for c in hello_cases)
    assert len(world_cases) > 0
