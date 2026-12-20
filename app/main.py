"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import identities, projects, report, runs, security, specs
from app.core.database import dispose_engine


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

    @app.get("/health", tags=["health"])
    async def health():
        return {"status": "ok"}

    app.include_router(projects.router)
    app.include_router(specs.router)
    app.include_router(runs.router)
    app.include_router(report.router)
    app.include_router(identities.router)
    app.include_router(security.router)

    return app


app = create_app()
