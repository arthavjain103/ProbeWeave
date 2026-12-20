"""Tests for test identity CRUD."""

import pytest


@pytest.mark.asyncio
async def test_create_and_list_identities(async_client, session):
    from app.models.project import Project

    project = Project(name="Identity Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    # Create identity
    resp = await async_client.post(
        f"/projects/{project.id}/identities",
        json={
            "name": "user_a",
            "auth_type": "bearer",
            "credential": "secret-token-a",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["name"] == "user_a"
    assert data["auth_type"] == "bearer"
    assert "id" in data
    # Credential must NOT be in the response
    assert "credential" not in data
    assert "credential_encrypted" not in data

    # Duplicate name → 409
    resp2 = await async_client.post(
        f"/projects/{project.id}/identities",
        json={
            "name": "user_a",
            "auth_type": "bearer",
            "credential": "another-token",
        },
    )
    assert resp2.status_code == 409

    # List identities (credentials not included)
    resp3 = await async_client.get(f"/projects/{project.id}/identities")
    assert resp3.status_code == 200
    ids = resp3.json()
    assert len(ids) == 1
    assert ids[0]["name"] == "user_a"
    assert "credential" not in ids[0]


@pytest.mark.asyncio
async def test_delete_identity(async_client, session):
    from app.models.project import Project

    project = Project(name="Delete Project", base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)

    resp = await async_client.post(
        f"/projects/{project.id}/identities",
        json={
            "name": "user_b",
            "auth_type": "bearer",
            "credential": "secret-token-b",
        },
    )
    identity_id = resp.json()["id"]

    resp2 = await async_client.delete(f"/projects/{project.id}/identities/{identity_id}")
    assert resp2.status_code == 204

    resp3 = await async_client.get(f"/projects/{project.id}/identities")
    assert len(resp3.json()) == 0


@pytest.mark.asyncio
async def test_create_identity_project_not_found(async_client):
    resp = await async_client.post(
        "/projects/99999/identities",
        json={
            "name": "user_a",
            "auth_type": "bearer",
            "credential": "token",
        },
    )
    assert resp.status_code == 404
