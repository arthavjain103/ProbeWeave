"""Replay verification for security findings.

Every check first produces a "candidate". A candidate is replayed
automatically (re-run the same request sequence, up to 2 replays).
It becomes "confirmed" only if it reproduces every time; otherwise
"unconfirmed" or "flaky".

# SECURITY-REVIEW: fetches user-supplied URL (client.request).
"""

from typing import Any


async def replay_check(
    check_fn: Any,
    max_replays: int = 2,
) -> str:
    """Re-run a check function up to max_replays times and return a status.

    check_fn is an async callable returning True (finding reproduces)
    or False (no finding).

    Returns: "confirmed" | "unconfirmed" | "flaky"
    """
    results: list[bool] = []
    for _ in range(max_replays):
        try:
            result = await check_fn()
            results.append(bool(result))
        except Exception:
            results.append(False)

    if not results:
        return "unconfirmed"

    if all(results):
        return "confirmed"
    if not any(results):
        return "unconfirmed"
    return "flaky"
