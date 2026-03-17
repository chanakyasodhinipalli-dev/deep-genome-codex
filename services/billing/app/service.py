"""Billing service business logic with real Stripe API integration."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import structlog
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import (
    BillingSubscription,
    Organization,
    PlanType,
    UsageRecord,
    User,
    UserRole,
)

from .config import BillingSettings
from .schemas import (
    AcademicSignupRequest,
    AcademicSignupResponse,
    CheckoutSessionRequest,
    CheckoutSessionResponse,
    CreditBalanceResponse,
    CustomerPortalRequest,
    CustomerPortalResponse,
    PaymentMethodInfo,
    PricingResponse,
    PricingTier,
    SubscriptionStatusResponse,
    UsageMeterEvent,
)

logger = structlog.get_logger(__name__)

STRIPE_API_BASE = "https://api.stripe.com/v1"


class BillingService:
    """Handles all billing, subscription, and credit-metering operations."""

    def __init__(self, settings: BillingSettings) -> None:
        self.settings = settings

    # ── Pricing ───────────────────────────────────────────────────────

    async def get_pricing_tiers(
        self, org_id: uuid.UUID | None = None, db: AsyncSession | None = None
    ) -> PricingResponse:
        """Return the full pricing catalogue. If *org_id* is provided, mark
        the organisation's current tier."""

        tiers = [
            PricingTier(
                id="academic",
                name="Academic",
                slug="academic",
                price_monthly=0.0,
                price_annual=0.0,
                features=[
                    "Sequence analysis (BLAST, ClustalW, MUSCLE)",
                    "Basic BLAST against NCBI nr/nt databases",
                    "RAG chatbot (5 queries/day)",
                    "1 active research project",
                    "Community support (forum + knowledge base)",
                ],
                credit_limit=self.settings.free_tier_credit_limit,
                max_seats=5,
                is_popular=False,
                cta_label="Start Free",
            ),
            PricingTier(
                id="starter",
                name="Starter",
                slug="starter",
                price_monthly=3500.0,
                price_annual=37800.0,
                features=[
                    "Everything in Academic",
                    "Structure prediction (ESMFold, Chai-1)",
                    "Pathway analysis (KEGG, Reactome, STRING)",
                    "Multi-modal RAG chatbot (unlimited queries)",
                    "10 active research projects",
                    "Email support (24h response SLA)",
                    "Full REST & Python SDK API access",
                ],
                credit_limit=self.settings.starter_credit_limit,
                max_seats=20,
                is_popular=True,
                cta_label="Start Trial",
            ),
            PricingTier(
                id="professional",
                name="Professional",
                slug="professional",
                price_monthly=15000.0,
                price_annual=162000.0,
                features=[
                    "Everything in Starter",
                    "Variant effect prediction (AlphaMissense, EVE, ClinVar)",
                    "Automated report generation (publication-ready)",
                    "Priority GPU access (A100/H100 scheduling)",
                    "Unlimited research projects",
                    "Priority support (4h response SLA)",
                    "SSO / SAML integration",
                    "Full audit logs & compliance reporting",
                ],
                credit_limit=self.settings.professional_credit_limit,
                max_seats=200,
                is_popular=False,
                cta_label="Contact Sales",
            ),
            PricingTier(
                id="enterprise",
                name="Enterprise",
                slug="enterprise",
                price_monthly=None,
                price_annual=None,
                features=[
                    "Everything in Professional",
                    "Custom AI model fine-tuning on proprietary data",
                    "Dedicated GPU cluster (reserved A100/H100 nodes)",
                    "HIPAA / BAA compliance package",
                    "Customer VPC / private deployment option",
                    "24/7 phone & Slack support with named account manager",
                    "Custom integrations (LIMS, ELN, internal pipelines)",
                    "SLA guarantee (99.95% uptime)",
                ],
                credit_limit=self.settings.enterprise_credit_limit,
                max_seats=0,  # unlimited
                is_popular=False,
                cta_label="Talk to Us",
            ),
        ]

        current_tier: str | None = None
        if org_id and db:
            sub_result = await db.execute(
                select(BillingSubscription).where(BillingSubscription.org_id == org_id)
            )
            subscription = sub_result.scalar_one_or_none()
            if subscription:
                current_tier = subscription.plan

        return PricingResponse(tiers=tiers, current_tier=current_tier)

    # ── Checkout ──────────────────────────────────────────────────────

    async def create_checkout_session(
        self,
        org_id: uuid.UUID,
        body: CheckoutSessionRequest,
        db: AsyncSession,
    ) -> CheckoutSessionResponse:
        """Create a Stripe Checkout Session for the selected plan."""

        if not self.settings.stripe_secret_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Payment processing is not configured.",
            )

        # Resolve Stripe price ID
        price_map = {
            "academic": self.settings.stripe_price_academic,
            "starter": self.settings.stripe_price_starter,
            "professional": self.settings.stripe_price_professional,
            "enterprise": self.settings.stripe_price_enterprise,
        }
        price_id = price_map.get(body.plan, "")
        if not price_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No Stripe price configured for plan '{body.plan}'.",
            )

        # Look up or create the Stripe customer
        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        org_result = await db.execute(
            select(Organization).where(Organization.id == org_id)
        )
        org = org_result.scalar_one_or_none()
        if not org:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
            )

        # Fetch org owner email for Stripe customer
        owner_result = await db.execute(
            select(User).where(User.org_id == org_id, User.role == UserRole.OWNER).limit(1)
        )
        owner = owner_result.scalar_one_or_none()
        owner_email = owner.email if owner else ""

        stripe_customer_id = await self._get_or_create_stripe_customer(
            org_id=org_id,
            email=owner_email,
            name=org.name,
            db=db,
            subscription=subscription,
        )

        success_url = body.success_url or self.settings.checkout_success_url
        cancel_url = body.cancel_url or self.settings.checkout_cancel_url

        # Create the Checkout Session via Stripe API
        payload: dict[str, str] = {
            "customer": stripe_customer_id,
            "mode": "subscription",
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "metadata[org_id]": str(org_id),
            "metadata[plan]": body.plan,
            "metadata[billing_period]": body.billing_period,
            "subscription_data[metadata][org_id]": str(org_id),
            "subscription_data[metadata][plan]": body.plan,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{STRIPE_API_BASE}/checkout/sessions",
                    data=payload,
                    headers={"Authorization": f"Bearer {self.settings.stripe_secret_key}"},
                )
                response.raise_for_status()
                session_data = response.json()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "stripe_checkout_session_failed",
                status_code=exc.response.status_code,
                detail=exc.response.text,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create checkout session with payment provider.",
            ) from exc

        return CheckoutSessionResponse(
            session_id=session_data["id"],
            checkout_url=session_data["url"],
        )

    # ── Customer Portal ───────────────────────────────────────────────

    async def create_customer_portal_session(
        self,
        org_id: uuid.UUID,
        body: CustomerPortalRequest,
        db: AsyncSession,
    ) -> CustomerPortalResponse:
        """Create a Stripe Customer Portal session for self-service billing
        management (payment methods, invoices, cancellation)."""

        if not self.settings.stripe_secret_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Payment processing is not configured.",
            )

        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()
        if not subscription or not subscription.stripe_customer_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No billing account found. Please subscribe to a plan first.",
            )

        return_url = body.return_url or self.settings.customer_portal_return_url

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{STRIPE_API_BASE}/billing_portal/sessions",
                    data={
                        "customer": subscription.stripe_customer_id,
                        "return_url": return_url,
                    },
                    headers={"Authorization": f"Bearer {self.settings.stripe_secret_key}"},
                )
                response.raise_for_status()
                portal_data = response.json()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "stripe_portal_session_failed",
                status_code=exc.response.status_code,
                detail=exc.response.text,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create customer portal session.",
            ) from exc

        return CustomerPortalResponse(portal_url=portal_data["url"])

    # ── Webhook Handling ──────────────────────────────────────────────

    async def handle_webhook_event(
        self,
        payload: bytes,
        stripe_signature: str,
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Verify the Stripe webhook signature and dispatch the event."""

        event = self._verify_stripe_signature(payload, stripe_signature)
        event_type: str = event.get("type", "")
        event_data: dict = event.get("data", {}).get("object", {})

        logger.info("stripe_webhook_received", event_type=event_type, event_id=event.get("id"))

        handler_map: dict[str, Any] = {
            "checkout.session.completed": self._handle_checkout_completed,
            "customer.subscription.updated": self._handle_subscription_updated,
            "customer.subscription.deleted": self._handle_subscription_deleted,
            "invoice.paid": self._handle_invoice_paid,
            "invoice.payment_failed": self._handle_invoice_payment_failed,
            "customer.subscription.trial_will_end": self._handle_trial_will_end,
        }

        handler = handler_map.get(event_type)
        if handler:
            await handler(event_data, db)
            return {"status": "processed", "type": event_type}

        logger.debug("stripe_webhook_unhandled", event_type=event_type)
        return {"status": "ignored", "type": event_type}

    async def _handle_checkout_completed(
        self, data: dict[str, Any], db: AsyncSession
    ) -> None:
        """Provision the subscription after successful Checkout."""

        metadata = data.get("metadata", {})
        org_id_str = metadata.get("org_id")
        plan = metadata.get("plan", "starter")
        stripe_customer_id = data.get("customer")
        stripe_subscription_id = data.get("subscription")

        if not org_id_str:
            logger.warning("checkout_completed_missing_org_id", data_keys=list(data.keys()))
            return

        org_id = uuid.UUID(org_id_str)

        # Determine credit limit for the plan
        credit_limits = {
            "academic": self.settings.free_tier_credit_limit,
            "starter": self.settings.starter_credit_limit,
            "professional": self.settings.professional_credit_limit,
            "enterprise": self.settings.enterprise_credit_limit,
        }
        credit_limit = credit_limits.get(plan, self.settings.free_tier_credit_limit)

        # Price amounts (monthly)
        price_amounts = {
            "academic": 0.0,
            "starter": 3500.0,
            "professional": 15000.0,
            "enterprise": 0.0,
        }

        now = datetime.now(UTC)
        period_end = now + timedelta(days=30)

        # Upsert BillingSubscription
        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        if subscription:
            await db.execute(
                update(BillingSubscription)
                .where(BillingSubscription.org_id == org_id)
                .values(
                    stripe_customer_id=stripe_customer_id,
                    stripe_subscription_id=stripe_subscription_id,
                    plan=plan,
                    status="active",
                    ai_credits_balance=float(credit_limit),
                    ai_credits_used_this_period=0.0,
                    billing_period_start=now,
                    billing_period_end=period_end,
                    monthly_invoice_amount=price_amounts.get(plan, 0.0),
                )
            )
        else:
            new_sub = BillingSubscription(
                org_id=org_id,
                stripe_customer_id=stripe_customer_id,
                stripe_subscription_id=stripe_subscription_id,
                plan=plan,
                status="active",
                ai_credits_balance=float(credit_limit),
                ai_credits_used_this_period=0.0,
                billing_period_start=now,
                billing_period_end=period_end,
                monthly_invoice_amount=price_amounts.get(plan, 0.0),
            )
            db.add(new_sub)

        # Update Organisation plan
        await db.execute(
            update(Organization)
            .where(Organization.id == org_id)
            .values(plan=plan)
        )

        await db.flush()

        logger.info(
            "subscription_provisioned",
            org_id=str(org_id),
            plan=plan,
            credits=credit_limit,
        )

    async def _handle_subscription_updated(
        self, data: dict[str, Any], db: AsyncSession
    ) -> None:
        """Sync plan changes from Stripe to the local database."""

        stripe_subscription_id = data.get("id")
        stripe_status = data.get("status", "active")
        cancel_at_period_end = data.get("cancel_at_period_end", False)

        # Determine plan from the first line item's price metadata
        items = data.get("items", {}).get("data", [])
        plan_from_stripe: str | None = None
        if items:
            price_meta = items[0].get("price", {}).get("metadata", {})
            plan_from_stripe = price_meta.get("plan")

        # Also check top-level subscription metadata
        sub_metadata = data.get("metadata", {})
        plan = plan_from_stripe or sub_metadata.get("plan")

        sub_result = await db.execute(
            select(BillingSubscription).where(
                BillingSubscription.stripe_subscription_id == stripe_subscription_id
            )
        )
        subscription = sub_result.scalar_one_or_none()
        if not subscription:
            logger.warning(
                "subscription_updated_not_found",
                stripe_subscription_id=stripe_subscription_id,
            )
            return

        update_values: dict[str, Any] = {"status": stripe_status}
        if plan:
            update_values["plan"] = plan
            # Also sync org plan
            await db.execute(
                update(Organization)
                .where(Organization.id == subscription.org_id)
                .values(plan=plan)
            )

        await db.execute(
            update(BillingSubscription)
            .where(BillingSubscription.stripe_subscription_id == stripe_subscription_id)
            .values(**update_values)
        )
        await db.flush()

        logger.info(
            "subscription_synced",
            stripe_subscription_id=stripe_subscription_id,
            status=stripe_status,
            plan=plan,
        )

    async def _handle_subscription_deleted(
        self, data: dict[str, Any], db: AsyncSession
    ) -> None:
        """Downgrade the organization to the free academic tier on cancellation."""

        stripe_subscription_id = data.get("id")

        sub_result = await db.execute(
            select(BillingSubscription).where(
                BillingSubscription.stripe_subscription_id == stripe_subscription_id
            )
        )
        subscription = sub_result.scalar_one_or_none()
        if not subscription:
            logger.warning(
                "subscription_deleted_not_found",
                stripe_subscription_id=stripe_subscription_id,
            )
            return

        org_id = subscription.org_id

        await db.execute(
            update(BillingSubscription)
            .where(BillingSubscription.stripe_subscription_id == stripe_subscription_id)
            .values(
                plan="academic",
                status="canceled",
                stripe_subscription_id=None,
                ai_credits_balance=float(self.settings.free_tier_credit_limit),
                ai_credits_used_this_period=0.0,
                monthly_invoice_amount=0.0,
            )
        )
        await db.execute(
            update(Organization)
            .where(Organization.id == org_id)
            .values(plan="academic")
        )
        await db.flush()

        logger.info(
            "subscription_canceled_downgraded",
            org_id=str(org_id),
            stripe_subscription_id=stripe_subscription_id,
        )

    async def _handle_invoice_paid(
        self, data: dict[str, Any], db: AsyncSession
    ) -> None:
        """Record a successful payment and update billing period dates."""

        stripe_subscription_id = data.get("subscription")
        if not stripe_subscription_id:
            return

        sub_result = await db.execute(
            select(BillingSubscription).where(
                BillingSubscription.stripe_subscription_id == stripe_subscription_id
            )
        )
        subscription = sub_result.scalar_one_or_none()
        if not subscription:
            return

        # Parse period from the invoice's period fields
        period_start_ts = data.get("period_start")
        period_end_ts = data.get("period_end")

        update_values: dict[str, Any] = {
            "status": "active",
            "ai_credits_used_this_period": 0.0,
        }

        if period_start_ts:
            update_values["billing_period_start"] = datetime.fromtimestamp(
                period_start_ts, tz=UTC
            )
        if period_end_ts:
            update_values["billing_period_end"] = datetime.fromtimestamp(
                period_end_ts, tz=UTC
            )

        # Replenish credits for the new period
        credit_limits = {
            "academic": self.settings.free_tier_credit_limit,
            "starter": self.settings.starter_credit_limit,
            "professional": self.settings.professional_credit_limit,
            "enterprise": self.settings.enterprise_credit_limit,
        }
        update_values["ai_credits_balance"] = float(
            credit_limits.get(subscription.plan, self.settings.free_tier_credit_limit)
        )

        # Update payment method info from the invoice charge
        amount_paid = data.get("amount_paid", 0)
        if amount_paid:
            update_values["monthly_invoice_amount"] = amount_paid / 100.0

        await db.execute(
            update(BillingSubscription)
            .where(BillingSubscription.stripe_subscription_id == stripe_subscription_id)
            .values(**update_values)
        )
        await db.flush()

        logger.info(
            "invoice_paid_period_updated",
            org_id=str(subscription.org_id),
            amount_cents=data.get("amount_paid"),
        )

    async def _handle_invoice_payment_failed(
        self, data: dict[str, Any], db: AsyncSession
    ) -> None:
        """Mark subscription as past_due and emit a notification event."""

        stripe_subscription_id = data.get("subscription")
        if not stripe_subscription_id:
            return

        await db.execute(
            update(BillingSubscription)
            .where(BillingSubscription.stripe_subscription_id == stripe_subscription_id)
            .values(status="past_due")
        )
        await db.flush()

        logger.warning(
            "invoice_payment_failed",
            stripe_subscription_id=stripe_subscription_id,
            amount_due=data.get("amount_due"),
        )

    async def _handle_trial_will_end(
        self, data: dict[str, Any], db: AsyncSession
    ) -> None:
        """Send a notification that the trial period ends in 3 days."""

        stripe_subscription_id = data.get("id")
        trial_end_ts = data.get("trial_end")

        sub_result = await db.execute(
            select(BillingSubscription).where(
                BillingSubscription.stripe_subscription_id == stripe_subscription_id
            )
        )
        subscription = sub_result.scalar_one_or_none()
        if not subscription:
            return

        trial_end = (
            datetime.fromtimestamp(trial_end_ts, tz=UTC) if trial_end_ts else None
        )

        logger.info(
            "trial_will_end_notification",
            org_id=str(subscription.org_id),
            trial_end=str(trial_end),
        )

    # ── Usage Metering ────────────────────────────────────────────────

    async def record_usage(
        self, event: UsageMeterEvent, db: AsyncSession
    ) -> None:
        """Record a usage event and decrement the organisation's credit balance."""

        now = datetime.now(UTC)
        billing_period = now.strftime("%Y-%m")

        record = UsageRecord(
            org_id=event.org_id,
            user_id=event.user_id,
            resource_type=event.resource_type,
            action=event.resource_type,
            quantity=event.quantity,
            unit=event.unit,
            cost_credits=event.cost_credits,
            metadata=event.metadata,
            billing_period=billing_period,
        )
        db.add(record)

        # Decrement credit balance and increment used counter
        sub_result = await db.execute(
            select(BillingSubscription).where(
                BillingSubscription.org_id == event.org_id
            )
        )
        subscription = sub_result.scalar_one_or_none()
        if subscription:
            new_balance = max(0.0, subscription.ai_credits_balance - event.cost_credits)
            new_used = subscription.ai_credits_used_this_period + event.cost_credits
            await db.execute(
                update(BillingSubscription)
                .where(BillingSubscription.org_id == event.org_id)
                .values(
                    ai_credits_balance=new_balance,
                    ai_credits_used_this_period=new_used,
                )
            )

        await db.flush()

        logger.debug(
            "usage_recorded",
            org_id=str(event.org_id),
            resource_type=event.resource_type,
            cost_credits=event.cost_credits,
        )

    # ── Credit Balance ────────────────────────────────────────────────

    async def get_credit_balance(
        self, org_id: uuid.UUID, db: AsyncSession
    ) -> CreditBalanceResponse:
        """Return the current credit balance for the organisation."""

        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        if not subscription:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No billing subscription found for this organization.",
            )

        credit_limits = {
            "academic": self.settings.free_tier_credit_limit,
            "starter": self.settings.starter_credit_limit,
            "professional": self.settings.professional_credit_limit,
            "enterprise": self.settings.enterprise_credit_limit,
        }
        limit = credit_limits.get(subscription.plan, self.settings.free_tier_credit_limit)
        used = subscription.ai_credits_used_this_period
        usage_percent = (used / limit * 100.0) if limit > 0 else 0.0

        return CreditBalanceResponse(
            org_id=org_id,
            balance=subscription.ai_credits_balance,
            used_this_period=used,
            limit=limit,
            usage_percent=round(usage_percent, 2),
        )

    # ── Subscription Status ───────────────────────────────────────────

    async def get_subscription_status(
        self, org_id: uuid.UUID, db: AsyncSession
    ) -> SubscriptionStatusResponse:
        """Return full subscription details for the organisation."""

        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        if not subscription:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No billing subscription found for this organization.",
            )

        payment_method: PaymentMethodInfo | None = None
        if subscription.payment_method_brand or subscription.payment_method_last4:
            payment_method = PaymentMethodInfo(
                brand=subscription.payment_method_brand,
                last4=subscription.payment_method_last4,
            )

        # Fetch additional payment method details from Stripe if available
        if (
            self.settings.stripe_secret_key
            and subscription.stripe_customer_id
            and not payment_method
        ):
            payment_method = await self._fetch_payment_method(
                subscription.stripe_customer_id
            )

        # Check cancel_at_period_end from Stripe if we have a subscription
        cancel_at_period_end = False
        if self.settings.stripe_secret_key and subscription.stripe_subscription_id:
            cancel_at_period_end = await self._check_cancel_at_period_end(
                subscription.stripe_subscription_id
            )

        return SubscriptionStatusResponse(
            org_id=org_id,
            plan=subscription.plan,
            status=subscription.status,
            current_period_start=subscription.billing_period_start,
            current_period_end=subscription.billing_period_end,
            cancel_at_period_end=cancel_at_period_end,
            stripe_customer_id=subscription.stripe_customer_id,
            stripe_subscription_id=subscription.stripe_subscription_id,
            payment_method=payment_method,
        )

    # ── Academic Registration ─────────────────────────────────────────

    async def register_academic(
        self, body: AcademicSignupRequest, db: AsyncSession
    ) -> AcademicSignupResponse:
        """Create a new academic/free-tier org, user, and billing subscription."""

        # Check if user already exists
        existing_user = await db.execute(
            select(User).where(User.email == body.email)
        )
        if existing_user.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        # Create organization
        org_slug = (
            body.institution.lower()
            .replace(" ", "-")
            .replace(".", "")[:60]
            + "-"
            + uuid.uuid4().hex[:8]
        )
        org = Organization(
            name=body.institution,
            slug=org_slug,
            plan=PlanType.ACADEMIC,
            settings={
                "research_area": body.research_area,
                "pi_name": body.pi_name,
                "institution": body.institution,
                "tier": "academic",
            },
        )
        db.add(org)
        await db.flush()

        # Create user as owner
        user = User(
            email=body.email,
            name=body.pi_name,
            org_id=org.id,
            role=UserRole.OWNER,
            auth0_id=f"pending|{uuid.uuid4().hex}",
            is_active=True,
        )
        db.add(user)

        # Create billing subscription with free tier credits
        now = datetime.now(UTC)
        billing_sub = BillingSubscription(
            org_id=org.id,
            plan="academic",
            status="active",
            ai_credits_balance=float(self.settings.free_tier_credit_limit),
            ai_credits_used_this_period=0.0,
            billing_period_start=now,
            billing_period_end=now + timedelta(days=30),
            monthly_invoice_amount=0.0,
        )
        db.add(billing_sub)
        await db.flush()

        logger.info(
            "academic_registration_complete",
            org_id=str(org.id),
            email=body.email,
            institution=body.institution,
        )

        return AcademicSignupResponse(
            org_id=org.id,
            message=(
                f"Academic account created for {body.institution}. "
                f"You have been allocated {self.settings.free_tier_credit_limit} "
                f"AI credits. An email verification link has been sent to {body.email}."
            ),
            verification_status="pending",
        )

    # ── Private Helpers ───────────────────────────────────────────────

    def _verify_stripe_signature(
        self, payload: bytes, signature: str
    ) -> dict[str, Any]:
        """Verify a Stripe webhook signature using HMAC-SHA256.

        Stripe sends the signature in the ``Stripe-Signature`` header with
        format: ``t=<timestamp>,v1=<signature>[,v0=<legacy>]``.
        """
        if not self.settings.stripe_webhook_secret:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Stripe webhook secret is not configured.",
            )

        # Parse the signature header
        elements: dict[str, str] = {}
        for item in signature.split(","):
            key_value = item.strip().split("=", 1)
            if len(key_value) == 2:
                elements[key_value[0]] = key_value[1]

        timestamp = elements.get("t")
        sig_v1 = elements.get("v1")

        if not timestamp or not sig_v1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Stripe signature header format.",
            )

        # Guard against replay attacks: reject events older than 5 minutes
        try:
            ts_int = int(timestamp)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid timestamp in Stripe signature.",
            )

        if abs(time.time() - ts_int) > 300:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Stripe webhook timestamp is too old.",
            )

        # Compute expected signature
        signed_payload = f"{timestamp}.".encode("utf-8") + payload
        expected_sig = hmac.new(
            self.settings.stripe_webhook_secret.encode("utf-8"),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(expected_sig, sig_v1):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Stripe webhook signature verification failed.",
            )

        return json.loads(payload)

    async def _get_or_create_stripe_customer(
        self,
        org_id: uuid.UUID,
        email: str,
        name: str,
        db: AsyncSession,
        subscription: BillingSubscription | None = None,
    ) -> str:
        """Return an existing Stripe customer ID or create a new one."""

        # Check if we already have a Stripe customer ID
        if subscription and subscription.stripe_customer_id:
            return subscription.stripe_customer_id

        # Create customer in Stripe
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{STRIPE_API_BASE}/customers",
                    data={
                        "email": email,
                        "name": name,
                        "metadata[org_id]": str(org_id),
                        "metadata[platform]": "deep-genome-research",
                    },
                    headers={"Authorization": f"Bearer {self.settings.stripe_secret_key}"},
                )
                response.raise_for_status()
                customer_data = response.json()
                stripe_customer_id = customer_data["id"]
        except httpx.HTTPStatusError as exc:
            logger.error(
                "stripe_customer_creation_failed",
                org_id=str(org_id),
                status_code=exc.response.status_code,
                detail=exc.response.text,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create customer with payment provider.",
            ) from exc

        # Persist the customer ID
        if subscription:
            await db.execute(
                update(BillingSubscription)
                .where(BillingSubscription.org_id == org_id)
                .values(stripe_customer_id=stripe_customer_id)
            )
        else:
            new_sub = BillingSubscription(
                org_id=org_id,
                stripe_customer_id=stripe_customer_id,
                plan="academic",
                status="incomplete",
                ai_credits_balance=0.0,
            )
            db.add(new_sub)

        await db.flush()
        return stripe_customer_id

    async def _fetch_payment_method(
        self, stripe_customer_id: str
    ) -> PaymentMethodInfo | None:
        """Fetch the default payment method from Stripe for a customer."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{STRIPE_API_BASE}/customers/{stripe_customer_id}",
                    params={"expand[]": "default_source"},
                    headers={"Authorization": f"Bearer {self.settings.stripe_secret_key}"},
                )
                response.raise_for_status()
                customer = response.json()

                # Try invoice_settings.default_payment_method first
                default_pm_id = (
                    customer.get("invoice_settings", {}).get("default_payment_method")
                )
                if default_pm_id and isinstance(default_pm_id, str):
                    pm_response = await client.get(
                        f"{STRIPE_API_BASE}/payment_methods/{default_pm_id}",
                        headers={
                            "Authorization": f"Bearer {self.settings.stripe_secret_key}"
                        },
                    )
                    pm_response.raise_for_status()
                    pm = pm_response.json()
                    card = pm.get("card", {})
                    return PaymentMethodInfo(
                        brand=card.get("brand"),
                        last4=card.get("last4"),
                        exp_month=card.get("exp_month"),
                        exp_year=card.get("exp_year"),
                    )

        except httpx.HTTPError as exc:
            logger.warning(
                "stripe_payment_method_fetch_failed",
                customer_id=stripe_customer_id,
                error=str(exc),
            )
        return None

    async def _check_cancel_at_period_end(
        self, stripe_subscription_id: str
    ) -> bool:
        """Check whether the Stripe subscription is set to cancel at period end."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{STRIPE_API_BASE}/subscriptions/{stripe_subscription_id}",
                    headers={"Authorization": f"Bearer {self.settings.stripe_secret_key}"},
                )
                response.raise_for_status()
                return response.json().get("cancel_at_period_end", False)
        except httpx.HTTPError:
            return False
