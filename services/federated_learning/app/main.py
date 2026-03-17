"""Federated Learning service FastAPI application entry point."""

from services.core.app_factory import create_app

from .config import settings
from .routes import router

app = create_app(
    title="DGR Federated Learning Service",
    version=settings.service_version,
    settings=settings,
    routers=[router],
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "services.federated_learning.app.main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
    )
