"""Agent orchestrator service FastAPI application entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI

from services.core.app_factory import create_app
from services.core.database import init_db

from .config import settings
from .routes import router


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: initialise database on startup."""
    init_db(settings)
    yield


app = create_app(
    title="DGR Agent Orchestrator Service",
    version=settings.service_version,
    settings=settings,
    routers=[router],
)

# Register lifespan — the create_app factory does not wire one,
# so we attach it after creation.
app.router.lifespan_context = lifespan

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "services.agent_orchestrator.app.main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
    )
