"""Phase 6 tests: findings ordering, detail, and evidence redaction."""

import json

import pytest
from app.models.finding import Finding
from app.models.project import Project


async def _project(session, name="Findings Project"):
    project = Project(name=name, base_url="http://localhost", authorized=True)
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


def _finding(project_id, status, severity="high", endpoint="/profile", evidence=None):
    return Finding(
        project_id=project_id,
        category="Broken Authentication",
        severity=severity,
        endpoint=endpoint,
        method="GET",
        status=status,
        fingerprint=f"fp-{status}-{endpoint}-{severity}",
        evidence=evidence,
        reproduction_steps="1. GET without auth",
    )


@pytest.mark.asyncio
async def test_findings_confirmed_first(async_client, session):
    project = await _project(session)
    session.add_all(
        [
            _finding(project.id, "unconfirmed", severity="critical"),
            _finding(project.id, "confirmed", severity="low", endpoint="/a"),
            _finding(project.id, "confirmed", severity="high", endpoint="/b"),
            _finding(project.id, "flaky", severity="medium", endpoint="/c"),
        ]
    )
    await session.commit()

    resp = await async_client.get(f"/security/findings?project_id={project.id}")
    assert resp.status_code == 200, resp.text
    statuses = [f["status"] for f in resp.json()]
    assert statuses[0] == "confirmed"
    assert statuses[1] == "confirmed"
    assert "unconfirmed" in statuses
    # Within confirmed, higher severity first.
    confirmed = [f for f in resp.json() if f["status"] == "confirmed"]
    assert confirmed[0]["severity"] == "high"


@pytest.mark.asyncio
async def test_findings_filters_and_pagination(async_client, session):
    project = await _project(session, "Filter Project")
    session.add_all(
        [
            _finding(project.id, "confirmed", severity="high", endpoint="/a"),
            _finding(project.id, "confirmed", severity="low", endpoint="/b"),
            _finding(project.id, "unconfirmed", severity="high", endpoint="/c"),
        ]
    )
    await session.commit()

    resp = await async_client.get(f"/security/findings?project_id={project.id}&severity=high")
    assert len(resp.json()) == 2

    resp = await async_client.get(f"/security/findings?project_id={project.id}&status=unconfirmed")
    assert len(resp.json()) == 1
    assert resp.json()[0]["status"] == "unconfirmed"

    resp = await async_client.get(f"/security/findings?project_id={project.id}&limit=1")
    assert len(resp.json()) == 1
    assert resp.headers["x-total-count"] == "3"

    resp = await async_client.get(f"/security/findings?project_id={project.id}&sort=bogus")
    assert resp.status_code == 422

    resp = await async_client.get("/security/findings?project_id=99999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_finding_detail_redacts_evidence(async_client, session):
    project = await _project(session, "Redaction Project")
    evidence = json.dumps(
        {
            "request": {
                "method": "GET",
                "url": "http://localhost/profile",
                "headers": {"Authorization": "Bearer super-secret-token-123"},
            },
            "response": {
                "status_code": 200,
                "headers": {"X-Api-Key": "sk-live-abcdef"},
                "body": {"note": "access_token=supersecrettokenvalue"},
            },
        }
    )
    finding = _finding(project.id, "confirmed", evidence=evidence)
    finding.reproduction_steps = "1. Send Authorization: Bearer hidden-token-xyz"
    session.add(finding)
    await session.commit()
    await session.refresh(finding)

    resp = await async_client.get(f"/security/findings/{finding.id}")
    assert resp.status_code == 200, resp.text
    body = resp.text
    assert "super-secret-token-123" not in body
    assert "sk-live-abcdef" not in body
    assert "supersecrettokenvalue" not in body
    assert "hidden-token-xyz" not in body
    assert "[REDACTED]" in body

    detail = resp.json()
    assert detail["evidence"]["response"]["status_code"] == 200
    assert detail["reproduction_steps"] is not None

    resp = await async_client.get("/security/findings/99999")
    assert resp.status_code == 404
