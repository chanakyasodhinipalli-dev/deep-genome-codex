"""Billing microservice configuration."""

from services.core.config import BaseServiceSettings


class BillingSettings(BaseServiceSettings):
    """Settings specific to the billing microservice."""

    service_name: str = "billing"
    service_port: int = 8019

    # Stripe price IDs per tier (set via environment)
    stripe_price_academic: str = ""
    stripe_price_starter: str = ""
    stripe_price_professional: str = ""
    stripe_price_enterprise: str = ""

    # Stripe price ID for purchasing additional AI credit packs
    stripe_credit_price_id: str = ""

    # Credit economics
    credit_cost_per_unit: float = 0.10

    # Per-tier credit allocations each billing period
    free_tier_credit_limit: int = 500
    starter_credit_limit: int = 5000
    professional_credit_limit: int = 25000
    enterprise_credit_limit: int = 100000

    # Usage metering flush interval (seconds)
    metering_flush_interval_seconds: int = 60

    # Checkout redirect URLs (templates with {session_id} placeholder)
    checkout_success_url: str = "https://app.deepgenome.research/billing/success?session_id={session_id}"
    checkout_cancel_url: str = "https://app.deepgenome.research/billing/cancel"

    # Customer portal return URL
    customer_portal_return_url: str = "https://app.deepgenome.research/settings/billing"


settings = BillingSettings()
