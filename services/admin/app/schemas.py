"""Pydantic v2 schemas for the admin console service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────


class UserStatus(str, Enum):
    """User account statuses."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"


class UsagePeriod(str, Enum):
    """Usage trend aggregation periods."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class SubscriptionPlan(str, Enum):
    """Available subscription plans."""

    ACADEMIC = "academic"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


# ── User Management ──────────────────────────────────────────────────


class UserSummary(BaseModel):
    """Brief user record for list views."""

    id: uuid.UUID
    email: str
    name: str
    role: str
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserListResponse(BaseModel):
    """Paginated list of users in an organization."""

    items: list[UserSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class UserActivity(BaseModel):
    """A user's recent activity entry."""

    action: str
    resource_type: str
    resource_id: str | None = None
    timestamp: datetime
    details: dict | None = None


class UserDetailResponse(BaseModel):
    """Detailed user profile with recent activity."""

    id: uuid.UUID
    email: str
    name: str
    avatar_url: str | None = None
    role: str
    is_active: bool
    auth0_id: str
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    recent_activity: list[UserActivity] = Field(default_factory=list)
    usage_summary: dict = Field(
        default_factory=dict,
        description="Resource usage summary for the current billing period",
    )


class UserRoleUpdate(BaseModel):
    """Request to update a user's role."""

    role: str = Field(
        ...,
        description="New role: owner, admin, member, viewer",
        pattern="^(owner|admin|member|viewer)$",
    )


class UserStatusUpdate(BaseModel):
    """Request to activate or deactivate a user."""

    is_active: bool


# ── Usage ─────────────────────────────────────────────────────────────


class ResourceUsage(BaseModel):
    """Usage aggregation for a single resource type."""

    resource_type: str
    total_quantity: float
    total_credits: float
    unit: str
    request_count: int


class UsageSummaryResponse(BaseModel):
    """Aggregated usage summary for the current billing period."""

    org_id: uuid.UUID
    billing_period_start: datetime | None = None
    billing_period_end: datetime | None = None
    total_credits_used: float
    credits_remaining: float
    resources: list[ResourceUsage]


class UsageBreakdownEntry(BaseModel):
    """Single usage record in the detailed breakdown."""

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    user_email: str | None = None
    resource_type: str
    action: str
    quantity: float
    unit: str
    cost_credits: float
    created_at: datetime
    metadata: dict | None = None


class UsageBreakdownResponse(BaseModel):
    """Detailed usage breakdown with pagination."""

    items: list[UsageBreakdownEntry]
    total: int
    page: int
    page_size: int
    total_pages: int


class UsageTrendPoint(BaseModel):
    """A single data point in a usage trend."""

    period: str = Field(..., description="ISO date or period label")
    total_credits: float
    request_count: int
    breakdown: dict[str, float] = Field(
        default_factory=dict,
        description="Credits broken down by resource_type",
    )


class UsageTrendResponse(BaseModel):
    """Usage trends over time."""

    org_id: uuid.UUID
    period_type: UsagePeriod
    data_points: list[UsageTrendPoint]
    total_credits: float
    average_daily_credits: float


# ── Billing ───────────────────────────────────────────────────────────


class InvoiceEntry(BaseModel):
    """A billing invoice record."""

    id: str
    amount: float
    currency: str = "usd"
    status: str
    period_start: datetime | None = None
    period_end: datetime | None = None
    pdf_url: str | None = None
    created_at: datetime


class BillingOverviewResponse(BaseModel):
    """Full billing overview for the organization."""

    org_id: uuid.UUID
    plan: str
    status: str
    stripe_customer_id: str | None = None
    ai_credits_balance: float
    ai_credits_used_this_period: float
    monthly_invoice_amount: float
    billing_period_start: datetime | None = None
    billing_period_end: datetime | None = None
    payment_method_last4: str | None = None
    payment_method_brand: str | None = None
    recent_invoices: list[InvoiceEntry] = Field(default_factory=list)


class CreditPurchaseRequest(BaseModel):
    """Request to purchase AI credits."""

    credit_amount: int = Field(
        ...,
        ge=100,
        description="Number of credits to purchase (min 100)",
    )
    payment_method_id: str | None = Field(
        default=None,
        description="Stripe payment method ID; uses default if omitted",
    )


class CreditPurchaseResponse(BaseModel):
    """Response after purchasing credits."""

    org_id: uuid.UUID
    credits_purchased: int
    new_balance: float
    charge_amount: float
    currency: str = "usd"
    stripe_payment_intent_id: str | None = None


class SubscriptionUpdateRequest(BaseModel):
    """Request to update the subscription plan."""

    plan: SubscriptionPlan


class SubscriptionUpdateResponse(BaseModel):
    """Response after updating the subscription."""

    org_id: uuid.UUID
    previous_plan: str
    new_plan: str
    effective_date: datetime
    stripe_subscription_id: str | None = None


# ── Data Retention ────────────────────────────────────────────────────


class DataRetentionPolicyResponse(BaseModel):
    """Current data retention policy settings."""

    org_id: uuid.UUID
    analysis_retention_days: int
    dataset_retention_days: int
    audit_log_retention_days: int
    report_retention_days: int
    deleted_data_purge_days: int
    auto_purge_enabled: bool
    last_purge_at: datetime | None = None
    next_purge_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DataRetentionPolicyUpdate(BaseModel):
    """Update data retention policy settings."""

    analysis_retention_days: int | None = Field(default=None, ge=30, le=3650)
    dataset_retention_days: int | None = Field(default=None, ge=30, le=3650)
    audit_log_retention_days: int | None = Field(default=None, ge=365, le=3650)
    report_retention_days: int | None = Field(default=None, ge=30, le=3650)
    deleted_data_purge_days: int | None = Field(default=None, ge=7, le=365)
    auto_purge_enabled: bool | None = None


# ── Organization Admin ────────────────────────────────────────────────


class OrgSettingsResponse(BaseModel):
    """Organization admin settings."""

    org_id: uuid.UUID
    name: str
    slug: str
    plan: str
    settings: dict = Field(default_factory=dict)
    user_count: int
    project_count: int
    created_at: datetime
    updated_at: datetime


class OrgSettingsUpdate(BaseModel):
    """Update organization settings."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    settings: dict | None = None
