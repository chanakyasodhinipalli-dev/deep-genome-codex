"""Audit log API routes for querying and exporting audit trails."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.audit import audit_logger
from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.get(
    "/logs",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def get_audit_logs(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    category: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict:
    """Query audit logs with filtering and pagination."""
    start_dt = datetime.fromisoformat(start_date) if start_date else None
    end_dt = datetime.fromisoformat(end_date) if end_date else None

    return await audit_logger.query_logs(
        db=db,
        org_id=payload.org_id,
        category=category,
        risk_level=risk_level,
        user_id=user_id,
        resource_type=resource_type,
        action=action,
        start_date=start_dt,
        end_date=end_dt,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/summary",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def get_audit_summary(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get audit log summary statistics for the dashboard."""
    return await audit_logger.get_summary(db=db, org_id=payload.org_id)
