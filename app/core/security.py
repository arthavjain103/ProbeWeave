"""Security helpers for the execution engine.

Every function that fetches a user-supplied URL should be tagged with a
# SECURITY-REVIEW comment so those call sites can be found with grep
before exposing scanning to untrusted input.
"""

from urllib.parse import urlparse

from app.core.config import get_settings


def is_host_allowed(base_url: str) -> bool:
    """Return True if the host of base_url is in the ALLOWED_HOSTS allowlist.

    The default allowlist is localhost only, which prevents the runner
    from reaching arbitrary external targets.
    """
    settings = get_settings()
    try:
        host = urlparse(base_url).hostname
    except Exception:
        return False
    if host is None:
        return False
    return host.lower() in settings.allowed_hosts_list


def require_host_allowed(base_url: str) -> None:
    """Raise ValueError if base_url's host is not in the allowlist.

    Called before any HTTP request is made to a user-supplied target.
    """
    if not is_host_allowed(base_url):
        allowed = ", ".join(get_settings().allowed_hosts_list)
        raise ValueError(
            f"Host not allowed: {urlparse(base_url).hostname}. Allowed hosts: {allowed}"
        )


def is_method_allowed(method: str) -> bool:
    """Return True if the HTTP method is allowed by default (GET only).

    Non-GET methods require ALLOW_NON_GET_METHODS=true.
    """
    if method.upper() == "GET":
        return True
    settings = get_settings()
    return settings.allow_non_get_methods


def require_method_allowed(method: str) -> None:
    """Raise ValueError if method is not allowed (non-GET without opt-in)."""
    if not is_method_allowed(method):
        raise ValueError(
            f"Method {method} is not allowed. "
            "Set ALLOW_NON_GET_METHODS=true to enable non-GET requests."
        )


# SECURITY-REVIEW: functions below this line fetch user-supplied URLs.
# Review all callers before enabling scanning of untrusted targets.


def fetch_user_url_review_marker(url: str) -> str:
    """Placeholder marker for code that fetches user-supplied URLs.

    Use this as a comment anchor in any new function that performs an
    HTTP request to a URL supplied by a user. Example:

        # SECURITY-REVIEW: fetches user-supplied URL
        async def my_fetch(url: str) -> httpx.Response:
            ...

    This function is intentionally not called anywhere; it exists so
    `grep SECURITY-REVIEW` finds all review points.
    """
    return url
