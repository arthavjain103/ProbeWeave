"""Demo API for API Sentinel local testing.

Endpoints (vulnerable mode, DEMO_FIXED_MODE=false):
  GET  /hello                        — works with no authentication
  GET  /profile                      — works with no authentication (seeded flaw: no auth)
  GET  /items/{item_id}              — no ownership check (seeded flaw: BOLA)
  GET  /admin/users                  — no role check (seeded flaw: authz)
  POST  /items                       — POST with body validation

Fixed mode (DEMO_FIXED_MODE=true):
  GET  /hello                        — public, no auth required
  GET  /profile                      — requires authentication (401 without)
  GET  /items/{item_id}              — requires auth + ownership check
  GET  /admin/users                  — requires admin role
  All responses include security headers.

Identities (bearer tokens):
  user_a   -> demo-token-user-a
  user_b   -> demo-token-user-b
  admin    -> demo-token-admin

This app is separate from the main API Sentinel app. It is used for
end-to-end tests and manual demoing.
"""

import os

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="Demo API", version="1.0.0")

FIXED_MODE = os.environ.get("DEMO_FIXED_MODE", "false").lower() == "true"

# Demo bearer tokens (never used in production).
TOKENS = {
    "user_a": "demo-token-user-a",
    "user_b": "demo-token-user-b",
    "admin": "demo-token-admin",
}

# Map token -> identity name.
TOKEN_TO_IDENTITY = {v: k for k, v in TOKENS.items()}

# Simulated items owned by user_a.
ITEMS = {
    1: {"item_id": 1, "name": "User A's item", "owner": "user_a"},
    2: {"item_id": 2, "name": "User B's item", "owner": "user_b"},
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Content-Security-Policy": "default-src 'self'",
}


class Item(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., ge=0)
    quantity: int = Field(default=1, ge=0)


def _add_security_headers(response: JSONResponse) -> JSONResponse:
    if FIXED_MODE:
        for key, value in SECURITY_HEADERS.items():
            response.headers[key] = value
    return response


def _get_identity(request: Request) -> str | None:
    """Return the authenticated identity name, or None if not authenticated."""
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        token = auth[len("Bearer ") :]
        return TOKEN_TO_IDENTITY.get(token)
    return None


def _require_auth(request: Request) -> str:
    """Return the identity if authenticated, else raise 401."""
    identity = _get_identity(request)
    if identity is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid credentials",
        )
    return identity


def _require_admin(request: Request) -> str:
    """Return the identity if admin, else raise 403."""
    identity = _require_auth(request)
    if identity != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return identity


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    return _add_security_headers(response)


@app.get("/hello", tags=["demo"])
async def hello():
    """Plain GET endpoint — public, no auth required."""
    return {"message": "Hello, world"}


@app.get("/profile", tags=["demo"])
async def profile(request: Request):
    """User profile.

    Vulnerable mode: works with no authentication (seeded flaw).
    Fixed mode: requires authentication.
    """
    if FIXED_MODE:
        _require_auth(request)
    identity = _get_identity(request) or "anonymous"
    return {"identity": identity, "profile": "public profile data"}


@app.get("/items/{item_id}", tags=["demo"])
async def get_item(request: Request, item_id: int):
    """Get an item.

    Vulnerable mode: no ownership check — any identity can read any item (BOLA).
    Fixed mode: requires auth + ownership check.
    """
    if FIXED_MODE:
        identity = _require_auth(request)
    else:
        identity = _get_identity(request) or "anonymous"

    item = ITEMS.get(item_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    if FIXED_MODE and item["owner"] != identity:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your item",
        )

    return item


@app.get("/admin/users", tags=["demo"])
async def admin_users(request: Request):
    """Admin-only endpoint.

    Vulnerable mode: no role check — normal user can access (authz flaw).
    Fixed mode: requires admin role.
    """
    if FIXED_MODE:
        _require_admin(request)
    else:
        _get_identity(request)  # may be None; no enforcement in vulnerable mode

    return {"users": ["user_a", "user_b", "admin"]}


@app.post("/items", status_code=201, tags=["demo"])
async def create_item(item: Item):
    """POST with body validation."""
    return {"item": item, "created": True}
