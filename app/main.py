"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import (
    auth,
    identities,
    projects,
    quality,
    rbac,
    report,
    runs,
    security,
    specs,
    suggestions,
)
from app.core import auth as auth_core
from app.core.config import get_settings
from app.core.database import dispose_engine

PUBLIC_PATHS = {"/health", "/auth/login", "/auth/me"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown."""
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="API Sentinel",
        description="OpenAPI-driven API testing platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def protect_admin_routes(request: Request, call_next):
        """Phase 6: require admin session on all non-public routes.

        - Public: /health, /auth/login, /auth/me
        - Fail closed (503) when ADMIN_PASSWORD/SESSION_SECRET unset.
        - Unsafe methods additionally require a valid X-CSRF-Token
          matching the signed session (Double Submit via signed token).
        """
        path = request.url.path
        if path in PUBLIC_PATHS or request.method == "OPTIONS":
            return await call_next(request)

        if not auth_core.auth_configured():
            return JSONResponse(
                status_code=503,
                content={"detail": "Admin authentication is not configured"},
            )

        settings = get_settings()
        payload = auth_core.verify_session_token(request.cookies.get(settings.session_cookie_name))
        if payload is None:
            return JSONResponse(status_code=401, content={"detail": "Not authenticated"})

        if request.method in UNSAFE_METHODS and path != "/auth/login":
            if not auth_core.verify_csrf(payload, request.headers.get("x-csrf-token")):
                return JSONResponse(status_code=403, content={"detail": "Invalid CSRF token"})

        return await call_next(request)

    @app.get("/health", tags=["health"])
    async def health():
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(rbac.router)
    app.include_router(specs.router)
    app.include_router(runs.router)
    app.include_router(report.router)
    app.include_router(identities.router)
    app.include_router(security.router)
    app.include_router(suggestions.router)
    app.include_router(quality.router)

    return app


app = create_app()
