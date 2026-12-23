"""Admin login routes (Phase 6).

Single password from the ADMIN_PASSWORD environment variable. On
success a stateless HMAC-signed HttpOnly session cookie is issued and
the CSRF token is returned to the caller. The password and session
secret are never returned in any response.

# SECURITY-REVIEW: handles credentials (admin password).
"""

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.core import auth as auth_core
from app.core.config import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1)


class SessionResponse(BaseModel):
    authenticated: bool
    csrf_token: str | None = None


def _cookie_kwargs(response: Response) -> dict:
    settings = get_settings()
    return {
        "key": settings.session_cookie_name,
        "httponly": True,
        "samesite": "lax",
        "secure": settings.session_cookie_secure,
        "path": "/",
        "max_age": settings.session_max_age_seconds,
    }


@router.post("/login", response_model=SessionResponse)
async def login(payload: LoginRequest, response: Response) -> SessionResponse:
    """Verify the admin password and issue a session cookie."""
    if not auth_core.auth_configured():
        raise HTTPException(status_code=503, detail="Admin authentication is not configured")
    # SECURITY-REVIEW: handles credentials (admin password verification).
    if not auth_core.verify_admin_password(payload.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token, csrf_token = auth_core.create_session_token()
    response.set_cookie(value=token, **_cookie_kwargs(response))
    return SessionResponse(authenticated=True, csrf_token=csrf_token)


@router.get("/me", response_model=SessionResponse)
async def me(request: Request) -> SessionResponse:
    """Return current session state (never includes secrets)."""
    settings = get_settings()
    payload = auth_core.verify_session_token(request.cookies.get(settings.session_cookie_name))
    if payload is None:
        return SessionResponse(authenticated=False, csrf_token=None)
    return SessionResponse(authenticated=True, csrf_token=str(payload.get("csrf")))


@router.post("/logout", response_model=SessionResponse)
async def logout(response: Response) -> SessionResponse:
    """Clear the session cookie. Requires a valid session + CSRF token
    (enforced by the protection middleware in app.main)."""
    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
    )
    return SessionResponse(authenticated=False, csrf_token=None)
