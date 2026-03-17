"""FastAPI middleware for request IDs, tenant context, and security headers."""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from typing import Any

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from services.core.security import SECURITY_HEADERS

# ── Request ID context ────────────────────────────────────────────────

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """Retrieve the current request ID from the context variable."""
    return _request_id_ctx.get()


# ── RequestIdMiddleware ───────────────────────────────────────────────


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Generate a unique request ID for every incoming request.

    If the client sends an ``X-Request-ID`` header its value is reused;
    otherwise a new UUID-4 is generated. The ID is:

    * stored in a ``ContextVar`` (accessible via ``get_request_id()``)
    * added to ``request.state.request_id``
    * echoed back in the ``X-Request-ID`` response header
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        _request_id_ctx.set(request_id)
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


# ── TenantMiddleware ──────────────────────────────────────────────────


class TenantMiddleware(BaseHTTPMiddleware):
    """Extract tenant (organisation) information from the JWT payload.

    If the request has already been authenticated (i.e. ``request.state.user``
    is set by the auth dependency), the ``org_id`` claim is copied to
    ``request.state.org_id`` for convenient downstream access.

    For unauthenticated routes (health checks, etc.) no action is taken.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # The auth dependency runs *inside* the route, so at middleware
        # level the user may not yet be resolved.  We defensively read
        # state attributes that may or may not exist.
        user: Any = getattr(request.state, "user", None)
        if user is not None:
            request.state.org_id = getattr(user, "org_id", None)
        else:
            request.state.org_id = None

        return await call_next(request)


# ── SecurityHeadersMiddleware ────────────────────────────────────────


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security response headers to every response.

    Implements OWASP recommended headers:
    - Strict-Transport-Security (HSTS)
    - X-Content-Type-Options
    - X-Frame-Options
    - X-XSS-Protection
    - Referrer-Policy
    - Permissions-Policy
    - Content-Security-Policy
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers[header] = value
        return response
