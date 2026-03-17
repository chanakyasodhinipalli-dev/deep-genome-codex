"""PLG analytics API routes for the admin console service."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, text
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db
from services.core.models import PLGEvent

from .analytics_schemas import (
    ActivationMetric,
    ActivationResponse,
    CohortResponse,
    CohortRow,
    FunnelResponse,
    FunnelStage,
    PLGEventCreate,
    PLGEventResponse,
    PLGOverviewResponse,
    TopActivationEvent,
)

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


# ── Service Class ────────────────────────────────────────────────────


class PLGAnalyticsService:
    """Provides PLG analytics queries against the plg_events table."""

    FUNNEL_STAGES = [
        "signup",
        "onboarding_complete",
        "first_upload",
        "first_analysis",
        "first_report",
        "upgrade_click",
        "checkout_started",
        "checkout_completed",
    ]

    ACTIVATION_MILESTONES = [
        "onboarding_complete",
        "first_upload",
        "first_analysis",
        "first_report",
        "invite_sent",
        "api_key_created",
    ]

    async def record_event(
        self, body: PLGEventCreate, db: AsyncSession,
    ) -> PLGEventResponse:
        """Insert a PLG event and return its ID."""
        event = PLGEvent(
            org_id=body.org_id,
            user_id=body.user_id,
            event_type=body.event_type,
            event_data=body.event_data,
            session_id=body.session_id,
            source=body.source,
            utm_source=body.utm_source,
            utm_medium=body.utm_medium,
            utm_campaign=body.utm_campaign,
        )
        db.add(event)
        await db.flush()
        return PLGEventResponse(
            id=event.id,
            event_type=event.event_type,
            created_at=event.created_at,
        )

    async def get_funnel(
        self,
        db: AsyncSession,
        days: int = 30,
    ) -> FunnelResponse:
        """Build a conversion funnel from signup through checkout."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        # Get counts per stage
        result = await db.execute(
            text("""
                SELECT event_type, count(DISTINCT user_id) AS cnt
                FROM plg_events
                WHERE created_at >= :cutoff
                  AND event_type = ANY(:stages)
                GROUP BY event_type
            """),
            {"cutoff": cutoff, "stages": self.FUNNEL_STAGES},
        )
        counts = {row.event_type: row.cnt for row in result}

        # Get average time between consecutive stages per user
        result = await db.execute(
            text("""
                WITH user_stages AS (
                    SELECT
                        user_id,
                        event_type,
                        MIN(created_at) AS first_at,
                        CASE event_type
                            WHEN 'signup' THEN 1
                            WHEN 'onboarding_complete' THEN 2
                            WHEN 'first_upload' THEN 3
                            WHEN 'first_analysis' THEN 4
                            WHEN 'first_report' THEN 5
                            WHEN 'upgrade_click' THEN 6
                            WHEN 'checkout_started' THEN 7
                            WHEN 'checkout_completed' THEN 8
                        END AS stage_order
                    FROM plg_events
                    WHERE created_at >= :cutoff
                      AND event_type = ANY(:stages)
                    GROUP BY user_id, event_type
                ),
                stage_pairs AS (
                    SELECT
                        s1.event_type AS from_stage,
                        EXTRACT(EPOCH FROM (s2.first_at - s1.first_at)) / 3600.0 AS hours_diff
                    FROM user_stages s1
                    JOIN user_stages s2
                      ON s1.user_id = s2.user_id
                     AND s2.stage_order = s1.stage_order + 1
                )
                SELECT
                    from_stage,
                    AVG(hours_diff) AS avg_hours
                FROM stage_pairs
                GROUP BY from_stage
            """),
            {"cutoff": cutoff, "stages": self.FUNNEL_STAGES},
        )
        avg_times = {row.from_stage: float(row.avg_hours) for row in result}

        total_signups = counts.get("signup", 0)
        total_conversions = counts.get("checkout_completed", 0)
        denominator = max(total_signups, 1)

        stages = []
        for stage_name in self.FUNNEL_STAGES:
            count = counts.get(stage_name, 0)
            stages.append(
                FunnelStage(
                    stage_name=stage_name,
                    count=count,
                    conversion_rate=round(count / denominator * 100, 2),
                    avg_time_to_next_hours=(
                        round(avg_times[stage_name], 2)
                        if stage_name in avg_times
                        else None
                    ),
                )
            )

        return FunnelResponse(
            stages=stages,
            total_signups=total_signups,
            total_conversions=total_conversions,
            overall_conversion_rate=round(
                total_conversions / denominator * 100, 2,
            ),
        )

    async def get_cohorts(
        self,
        db: AsyncSession,
        weeks: int = 12,
    ) -> CohortResponse:
        """Build weekly cohort retention data."""
        result = await db.execute(
            text("""
                WITH cohorts AS (
                    SELECT
                        date_trunc('week', e.created_at)::date AS cohort_week,
                        e.user_id
                    FROM plg_events e
                    WHERE e.event_type = 'signup'
                      AND e.created_at >= now() - (:weeks || ' weeks')::interval
                    GROUP BY 1, 2
                ),
                activity AS (
                    SELECT DISTINCT
                        e.user_id,
                        date_trunc('week', e.created_at)::date AS activity_week
                    FROM plg_events e
                    WHERE e.created_at >= now() - (:weeks || ' weeks')::interval
                ),
                retention AS (
                    SELECT
                        c.cohort_week,
                        count(DISTINCT c.user_id) AS signup_count,
                        ((a.activity_week - c.cohort_week) / 7) AS week_number,
                        count(DISTINCT a.user_id) AS active_count
                    FROM cohorts c
                    LEFT JOIN activity a
                      ON a.user_id = c.user_id
                     AND a.activity_week >= c.cohort_week
                    GROUP BY c.cohort_week, week_number
                )
                SELECT
                    cohort_week,
                    signup_count,
                    week_number,
                    CASE WHEN signup_count > 0
                         THEN round(active_count::numeric / signup_count * 100, 2)
                         ELSE 0
                    END AS retention_rate
                FROM retention
                WHERE week_number >= 0 AND week_number <= 12
                ORDER BY cohort_week, week_number
            """),
            {"weeks": weeks},
        )
        rows = result.fetchall()

        # Pivot into CohortRow objects
        cohort_map: dict[str, dict] = {}
        for row in rows:
            cw = str(row.cohort_week)
            if cw not in cohort_map:
                cohort_map[cw] = {
                    "cohort_week": cw,
                    "signup_count": row.signup_count,
                }
            wn = row.week_number
            if 1 <= wn <= 12:
                cohort_map[cw][f"week_{wn}"] = float(row.retention_rate)

        cohorts = [CohortRow(**data) for data in cohort_map.values()]
        return CohortResponse(cohorts=cohorts)

    async def get_activation(
        self,
        db: AsyncSession,
        days: int = 90,
    ) -> ActivationResponse:
        """Calculate activation metrics for key milestones."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        # Total signups in the period
        signup_result = await db.execute(
            text("""
                SELECT count(DISTINCT user_id) AS cnt
                FROM plg_events
                WHERE event_type = 'signup'
                  AND created_at >= :cutoff
            """),
            {"cutoff": cutoff},
        )
        total_signups = signup_result.scalar() or 0
        denominator = max(total_signups, 1)

        # Per-milestone counts and avg time from signup
        result = await db.execute(
            text("""
                WITH signups AS (
                    SELECT user_id, MIN(created_at) AS signup_at
                    FROM plg_events
                    WHERE event_type = 'signup'
                      AND created_at >= :cutoff
                    GROUP BY user_id
                ),
                milestones AS (
                    SELECT
                        e.event_type,
                        e.user_id,
                        MIN(e.created_at) AS milestone_at
                    FROM plg_events e
                    WHERE e.event_type = ANY(:milestones)
                      AND e.created_at >= :cutoff
                    GROUP BY e.event_type, e.user_id
                )
                SELECT
                    m.event_type,
                    count(DISTINCT m.user_id) AS total_reached,
                    AVG(
                        EXTRACT(EPOCH FROM (m.milestone_at - s.signup_at)) / 86400.0
                    ) AS avg_days
                FROM milestones m
                JOIN signups s ON s.user_id = m.user_id
                GROUP BY m.event_type
            """),
            {"cutoff": cutoff, "milestones": self.ACTIVATION_MILESTONES},
        )

        metrics = []
        for row in result:
            metrics.append(
                ActivationMetric(
                    milestone_name=row.event_type,
                    total_reached=row.total_reached,
                    percent_of_signups=round(
                        row.total_reached / denominator * 100, 2,
                    ),
                    avg_days_to_reach=(
                        round(float(row.avg_days), 2) if row.avg_days else None
                    ),
                )
            )

        # Sort by funnel order
        order = {m: i for i, m in enumerate(self.ACTIVATION_MILESTONES)}
        metrics.sort(key=lambda m: order.get(m.milestone_name, 99))

        return ActivationResponse(
            metrics=metrics,
            total_signups=total_signups,
        )

    async def get_overview(
        self,
        db: AsyncSession,
    ) -> PLGOverviewResponse:
        """Build a dashboard overview with key PLG and revenue metrics."""
        now = datetime.now(timezone.utc)
        thirty_days_ago = now - timedelta(days=30)
        sixty_days_ago = now - timedelta(days=60)

        # Total signups (all time)
        total_signups_result = await db.execute(
            text("""
                SELECT count(DISTINCT user_id) AS cnt
                FROM plg_events
                WHERE event_type = 'signup'
            """),
        )
        total_signups = total_signups_result.scalar() or 0

        # Active users last 30 days
        active_result = await db.execute(
            text("""
                SELECT count(DISTINCT user_id) AS cnt
                FROM plg_events
                WHERE created_at >= :cutoff
            """),
            {"cutoff": thirty_days_ago},
        )
        active_users_30d = active_result.scalar() or 0

        # Paid conversions (checkout_completed)
        paid_result = await db.execute(
            text("""
                SELECT count(DISTINCT user_id) AS cnt
                FROM plg_events
                WHERE event_type = 'checkout_completed'
            """),
        )
        paid_count = paid_result.scalar() or 0
        paid_conversion_rate = round(
            paid_count / max(total_signups, 1) * 100, 2,
        )

        # MRR from billing_subscriptions
        mrr_result = await db.execute(
            text("""
                SELECT COALESCE(SUM(monthly_invoice_amount), 0) AS mrr
                FROM billing_subscriptions
                WHERE status = 'active'
            """),
        )
        mrr = float(mrr_result.scalar() or 0)
        arr = mrr * 12

        # Churn: orgs that were active 30-60d ago but not in last 30d
        churn_result = await db.execute(
            text("""
                WITH prev_active AS (
                    SELECT DISTINCT org_id
                    FROM plg_events
                    WHERE created_at BETWEEN :sixty_ago AND :thirty_ago
                      AND org_id IS NOT NULL
                ),
                curr_active AS (
                    SELECT DISTINCT org_id
                    FROM plg_events
                    WHERE created_at >= :thirty_ago
                      AND org_id IS NOT NULL
                )
                SELECT
                    count(p.org_id) AS prev_count,
                    count(p.org_id) - count(c.org_id) AS churned
                FROM prev_active p
                LEFT JOIN curr_active c ON c.org_id = p.org_id
            """),
            {"thirty_ago": thirty_days_ago, "sixty_ago": sixty_days_ago},
        )
        churn_row = churn_result.fetchone()
        prev_count = churn_row.prev_count if churn_row else 0
        churned = churn_row.churned if churn_row else 0
        churn_rate_monthly = round(
            churned / max(prev_count, 1) * 100, 2,
        )

        # Avg credits per user
        credits_result = await db.execute(
            text("""
                SELECT COALESCE(AVG(ai_credits_used_this_period), 0) AS avg_credits
                FROM billing_subscriptions
                WHERE status = 'active'
            """),
        )
        avg_credits_per_user = round(float(credits_result.scalar() or 0), 2)

        # Top activation events last 30 days
        top_events_result = await db.execute(
            text("""
                SELECT event_type, count(*) AS cnt
                FROM plg_events
                WHERE created_at >= :cutoff
                GROUP BY event_type
                ORDER BY cnt DESC
                LIMIT 10
            """),
            {"cutoff": thirty_days_ago},
        )
        top_activation_events = [
            TopActivationEvent(event_type=row.event_type, count=row.cnt)
            for row in top_events_result
        ]

        return PLGOverviewResponse(
            total_signups=total_signups,
            active_users_30d=active_users_30d,
            paid_conversion_rate=paid_conversion_rate,
            mrr=mrr,
            arr=arr,
            churn_rate_monthly=churn_rate_monthly,
            avg_credits_per_user=avg_credits_per_user,
            top_activation_events=top_activation_events,
        )


# ── Service singleton ────────────────────────────────────────────────

_analytics_service = PLGAnalyticsService()


# ── Routes ───────────────────────────────────────────────────────────


@router.post(
    "/events",
    response_model=PLGEventResponse,
    status_code=201,
)
async def record_event(
    body: PLGEventCreate,
    db: AsyncSession = Depends(get_db),
) -> PLGEventResponse:
    """Record a product-led growth analytics event.

    Events feed the conversion funnel, cohort retention, and
    activation dashboards. No authentication required so that
    anonymous signup events can be tracked.
    """
    return await _analytics_service.record_event(body, db)


@router.get(
    "/funnel",
    response_model=FunnelResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_funnel(
    user: JWTPayload = Depends(get_current_user),
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> FunnelResponse:
    """Get the conversion funnel metrics.

    Returns signup -> onboarding -> first_upload -> first_analysis ->
    first_report -> upgrade_click -> checkout_started -> checkout_completed
    with counts, conversion rates, and average time between stages.
    """
    return await _analytics_service.get_funnel(db, days=days)


@router.get(
    "/cohorts",
    response_model=CohortResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_cohorts(
    user: JWTPayload = Depends(get_current_user),
    weeks: int = Query(default=12, ge=1, le=52),
    db: AsyncSession = Depends(get_db),
) -> CohortResponse:
    """Get weekly cohort retention data.

    Each cohort is a group of users who signed up in the same week.
    Retention is measured as the percentage of that cohort that was
    active in subsequent weeks.
    """
    return await _analytics_service.get_cohorts(db, weeks=weeks)


@router.get(
    "/activation",
    response_model=ActivationResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_activation(
    user: JWTPayload = Depends(get_current_user),
    days: int = Query(default=90, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> ActivationResponse:
    """Get activation metrics.

    Returns the percentage of signups that completed each key
    milestone (onboarding, first upload, first analysis, etc.)
    and the average number of days to reach each milestone.
    """
    return await _analytics_service.get_activation(db, days=days)


@router.get(
    "/overview",
    response_model=PLGOverviewResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_overview(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PLGOverviewResponse:
    """Dashboard overview with key PLG metrics.

    Returns total signups, 30-day active users, paid conversion rate,
    MRR, ARR, monthly churn rate, average credits per user, and
    the top activation events from the last 30 days.
    """
    return await _analytics_service.get_overview(db)
