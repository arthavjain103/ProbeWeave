"""Tests for Phase 6 admin authentication."""

import os

import app.core.config as cfg
import pytest


def _set_auth_env(password="test-admin-password", secret="test-session-secret-for-tests-only"):
    cfg.get_settings.cache_clear()
    if password is None:
        os.environ.pop("ADMIN_PASSWORD", None)
    else:
        os.environ["ADMIN_PASSWORD"] = password
    if secret is None:
        os.environ.pop("SESSION_SECRET", None)
    else:
        os.environ["SESSION_SECRET"] = secret
    cfg.get_settings.cache_clear()


@pytest.mark.asyncio
async def test_login_success_sets_httponly_cookie_and_csrf(unauthenticated_client):
    _set_auth_env()
    resp = await unauthenticated_client.post(
        "/auth/login", json={"password": "test-admin-password"}
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["authenticated"] is True
    assert data["csrf_token"]
    assert "password" not in data
    set_cookie = resp.headers.get("set-cookie", "")
    assert "sentinel_session=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()
    # Cookie was stored by the client: /auth/me now authenticated.
    me = await unauthenticated_client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["authenticated"] is True
    assert me.json()["csrf_token"] == data["csrf_token"]


@pytest.mark.asyncio
async def test_login_wrong_password_401(unauthenticated_client):
    _set_auth_env()
    resp = await unauthenticated_client.post("/auth/login", json={"password": "wrong"})
    assert resp.status_code == 401
    assert "sentinel_session=" not in resp.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_login_missing_config_503(unauthenticated_client):
    _set_auth_env(password=None, secret=None)
    try:
        resp = await unauthenticated_client.post("/auth/login", json={"password": "anything"})
        assert resp.status_code == 503
    finally:
        _set_auth_env()


@pytest.mark.asyncio
async def test_protected_route_requires_auth(unauthenticated_client):
    _set_auth_env()
    resp = await unauthenticated_client.get("/projects")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_health_is_public(unauthenticated_client):
    _set_auth_env()
    resp = await unauthenticated_client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_me_unauthenticated(unauthenticated_client):
    _set_auth_env()
    resp = await unauthenticated_client.get("/auth/me")
    assert resp.status_code == 200
    assert resp.json() == {"authenticated": False, "csrf_token": None}


@pytest.mark.asyncio
async def test_csrf_required_for_post(unauthenticated_client, session):
    # session fixture is only for DB cleanup after this HTTP-only test.
    _set_auth_env()
    login = await unauthenticated_client.post(
        "/auth/login", json={"password": "test-admin-password"}
    )
    assert login.status_code == 200
    # No CSRF header -> 403
    resp = await unauthenticated_client.post(
        "/projects", json={"name": "No CSRF", "base_url": "http://localhost"}
    )
    assert resp.status_code == 403
    # Wrong CSRF -> 403
    resp = await unauthenticated_client.post(
        "/projects",
        json={"name": "Bad CSRF", "base_url": "http://localhost"},
        headers={"X-CSRF-Token": "bogus"},
    )
    assert resp.status_code == 403
    # Valid CSRF -> success
    resp = await unauthenticated_client.post(
        "/projects",
        json={"name": "Good CSRF", "base_url": "http://localhost"},
        headers={"X-CSRF-Token": login.json()["csrf_token"]},
    )
    assert resp.status_code == 201, resp.text


@pytest.mark.asyncio
async def test_tampered_cookie_rejected(unauthenticated_client):
    _set_auth_env()
    unauthenticated_client.cookies.set("sentinel_session", "tampered.token")
    resp = await unauthenticated_client.get("/projects")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_logout_clears_session(unauthenticated_client):
    _set_auth_env()
    login = await unauthenticated_client.post(
        "/auth/login", json={"password": "test-admin-password"}
    )
    csrf = login.json()["csrf_token"]
    resp = await unauthenticated_client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    assert resp.status_code == 200
    assert resp.json()["authenticated"] is False
    me = await unauthenticated_client.get("/auth/me")
    assert me.json()["authenticated"] is False


@pytest.mark.asyncio
async def test_auth_not_configured_fails_closed(unauthenticated_client):
    _set_auth_env(password=None, secret=None)
    try:
        resp = await unauthenticated_client.get("/projects")
        assert resp.status_code == 503
    finally:
        _set_auth_env()
