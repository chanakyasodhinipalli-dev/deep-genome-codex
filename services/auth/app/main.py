"""Auth service FastAPI application entry point."""

from services.core.app_factory import create_app

from .config import AuthSettings, settings
from .admin_routes import router as admin_router
from .audit_routes import router as audit_router
from .onboarding_routes import router as onboarding_router
from .routes import router
from .sso_routes import router as sso_router

app = create_app(
    title="DGR Auth Service",
    version=settings.service_version,
    settings=settings,
    routers=[router, sso_router, audit_router, admin_router, onboarding_router],
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "services.auth.app.main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
    )
