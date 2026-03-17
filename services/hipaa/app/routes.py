"""HIPAA compliance service API routes."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .schemas import (
    BAACreate,
    BAAResponse,
    BAAUpdate,
    BreachReportRequest,
    BreachReportResponse,
    EncryptionKeyInfo,
    HIPAAComplianceStatus,
    PHIAccessLogEntry,
    PHIAccessLogResponse,
    PHIAccessRequest,
    PHIDataInventoryResponse,
)
from .service import HIPAAService

router = APIRouter(prefix="/api/v1/hipaa", tags=["hipaa"])

_hipaa_service = HIPAAService(settings)


# ── BAA Management ────────────────────────────────────────────────────


@router.post(
    "/baa",
    response_model=BAAResponse,
    dependencies=[require_role("admin", "owner")],
)
async def create_baa(
    body: BAACreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BAAResponse:
    """Create a Business Associate Agreement for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.create_baa(org_id, body, db)


@router.get(
    "/baa",
    response_model=BAAResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_baa(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BAAResponse:
    """Get the BAA for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.get_baa(org_id, db)


@router.put(
    "/baa",
    response_model=BAAResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_baa(
    body: BAAUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BAAResponse:
    """Update the BAA for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.update_baa(org_id, body, db)


# ── Compliance Status ─────────────────────────────────────────────────


@router.get(
    "/compliance-status",
    response_model=HIPAAComplianceStatus,
    dependencies=[require_role("admin", "owner")],
)
async def get_compliance_status(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HIPAAComplianceStatus:
    """Get the HIPAA compliance status for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.get_compliance_status(org_id, db)


# ── PHI Access Log ────────────────────────────────────────────────────


@router.get(
    "/phi-access-log",
    response_model=PHIAccessLogResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_phi_access_log(
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    filter_user_id: uuid.UUID | None = Query(default=None, alias="user_id"),
    phi_type: str | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> PHIAccessLogResponse:
    """View the PHI access log (paginated, filterable)."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.get_phi_access_log(
        org_id=org_id,
        db=db,
        page=page,
        page_size=page_size,
        user_id=filter_user_id,
        phi_type=phi_type,
        start_date=start_date,
        end_date=end_date,
    )


@router.post(
    "/phi-access",
    response_model=PHIAccessLogEntry,
)
async def record_phi_access(
    body: PHIAccessRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PHIAccessLogEntry:
    """Record a PHI access event (for internal service use)."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.record_phi_access(org_id, body, db)


# ── PHI Data Inventory ───────────────────────────────────────────────


@router.get(
    "/data-inventory",
    response_model=PHIDataInventoryResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_data_inventory(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PHIDataInventoryResponse:
    """Get the PHI data inventory for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.get_data_inventory(org_id, db)


# ── Breach Reporting ──────────────────────────────────────────────────


@router.post(
    "/breach-report",
    response_model=BreachReportResponse,
    dependencies=[require_role("admin", "owner")],
)
async def report_breach(
    body: BreachReportRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BreachReportResponse:
    """Report a potential PHI breach."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.report_breach(org_id, body, db)


# ── Encryption ────────────────────────────────────────────────────────


@router.get(
    "/encryption-status",
    response_model=EncryptionKeyInfo,
    dependencies=[require_role("admin", "owner")],
)
async def get_encryption_status(
    user: JWTPayload = Depends(get_current_user),
) -> EncryptionKeyInfo:
    """Get encryption key status for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.get_encryption_status(org_id)


@router.post(
    "/encryption/rotate-key",
    response_model=EncryptionKeyInfo,
    dependencies=[require_role("owner")],
)
async def rotate_encryption_key(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EncryptionKeyInfo:
    """Rotate the Customer Managed Key (owner only)."""
    org_id = uuid.UUID(user.org_id)
    return await _hipaa_service.rotate_encryption_key(org_id, db)
