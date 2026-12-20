"""End-to-end security scan test against the demo API.

Flow:
  1. Start the demo API as a local server.
  2. Create an authorized project pointing at the demo server.
  3. Create test identities (user_a, user_b, admin).
  4. Run POST /security/scan → confirmed findings.
  5. Verify findings stored with redacted credentials.
  6. Verify scan refuses unauthorized project.
"""

import os
import subprocess
import time

import pytest
from app.core.config import get_settings
from app.models.finding import Finding
from app.models.project import Project
from sqlalchemy import select

DEMO_PORT = 18000
DEMO_BASE_URL = f"http://127.0.0.1:{DEMO_PORT}"


@pytest.fixture(scope="module")
def demo_server():
    """Start the demo API as a local server for E2E testing."""
    env = {**os.environ, "DEMO_FIXED_MODE": "false"}
    proc = subprocess.Popen(
        [
            "python",
            "-m",
            "uvicorn",
            "app.demo.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(DEMO_PORT),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Wait for server to be ready
    import httpx

    for _ in range(30):
        try:
            resp = httpx.get(f"{DEMO_BASE_URL}/hello", timeout=1.0)
            if resp.status_code == 200:
                break
        except Exception:
            pass
        time.sleep(0.2)
    yield
    proc.terminate()
    proc.wait(timeout=5)


@pytest.mark.asyncio
async def test_e2e_security_scan(async_client, session, demo_server):
    # Ensure settings allow localhost and encryption key is set
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    from cryptography.fernet import Fernet

    os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    os.environ["ALLOWED_HOSTS"] = "localhost,127.0.0.1"
    os.environ["ALLOW_NON_GET_METHODS"] = "true"
    get_settings()

    # 1. Create authorized project pointing at demo server
    project = Project(
        name="Security E2E Project",
        base_url=DEMO_BASE_URL,
        authorized=True,
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)

    # 2. Create identities via API
    for name, token in [
        ("user_a", "demo-token-user-a"),
        ("user_b", "demo-token-user-b"),
        ("admin", "demo-token-admin"),
    ]:
        resp = await async_client.post(
            f"/projects/{project.id}/identities",
            json={"name": name, "auth_type": "bearer", "credential": token},
        )
        assert resp.status_code == 201, resp.text

    # 3. Run security scan against demo server
    resp = await async_client.post(f"/security/scan?project_id={project.id}")
    assert resp.status_code == 202, resp.text
    data = resp.json()
    assert data["candidates"] > 0
    assert data["confirmed"] > 0

    # 4. Verify findings stored (confirmed)
    result = await session.execute(select(Finding).where(Finding.project_id == project.id))
    findings = list(result.scalars().all())
    assert len(findings) > 0
    confirmed = [f for f in findings if f.status == "confirmed"]
    assert len(confirmed) > 0

    # Verify no raw credentials in evidence
    for f in findings:
        evidence = f.evidence or ""
        assert "demo-token" not in evidence.lower()

    # 5. Verify scan refuses unauthorized project
    unauthorized_project = Project(
        name="Unauthorized Project",
        base_url=DEMO_BASE_URL,
        authorized=False,
    )
    session.add(unauthorized_project)
    await session.commit()
    await session.refresh(unauthorized_project)

    resp = await async_client.post(f"/security/scan?project_id={unauthorized_project.id}")
    assert resp.status_code == 403

    # Restore env
    os.environ.pop("ENCRYPTION_KEY", None)
    os.environ.pop("ALLOWED_HOSTS", None)
    os.environ.pop("ALLOW_NON_GET_METHODS", None)
    cfg.get_settings.cache_clear()
