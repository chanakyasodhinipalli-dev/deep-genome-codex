"""Token bucket rate limiter backed by Redis.

Provides per-user, per-org, per-IP, and per-API-key rate limiting with
sliding window counters stored in Redis. Integrates with FastAPI as
middleware or dependency.
"""

from __future__ import annotations

import time
from typing import Any

from fastapi import HTTPException, Request, Response, status
from redis.asyncio import Redis
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from services.core.logging import get_logger

logger = get_logger("rate_limiter")


class RateLimiter:
    """Sliding window rate limiter backed by Redis.

    Uses a sorted set per key where each entry is a request timestamp.
    The window slides forward in time, expiring old entries automatically.
    """

    def __init__(self, redis: Redis, prefix: str = "rl") -> None:
        self._redis = redis
        self._prefix = prefix

    async def check(
        self,
        key: str,
        max_requests: int,
        window_seconds: int = 60,
    ) -> tuple[bool, dict[str, int]]:
        """Check if a request is allowed under the rate limit.

        Returns (allowed, info) where info contains remaining, limit,
        and reset_at (Unix timestamp).
        """
        now = time.time()
        window_start = now - window_seconds
        redis_key = f"{self._prefix}:{key}"

        pipe = self._redis.pipeline()
        # Remove expired entries
        pipe.zremrangebyscore(redis_key, 0, window_start)
        # Count current entries
        pipe.zcard(redis_key)
        # Add current request
        pipe.zadd(redis_key, {str(now): now})
        # Set expiry on the key
        pipe.expire(redis_key, window_seconds + 1)
        results = await pipe.execute()

        current_count = results[1]
        allowed = current_count < max_requests
        remaining = max(0, max_requests - current_count - 1) if allowed else 0
        reset_at = int(now + window_seconds)

        if not allowed:
            # Remove the entry we just added since request is denied
            await self._redis.zrem(redis_key, str(now))
            remaining = 0

        return allowed, {
            "remaining": remaining,
            "limit": max_requests,
            "reset_at": reset_at,
        }

    async def get_usage(self, key: str, window_seconds: int = 60) -> int:
        """Get current usage count for a key within the window."""
        now = time.time()
        window_start = now - window_seconds
        redis_key = f"{self._prefix}:{key}"
        await self._redis.zremrangebyscore(redis_key, 0, window_start)
        return await self._redis.zcard(redis_key)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware that applies rate limiting to all routes.

    Rate limits are applied in order of specificity:
    1. Per-API-key limit (if API key auth)
    2. Per-user limit (if JWT auth)
    3. Per-IP limit (fallback)

    Rate limit headers are added to every response:
    - X-RateLimit-Limit
    - X-RateLimit-Remaining
    - X-RateLimit-Reset
    """

    def __init__(
        self,
        app: Any,
        redis: Redis,
        default_limit: int = 60,
        window_seconds: int = 60,
        excluded_paths: set[str] | None = None,
    ) -> None:
        super().__init__(app)
        self._limiter = RateLimiter(redis, prefix="rl:http")
        self._default_limit = default_limit
        self._window = window_seconds
        self._excluded = excluded_paths or {"/health", "/ready", "/metrics"}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in self._excluded:
            return await call_next(request)

        # Determine rate limit key and limit
        key, limit = self._resolve_key_and_limit(request)

        allowed, info = await self._limiter.check(key, limit, self._window)

        if not allowed:
            response = Response(
                content='{"code":"rate_limited","message":"Too many requests"}',
                status_code=429,
                media_type="application/json",
            )
            response.headers["X-RateLimit-Limit"] = str(info["limit"])
            response.headers["X-RateLimit-Remaining"] = "0"
            response.headers["X-RateLimit-Reset"] = str(info["reset_at"])
            response.headers["Retry-After"] = str(self._window)
            return response

        response = await call_next(request)

        response.headers["X-RateLimit-Limit"] = str(info["limit"])
        response.headers["X-RateLimit-Remaining"] = str(info["remaining"])
        response.headers["X-RateLimit-Reset"] = str(info["reset_at"])

        return response

    def _resolve_key_and_limit(self, request: Request) -> tuple[str, int]:
        """Determine the rate limit key and per-minute limit for a request."""
        # Check for API key
        api_key_header = request.headers.get("x-api-key")
        if api_key_header:
            return f"apikey:{api_key_header[:12]}", self._default_limit

        # Check for user from JWT (set by auth dependency or middleware)
        user = getattr(request.state, "user", None)
        if user is not None:
            user_id = getattr(user, "sub", None)
            if user_id:
                return f"user:{user_id}", self._default_limit * 2  # Authenticated users get 2x

        # Fallback to IP
        client_ip = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip()
        return f"ip:{client_ip}", self._default_limit


class APIKeyRateLimiter:
    """Dedicated rate limiter for API key access with per-key limits."""

    def __init__(self, redis: Redis) -> None:
        self._limiter = RateLimiter(redis, prefix="rl:apikey")

    async def check_key(
        self,
        key_prefix: str,
        rate_limit: int,
        window_seconds: int = 60,
    ) -> tuple[bool, dict[str, int]]:
        """Check rate limit for a specific API key."""
        return await self._limiter.check(
            f"key:{key_prefix}",
            rate_limit,
            window_seconds,
        )


class MCPToolRateLimiter:
    """Rate limiter specifically for MCP tool invocations."""

    def __init__(self, redis: Redis) -> None:
        self._limiter = RateLimiter(redis, prefix="rl:mcp")

    async def check_tool_call(
        self,
        org_id: str,
        user_id: str,
        tool_name: str,
        max_calls_per_hour: int = 100,
    ) -> tuple[bool, dict[str, int]]:
        """Check if a user can invoke an MCP tool."""
        key = f"{org_id}:{user_id}:{tool_name}"
        return await self._limiter.check(key, max_calls_per_hour, window_seconds=3600)

    async def get_tool_usage(
        self,
        org_id: str,
        user_id: str,
        tool_name: str,
    ) -> int:
        """Get current hourly usage for a specific tool."""
        key = f"{org_id}:{user_id}:{tool_name}"
        return await self._limiter.get_usage(key, window_seconds=3600)
