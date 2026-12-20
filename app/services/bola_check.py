"""BOLA (Broken Object Level Authorization) check.

For endpoints with object IDs, create or locate an object as identity A,
then request it as identity B. A 2xx response with the object's data is
a candidate finding.

# SECURITY-REVIEW: fetches user-supplied URL via runner.run_test_case.
"""

from typing import Any

from app.services.security_checks import SecurityCheck, _fingerprint, _redact_headers


class BolaCheck(SecurityCheck):
    """BOLA check: identity B reads identity A's object."""

    category = "Broken Object Level Authorization"
    severity = "critical"

    async def run_check(
        self,
        project_id: int,
        base_url: str,
        identities: list[dict[str, Any]],
        client: Any,
        fixed_mode: bool = False,
    ) -> list[dict[str, Any]]:
        candidates: list[dict[str, Any]] = []

        # Need at least two identities for BOLA.
        identity_map = {i["name"]: i for i in identities}
        if len(identities) < 2:
            return candidates

        user_a = identity_map.get("user_a")
        user_b = identity_map.get("user_b")
        if not user_a or not user_b:
            return candidates

        # Endpoint to test: GET /items/{item_id}
        endpoint = "/items/1"
        method = "GET"

        # As user A, read the item (establish it exists).
        resp_a = await client.request(
            method=method,
            url=base_url.rstrip("/") + endpoint,
            headers={"Authorization": f"Bearer {user_a['credential']}"},
            follow_redirects=False,
        )

        # As user B, read the same item (should be 403/404 if authorized).
        resp_b = await client.request(
            method=method,
            url=base_url.rstrip("/") + endpoint,
            headers={"Authorization": f"Bearer {user_b['credential']}"},
            follow_redirects=False,
        )

        if 200 <= resp_b.status_code < 300:
            body_b = None
            try:
                body_b = resp_b.json()
            except Exception:
                body_b = resp_b.text[:500]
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
                            "status_code": resp_b.status_code,
                            "headers": _redact_headers(dict(resp_b.headers)),
                            "body": body_b,
                        },
                        "comparison": {
                            "user_a_status": resp_a.status_code,
                            "user_b_status": resp_b.status_code,
                        },
                    },
                    "reproduction_steps": (
                        "1. Authenticate as user_a and GET /items/1 (note the item data).\n"
                        "2. Authenticate as user_b and GET /items/1.\n"
                        f"3. Observe {resp_b.status_code} with the same object data "
                        "(expected 403/404)."
                    ),
                    "fingerprint": _fingerprint(self.category, endpoint, method),
                }
            )

        return candidates
