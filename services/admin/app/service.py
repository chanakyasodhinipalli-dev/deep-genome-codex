"""Admin console service business logic."""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import structlog
from fastapi import HTTPException, status
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import (
    AuditLog,
    BillingSubscription,
    DataRetentionPolicy,
    Organization,
    Project,
    UsageRecord,
    User,
)

from .config import AdminSettings
from .schemas import (
    BillingOverviewResponse,
    CreditPurchaseRequest,
    CreditPurchaseResponse,
    DataRetentionPolicyResponse,
    DataRetentionPolicyUpdate,
    InvoiceEntry,
    OrgSettingsResponse,
    OrgSettingsUpdate,
    ResourceUsage,
    SubscriptionPlan,
    SubscriptionUpdateRequest,
    SubscriptionUpdateResponse,
    UsageBreakdownEntry,
    UsageBreakdownResponse,
    UsagePeriod,
    UsageSummaryResponse,
    UsageTrendPoint,
    UsageTrendResponse,
    UserActivity,
    UserDetailResponse,
    UserListResponse,
    UserRoleUpdate,
    UserStatusUpdate,
    UserSummary,
)

logger = structlog.get_logger(__name__)


class AdminService:
    """Manages admin console operations for enterprise customers."""

    def __init__(self, settings: AdminSettings) -> None:
        self.settings = settings

    # ── User Management ──────────────────────────────────────────────

    async def list_users(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        role: str | None = None,
        is_active: bool | None = None,
    ) -> UserListResponse:
        """List all users in the organization with pagination and filters."""
        page_size = min(page_size, self.settings.admin_max_page_size)
        offset = (page - 1) * page_size

        query = select(User).where(User.org_id == org_id)

        if search:
            search_pattern = f"%{search}%"
            query = query.where(
                (User.name.ilike(search_pattern)) | (User.email.ilike(search_pattern))
            )
        if role:
            query = query.where(User.role == role)
        if is_active is not None:
            query = query.where(User.is_active == is_active)

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await db.execute(count_query)
        total = count_result.scalar_one()

        # Fetch page
        query = query.order_by(User.created_at.desc()).offset(offset).limit(page_size)
        result = await db.execute(query)
        users = result.scalars().all()

        items = [
            UserSummary(
                id=u.id,
                email=u.email,
                name=u.name,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                is_active=u.is_active,
                last_login_at=u.last_login_at,
                created_at=u.created_at,
            )
            for u in users
        ]

        total_pages = max(1, math.ceil(total / page_size))

        return UserListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_user_detail(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        db: AsyncSession,
    ) -> UserDetailResponse:
        """Get detailed user profile with recent activity."""
        result = await db.execute(
            select(User).where(User.id == user_id, User.org_id == org_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {user_id} not found in this organization.",
            )

        # Fetch recent activity from audit log
        activity_result = await db.execute(
            select(AuditLog)
            .where(AuditLog.user_id == user_id, AuditLog.org_id == org_id)
            .order_by(AuditLog.created_at.desc())
            .limit(20)
        )
        activity_rows = activity_result.scalars().all()

        recent_activity = [
            UserActivity(
                action=a.action,
                resource_type=a.resource_type,
                resource_id=a.resource_id,
                timestamp=a.created_at,
                details=a.details,
            )
            for a in activity_rows
        ]

        # Fetch usage summary for current billing period
        now = datetime.now(UTC)
        period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        usage_result = await db.execute(
            select(
                UsageRecord.resource_type,
                func.sum(UsageRecord.cost_credits).label("total_credits"),
                func.count().label("request_count"),
            )
            .where(
                UsageRecord.user_id == user_id,
                UsageRecord.org_id == org_id,
                UsageRecord.created_at >= period_start,
            )
            .group_by(UsageRecord.resource_type)
        )
        usage_rows = usage_result.all()
        usage_summary = {
            row.resource_type: {
                "total_credits": float(row.total_credits or 0),
                "request_count": row.request_count,
            }
            for row in usage_rows
        }

        return UserDetailResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            avatar_url=user.avatar_url,
            role=user.role.value if hasattr(user.role, "value") else str(user.role),
            is_active=user.is_active,
            auth0_id=user.auth0_id,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
            updated_at=user.updated_at,
            recent_activity=recent_activity,
            usage_summary=usage_summary,
        )

    async def update_user_role(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: UserRoleUpdate,
        db: AsyncSession,
    ) -> UserDetailResponse:
        """Update a user's role within the organization."""
        result = await db.execute(
            select(User).where(User.id == user_id, User.org_id == org_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {user_id} not found in this organization.",
            )

        # Prevent demoting the last owner
        if user.role.value == "owner" and body.role != "owner":
            owner_count_result = await db.execute(
                select(func.count()).where(
                    User.org_id == org_id,
                    User.role == "owner",
                    User.is_active.is_(True),
                )
            )
            owner_count = owner_count_result.scalar_one()
            if owner_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot demote the last owner of the organization.",
                )

        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(role=body.role)
        )
        await db.flush()

        logger.info(
            "user_role_updated",
            user_id=str(user_id),
            org_id=str(org_id),
            new_role=body.role,
        )

        return await self.get_user_detail(org_id, user_id, db)

    async def update_user_status(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: UserStatusUpdate,
        db: AsyncSession,
    ) -> UserDetailResponse:
        """Activate or deactivate a user account."""
        result = await db.execute(
            select(User).where(User.id == user_id, User.org_id == org_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {user_id} not found in this organization.",
            )

        # Prevent deactivating the last active owner
        if not body.is_active and user.role.value == "owner":
            active_owner_count = await db.execute(
                select(func.count()).where(
                    User.org_id == org_id,
                    User.role == "owner",
                    User.is_active.is_(True),
                )
            )
            if active_owner_count.scalar_one() <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot deactivate the last active owner.",
                )

        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(is_active=body.is_active)
        )
        await db.flush()

        logger.info(
            "user_status_updated",
            user_id=str(user_id),
            org_id=str(org_id),
            is_active=body.is_active,
        )

        return await self.get_user_detail(org_id, user_id, db)

    # ── Usage ─────────────────────────────────────────────────────────

    async def get_usage_summary(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> UsageSummaryResponse:
        """Get aggregated usage summary for the current billing period."""
        # Fetch billing subscription for period bounds and credit balance
        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        now = datetime.now(UTC)
        period_start = (
            subscription.billing_period_start
            if subscription and subscription.billing_period_start
            else now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        )
        period_end = (
            subscription.billing_period_end
            if subscription and subscription.billing_period_end
            else (period_start + timedelta(days=30))
        )

        # Aggregate usage by resource type
        usage_result = await db.execute(
            select(
                UsageRecord.resource_type,
                UsageRecord.unit,
                func.sum(UsageRecord.quantity).label("total_quantity"),
                func.sum(UsageRecord.cost_credits).label("total_credits"),
                func.count().label("request_count"),
            )
            .where(
                UsageRecord.org_id == org_id,
                UsageRecord.created_at >= period_start,
                UsageRecord.created_at <= period_end,
            )
            .group_by(UsageRecord.resource_type, UsageRecord.unit)
        )
        usage_rows = usage_result.all()

        resources = [
            ResourceUsage(
                resource_type=row.resource_type,
                total_quantity=float(row.total_quantity or 0),
                total_credits=float(row.total_credits or 0),
                unit=row.unit,
                request_count=row.request_count,
            )
            for row in usage_rows
        ]

        total_credits_used = sum(r.total_credits for r in resources)
        credits_remaining = (
            (subscription.ai_credits_balance if subscription else 0.0) - total_credits_used
        )

        return UsageSummaryResponse(
            org_id=org_id,
            billing_period_start=period_start,
            billing_period_end=period_end,
            total_credits_used=total_credits_used,
            credits_remaining=max(0.0, credits_remaining),
            resources=resources,
        )

    async def get_usage_breakdown(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
        resource_type: str | None = None,
        user_id: uuid.UUID | None = None,
    ) -> UsageBreakdownResponse:
        """Get detailed usage breakdown with pagination."""
        page_size = min(page_size, self.settings.admin_max_page_size)
        offset = (page - 1) * page_size

        query = select(UsageRecord).where(UsageRecord.org_id == org_id)
        if resource_type:
            query = query.where(UsageRecord.resource_type == resource_type)
        if user_id:
            query = query.where(UsageRecord.user_id == user_id)

        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await db.execute(count_query)
        total = count_result.scalar_one()

        # Fetch page with user email join
        records_query = (
            select(UsageRecord, User.email)
            .outerjoin(User, UsageRecord.user_id == User.id)
            .where(UsageRecord.org_id == org_id)
        )
        if resource_type:
            records_query = records_query.where(UsageRecord.resource_type == resource_type)
        if user_id:
            records_query = records_query.where(UsageRecord.user_id == user_id)

        records_query = (
            records_query.order_by(UsageRecord.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await db.execute(records_query)
        rows = result.all()

        items = [
            UsageBreakdownEntry(
                id=row.UsageRecord.id,
                user_id=row.UsageRecord.user_id,
                user_email=row.email,
                resource_type=row.UsageRecord.resource_type,
                action=row.UsageRecord.action,
                quantity=float(row.UsageRecord.quantity),
                unit=row.UsageRecord.unit,
                cost_credits=float(row.UsageRecord.cost_credits),
                created_at=row.UsageRecord.created_at,
                metadata=row.UsageRecord.metadata,
            )
            for row in rows
        ]

        total_pages = max(1, math.ceil(total / page_size))

        return UsageBreakdownResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_usage_trends(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
        period: UsagePeriod = UsagePeriod.DAILY,
        days: int = 30,
    ) -> UsageTrendResponse:
        """Get usage trends over time, grouped by the requested period."""
        days = min(days, self.settings.usage_trend_max_days)
        now = datetime.now(UTC)
        start_date = now - timedelta(days=days)

        # Choose date truncation function based on period
        trunc_map = {
            UsagePeriod.DAILY: "day",
            UsagePeriod.WEEKLY: "week",
            UsagePeriod.MONTHLY: "month",
        }
        trunc_value = trunc_map[period]

        trend_result = await db.execute(
            text(
                f"""
                SELECT
                    date_trunc(:trunc, created_at) AS period,
                    resource_type,
                    COALESCE(SUM(cost_credits), 0) AS total_credits,
                    COUNT(*) AS request_count
                FROM usage_records
                WHERE org_id = :org_id AND created_at >= :start_date
                GROUP BY date_trunc(:trunc, created_at), resource_type
                ORDER BY period ASC
                """
            ),
            {
                "trunc": trunc_value,
                "org_id": str(org_id),
                "start_date": start_date,
            },
        )
        rows = trend_result.all()

        # Aggregate into data points
        period_data: dict[str, UsageTrendPoint] = {}
        for row in rows:
            period_key = row.period.isoformat() if row.period else "unknown"
            if period_key not in period_data:
                period_data[period_key] = UsageTrendPoint(
                    period=period_key,
                    total_credits=0.0,
                    request_count=0,
                    breakdown={},
                )
            point = period_data[period_key]
            point.total_credits += float(row.total_credits)
            point.request_count += row.request_count
            point.breakdown[row.resource_type] = float(row.total_credits)

        data_points = list(period_data.values())
        total_credits = sum(dp.total_credits for dp in data_points)
        avg_daily = total_credits / max(days, 1)

        return UsageTrendResponse(
            org_id=org_id,
            period_type=period,
            data_points=data_points,
            total_credits=total_credits,
            average_daily_credits=round(avg_daily, 4),
        )

    # ── Billing ────────────────────────────────────────────────────────

    async def get_billing_overview(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> BillingOverviewResponse:
        """Get full billing overview for the organization."""
        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        if subscription is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No billing subscription found for this organization.",
            )

        # Fetch recent invoices from Stripe if configured
        recent_invoices: list[InvoiceEntry] = []
        if self.settings.stripe_secret_key and subscription.stripe_customer_id:
            recent_invoices = await self._fetch_stripe_invoices(
                subscription.stripe_customer_id
            )

        return BillingOverviewResponse(
            org_id=org_id,
            plan=subscription.plan,
            status=subscription.status,
            stripe_customer_id=subscription.stripe_customer_id,
            ai_credits_balance=subscription.ai_credits_balance,
            ai_credits_used_this_period=subscription.ai_credits_used_this_period,
            monthly_invoice_amount=subscription.monthly_invoice_amount,
            billing_period_start=subscription.billing_period_start,
            billing_period_end=subscription.billing_period_end,
            payment_method_last4=subscription.payment_method_last4,
            payment_method_brand=subscription.payment_method_brand,
            recent_invoices=recent_invoices,
        )

    async def purchase_credits(
        self,
        org_id: uuid.UUID,
        body: CreditPurchaseRequest,
        db: AsyncSession,
    ) -> CreditPurchaseResponse:
        """Purchase AI credits via Stripe."""
        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        if subscription is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No billing subscription found for this organization.",
            )

        # Calculate charge amount: $0.10 per credit
        charge_amount_cents = body.credit_amount * 10
        payment_intent_id: str | None = None

        if self.settings.stripe_secret_key and subscription.stripe_customer_id:
            payment_intent_id = await self._create_stripe_charge(
                customer_id=subscription.stripe_customer_id,
                amount_cents=charge_amount_cents,
                description=f"AI Credits x{body.credit_amount}",
                payment_method_id=body.payment_method_id,
            )

        # Update credit balance
        new_balance = subscription.ai_credits_balance + body.credit_amount
        await db.execute(
            update(BillingSubscription)
            .where(BillingSubscription.org_id == org_id)
            .values(ai_credits_balance=new_balance)
        )
        await db.flush()

        logger.info(
            "credits_purchased",
            org_id=str(org_id),
            amount=body.credit_amount,
            new_balance=new_balance,
        )

        return CreditPurchaseResponse(
            org_id=org_id,
            credits_purchased=body.credit_amount,
            new_balance=new_balance,
            charge_amount=charge_amount_cents / 100.0,
            currency="usd",
            stripe_payment_intent_id=payment_intent_id,
        )

    async def update_subscription(
        self,
        org_id: uuid.UUID,
        body: SubscriptionUpdateRequest,
        db: AsyncSession,
    ) -> SubscriptionUpdateResponse:
        """Update the organization's subscription plan."""
        sub_result = await db.execute(
            select(BillingSubscription).where(BillingSubscription.org_id == org_id)
        )
        subscription = sub_result.scalar_one_or_none()

        if subscription is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No billing subscription found for this organization.",
            )

        previous_plan = subscription.plan
        new_plan = body.plan.value

        if previous_plan == new_plan:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization is already on this plan.",
            )

        # Update Stripe subscription if configured
        stripe_subscription_id = subscription.stripe_subscription_id
        if self.settings.stripe_secret_key and stripe_subscription_id:
            price_map = {
                "academic": self.settings.stripe_price_academic,
                "starter": self.settings.stripe_price_starter,
                "professional": self.settings.stripe_price_professional,
                "enterprise": self.settings.stripe_price_enterprise,
            }
            new_price_id = price_map.get(new_plan, "")
            if new_price_id:
                await self._update_stripe_subscription(
                    stripe_subscription_id, new_price_id
                )

        # Update local records
        now = datetime.now(UTC)
        await db.execute(
            update(BillingSubscription)
            .where(BillingSubscription.org_id == org_id)
            .values(plan=new_plan)
        )
        await db.execute(
            update(Organization)
            .where(Organization.id == org_id)
            .values(plan=new_plan)
        )
        await db.flush()

        logger.info(
            "subscription_updated",
            org_id=str(org_id),
            previous_plan=previous_plan,
            new_plan=new_plan,
        )

        return SubscriptionUpdateResponse(
            org_id=org_id,
            previous_plan=previous_plan,
            new_plan=new_plan,
            effective_date=now,
            stripe_subscription_id=stripe_subscription_id,
        )

    # ── Data Retention ────────────────────────────────────────────────

    async def get_data_retention_policy(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> DataRetentionPolicyResponse:
        """Get the data retention policy for the organization."""
        result = await db.execute(
            select(DataRetentionPolicy).where(DataRetentionPolicy.org_id == org_id)
        )
        policy = result.scalar_one_or_none()

        if policy is None:
            # Create default policy
            policy = DataRetentionPolicy(org_id=org_id)
            db.add(policy)
            await db.flush()

        return DataRetentionPolicyResponse(
            org_id=org_id,
            analysis_retention_days=policy.analysis_retention_days,
            dataset_retention_days=policy.dataset_retention_days,
            audit_log_retention_days=policy.audit_log_retention_days,
            report_retention_days=policy.report_retention_days,
            deleted_data_purge_days=policy.deleted_data_purge_days,
            auto_purge_enabled=policy.auto_purge_enabled,
            last_purge_at=policy.last_purge_at,
            next_purge_at=policy.next_purge_at,
            created_at=policy.created_at,
            updated_at=policy.updated_at,
        )

    async def update_data_retention_policy(
        self,
        org_id: uuid.UUID,
        body: DataRetentionPolicyUpdate,
        db: AsyncSession,
    ) -> DataRetentionPolicyResponse:
        """Update the data retention policy for the organization."""
        result = await db.execute(
            select(DataRetentionPolicy).where(DataRetentionPolicy.org_id == org_id)
        )
        policy = result.scalar_one_or_none()

        if policy is None:
            policy = DataRetentionPolicy(org_id=org_id)
            db.add(policy)

        if body.analysis_retention_days is not None:
            policy.analysis_retention_days = body.analysis_retention_days
        if body.dataset_retention_days is not None:
            policy.dataset_retention_days = body.dataset_retention_days
        if body.audit_log_retention_days is not None:
            policy.audit_log_retention_days = body.audit_log_retention_days
        if body.report_retention_days is not None:
            policy.report_retention_days = body.report_retention_days
        if body.deleted_data_purge_days is not None:
            policy.deleted_data_purge_days = body.deleted_data_purge_days
        if body.auto_purge_enabled is not None:
            policy.auto_purge_enabled = body.auto_purge_enabled
            if body.auto_purge_enabled:
                policy.next_purge_at = datetime.now(UTC) + timedelta(days=1)

        await db.flush()

        logger.info(
            "data_retention_policy_updated",
            org_id=str(org_id),
        )

        return await self.get_data_retention_policy(org_id, db)

    # ── Organization Settings ─────────────────────────────────────────

    async def get_org_settings(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> OrgSettingsResponse:
        """Get organization admin settings."""
        result = await db.execute(
            select(Organization).where(Organization.id == org_id)
        )
        org = result.scalar_one_or_none()

        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
            )

        # Count users and projects
        user_count_result = await db.execute(
            select(func.count()).where(User.org_id == org_id)
        )
        user_count = user_count_result.scalar_one()

        project_count_result = await db.execute(
            select(func.count()).where(Project.org_id == org_id)
        )
        project_count = project_count_result.scalar_one()

        return OrgSettingsResponse(
            org_id=org.id,
            name=org.name,
            slug=org.slug,
            plan=org.plan.value if hasattr(org.plan, "value") else str(org.plan),
            settings=org.settings or {},
            user_count=user_count,
            project_count=project_count,
            created_at=org.created_at,
            updated_at=org.updated_at,
        )

    async def update_org_settings(
        self,
        org_id: uuid.UUID,
        body: OrgSettingsUpdate,
        db: AsyncSession,
    ) -> OrgSettingsResponse:
        """Update organization settings."""
        result = await db.execute(
            select(Organization).where(Organization.id == org_id)
        )
        org = result.scalar_one_or_none()

        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
            )

        update_values: dict = {}
        if body.name is not None:
            update_values["name"] = body.name
        if body.settings is not None:
            # Merge settings rather than replacing
            current_settings = org.settings or {}
            current_settings.update(body.settings)
            update_values["settings"] = current_settings

        if update_values:
            await db.execute(
                update(Organization)
                .where(Organization.id == org_id)
                .values(**update_values)
            )
            await db.flush()

        logger.info(
            "org_settings_updated",
            org_id=str(org_id),
            updated_fields=list(update_values.keys()),
        )

        return await self.get_org_settings(org_id, db)

    # ── Stripe Integration Helpers ────────────────────────────────────

    async def _fetch_stripe_invoices(
        self, customer_id: str
    ) -> list[InvoiceEntry]:
        """Fetch recent invoices from Stripe for a customer."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    "https://api.stripe.com/v1/invoices",
                    params={"customer": customer_id, "limit": 10},
                    headers={
                        "Authorization": f"Bearer {self.settings.stripe_secret_key}",
                    },
                )
                response.raise_for_status()
                data = response.json()

                return [
                    InvoiceEntry(
                        id=inv["id"],
                        amount=inv.get("amount_due", 0) / 100.0,
                        currency=inv.get("currency", "usd"),
                        status=inv.get("status", "unknown"),
                        period_start=(
                            datetime.fromtimestamp(inv["period_start"], tz=UTC)
                            if inv.get("period_start")
                            else None
                        ),
                        period_end=(
                            datetime.fromtimestamp(inv["period_end"], tz=UTC)
                            if inv.get("period_end")
                            else None
                        ),
                        pdf_url=inv.get("invoice_pdf"),
                        created_at=datetime.fromtimestamp(
                            inv.get("created", 0), tz=UTC
                        ),
                    )
                    for inv in data.get("data", [])
                ]
        except httpx.HTTPError as exc:
            logger.warning(
                "stripe_invoice_fetch_failed",
                customer_id=customer_id,
                error=str(exc),
            )
            return []

    async def _create_stripe_charge(
        self,
        customer_id: str,
        amount_cents: int,
        description: str,
        payment_method_id: str | None = None,
    ) -> str | None:
        """Create a Stripe payment intent for a credit purchase."""
        try:
            payload: dict = {
                "amount": amount_cents,
                "currency": "usd",
                "customer": customer_id,
                "description": description,
                "confirm": "true",
                "automatic_payment_methods[enabled]": "true",
                "automatic_payment_methods[allow_redirects]": "never",
            }
            if payment_method_id:
                payload["payment_method"] = payment_method_id

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    "https://api.stripe.com/v1/payment_intents",
                    data=payload,
                    headers={
                        "Authorization": f"Bearer {self.settings.stripe_secret_key}",
                    },
                )
                response.raise_for_status()
                data = response.json()
                return data.get("id")
        except httpx.HTTPError as exc:
            logger.error(
                "stripe_charge_failed",
                customer_id=customer_id,
                amount_cents=amount_cents,
                error=str(exc),
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Payment processing failed. Please try again.",
            ) from exc

    async def _update_stripe_subscription(
        self, subscription_id: str, new_price_id: str
    ) -> None:
        """Update a Stripe subscription to a new price."""
        try:
            # First, get the current subscription to find the item ID
            async with httpx.AsyncClient(timeout=15.0) as client:
                get_response = await client.get(
                    f"https://api.stripe.com/v1/subscriptions/{subscription_id}",
                    headers={
                        "Authorization": f"Bearer {self.settings.stripe_secret_key}",
                    },
                )
                get_response.raise_for_status()
                sub_data = get_response.json()

                items = sub_data.get("items", {}).get("data", [])
                if not items:
                    logger.warning(
                        "stripe_subscription_no_items",
                        subscription_id=subscription_id,
                    )
                    return

                item_id = items[0]["id"]

                # Update the subscription item to the new price
                update_response = await client.post(
                    f"https://api.stripe.com/v1/subscriptions/{subscription_id}",
                    data={
                        f"items[0][id]": item_id,
                        f"items[0][price]": new_price_id,
                        "proration_behavior": "create_prorations",
                    },
                    headers={
                        "Authorization": f"Bearer {self.settings.stripe_secret_key}",
                    },
                )
                update_response.raise_for_status()

        except httpx.HTTPError as exc:
            logger.error(
                "stripe_subscription_update_failed",
                subscription_id=subscription_id,
                error=str(exc),
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to update subscription with payment provider.",
            ) from exc
