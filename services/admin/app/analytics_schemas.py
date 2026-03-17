"""Pydantic v2 schemas for PLG analytics endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# ── Event Ingestion ──────────────────────────────────────────────────


class PLGEventCreate(BaseModel):
    """Schema for recording a PLG analytics event."""

    event_type: str = Field(
        ...,
        description=(
            "Type of event: signup, onboarding_complete, first_upload, "
            "first_analysis, first_report, upgrade_click, checkout_started, "
            "checkout_completed, invite_sent, api_key_created"
        ),
        pattern=(
            "^(signup|onboarding_complete|first_upload|first_analysis|"
            "first_report|upgrade_click|checkout_started|checkout_completed|"
            "invite_sent|api_key_created)$"
        ),
    )
    org_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    event_data: dict | None = None
    session_id: str | None = None
    source: str | None = Field(
        default=None,
        description="Acquisition source: organic, referral, conference, blog, partner",
    )
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None


class PLGEventResponse(BaseModel):
    """Confirmation response after recording a PLG event."""

    id: uuid.UUID
    event_type: str
    created_at: datetime


# ── Funnel ───────────────────────────────────────────────────────────


class FunnelStage(BaseModel):
    """A single stage in the conversion funnel."""

    stage_name: str
    count: int
    conversion_rate: float = Field(
        ..., description="Percentage of signups that reached this stage",
    )
    avg_time_to_next_hours: float | None = Field(
        default=None,
        description="Average hours between this stage and the next",
    )


class FunnelResponse(BaseModel):
    """Full conversion funnel from signup through checkout."""

    stages: list[FunnelStage]
    total_signups: int
    total_conversions: int
    overall_conversion_rate: float = Field(
        ..., description="Percentage of signups that completed checkout",
    )


# ── Cohorts ──────────────────────────────────────────────────────────


class CohortRow(BaseModel):
    """Weekly cohort with retention rates."""

    cohort_week: str = Field(..., description="ISO date of cohort start week")
    signup_count: int
    week_1: float | None = None
    week_2: float | None = None
    week_3: float | None = None
    week_4: float | None = None
    week_5: float | None = None
    week_6: float | None = None
    week_7: float | None = None
    week_8: float | None = None
    week_9: float | None = None
    week_10: float | None = None
    week_11: float | None = None
    week_12: float | None = None


class CohortResponse(BaseModel):
    """Weekly cohort retention data."""

    cohorts: list[CohortRow]


# ── Activation ───────────────────────────────────────────────────────


class ActivationMetric(BaseModel):
    """Activation metric for a single milestone."""

    milestone_name: str
    total_reached: int
    percent_of_signups: float
    avg_days_to_reach: float | None = None


class ActivationResponse(BaseModel):
    """Activation metrics across all key milestones."""

    metrics: list[ActivationMetric]
    total_signups: int


# ── Overview Dashboard ───────────────────────────────────────────────


class TopActivationEvent(BaseModel):
    """An event type with its count for the overview dashboard."""

    event_type: str
    count: int


class PLGOverviewResponse(BaseModel):
    """Dashboard overview with key PLG and revenue metrics."""

    total_signups: int
    active_users_30d: int
    paid_conversion_rate: float = Field(
        ..., description="Percentage of signups that became paying customers",
    )
    mrr: float = Field(..., description="Monthly recurring revenue in USD")
    arr: float = Field(..., description="Annual recurring revenue in USD")
    churn_rate_monthly: float = Field(
        ..., description="Monthly churn rate as a percentage",
    )
    avg_credits_per_user: float
    top_activation_events: list[TopActivationEvent] = Field(default_factory=list)
