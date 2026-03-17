"""Billing microservice API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .schemas import (
    AcademicSignupRequest,
    AcademicSignupResponse,
    CheckoutSessionRequest,
    CheckoutSessionResponse,
    CreditBalanceResponse,
    CustomerPortalRequest,
    CustomerPortalResponse,
    MeteringBatchResponse,
    PricingResponse,
    SubscriptionStatusResponse,
    UsageMeterEvent,
)
from .service import BillingService

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

_billing_service = BillingService(settings)


# ── Pricing (public) ─────────────────────────────────────────────────


@router.get("/pricing", response_model=PricingResponse)
async def get_pricing_tiers() -> PricingResponse:
    """Return all available pricing tiers. No authentication required."""
    return await _billing_service.get_pricing_tiers()


@router.get("/pricing/current", response_model=PricingResponse)
async def get_current_pricing(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PricingResponse:
    """Return pricing tiers with the caller's current plan highlighted."""
    org_id = uuid.UUID(user.org_id)
    return await _billing_service.get_pricing_tiers(org_id=org_id, db=db)


# ── Checkout ──────────────────────────────────────────────────────────


@router.post(
    "/checkout",
    response_model=CheckoutSessionResponse,
    dependencies=[require_role("admin", "owner")],
)
async def create_checkout_session(
    body: CheckoutSessionRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CheckoutSessionResponse:
    """Create a Stripe Checkout Session for the selected subscription plan.
    Requires admin or owner role."""
    org_id = uuid.UUID(user.org_id)
    return await _billing_service.create_checkout_session(org_id, body, db)


# ── Customer Portal ───────────────────────────────────────────────────


@router.post(
    "/portal",
    response_model=CustomerPortalResponse,
    dependencies=[require_role("admin", "owner")],
)
async def create_customer_portal_session(
    body: CustomerPortalRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CustomerPortalResponse:
    """Create a Stripe Customer Portal session so customers can manage
    payment methods, view invoices, and cancel subscriptions.
    Requires admin or owner role."""
    org_id = uuid.UUID(user.org_id)
    return await _billing_service.create_customer_portal_session(org_id, body, db)


# ── Stripe Webhooks (public, signature-verified) ─────────────────────


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Receive and process Stripe webhook events.

    This endpoint is public (no Bearer auth) because Stripe calls it
    directly. Security is enforced via HMAC signature verification of
    the ``Stripe-Signature`` header.
    """
    payload = await request.body()
    stripe_signature = request.headers.get("Stripe-Signature", "")
    return await _billing_service.handle_webhook_event(payload, stripe_signature, db)


# ── Credits ───────────────────────────────────────────────────────────


@router.get("/credits", response_model=CreditBalanceResponse)
async def get_credit_balance(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreditBalanceResponse:
    """Return the current AI credit balance for the authenticated user's org."""
    org_id = uuid.UUID(user.org_id)
    return await _billing_service.get_credit_balance(org_id, db)


# ── Subscription Status ──────────────────────────────────────────────


@router.get(
    "/subscription",
    response_model=SubscriptionStatusResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_subscription_status(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionStatusResponse:
    """Return full subscription details including payment method.
    Requires admin or owner role."""
    org_id = uuid.UUID(user.org_id)
    return await _billing_service.get_subscription_status(org_id, db)


# ── Usage Metering (internal service-to-service) ─────────────────────


@router.post("/usage", response_model=MeteringBatchResponse)
async def record_usage(
    body: UsageMeterEvent,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> MeteringBatchResponse:
    """Record an AI resource usage event. Intended for internal
    service-to-service calls (e.g., agent orchestrator reporting
    GPU usage after a structure prediction completes)."""
    await _billing_service.record_usage(body, db)
    return MeteringBatchResponse(
        events_processed=1,
        total_credits=body.cost_credits,
    )


# ── Academic Registration (public) ───────────────────────────────────


@router.post("/academic/register", response_model=AcademicSignupResponse)
async def register_academic(
    body: AcademicSignupRequest,
    db: AsyncSession = Depends(get_db),
) -> AcademicSignupResponse:
    """Register a new academic/free-tier account. No authentication
    required -- this is the entry point for new academic users."""
    return await _billing_service.register_academic(body, db)
