"""Factory function for building fully-configured FastAPI applications.

Every backend micro-service calls ``create_app(...)`` to get a FastAPI
instance with standardised middleware, health endpoints, metrics,
structured logging, and OpenTelemetry instrumentation.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

_logger = logging.getLogger(__name__)
from fastapi.responses import ORJSONResponse
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from services.core.config import BaseServiceSettings
from services.core.logging import RequestLoggingMiddleware, setup_logging
from services.core.metrics import MetricsMiddleware, metrics_endpoint
from services.core.middleware import RequestIdMiddleware, SecurityHeadersMiddleware, TenantMiddleware
from services.core.model_registry import ModelRegistry
from services.core.schemas import HealthResponse

_start_time: float = 0.0


def _setup_otel(settings: BaseServiceSettings) -> None:
    """Initialise OpenTelemetry tracing with OTLP/gRPC export."""
    resource = Resource.create(
        {
            "service.name": settings.service_name,
            "service.version": settings.service_version,
            "deployment.environment": settings.environment,
        }
    )
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)


def create_app(
    title: str,
    version: str,
    settings: BaseServiceSettings,
    routers: list[APIRouter] | None = None,
) -> FastAPI:
    """Create and return a production-ready FastAPI application.

    Parameters
    ----------
    title:
        Human-readable service title shown in OpenAPI docs.
    version:
        Semantic version string.
    settings:
        Populated ``BaseServiceSettings`` (or subclass) instance.
    routers:
        Optional list of ``APIRouter`` instances to include.

    Returns
    -------
    FastAPI
        Fully configured application ready to be served by uvicorn.
    """
    global _start_time  # noqa: PLW0603
    _start_time = time.time()

    # ── Structured logging ────────────────────────────────────────────
    setup_logging(service_name=settings.service_name, log_level=settings.log_level)

    # ── OpenTelemetry ─────────────────────────────────────────────────
    _setup_otel(settings)

    # ── FastAPI app ───────────────────────────────────────────────────
    app = FastAPI(
        title=title,
        version=version,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        default_response_class=ORJSONResponse,
    )

    # Store settings on app state so dependencies can access them.
    app.state.settings = settings

    # ── Model registry (risk mitigation: model licensing changes) ─────
    model_registry = ModelRegistry()
    app.state.model_registry = model_registry

    # ── Middleware (order matters: first added = outermost) ────────────
    # CORS – outermost so preflight OPTIONS are handled early.
    cors_origins: list[str] = ["*"] if settings.environment == "development" else []
    allow_credentials = True

    if hasattr(settings, "cors_allowed_origins") and settings.cors_allowed_origins:
        cors_origins = [o.strip() for o in settings.cors_allowed_origins.split(",")]

    # ── CORS safety validation ───────────────────────────────────────
    # In non-development environments, prevent the dangerous combination
    # of allow_credentials=True with a wildcard origin, which would allow
    # any website to make authenticated cross-origin requests.
    if settings.environment != "development":
        if "*" in cors_origins and allow_credentials:
            _logger.error(
                "CORS MISCONFIGURATION: allow_credentials=True with wildcard "
                "origin is forbidden in %s. Disabling credentials.",
                settings.environment,
            )
            allow_credentials = False

        if "*" in cors_origins:
            _logger.warning(
                "CORS WARNING: wildcard origin ('*') is configured in %s environment. "
                "Set CORS_ALLOWED_ORIGINS to explicit origins for production.",
                settings.environment,
            )

        # Validate that all configured origins are well-formed URLs
        for origin in cors_origins:
            if origin != "*" and not origin.startswith(("http://", "https://")):
                _logger.warning(
                    "CORS WARNING: origin '%s' does not start with http:// or https://",
                    origin,
                )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Security response headers (HSTS, CSP, X-Frame-Options, etc.)
    if getattr(settings, "enable_security_headers", True) and settings.environment != "development":
        app.add_middleware(SecurityHeadersMiddleware)

    # Request ID generation / propagation.
    app.add_middleware(RequestIdMiddleware)

    # Tenant context extraction.
    app.add_middleware(TenantMiddleware)

    # Prometheus metrics collection.
    app.add_middleware(MetricsMiddleware)

    # Request/response logging.
    app.add_middleware(RequestLoggingMiddleware)

    # ── OpenTelemetry auto-instrumentation ────────────────────────────
    FastAPIInstrumentor.instrument_app(app)

    # ── Standard endpoints ────────────────────────────────────────────

    @app.get("/health", response_model=HealthResponse, tags=["ops"])
    async def health(request: Request) -> HealthResponse:
        """Liveness probe – always returns 200 if the process is up."""
        return HealthResponse(
            service=settings.service_name,
            status="healthy",
            version=settings.service_version,
            uptime_seconds=round(time.time() - _start_time, 2),
        )

    @app.get("/ready", response_model=HealthResponse, tags=["ops"])
    async def readiness(request: Request) -> HealthResponse:
        """Readiness probe – checks dependent services.

        Kubernetes uses this to decide whether to route traffic to the pod.
        Individual services can override this by adding their own ``/ready``
        route *before* calling ``create_app``.
        """
        checks: dict[str, str] = {}

        # PostgreSQL connectivity check
        from services.core.database import _engine

        if _engine is not None:
            try:
                async with _engine.connect() as conn:
                    await conn.execute(__import__("sqlalchemy").text("SELECT 1"))
                checks["postgres"] = "ok"
            except Exception as exc:
                checks["postgres"] = f"error: {exc}"

        # Model registry health summary (risk mitigation: model licensing)
        try:
            registry: ModelRegistry = app.state.model_registry
            all_models = registry.list_all_models()
            unhealthy = [m for m in all_models if not m["is_healthy"] and not m["is_disabled"]]
            checks["model_registry"] = "ok" if not unhealthy else f"degraded: {len(unhealthy)} unhealthy"
        except Exception:
            pass

        overall = "ready" if all(v == "ok" for v in checks.values()) else "degraded"
        return HealthResponse(
            service=settings.service_name,
            status=overall,
            version=settings.service_version,
            uptime_seconds=round(time.time() - _start_time, 2),
            checks=checks,
        )

    app.add_api_route("/metrics", metrics_endpoint, methods=["GET"], tags=["ops"], include_in_schema=False)

    # ── User-supplied routers ─────────────────────────────────────────
    for router in routers or []:
        app.include_router(router)

    return app
