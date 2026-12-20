"""Security check base classes and authentication check.

Each check produces "candidate" findings. Replay verification (replay.py)
promotes a candidate to "confirmed" only if it reproduces on every replay.

# SECURITY-REVIEW: functions below may fetch user-supplied URLs
(runner.run_test_case is the single fetch point).
"""

from abc import ABC, abstractmethod
from typing import Any


class SecurityCheck(ABC):
    """Base class for a security check.

    Subclasses set category, severity, and implement run_check().
    """

    category: str = ""
    severity: str = "medium"

    @abstractmethod
    async def run_check(
        self,
        project_id: int,
        base_url: str,
        identities: list[dict[str, Any]],
        client: Any,
        fixed_mode: bool = False,
    ) -> list[dict[str, Any]]:
        """Run the check and return a list of candidate findings.

        Each candidate dict has keys:
            category, severity, endpoint, method,
            evidence (redacted), reproduction_steps, fingerprint
        """
        ...


def _fingerprint(category: str, endpoint: str, method: str) -> str:
    """Build a dedup fingerprint for a finding."""
    import hashlib

    raw = f"{category}:{endpoint}:{method.upper()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _redact_headers(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Redact Authorization headers from evidence."""
    if not headers:
        return {}
    redacted = {}
    for key, value in headers.items():
        if key.lower() == "authorization":
            redacted[key] = "[REDACTED]"
        else:
            redacted[key] = value
    return redacted


class AuthCheck(SecurityCheck):
    """Authentication check: protected endpoints must reject missing/invalid credentials.

    Expected: 401 or 403 when no/invalid credentials are sent.
    Candidate: endpoint returns 2xx without credentials.
    """

    category = "Broken Authentication"
    severity = "high"

    async def run_check(
        self,
        project_id: int,
        base_url: str,
        identities: list[dict[str, Any]],
        client: Any,
        fixed_mode: bool = False,
    ) -> list[dict[str, Any]]:
        candidates: list[dict[str, Any]] = []

        # Endpoints that should require authentication.
        protected_endpoints = [
            ("GET", "/profile"),
            ("GET", "/items/1"),
            ("GET", "/admin/users"),
        ]

        for method, endpoint in protected_endpoints:
            resp = await client.request(
                method=method,
                url=base_url.rstrip("/") + endpoint,
                follow_redirects=False,
            )
            if 200 <= resp.status_code < 300:
                body = None
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text[:500]
                candidates.append(
                    {
                        "category": self.category,
                        "severity": self.severity,
                        "endpoint": endpoint,
                        "method": method,
                        "evidence": {
                            "request": {
                                "method": method,
                                "url": base_url.rstrip("/") + endpoint,
                                "headers": {},
                            },
                            "response": {
                                "status_code": resp.status_code,
                                "headers": _redact_headers(dict(resp.headers)),
                                "body": body,
                            },
                        },
                        "reproduction_steps": (
                            f"1. Send {method} {endpoint} with no Authorization header.\n"
                            f"2. Observe {resp.status_code} response (expected 401/403)."
                        ),
                        "fingerprint": _fingerprint(self.category, endpoint, method),
                    }
                )

        return candidates
