"""Pydantic v2 schemas for the API marketplace service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────


class WebhookEventType(str, Enum):
    """Webhook event types."""

    ANALYSIS_COMPLETE = "analysis.complete"
    DATASET_READY = "dataset.ready"
    STRUCTURE_PREDICTED = "structure.predicted"
    REPORT_GENERATED = "report.generated"
    PIPELINE_COMPLETE = "pipeline.complete"


# ── API Keys ──────────────────────────────────────────────────────────


class APIKeyCreate(BaseModel):
    """Request to create a new API key."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)
    scopes: list[str] = Field(
        default_factory=lambda: ["read"],
        description="API scopes: read, write, admin",
    )
    rate_limit_per_hour: int | None = Field(
        default=None,
        ge=10,
        le=100000,
        description="Override default rate limit",
    )
    expires_at: datetime | None = Field(
        default=None,
        description="Expiration date; null for non-expiring",
    )


class APIKeyResponse(BaseModel):
    """API key record returned from the API.

    The full key value is only returned once on creation.
    """

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str | None = None
    key_prefix: str = Field(..., description="First 12 characters for identification")
    full_key: str | None = Field(
        default=None,
        description="Full key; only present on creation",
    )
    scopes: list[str]
    rate_limit_per_hour: int
    is_active: bool = True
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    created_at: datetime


class APIKeyListResponse(BaseModel):
    """List of API keys."""

    items: list[APIKeyResponse]
    total: int


# ── Webhooks ──────────────────────────────────────────────────────────


class WebhookCreate(BaseModel):
    """Request to register a new webhook."""

    url: str = Field(..., max_length=2048)
    events: list[WebhookEventType] = Field(
        ...,
        min_length=1,
        description="Event types to subscribe to",
    )
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool = True


class WebhookUpdate(BaseModel):
    """Request to update a webhook."""

    url: str | None = Field(default=None, max_length=2048)
    events: list[WebhookEventType] | None = None
    description: str | None = None
    is_active: bool | None = None


class WebhookResponse(BaseModel):
    """A webhook registration record."""

    id: uuid.UUID
    org_id: uuid.UUID
    url: str
    events: list[str]
    description: str | None = None
    is_active: bool = True
    secret_preview: str = Field(
        ...,
        description="First 8 characters of the signing secret",
    )
    last_triggered_at: datetime | None = None
    failure_count: int = 0
    last_response_code: int | None = None
    created_at: datetime
    updated_at: datetime


class WebhookTestResponse(BaseModel):
    """Result of testing a webhook endpoint."""

    webhook_id: uuid.UUID
    test_event_type: str
    delivered: bool
    response_code: int | None = None
    response_time_ms: float | None = None
    error_message: str | None = None


class WebhookListResponse(BaseModel):
    """List of webhooks."""

    items: list[WebhookResponse]
    total: int


# ── Webhook Deliveries ───────────────────────────────────────────────


class WebhookDeliveryResponse(BaseModel):
    """A single webhook delivery attempt."""

    id: uuid.UUID
    webhook_id: uuid.UUID
    event_type: str
    payload: dict
    response_code: int | None = None
    response_body: str | None = None
    duration_ms: float | None = None
    success: bool
    error_message: str | None = None
    attempt_number: int
    created_at: datetime


class WebhookDeliveryList(BaseModel):
    """List of webhook delivery records."""

    items: list[WebhookDeliveryResponse]
    total: int
    page: int
    page_size: int


# ── Public API Usage ─────────────────────────────────────────────────


class APIUsageEntry(BaseModel):
    """API usage for a single endpoint or key."""

    api_key_id: uuid.UUID | None = None
    api_key_name: str | None = None
    endpoint: str | None = None
    request_count: int
    total_credits: float
    period: str


class PublicAPIUsageResponse(BaseModel):
    """API usage statistics."""

    org_id: uuid.UUID
    period_start: datetime
    period_end: datetime
    total_requests: int
    total_credits: float
    by_key: list[APIUsageEntry] = Field(default_factory=list)
    by_endpoint: list[APIUsageEntry] = Field(default_factory=list)


class RateLimitInfo(BaseModel):
    """Current rate limit status for an API key."""

    api_key_id: uuid.UUID
    limit: int
    remaining: int
    reset_at: datetime
    window_seconds: int
