"""Model fine-tuning microservice FastAPI application entry point."""

from services.core.app_factory import create_app

from .config import settings
from .routes import router

app = create_app(
    title="DGR Model Fine-tuning Service",
    version=settings.service_version,
    settings=settings,
    routers=[router],
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "services.model_finetuning.app.main:app",
        host="0.0.0.0",
        port=settings.service_port,
        reload=settings.debug,
    )
