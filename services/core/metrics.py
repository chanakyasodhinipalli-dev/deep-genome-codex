"""Prometheus metrics collection and exposition for FastAPI services."""

from __future__ import annotations

import time
from typing import Any

from fastapi import Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response as StarletteResponse

# ── Shared registry & standard metrics ────────────────────────────────

registry = CollectorRegistry()

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total number of HTTP requests",
    ["method", "path", "status"],
    registry=registry,
)

REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=registry,
)

ACTIVE_REQUESTS = Gauge(
    "http_active_requests",
    "Number of in-flight HTTP requests",
    registry=registry,
)


# ── Metrics middleware ────────────────────────────────────────────────


class MetricsMiddleware(BaseHTTPMiddleware):
    """Collect Prometheus metrics for every HTTP request.

    Tracks request count (by method, path, status), request duration, and
    active (in-flight) request gauge.
    """

    def __init__(self, app: Any, excluded_paths: set[str] | None = None) -> None:
        super().__init__(app)
        self._excluded = excluded_paths or {"/metrics", "/health", "/ready"}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in self._excluded:
            return await call_next(request)

        method = request.method
        path = request.url.path

        ACTIVE_REQUESTS.inc()
        start = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            REQUEST_COUNT.labels(method=method, path=path, status="500").inc()
            duration = time.perf_counter() - start
            REQUEST_DURATION.labels(method=method, path=path).observe(duration)
            ACTIVE_REQUESTS.dec()
            raise

        duration = time.perf_counter() - start
        REQUEST_COUNT.labels(method=method, path=path, status=str(response.status_code)).inc()
        REQUEST_DURATION.labels(method=method, path=path).observe(duration)
        ACTIVE_REQUESTS.dec()

        return response


# ── /metrics endpoint handler ─────────────────────────────────────────


async def metrics_endpoint(request: Request) -> StarletteResponse:
    """Return Prometheus-formatted metrics.

    Wire this into your app via::

        app.add_api_route("/metrics", metrics_endpoint, methods=["GET"])
    """
    body = generate_latest(registry)
    return StarletteResponse(
        content=body,
        media_type=CONTENT_TYPE_LATEST,
    )
