"""API Marketplace service business logic."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import redis.asyncio as aioredis
import structlog
from fastapi import HTTPException, status
from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, Uuid, delete, func, select, update
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base
from services.core.models import (
    UsageRecord,
    Webhook,
    WebhookDelivery,
)
from services.core.security import generate_api_key, hash_api_key

from .config import MarketplaceSettings
from .schemas import (
    APIKeyCreate,
    APIKeyListResponse,
    APIKeyResponse,
    APIUsageEntry,
    PublicAPIUsageResponse,
    RateLimitInfo,
    WebhookCreate,
    WebhookDeliveryList,
    WebhookDeliveryResponse,
    WebhookListResponse,
    WebhookResponse,
    WebhookTestResponse,
    WebhookUpdate,
)

logger = structlog.get_logger(__name__)


# ── Local ORM model for API keys ─────────────────────────────────────


class APIKey(Base):
    """API key record for programmatic access."""

    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    key_prefix: Mapped[str] = mapped_column(String(12), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    rate_limit_per_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=1000)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


class MarketplaceService:
    """Manages API keys, webhooks, and public API usage."""

    def __init__(self, settings: MarketplaceSettings) -> None:
        self.settings = settings
        self._redis: aioredis.Redis | None = None

    async def _get_redis(self) -> aioredis.Redis:
        """Get or create a Redis connection for rate limiting."""
        if self._redis is None:
            self._redis = aioredis.from_url(
                self.settings.redis_url,
                decode_responses=True,
            )
        return self._redis

    # ── API Keys ──────────────────────────────────────────────────────

    async def create_api_key(
        self,
        org_id: uuid.UUID,
        body: APIKeyCreate,
        db: AsyncSession,
    ) -> APIKeyResponse:
        """Create a new API key for the organization."""
        # Check key limit
        count_result = await db.execute(
            select(func.count()).where(
                APIKey.org_id == org_id,
                APIKey.is_active.is_(True),
            )
        )
        count = count_result.scalar_one()
        if count >= self.settings.max_api_keys_per_org:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum of {self.settings.max_api_keys_per_org} active API keys per organization.",
            )

        full_key, key_prefix, key_hash_value = generate_api_key()

        rate_limit = body.rate_limit_per_hour or self.settings.api_key_default_rate_limit

        api_key = APIKey(
            org_id=org_id,
            name=body.name,
            description=body.description,
            key_hash=key_hash_value,
            key_prefix=key_prefix,
            scopes=body.scopes,
            rate_limit_per_hour=rate_limit,
            expires_at=body.expires_at,
        )
        db.add(api_key)
        await db.flush()

        logger.info(
            "api_key_created",
            org_id=str(org_id),
            key_prefix=key_prefix,
            name=body.name,
        )

        return APIKeyResponse(
            id=api_key.id,
            org_id=org_id,
            name=body.name,
            description=body.description,
            key_prefix=key_prefix,
            full_key=full_key,
            scopes=body.scopes,
            rate_limit_per_hour=rate_limit,
            is_active=True,
            expires_at=body.expires_at,
            created_at=api_key.created_at,
        )

    async def list_api_keys(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> APIKeyListResponse:
        """List all API keys for the organization."""
        result = await db.execute(
            select(APIKey)
            .where(APIKey.org_id == org_id)
            .order_by(APIKey.created_at.desc())
        )
        keys = result.scalars().all()

        items = [
            APIKeyResponse(
                id=k.id,
                org_id=k.org_id,
                name=k.name,
                description=k.description,
                key_prefix=k.key_prefix,
                full_key=None,
                scopes=k.scopes or [],
                rate_limit_per_hour=k.rate_limit_per_hour,
                is_active=k.is_active,
                expires_at=k.expires_at,
                last_used_at=k.last_used_at,
                created_at=k.created_at,
            )
            for k in keys
        ]

        return APIKeyListResponse(items=items, total=len(items))

    async def revoke_api_key(
        self,
        org_id: uuid.UUID,
        key_id: uuid.UUID,
        db: AsyncSession,
    ) -> dict[str, str]:
        """Revoke (deactivate) an API key."""
        result = await db.execute(
            select(APIKey).where(APIKey.id == key_id, APIKey.org_id == org_id)
        )
        api_key = result.scalar_one_or_none()

        if api_key is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="API key not found.",
            )

        await db.execute(
            update(APIKey)
            .where(APIKey.id == key_id)
            .values(is_active=False)
        )
        await db.flush()

        logger.info(
            "api_key_revoked",
            org_id=str(org_id),
            key_id=str(key_id),
            key_prefix=api_key.key_prefix,
        )

        return {"status": "revoked", "key_id": str(key_id)}

    async def rotate_api_key(
        self,
        org_id: uuid.UUID,
        key_id: uuid.UUID,
        db: AsyncSession,
    ) -> APIKeyResponse:
        """Rotate an API key: deactivate old, generate new with same settings."""
        result = await db.execute(
            select(APIKey).where(APIKey.id == key_id, APIKey.org_id == org_id)
        )
        old_key = result.scalar_one_or_none()

        if old_key is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="API key not found.",
            )

        # Deactivate old key
        await db.execute(
            update(APIKey)
            .where(APIKey.id == key_id)
            .values(is_active=False)
        )

        # Create new key with same settings
        full_key, key_prefix, key_hash_value = generate_api_key()

        new_key = APIKey(
            org_id=org_id,
            name=old_key.name,
            description=old_key.description,
            key_hash=key_hash_value,
            key_prefix=key_prefix,
            scopes=old_key.scopes or [],
            rate_limit_per_hour=old_key.rate_limit_per_hour,
            expires_at=old_key.expires_at,
        )
        db.add(new_key)
        await db.flush()

        logger.info(
            "api_key_rotated",
            org_id=str(org_id),
            old_key_id=str(key_id),
            new_key_prefix=key_prefix,
        )

        return APIKeyResponse(
            id=new_key.id,
            org_id=org_id,
            name=new_key.name,
            description=new_key.description,
            key_prefix=key_prefix,
            full_key=full_key,
            scopes=new_key.scopes or [],
            rate_limit_per_hour=new_key.rate_limit_per_hour,
            is_active=True,
            expires_at=new_key.expires_at,
            created_at=new_key.created_at,
        )

    # ── Webhooks ──────────────────────────────────────────────────────

    async def create_webhook(
        self,
        org_id: uuid.UUID,
        body: WebhookCreate,
        db: AsyncSession,
    ) -> WebhookResponse:
        """Register a new webhook endpoint."""
        # Check webhook limit
        count_result = await db.execute(
            select(func.count()).where(Webhook.org_id == org_id)
        )
        count = count_result.scalar_one()
        if count >= self.settings.max_webhooks_per_org:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum of {self.settings.max_webhooks_per_org} webhooks per organization.",
            )

        # Generate a signing secret
        import secrets
        webhook_secret = secrets.token_urlsafe(32)

        webhook = Webhook(
            org_id=org_id,
            url=body.url,
            secret=webhook_secret,
            events=[e.value for e in body.events],
            description=body.description,
            is_active=body.is_active,
        )
        db.add(webhook)
        await db.flush()

        logger.info(
            "webhook_created",
            org_id=str(org_id),
            webhook_id=str(webhook.id),
            url=body.url,
        )

        return WebhookResponse(
            id=webhook.id,
            org_id=org_id,
            url=body.url,
            events=[e.value for e in body.events],
            description=body.description,
            is_active=body.is_active,
            secret_preview=webhook_secret[:8],
            created_at=webhook.created_at,
            updated_at=webhook.updated_at,
        )

    async def list_webhooks(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> WebhookListResponse:
        """List all webhooks for the organization."""
        result = await db.execute(
            select(Webhook)
            .where(Webhook.org_id == org_id)
            .order_by(Webhook.created_at.desc())
        )
        webhooks = result.scalars().all()

        items = [
            WebhookResponse(
                id=wh.id,
                org_id=wh.org_id,
                url=wh.url,
                events=wh.events or [],
                description=wh.description,
                is_active=wh.is_active,
                secret_preview=wh.secret[:8] if wh.secret else "",
                last_triggered_at=wh.last_triggered_at,
                failure_count=wh.failure_count,
                last_response_code=wh.last_response_code,
                created_at=wh.created_at,
                updated_at=wh.updated_at,
            )
            for wh in webhooks
        ]

        return WebhookListResponse(items=items, total=len(items))

    async def update_webhook(
        self,
        org_id: uuid.UUID,
        webhook_id: uuid.UUID,
        body: WebhookUpdate,
        db: AsyncSession,
    ) -> WebhookResponse:
        """Update a webhook registration."""
        result = await db.execute(
            select(Webhook).where(
                Webhook.id == webhook_id,
                Webhook.org_id == org_id,
            )
        )
        webhook = result.scalar_one_or_none()

        if webhook is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Webhook not found.",
            )

        update_values: dict[str, Any] = {}
        if body.url is not None:
            update_values["url"] = body.url
        if body.events is not None:
            update_values["events"] = [e.value for e in body.events]
        if body.description is not None:
            update_values["description"] = body.description
        if body.is_active is not None:
            update_values["is_active"] = body.is_active

        if update_values:
            await db.execute(
                update(Webhook)
                .where(Webhook.id == webhook_id)
                .values(**update_values)
            )
            await db.flush()

        # Re-fetch
        result = await db.execute(
            select(Webhook).where(Webhook.id == webhook_id)
        )
        updated = result.scalar_one()

        return WebhookResponse(
            id=updated.id,
            org_id=updated.org_id,
            url=updated.url,
            events=updated.events or [],
            description=updated.description,
            is_active=updated.is_active,
            secret_preview=updated.secret[:8] if updated.secret else "",
            last_triggered_at=updated.last_triggered_at,
            failure_count=updated.failure_count,
            last_response_code=updated.last_response_code,
            created_at=updated.created_at,
            updated_at=updated.updated_at,
        )

    async def delete_webhook(
        self,
        org_id: uuid.UUID,
        webhook_id: uuid.UUID,
        db: AsyncSession,
    ) -> dict[str, str]:
        """Delete a webhook registration."""
        result = await db.execute(
            select(Webhook).where(
                Webhook.id == webhook_id,
                Webhook.org_id == org_id,
            )
        )
        webhook = result.scalar_one_or_none()

        if webhook is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Webhook not found.",
            )

        await db.execute(delete(Webhook).where(Webhook.id == webhook_id))
        await db.flush()

        return {"status": "deleted", "webhook_id": str(webhook_id)}

    async def test_webhook(
        self,
        org_id: uuid.UUID,
        webhook_id: uuid.UUID,
        db: AsyncSession,
    ) -> WebhookTestResponse:
        """Send a test event to a webhook endpoint."""
        result = await db.execute(
            select(Webhook).where(
                Webhook.id == webhook_id,
                Webhook.org_id == org_id,
            )
        )
        webhook = result.scalar_one_or_none()

        if webhook is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Webhook not found.",
            )

        test_payload = {
            "event": "test.ping",
            "webhook_id": str(webhook_id),
            "org_id": str(org_id),
            "timestamp": datetime.now(UTC).isoformat(),
            "data": {"message": "This is a test webhook delivery from Deep Genome Research."},
        }

        delivered, response_code, response_time_ms, error_message = await self._deliver_webhook(
            url=webhook.url,
            secret=webhook.secret,
            payload=test_payload,
        )

        # Record the delivery
        delivery = WebhookDelivery(
            webhook_id=webhook_id,
            event_type="test.ping",
            payload=test_payload,
            response_code=response_code,
            duration_ms=response_time_ms,
            success=delivered,
            error_message=error_message,
            attempt_number=1,
        )
        db.add(delivery)
        await db.flush()

        return WebhookTestResponse(
            webhook_id=webhook_id,
            test_event_type="test.ping",
            delivered=delivered,
            response_code=response_code,
            response_time_ms=response_time_ms,
            error_message=error_message,
        )

    async def list_webhook_deliveries(
        self,
        org_id: uuid.UUID,
        webhook_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
    ) -> WebhookDeliveryList:
        """List webhook delivery records."""
        # Verify webhook belongs to org
        wh_result = await db.execute(
            select(Webhook).where(
                Webhook.id == webhook_id,
                Webhook.org_id == org_id,
            )
        )
        if wh_result.scalar_one_or_none() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Webhook not found.",
            )

        offset = (page - 1) * page_size

        count_result = await db.execute(
            select(func.count()).where(WebhookDelivery.webhook_id == webhook_id)
        )
        total = count_result.scalar_one()

        result = await db.execute(
            select(WebhookDelivery)
            .where(WebhookDelivery.webhook_id == webhook_id)
            .order_by(WebhookDelivery.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        deliveries = result.scalars().all()

        items = [
            WebhookDeliveryResponse(
                id=d.id,
                webhook_id=d.webhook_id,
                event_type=d.event_type,
                payload=d.payload or {},
                response_code=d.response_code,
                response_body=d.response_body,
                duration_ms=d.duration_ms,
                success=d.success,
                error_message=d.error_message,
                attempt_number=d.attempt_number,
                created_at=d.created_at,
            )
            for d in deliveries
        ]

        return WebhookDeliveryList(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    # ── API Usage ─────────────────────────────────────────────────────

    async def get_api_usage(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
        days: int = 30,
    ) -> PublicAPIUsageResponse:
        """Get API usage statistics for the organization."""
        now = datetime.now(UTC)
        period_start = now - timedelta(days=days)

        # Usage by API key
        key_usage_result = await db.execute(
            select(
                UsageRecord.resource_id,
                func.count().label("request_count"),
                func.sum(UsageRecord.cost_credits).label("total_credits"),
            )
            .where(
                UsageRecord.org_id == org_id,
                UsageRecord.resource_type == "api_call",
                UsageRecord.created_at >= period_start,
            )
            .group_by(UsageRecord.resource_id)
        )
        key_usage_rows = key_usage_result.all()

        # Map key IDs to names
        key_ids = [row.resource_id for row in key_usage_rows if row.resource_id]
        key_id_uuids = []
        for kid in key_ids:
            try:
                key_id_uuids.append(uuid.UUID(kid))
            except ValueError:
                continue

        key_name_map: dict[str, str] = {}
        if key_id_uuids:
            keys_result = await db.execute(
                select(APIKey.id, APIKey.name).where(APIKey.id.in_(key_id_uuids))
            )
            for row in keys_result.all():
                key_name_map[str(row.id)] = row.name

        by_key = [
            APIUsageEntry(
                api_key_id=uuid.UUID(row.resource_id) if row.resource_id else None,
                api_key_name=key_name_map.get(row.resource_id or ""),
                request_count=row.request_count,
                total_credits=float(row.total_credits or 0),
                period=f"{period_start.date()}/{now.date()}",
            )
            for row in key_usage_rows
        ]

        # Usage by action (endpoint approximation)
        endpoint_usage_result = await db.execute(
            select(
                UsageRecord.action,
                func.count().label("request_count"),
                func.sum(UsageRecord.cost_credits).label("total_credits"),
            )
            .where(
                UsageRecord.org_id == org_id,
                UsageRecord.resource_type == "api_call",
                UsageRecord.created_at >= period_start,
            )
            .group_by(UsageRecord.action)
        )
        endpoint_rows = endpoint_usage_result.all()

        by_endpoint = [
            APIUsageEntry(
                endpoint=row.action,
                request_count=row.request_count,
                total_credits=float(row.total_credits or 0),
                period=f"{period_start.date()}/{now.date()}",
            )
            for row in endpoint_rows
        ]

        total_requests = sum(e.request_count for e in by_key)
        total_credits = sum(e.total_credits for e in by_key)

        return PublicAPIUsageResponse(
            org_id=org_id,
            period_start=period_start,
            period_end=now,
            total_requests=total_requests,
            total_credits=total_credits,
            by_key=by_key,
            by_endpoint=by_endpoint,
        )

    # ── Rate Limiting ─────────────────────────────────────────────────

    async def check_rate_limit(
        self,
        api_key_id: uuid.UUID,
        limit: int,
    ) -> RateLimitInfo:
        """Check and increment the rate limit counter for an API key."""
        redis = await self._get_redis()
        key = f"{self.settings.rate_limit_redis_prefix}:{api_key_id}"
        window = self.settings.rate_limit_window_seconds

        current = await redis.get(key)
        if current is None:
            await redis.setex(key, window, 1)
            ttl = window
            remaining = limit - 1
        else:
            count = int(current) + 1
            await redis.incr(key)
            ttl = await redis.ttl(key)
            remaining = max(0, limit - count)

        reset_at = datetime.now(UTC) + timedelta(seconds=max(ttl, 0))

        return RateLimitInfo(
            api_key_id=api_key_id,
            limit=limit,
            remaining=remaining,
            reset_at=reset_at,
            window_seconds=window,
        )

    # ── Webhook Delivery ──────────────────────────────────────────────

    async def _deliver_webhook(
        self,
        url: str,
        secret: str,
        payload: dict[str, Any],
    ) -> tuple[bool, int | None, float | None, str | None]:
        """Deliver a webhook with HMAC signing and retry logic.

        Returns (delivered, response_code, response_time_ms, error_message).
        """
        payload_bytes = json.dumps(payload, default=str).encode()

        # Generate HMAC-SHA256 signature
        signature = hmac.new(
            secret.encode(),
            payload_bytes,
            hashlib.sha256,
        ).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "X-DGR-Signature": f"sha256={signature}",
            "X-DGR-Event": payload.get("event", "unknown"),
            "X-DGR-Delivery-ID": str(uuid.uuid4()),
            "User-Agent": "DeepGenomeResearch-Webhook/1.0",
        }

        for attempt in range(self.settings.webhook_max_retries):
            start_time = time.monotonic()
            try:
                async with httpx.AsyncClient(
                    timeout=self.settings.webhook_timeout_seconds
                ) as client:
                    response = await client.post(
                        url,
                        content=payload_bytes,
                        headers=headers,
                    )
                elapsed_ms = (time.monotonic() - start_time) * 1000

                if 200 <= response.status_code < 300:
                    return True, response.status_code, elapsed_ms, None

                # Non-2xx response; retry
                if attempt < self.settings.webhook_max_retries - 1:
                    logger.warning(
                        "webhook_delivery_retry",
                        url=url,
                        attempt=attempt + 1,
                        status_code=response.status_code,
                    )
                    continue

                return (
                    False,
                    response.status_code,
                    elapsed_ms,
                    f"Non-2xx response: {response.status_code}",
                )

            except httpx.TimeoutException:
                elapsed_ms = (time.monotonic() - start_time) * 1000
                if attempt < self.settings.webhook_max_retries - 1:
                    continue
                return False, None, elapsed_ms, "Connection timed out"

            except httpx.HTTPError as exc:
                elapsed_ms = (time.monotonic() - start_time) * 1000
                if attempt < self.settings.webhook_max_retries - 1:
                    continue
                return False, None, elapsed_ms, str(exc)

        return False, None, None, "All retry attempts exhausted"

    async def deliver_event(
        self,
        org_id: uuid.UUID,
        event_type: str,
        payload: dict[str, Any],
        db: AsyncSession,
    ) -> int:
        """Deliver an event to all matching webhooks for an organization.

        Returns the number of webhooks that received the event.
        """
        result = await db.execute(
            select(Webhook).where(
                Webhook.org_id == org_id,
                Webhook.is_active.is_(True),
            )
        )
        webhooks = result.scalars().all()

        delivered_count = 0
        for wh in webhooks:
            if event_type not in (wh.events or []):
                continue

            full_payload = {
                "event": event_type,
                "webhook_id": str(wh.id),
                "org_id": str(org_id),
                "timestamp": datetime.now(UTC).isoformat(),
                "data": payload,
            }

            delivered, code, duration_ms, error = await self._deliver_webhook(
                url=wh.url,
                secret=wh.secret,
                payload=full_payload,
            )

            # Record delivery
            delivery = WebhookDelivery(
                webhook_id=wh.id,
                event_type=event_type,
                payload=full_payload,
                response_code=code,
                duration_ms=duration_ms,
                success=delivered,
                error_message=error,
                attempt_number=1,
            )
            db.add(delivery)

            # Update webhook status
            update_values: dict[str, Any] = {
                "last_triggered_at": datetime.now(UTC),
                "last_response_code": code,
            }
            if delivered:
                update_values["failure_count"] = 0
            else:
                update_values["failure_count"] = wh.failure_count + 1

            await db.execute(
                update(Webhook)
                .where(Webhook.id == wh.id)
                .values(**update_values)
            )

            if delivered:
                delivered_count += 1

        await db.flush()
        return delivered_count
