"""Tests for security helpers (allowlist, method restrictions)."""

import os

import pytest
from app.core import security


def _reload_settings(**env):
    """Re-import config with patched env vars to clear lru_cache."""
    import app.core.config as cfg

    cfg.get_settings.cache_clear()
    for k, v in env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    return cfg.get_settings()


def test_is_host_allowed_localhost():
    _reload_settings(ALLOWED_HOSTS="localhost,127.0.0.1")
    assert security.is_host_allowed("http://localhost:8000/items") is True
    assert security.is_host_allowed("http://127.0.0.1:8000/items") is True


def test_is_host_allowed_refuses_external():
    _reload_settings(ALLOWED_HOSTS="localhost,127.0.0.1")
    assert security.is_host_allowed("https://evil.example.com/") is False
    assert security.is_host_allowed("http://example.com") is False


def test_is_host_allowed_default_localhost_only():
    _reload_settings(ALLOWED_HOSTS="localhost")
    assert security.is_host_allowed("http://localhost/") is True
    assert security.is_host_allowed("http://127.0.0.1/") is False


def test_require_host_allowed_raises():
    _reload_settings(ALLOWED_HOSTS="localhost")
    with pytest.raises(ValueError, match="Host not allowed"):
        security.require_host_allowed("https://evil.example.com/")


def test_is_method_allowed_get_default():
    _reload_settings(ALLOW_NON_GET_METHODS="false")
    assert security.is_method_allowed("GET") is True
    assert security.is_method_allowed("POST") is False
    assert security.is_method_allowed("DELETE") is False


def test_is_method_allowed_non_get_opt_in():
    _reload_settings(ALLOW_NON_GET_METHODS="true")
    assert security.is_method_allowed("POST") is True
    assert security.is_method_allowed("DELETE") is True


def test_require_method_allowed_raises_for_post():
    _reload_settings(ALLOW_NON_GET_METHODS="false")
    with pytest.raises(ValueError, match="not allowed"):
        security.require_method_allowed("POST")
