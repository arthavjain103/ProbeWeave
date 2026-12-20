"""Function-level authorization check.

Call admin-only endpoints as a normal user. A 2xx response is a
candidate finding.

# SECURITY-REVIEW: fetches user-supplied URL via runner.run_test_case.
"""

from typing import Any

from app.services.security_checks import SecurityCheck, _fingerprint, _redact_headers


class AuthzCheck(SecurityCheck):
    """Function-level authorization: normal user accessing admin endpoint."""

    category = "Broken Function Level Authorization"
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

        identity_map = {i["name"]: i for i in identities}
        user_a = identity_map.get("user_a")
        if not user_a:
            return candidates

        endpoint = "/admin/users"
        method = "GET"

        # As a normal user (user_a), access admin-only endpoint.
        resp = await client.request(
            method=method,
            url=base_url.rstrip("/") + endpoint,
            headers={"Authorization": f"Bearer {user_a['credential']}"},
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
                            "headers": {"Authorization": "[REDACTED]"},
                        },
                        "response": {
                            "status_code": resp.status_code,
                            "headers": _redact_headers(dict(resp.headers)),
                            "body": body,
                        },
                    },
                    "reproduction_steps": (
                        "1. Authenticate as user_a (normal user).\n"
                        "2. GET /admin/users.\n"
                        f"3. Observe {resp.status_code} response (expected 403)."
                    ),
                    "fingerprint": _fingerprint(self.category, endpoint, method),
                }
            )

        return candidates
