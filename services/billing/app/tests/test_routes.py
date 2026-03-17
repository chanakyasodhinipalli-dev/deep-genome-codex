"""Comprehensive tests for the billing microservice routes."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient, Response

from services.billing.app.config import BillingSettings
from services.billing.app.schemas import (
    CheckoutSessionRequest,
    CreditBalanceResponse,
    PricingResponse,
    UsageMeterEvent,
)
from services.billing.app.service import BillingService

# ── Fixtures ──────────────────────────────────────────────────────────

TEST_ORG_ID = uuid.uuid4()
TEST_USER_ID = uuid.uuid4()
TEST_STRIPE_CUSTOMER_ID = "cus_test_123456"
TEST_STRIPE_SUBSCRIPTION_ID = "sub_test_789012"
TEST_WEBHOOK_SECRET = "whsec_test_secret_key_for_testing"


def _make_settings(**overrides: Any) -> BillingSettings:
    """Create test settings with sensible defaults."""
    defaults = {
        "stripe_secret_key": "sk_test_fake_key",
        "stripe_publishable_key": "pk_test_fake_key",
        "stripe_webhook_secret": TEST_WEBHOOK_SECRET,
        "stripe_price_starter": "price_starter_test",
        "stripe_price_professional": "price_professional_test",
        "stripe_price_academic": "price_academic_test",
        "stripe_price_enterprise": "price_enterprise_test",
        "stripe_credit_price_id": "price_credits_test",
    }
    defaults.update(overrides)
    return BillingSettings(**defaults)


def _make_subscription_mock(
    org_id: uuid.UUID = TEST_ORG_ID,
    plan: str = "starter",
    status: str = "active",
    balance: float = 5000.0,
    used: float = 250.0,
) -> MagicMock:
    """Create a mock BillingSubscription row."""
    sub = MagicMock()
    sub.org_id = org_id
    sub.plan = plan
    sub.status = status
    sub.ai_credits_balance = balance
    sub.ai_credits_used_this_period = used
    sub.stripe_customer_id = TEST_STRIPE_CUSTOMER_ID
    sub.stripe_subscription_id = TEST_STRIPE_SUBSCRIPTION_ID
    sub.billing_period_start = datetime.now(UTC) - timedelta(days=15)
    sub.billing_period_end = datetime.now(UTC) + timedelta(days=15)
    sub.monthly_invoice_amount = 3500.0
    sub.payment_method_last4 = "4242"
    sub.payment_method_brand = "visa"
    return sub


def _make_org_mock(org_id: uuid.UUID = TEST_ORG_ID) -> MagicMock:
    """Create a mock Organization row."""
    org = MagicMock()
    org.id = org_id
    org.name = "Test Lab"
    org.slug = "test-lab"
    org.plan = "starter"
    return org


def _make_user_mock(
    org_id: uuid.UUID = TEST_ORG_ID,
    user_id: uuid.UUID | None = None,
) -> MagicMock:
    """Create a mock User row."""
    user = MagicMock()
    user.id = user_id or TEST_USER_ID
    user.email = "researcher@university.edu"
    user.name = "Dr. Test Researcher"
    user.org_id = org_id
    user.role = MagicMock(value="owner")
    return user


def _build_stripe_signature(payload: bytes, secret: str) -> str:
    """Build a valid Stripe-Signature header for testing."""
    timestamp = str(int(time.time()))
    signed_payload = f"{timestamp}.".encode("utf-8") + payload
    sig = hmac.new(
        secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={sig}"


def _mock_scalar_one_or_none(return_value: Any) -> MagicMock:
    """Create a mock db.execute() result with scalar_one_or_none."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = return_value
    return result


# ── Test: Pricing Tiers ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_pricing_tiers() -> None:
    """Verify all 4 tiers are returned with correct data."""
    settings = _make_settings()
    service = BillingService(settings)

    response = await service.get_pricing_tiers()

    assert isinstance(response, PricingResponse)
    assert len(response.tiers) == 4
    assert response.current_tier is None

    tier_ids = [t.id for t in response.tiers]
    assert tier_ids == ["academic", "starter", "professional", "enterprise"]

    # Academic tier validation
    academic = response.tiers[0]
    assert academic.price_monthly == 0.0
    assert academic.credit_limit == 500
    assert academic.max_seats == 5
    assert len(academic.features) >= 4

    # Starter tier validation
    starter = response.tiers[1]
    assert starter.price_monthly == 3500.0
    assert starter.price_annual == 37800.0
    assert starter.credit_limit == 5000
    assert starter.max_seats == 20
    assert starter.is_popular is True

    # Professional tier validation
    professional = response.tiers[2]
    assert professional.price_monthly == 15000.0
    assert professional.price_annual == 162000.0
    assert professional.credit_limit == 25000
    assert professional.max_seats == 200

    # Enterprise tier validation
    enterprise = response.tiers[3]
    assert enterprise.price_monthly is None
    assert enterprise.credit_limit == 100000
    assert enterprise.max_seats == 0  # unlimited


@pytest.mark.asyncio
async def test_get_pricing_tiers_with_current_plan() -> None:
    """When org_id is provided, current_tier should be populated."""
    settings = _make_settings()
    service = BillingService(settings)
    subscription = _make_subscription_mock(plan="professional")

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))

    response = await service.get_pricing_tiers(org_id=TEST_ORG_ID, db=db)
    assert response.current_tier == "professional"


# ── Test: Checkout Session ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_checkout_session() -> None:
    """Mock Stripe and verify session creation returns a valid URL."""
    settings = _make_settings()
    service = BillingService(settings)

    subscription = _make_subscription_mock()
    org = _make_org_mock()
    owner = _make_user_mock()

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _mock_scalar_one_or_none(subscription)
        elif call_count == 2:
            return _mock_scalar_one_or_none(org)
        elif call_count == 3:
            return _mock_scalar_one_or_none(owner)
        return _mock_scalar_one_or_none(None)

    db.execute = AsyncMock(side_effect=mock_execute)
    db.flush = AsyncMock()

    body = CheckoutSessionRequest(plan="starter", billing_period="monthly")

    mock_stripe_response = MagicMock()
    mock_stripe_response.status_code = 200
    mock_stripe_response.json.return_value = {
        "id": "cs_test_session_123",
        "url": "https://checkout.stripe.com/pay/cs_test_session_123",
    }
    mock_stripe_response.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_stripe_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client_class.return_value = mock_client

        result = await service.create_checkout_session(TEST_ORG_ID, body, db)

    assert result.session_id == "cs_test_session_123"
    assert "checkout.stripe.com" in result.checkout_url


# ── Test: Webhook - checkout.session.completed ────────────────────────


@pytest.mark.asyncio
async def test_stripe_webhook_checkout_completed() -> None:
    """Verify subscription provisioning on checkout.session.completed."""
    settings = _make_settings()
    service = BillingService(settings)

    event_data = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer": TEST_STRIPE_CUSTOMER_ID,
                "subscription": TEST_STRIPE_SUBSCRIPTION_ID,
                "metadata": {
                    "org_id": str(TEST_ORG_ID),
                    "plan": "starter",
                },
            }
        },
    }

    payload = json.dumps(event_data).encode("utf-8")
    signature = _build_stripe_signature(payload, TEST_WEBHOOK_SECRET)

    subscription = _make_subscription_mock(plan="academic")
    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))
    db.flush = AsyncMock()

    result = await service.handle_webhook_event(payload, signature, db)

    assert result["status"] == "processed"
    assert result["type"] == "checkout.session.completed"
    # Verify that db.execute was called (for upsert)
    assert db.execute.call_count >= 1


# ── Test: Webhook - customer.subscription.deleted ─────────────────────


@pytest.mark.asyncio
async def test_stripe_webhook_subscription_deleted() -> None:
    """Verify downgrade to academic tier on subscription deletion."""
    settings = _make_settings()
    service = BillingService(settings)

    event_data = {
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "id": TEST_STRIPE_SUBSCRIPTION_ID,
                "customer": TEST_STRIPE_CUSTOMER_ID,
            }
        },
    }

    payload = json.dumps(event_data).encode("utf-8")
    signature = _build_stripe_signature(payload, TEST_WEBHOOK_SECRET)

    subscription = _make_subscription_mock(plan="professional")
    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))
    db.flush = AsyncMock()

    result = await service.handle_webhook_event(payload, signature, db)

    assert result["status"] == "processed"
    assert result["type"] == "customer.subscription.deleted"
    assert db.execute.call_count >= 1


# ── Test: Webhook - invoice.paid ──────────────────────────────────────


@pytest.mark.asyncio
async def test_stripe_webhook_invoice_paid() -> None:
    """Verify billing period update on invoice.paid."""
    settings = _make_settings()
    service = BillingService(settings)

    now_ts = int(time.time())
    event_data = {
        "type": "invoice.paid",
        "data": {
            "object": {
                "subscription": TEST_STRIPE_SUBSCRIPTION_ID,
                "amount_paid": 350000,
                "period_start": now_ts,
                "period_end": now_ts + 2592000,
            }
        },
    }

    payload = json.dumps(event_data).encode("utf-8")
    signature = _build_stripe_signature(payload, TEST_WEBHOOK_SECRET)

    subscription = _make_subscription_mock(plan="starter")
    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))
    db.flush = AsyncMock()

    result = await service.handle_webhook_event(payload, signature, db)

    assert result["status"] == "processed"
    assert result["type"] == "invoice.paid"


# ── Test: Webhook - invalid signature ─────────────────────────────────


@pytest.mark.asyncio
async def test_stripe_webhook_invalid_signature() -> None:
    """Verify that an invalid signature returns a 400 error."""
    settings = _make_settings()
    service = BillingService(settings)

    payload = b'{"type": "test.event"}'
    bad_signature = "t=1234567890,v1=invalid_signature_value"

    db = AsyncMock()

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await service.handle_webhook_event(payload, bad_signature, db)

    assert exc_info.value.status_code == 400


# ── Test: Credit Balance ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_credit_balance() -> None:
    """Verify credit balance calculation."""
    settings = _make_settings()
    service = BillingService(settings)

    subscription = _make_subscription_mock(
        plan="starter",
        balance=4750.0,
        used=250.0,
    )

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))

    result = await service.get_credit_balance(TEST_ORG_ID, db)

    assert isinstance(result, CreditBalanceResponse)
    assert result.org_id == TEST_ORG_ID
    assert result.balance == 4750.0
    assert result.used_this_period == 250.0
    assert result.limit == 5000
    assert result.usage_percent == 5.0


@pytest.mark.asyncio
async def test_get_credit_balance_not_found() -> None:
    """Verify 404 when no subscription exists."""
    settings = _make_settings()
    service = BillingService(settings)

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(None))

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await service.get_credit_balance(TEST_ORG_ID, db)

    assert exc_info.value.status_code == 404


# ── Test: Record Usage ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_record_usage() -> None:
    """Verify that recording usage decrements the credit balance."""
    settings = _make_settings()
    service = BillingService(settings)

    subscription = _make_subscription_mock(balance=5000.0, used=0.0)

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))
    db.add = MagicMock()
    db.flush = AsyncMock()

    event = UsageMeterEvent(
        org_id=TEST_ORG_ID,
        user_id=TEST_USER_ID,
        resource_type="structure_prediction",
        quantity=1.0,
        unit="prediction",
        cost_credits=10.0,
        metadata={"model": "chai-1", "sequence_length": 256},
    )

    await service.record_usage(event, db)

    # Verify a UsageRecord was added
    db.add.assert_called_once()
    # Verify the subscription balance update was executed
    assert db.execute.call_count >= 2
    db.flush.assert_called_once()


# ── Test: Academic Registration ───────────────────────────────────────


@pytest.mark.asyncio
async def test_academic_registration() -> None:
    """Verify the full academic signup flow creates org, user, and sub."""
    settings = _make_settings()
    service = BillingService(settings)

    db = AsyncMock()
    # First call: check existing user -> None
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(None))
    db.add = MagicMock()
    db.flush = AsyncMock()

    from services.billing.app.schemas import AcademicSignupRequest

    body = AcademicSignupRequest(
        email="researcher@mit.edu",
        institution="Massachusetts Institute of Technology",
        research_area="Structural Biology",
        pi_name="Dr. Jane Smith",
    )

    result = await service.register_academic(body, db)

    assert result.verification_status == "pending"
    assert "MIT" in result.message or "Massachusetts" in result.message
    assert result.org_id is not None
    # 3 adds: Organization, User, BillingSubscription
    assert db.add.call_count == 3


@pytest.mark.asyncio
async def test_academic_registration_duplicate_email() -> None:
    """Verify 409 when email already exists."""
    settings = _make_settings()
    service = BillingService(settings)

    existing_user = _make_user_mock()
    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(existing_user))

    from services.billing.app.schemas import AcademicSignupRequest

    body = AcademicSignupRequest(
        email="researcher@university.edu",
        institution="Test University",
        research_area="Genomics",
        pi_name="Dr. Existing",
    )

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await service.register_academic(body, db)

    assert exc_info.value.status_code == 409


# ── Test: Subscription Status ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_subscription_status() -> None:
    """Verify subscription status returns plan, payment method, etc."""
    settings = _make_settings(stripe_secret_key="")  # skip Stripe calls
    service = BillingService(settings)

    subscription = _make_subscription_mock(plan="professional", status="active")

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(subscription))

    result = await service.get_subscription_status(TEST_ORG_ID, db)

    assert result.org_id == TEST_ORG_ID
    assert result.plan == "professional"
    assert result.status == "active"
    assert result.stripe_customer_id == TEST_STRIPE_CUSTOMER_ID
    assert result.stripe_subscription_id == TEST_STRIPE_SUBSCRIPTION_ID
    assert result.payment_method is not None
    assert result.payment_method.brand == "visa"
    assert result.payment_method.last4 == "4242"


# ── Test: Webhook - invoice.payment_failed ────────────────────────────


@pytest.mark.asyncio
async def test_stripe_webhook_invoice_payment_failed() -> None:
    """Verify subscription is set to past_due on payment failure."""
    settings = _make_settings()
    service = BillingService(settings)

    event_data = {
        "type": "invoice.payment_failed",
        "data": {
            "object": {
                "subscription": TEST_STRIPE_SUBSCRIPTION_ID,
                "amount_due": 350000,
            }
        },
    }

    payload = json.dumps(event_data).encode("utf-8")
    signature = _build_stripe_signature(payload, TEST_WEBHOOK_SECRET)

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mock_scalar_one_or_none(None))
    db.flush = AsyncMock()

    result = await service.handle_webhook_event(payload, signature, db)

    assert result["status"] == "processed"
    assert result["type"] == "invoice.payment_failed"
    # Should have called execute to update status to past_due
    assert db.execute.call_count >= 1


# ── Test: Stripe Signature Verification ───────────────────────────────


@pytest.mark.asyncio
async def test_stripe_signature_missing_components() -> None:
    """Verify 400 when signature header lacks required components."""
    settings = _make_settings()
    service = BillingService(settings)

    payload = b'{"type": "test"}'
    # Missing v1 component
    bad_sig = "t=1234567890"

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        service._verify_stripe_signature(payload, bad_sig)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_stripe_signature_timestamp_too_old() -> None:
    """Verify 400 when webhook timestamp is too old (replay attack guard)."""
    settings = _make_settings()
    service = BillingService(settings)

    payload = b'{"type": "test"}'
    old_timestamp = str(int(time.time()) - 600)  # 10 minutes ago
    signed_payload = f"{old_timestamp}.".encode("utf-8") + payload
    sig = hmac.new(
        TEST_WEBHOOK_SECRET.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    stale_sig = f"t={old_timestamp},v1={sig}"

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        service._verify_stripe_signature(payload, stale_sig)

    assert exc_info.value.status_code == 400
    assert "too old" in exc_info.value.detail.lower()
