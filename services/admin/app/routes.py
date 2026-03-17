"""Admin console service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .schemas import (
    BillingOverviewResponse,
    CreditPurchaseRequest,
    CreditPurchaseResponse,
    DataRetentionPolicyResponse,
    DataRetentionPolicyUpdate,
    OrgSettingsResponse,
    OrgSettingsUpdate,
    SubscriptionUpdateRequest,
    SubscriptionUpdateResponse,
    UsageBreakdownResponse,
    UsagePeriod,
    UsageSummaryResponse,
    UsageTrendResponse,
    UserDetailResponse,
    UserListResponse,
    UserRoleUpdate,
    UserStatusUpdate,
)
from .analytics_routes import router as analytics_router
from .service import AdminService

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_admin_service = AdminService(settings)


# ── User Management ──────────────────────────────────────────────────


@router.get(
    "/users",
    response_model=UserListResponse,
    dependencies=[require_role("admin", "owner")],
)
async def list_users(
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=255),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> UserListResponse:
    """List all users in the organization (paginated, searchable)."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.list_users(
        org_id=org_id,
        db=db,
        page=page,
        page_size=page_size,
        search=search,
        role=role,
        is_active=is_active,
    )


@router.get(
    "/users/{user_id}",
    response_model=UserDetailResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_user_detail(
    user_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserDetailResponse:
    """Get detailed user profile with activity history."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_user_detail(org_id, user_id, db)


@router.put(
    "/users/{user_id}/role",
    response_model=UserDetailResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_user_role(
    user_id: uuid.UUID,
    body: UserRoleUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserDetailResponse:
    """Update a user's role within the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.update_user_role(org_id, user_id, body, db)


@router.put(
    "/users/{user_id}/status",
    response_model=UserDetailResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_user_status(
    user_id: uuid.UUID,
    body: UserStatusUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserDetailResponse:
    """Activate or deactivate a user account."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.update_user_status(org_id, user_id, body, db)


# ── Usage ─────────────────────────────────────────────────────────────


@router.get(
    "/usage",
    response_model=UsageSummaryResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_usage_summary(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UsageSummaryResponse:
    """Get aggregated usage summary for the current billing period."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_usage_summary(org_id, db)


@router.get(
    "/usage/breakdown",
    response_model=UsageBreakdownResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_usage_breakdown(
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    resource_type: str | None = Query(default=None),
    filter_user_id: uuid.UUID | None = Query(default=None, alias="user_id"),
    db: AsyncSession = Depends(get_db),
) -> UsageBreakdownResponse:
    """Get detailed usage breakdown with filtering."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_usage_breakdown(
        org_id=org_id,
        db=db,
        page=page,
        page_size=page_size,
        resource_type=resource_type,
        user_id=filter_user_id,
    )


@router.get(
    "/usage/trends",
    response_model=UsageTrendResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_usage_trends(
    user: JWTPayload = Depends(get_current_user),
    period: UsagePeriod = Query(default=UsagePeriod.DAILY),
    days: int = Query(default=30, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
) -> UsageTrendResponse:
    """Get usage trends over time periods."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_usage_trends(
        org_id=org_id,
        db=db,
        period=period,
        days=days,
    )


# ── Billing ───────────────────────────────────────────────────────────


@router.get(
    "/billing",
    response_model=BillingOverviewResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_billing_overview(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BillingOverviewResponse:
    """Get billing overview including subscription, credits, and invoices."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_billing_overview(org_id, db)


@router.post(
    "/billing/credits",
    response_model=CreditPurchaseResponse,
    dependencies=[require_role("admin", "owner")],
)
async def purchase_credits(
    body: CreditPurchaseRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreditPurchaseResponse:
    """Purchase AI credits for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.purchase_credits(org_id, body, db)


@router.put(
    "/billing/subscription",
    response_model=SubscriptionUpdateResponse,
    dependencies=[require_role("owner")],
)
async def update_subscription(
    body: SubscriptionUpdateRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionUpdateResponse:
    """Update the subscription plan (owner only)."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.update_subscription(org_id, body, db)


# ── Data Retention ────────────────────────────────────────────────────


@router.get(
    "/data-retention",
    response_model=DataRetentionPolicyResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_data_retention_policy(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DataRetentionPolicyResponse:
    """Get the data retention policy for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_data_retention_policy(org_id, db)


@router.put(
    "/data-retention",
    response_model=DataRetentionPolicyResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_data_retention_policy(
    body: DataRetentionPolicyUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DataRetentionPolicyResponse:
    """Update the data retention policy."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.update_data_retention_policy(org_id, body, db)


# ── Organization Settings ────────────────────────────────────────────


@router.get(
    "/settings",
    response_model=OrgSettingsResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_org_settings(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrgSettingsResponse:
    """Get organization admin settings."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.get_org_settings(org_id, db)


@router.put(
    "/settings",
    response_model=OrgSettingsResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_org_settings(
    body: OrgSettingsUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrgSettingsResponse:
    """Update organization settings."""
    org_id = uuid.UUID(user.org_id)
    return await _admin_service.update_org_settings(org_id, body, db)
