"""Admin console service FastAPI application entry point."""

from services.core.app_factory import create_app

from .config import settings
from .analytics_routes import router as analytics_router
from .contact_routes import router as contact_router
from .partner_routes import router as partner_router
from .routes import router

app = create_app(
    title="DGR Admin Console Service",
    version=settings.service_version,
    settings=settings,
    routers=[router, partner_router, contact_router, analytics_router],
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "services.admin.app.main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
    )
