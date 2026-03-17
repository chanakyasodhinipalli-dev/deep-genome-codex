"""API Marketplace service routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

from .config import settings
from .schemas import (
    APIKeyCreate,
    APIKeyListResponse,
    APIKeyResponse,
    PublicAPIUsageResponse,
    WebhookCreate,
    WebhookDeliveryList,
    WebhookListResponse,
    WebhookResponse,
    WebhookTestResponse,
    WebhookUpdate,
)
from .service import MarketplaceService

router = APIRouter(prefix="/api/v1/marketplace", tags=["marketplace"])

_marketplace_service = MarketplaceService(settings)


# ── API Keys ──────────────────────────────────────────────────────────


@router.post("/api-keys", response_model=APIKeyResponse)
async def create_api_key(
    body: APIKeyCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIKeyResponse:
    """Create a new API key for programmatic access."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.create_api_key(org_id, body, db)


@router.get("/api-keys", response_model=APIKeyListResponse)
async def list_api_keys(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIKeyListResponse:
    """List all API keys for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.list_api_keys(org_id, db)


@router.delete("/api-keys/{key_id}")
async def revoke_api_key(
    key_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Revoke an API key."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.revoke_api_key(org_id, key_id, db)


@router.post("/api-keys/{key_id}/rotate", response_model=APIKeyResponse)
async def rotate_api_key(
    key_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIKeyResponse:
    """Rotate an API key (deactivate old, create new with same settings)."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.rotate_api_key(org_id, key_id, db)


# ── Webhooks ──────────────────────────────────────────────────────────


@router.post("/webhooks", response_model=WebhookResponse)
async def create_webhook(
    body: WebhookCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WebhookResponse:
    """Register a new webhook endpoint."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.create_webhook(org_id, body, db)


@router.get("/webhooks", response_model=WebhookListResponse)
async def list_webhooks(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WebhookListResponse:
    """List all webhooks for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.list_webhooks(org_id, db)


@router.put("/webhooks/{webhook_id}", response_model=WebhookResponse)
async def update_webhook(
    webhook_id: uuid.UUID,
    body: WebhookUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WebhookResponse:
    """Update a webhook registration."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.update_webhook(org_id, webhook_id, body, db)


@router.delete("/webhooks/{webhook_id}")
async def delete_webhook(
    webhook_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a webhook registration."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.delete_webhook(org_id, webhook_id, db)


@router.post("/webhooks/{webhook_id}/test", response_model=WebhookTestResponse)
async def test_webhook(
    webhook_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WebhookTestResponse:
    """Send a test event to a webhook endpoint."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.test_webhook(org_id, webhook_id, db)


@router.get("/webhooks/{webhook_id}/deliveries", response_model=WebhookDeliveryList)
async def list_webhook_deliveries(
    webhook_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> WebhookDeliveryList:
    """List delivery records for a webhook."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.list_webhook_deliveries(
        org_id, webhook_id, db, page, page_size
    )


# ── API Usage ─────────────────────────────────────────────────────────


@router.get("/usage", response_model=PublicAPIUsageResponse)
async def get_api_usage(
    user: JWTPayload = Depends(get_current_user),
    days: int = Query(default=30, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
) -> PublicAPIUsageResponse:
    """Get API usage statistics for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _marketplace_service.get_api_usage(org_id, db, days)
