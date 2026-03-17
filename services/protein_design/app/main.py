"""Protein design service FastAPI application entry point."""

from services.core.app_factory import create_app

from .config import settings
from .routes import router

app = create_app(
    title="DGR Protein Design Service",
    version=settings.service_version,
    settings=settings,
    routers=[router],
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "services.protein_design.app.main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
    )
