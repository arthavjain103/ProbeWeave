"""Phase 6 tests: project listing/detail, spec upload/list/detail."""

import pytest
from app.models.project import Project

SPEC_V1 = """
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

SPEC_V2 = (
    SPEC_V1
    + """
  /world:
    get:
      responses:
        '200':
          description: OK
"""
)


@pytest.mark.asyncio
async def test_create_and_list_projects(async_client, session):
    resp = await async_client.post(
        "/projects",
        json={"name": "Alpha", "base_url": "http://localhost:8001", "authorized": True},
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["authorized"] is True

    resp = await async_client.post(
        "/projects", json={"name": "Beta", "base_url": "http://localhost:8002"}
    )
    assert resp.status_code == 201
    assert resp.json()["authorized"] is False

    resp = await async_client.get("/projects")
    assert resp.status_code == 200
    names = {p["name"] for p in resp.json()}
    assert names == {"Alpha", "Beta"}


@pytest.mark.asyncio
async def test_project_search_filter_and_pagination(async_client, session):
    for name in ["One", "Two", "Three"]:
        session.add(Project(name=name, base_url="http://localhost"))
    await session.commit()

    resp = await async_client.get("/projects?search=tw")
    assert resp.status_code == 200
    assert [p["name"] for p in resp.json()] == ["Two"]

    resp = await async_client.get("/projects?authorized=false")
    assert len(resp.json()) == 3

    resp = await async_client.get("/projects?limit=2&offset=0")
    assert resp.status_code == 200
    assert len(resp.json()) == 2
    assert resp.headers["x-total-count"] == "3"

    resp = await async_client.get("/projects?limit=0")
    assert resp.status_code == 422

    resp = await async_client.get("/projects?limit=999")
    assert resp.status_code == 422

    resp = await async_client.get("/projects?sort=nonexistent")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_project_detail_with_counts(async_client, session):
    project = Project(name="Detail Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    resp = await async_client.get(f"/projects/{project.id}")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["name"] == "Detail Project"
    assert data["authorized"] is True
    assert data["specs_count"] == 0
    assert data["runs_count"] == 0

    resp = await async_client.get("/projects/99999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_spec_upload_list_and_detail(async_client, session):
    project = Project(name="Spec Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", SPEC_V1, "application/yaml")},
    )
    assert resp.status_code == 201, resp.text
    spec_id = resp.json()["spec_id"]

    resp = await async_client.get(f"/projects/{project.id}/specs")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["version"] == 1
    assert items[0]["is_latest"] is True
    assert items[0]["endpoints_count"] == 1
    assert items[0]["test_cases_count"] > 0
    # Raw spec content must not be exposed.
    assert "content" not in items[0]

    resp = await async_client.get(f"/projects/{project.id}/specs/{spec_id}")
    assert resp.status_code == 200, resp.text
    detail = resp.json()
    assert detail["endpoints"] == [{"method": "get", "path": "/hello"}] or {
        e["path"] for e in detail["endpoints"]
    } == {"/hello"}

    # Second version shows a diff with one added endpoint.
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", SPEC_V2, "application/yaml")},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["diff"]["added"] == 1

    resp = await async_client.get(f"/projects/{project.id}/specs/{resp.json()['spec_id']}")
    assert resp.json()["diff"]["added"] == 1


@pytest.mark.asyncio
async def test_spec_upload_validation_errors(async_client, session):
    project = Project(name="Validation Project", base_url="http://localhost")
    session.add(project)
    await session.commit()
    await session.refresh(project)

    # Empty file
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("empty.yaml", "", "application/yaml")},
    )
    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()

    # Invalid YAML
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("bad.yaml", "openapi: [unclosed", "application/yaml")},
    )
    assert resp.status_code == 400

    # Unsupported OpenAPI version (Swagger 2.0)
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("swagger.yaml", "swagger: '2.0'\ninfo: {}\npaths: {}", "application/yaml")},
    )
    assert resp.status_code == 400

    # Duplicate content -> 409
    await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", SPEC_V1, "application/yaml")},
    )
    resp = await async_client.post(
        f"/projects/{project.id}/specs",
        files={"file": ("spec.yaml", SPEC_V1, "application/yaml")},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_spec_list_not_found_project(async_client):
    resp = await async_client.get("/projects/99999/specs")
    assert resp.status_code == 404
