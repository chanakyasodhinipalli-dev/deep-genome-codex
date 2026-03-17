"""Pydantic v2 schemas for the billing microservice."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ── Pricing ───────────────────────────────────────────────────────────


class PricingTier(BaseModel):
    """A single subscription tier displayed on the pricing page."""

    id: str
    name: str
    slug: str
    price_monthly: float | None = None
    price_annual: float | None = None
    features: list[str]
    credit_limit: int
    max_seats: int
    is_popular: bool = False
    cta_label: str = "Get Started"


class PricingResponse(BaseModel):
    """Response containing all available pricing tiers."""

    tiers: list[PricingTier]
    current_tier: str | None = None


# ── Checkout ──────────────────────────────────────────────────────────


class CheckoutSessionRequest(BaseModel):
    """Request to create a Stripe Checkout Session."""

    plan: str = Field(
        ...,
        pattern=r"^(academic|starter|professional|enterprise)$",
        description="Target subscription plan.",
    )
    billing_period: str = Field(
        default="monthly",
        pattern=r"^(monthly|annual)$",
        description="Billing period: monthly or annual.",
    )
    success_url: str | None = None
    cancel_url: str | None = None


class CheckoutSessionResponse(BaseModel):
    """Stripe Checkout Session details returned to the client."""

    session_id: str
    checkout_url: str


# ── Customer Portal ───────────────────────────────────────────────────


class CustomerPortalRequest(BaseModel):
    """Request to create a Stripe Customer Portal session."""

    return_url: str | None = None


class CustomerPortalResponse(BaseModel):
    """Stripe Customer Portal session URL."""

    portal_url: str


# ── Webhooks ──────────────────────────────────────────────────────────


class StripeWebhookEvent(BaseModel):
    """Simplified representation of an inbound Stripe webhook event."""

    type: str
    data: dict[str, Any]


# ── Usage Metering ────────────────────────────────────────────────────


class UsageMeterEvent(BaseModel):
    """A single resource-consumption event sent by internal services."""

    org_id: uuid.UUID
    user_id: uuid.UUID | None = None
    resource_type: str = Field(
        ...,
        description="E.g. blast_search, structure_prediction, rag_query.",
    )
    quantity: float = 1.0
    unit: str = "request"
    cost_credits: float = 1.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class MeteringBatchResponse(BaseModel):
    """Summary after processing a batch of metering events."""

    events_processed: int
    total_credits: float


# ── Credits ───────────────────────────────────────────────────────────


class CreditBalanceResponse(BaseModel):
    """Current credit balance for an organization."""

    org_id: uuid.UUID
    balance: float
    used_this_period: float
    limit: int
    usage_percent: float


# ── Subscription Status ──────────────────────────────────────────────


class PaymentMethodInfo(BaseModel):
    """Summary of the payment method on file."""

    brand: str | None = None
    last4: str | None = None
    exp_month: int | None = None
    exp_year: int | None = None


class SubscriptionStatusResponse(BaseModel):
    """Full subscription status for an organization."""

    org_id: uuid.UUID
    plan: str
    status: str
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    stripe_customer_id: str | None = None
    stripe_subscription_id: str | None = None
    payment_method: PaymentMethodInfo | None = None


# ── Academic Registration ─────────────────────────────────────────────


class AcademicSignupRequest(BaseModel):
    """Request to register a new academic/free-tier account."""

    email: str = Field(..., max_length=320)
    institution: str = Field(..., max_length=512)
    research_area: str = Field(..., max_length=512)
    pi_name: str = Field(
        ...,
        max_length=255,
        description="Name of the principal investigator.",
    )


class AcademicSignupResponse(BaseModel):
    """Response after successful academic registration."""

    org_id: uuid.UUID
    message: str
    verification_status: str = "pending"
