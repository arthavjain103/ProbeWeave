"""Evidence sanitization for API output.

Recursively redacts credential-like keys and bearer/token patterns so
finding evidence returned by the API (or embedded in HTML reports)
never contains raw tokens, passwords, or Authorization values.

# SECURITY-REVIEW: handles redacted evidence output.
"""

import ast
import json
import re
from typing import Any

SENSITIVE_KEYS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "token",
    "access_token",
    "access-token",
    "refresh_token",
    "refresh-token",
    "id_token",
    "api_key",
    "api-key",
    "apikey",
    "x-api-key",
    "secret",
    "client_secret",
    "password",
    "passwd",
    "credential",
    "credentials",
    "credential_encrypted",
    "auth",
}

REDACTED = "[REDACTED]"

_BEARER_RE = re.compile(r"(?i)\bBearer\s+\S+")
_ASSIGN_RE = re.compile(
    r"(?i)\b(authorization|access_token|refresh_token|api[_-]?key|x-api-key|token|password|secret)\b"
    r"(\s*[:=]\s*)(\S+)"
)
_BASIC_RE = re.compile(r"(?i)\bBasic\s+\S+")


def _redact_string(value: str) -> str:
    value = _BEARER_RE.sub(f"Bearer {REDACTED}", value)
    value = _BASIC_RE.sub(f"Basic {REDACTED}", value)
    value = _ASSIGN_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", value)
    return value


def sanitize_evidence(value: Any) -> Any:
    """Return a redacted deep copy of evidence (dict/list/str/scalar)."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if str(key).lower().strip() in SENSITIVE_KEYS:
                out[key] = REDACTED
            else:
                out[key] = sanitize_evidence(item)
        return out
    if isinstance(value, (list, tuple)):
        return [sanitize_evidence(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


def parse_and_sanitize_evidence(raw: Any) -> Any:
    """Parse stored evidence text (JSON or Python repr) and redact it.

    Returns None for empty input. Strings that cannot be parsed are
    returned after string-level redaction.
    """
    if raw is None or raw == "":
        return None
    if isinstance(raw, (dict, list)):
        return sanitize_evidence(raw)
    if not isinstance(raw, str):
        return sanitize_evidence(raw)
    parsed: Any = None
    try:
        parsed = json.loads(raw)
    except Exception:
        try:
            parsed = ast.literal_eval(raw)
        except Exception:
            parsed = None
    if isinstance(parsed, (dict, list)):
        return sanitize_evidence(parsed)
    return _redact_string(raw)


def sanitize_text(value: str | None) -> str | None:
    """Redact a free-text field (e.g. reproduction steps)."""
    if value is None:
        return None
    return _redact_string(value)
