"""Shared Pydantic v2 schemas used across all services."""

from __future__ import annotations

import uuid
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class HealthResponse(BaseModel):
    """Response for /health and /ready endpoints."""

    service: str
    status: str
    version: str
    uptime_seconds: float
    checks: dict[str, str] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Standard error envelope returned on 4xx/5xx responses."""

    code: str
    message: str
    details: dict | None = None
    request_id: str


class PaginationParams(BaseModel):
    """Query-string pagination parameters."""

    page: int = Field(default=1, ge=1, description="Page number (1-based)")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")

    @property
    def offset(self) -> int:
        """SQL OFFSET derived from page number."""
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated response wrapper."""

    items: list[T]
    total: int
    page: int
    page_size: int
    has_more: bool

    @classmethod
    def build(
        cls,
        items: list[T],
        total: int,
        page: int,
        page_size: int,
    ) -> PaginatedResponse[T]:
        """Convenience constructor that auto-calculates ``has_more``."""
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )


class RequestContext(BaseModel):
    """Per-request context passed through the call chain."""

    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str | None = None
    org_id: str | None = None
