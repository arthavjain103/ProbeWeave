"""Security headers check.

Check for common security headers and report which are missing:
X-Content-Type-Options, Strict-Transport-Security, Content-Security-Policy.

# SECURITY-REVIEW: fetches user-supplied URL via runner.run_test_case.
"""

from typing import Any

from app.services.security_checks import SecurityCheck, _fingerprint, _redact_headers

EXPECTED_HEADERS = [
    "X-Content-Type-Options",
    "Strict-Transport-Security",
    "Content-Security-Policy",
]


class HeadersCheck(SecurityCheck):
    """Missing security headers check."""

    category = "Security Misconfiguration"
    severity = "low"

    async def run_check(
        self,
        project_id: int,
        base_url: str,
        identities: list[dict[str, Any]],
        client: Any,
        fixed_mode: bool = False,
    ) -> list[dict[str, Any]]:
        candidates: list[dict[str, Any]] = []

        resp = await client.request(
            method="GET",
            url=base_url.rstrip("/") + "/hello",
            follow_redirects=False,
        )

        headers = {k.lower(): v for k, v in resp.headers.items()}
        missing = [h for h in EXPECTED_HEADERS if h.lower() not in headers]

        if missing:
            candidates.append(
                {
                    "category": self.category,
                    "severity": self.severity,
                    "endpoint": "/hello",
                    "method": "GET",
                    "evidence": {
                        "request": {
                            "method": "GET",
                            "url": base_url.rstrip("/") + "/hello",
                            "headers": {},
                        },
                        "response": {
                            "status_code": resp.status_code,
                            "headers": _redact_headers(dict(resp.headers)),
                            "missing_headers": missing,
                        },
                    },
                    "reproduction_steps": (
                        "1. GET /hello.\n"
                        "2. Observe response headers.\n"
                        f"3. Missing security headers: {', '.join(missing)}."
                    ),
                    "fingerprint": _fingerprint(self.category, "/hello", "GET"),
                }
            )

        return candidates
