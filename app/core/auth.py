"""Admin authentication for the Phase 6 dashboard.

Single-admin, stateless signed-session authentication using only the
Python standard library. The admin password and session secret come
from environment variables only and are never logged or returned.

Session token format: base64url(payload_json) + "." + base64url(hmac)
Payload: {"sub": "admin", "iat": ..., "exp": ..., "csrf": ...}

# SECURITY-REVIEW: handles credentials (admin password verification).
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import get_settings


def auth_configured() -> bool:
    """Return True only when both admin password and session secret are set."""
    settings = get_settings()
    return bool(settings.admin_password) and bool(settings.session_secret)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# SECURITY-REVIEW: handles credentials (admin password verification).
def verify_admin_password(provided: str) -> bool:
    """Constant-time check of the provided admin password.

    Returns False when auth is not configured (fail closed).
    """
    settings = get_settings()
    if not settings.admin_password:
        return False
    return hmac.compare_digest(_digest(provided or ""), _digest(settings.admin_password))


def _sign(payload_b64: str) -> str:
    secret = get_settings().session_secret
    mac = hmac.new(secret.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()).decode("utf-8").rstrip("=")


def create_session_token() -> tuple[str, str]:
    """Create a signed session token. Returns (token, csrf_token)."""
    settings = get_settings()
    now = int(time.time())
    csrf_token = secrets.token_urlsafe(32)
    payload = {
        "sub": "admin",
        "iat": now,
        "exp": now + settings.session_max_age_seconds,
        "csrf": csrf_token,
    }
    payload_b64 = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        .decode("utf-8")
        .rstrip("=")
    )
    return f"{payload_b64}.{_sign(payload_b64)}", csrf_token


def verify_session_token(token: str | None) -> dict | None:
    """Verify a session token. Returns the payload dict or None."""
    if not token or not get_settings().session_secret:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload_b64, signature = parts
    if not hmac.compare_digest(signature, _sign(payload_b64)):
        return None
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")))
    except Exception:
        return None
    if payload.get("sub") != "admin":
        return None
    if int(payload.get("exp", 0)) <= int(time.time()):
        return None
    if not payload.get("csrf"):
        return None
    return payload


def verify_csrf(payload: dict | None, provided: str | None) -> bool:
    """Constant-time CSRF token check against the session payload."""
    if not payload or not provided:
        return False
    return hmac.compare_digest(str(payload.get("csrf", "")), provided)
