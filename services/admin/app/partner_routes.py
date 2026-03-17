"""API routes for the design partner program."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import require_role, get_current_user, JWTPayload
from services.core.database import get_db

from .partner_schemas import (
    PartnerApplication,
    PartnerListResponse,
    PartnerNotesUpdate,
    PartnerResponse,
    PartnerStats,
    PartnerStatus,
    PartnerStatusUpdate,
)

router = APIRouter(prefix="/api/v1/admin/partners", tags=["partners"])


# ---------------------------------------------------------------------------
# Helper: ORM model import (deferred to avoid circular imports at module level)
# ---------------------------------------------------------------------------

def _get_partner_model():
    """Lazily import the DesignPartner ORM model."""
    from services.core.models import DesignPartner
    return DesignPartner


def _row_to_response(row) -> PartnerResponse:
    """Map a DesignPartner ORM row to its Pydantic response."""
    return PartnerResponse(
        id=row.id,
        company_name=row.company_name,
        contact_name=row.contact_name,
        contact_email=row.contact_email,
        industry=row.industry,
        company_size=row.company_size,
        status=row.status,
        region=row.region,
        partnership_start_date=row.partnership_start_date,
        notes=row.notes,
        use_case_summary=row.use_case_summary,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/apply", response_model=PartnerResponse, status_code=201)
async def apply_as_partner(
    body: PartnerApplication,
    db: AsyncSession = Depends(get_db),
) -> PartnerResponse:
    """Public endpoint: submit a design partner application."""
    DesignPartner = _get_partner_model()

    partner = DesignPartner(
        id=uuid.uuid4(),
        company_name=body.company_name,
        contact_name=body.contact_name,
        contact_email=body.contact_email,
        industry=body.industry,
        company_size=body.company_size,
        status=PartnerStatus.APPLIED.value,
        region=body.region.lower(),
        use_case_summary=body.use_case_description,
    )
    db.add(partner)
    await db.commit()
    await db.refresh(partner)
    return _row_to_response(partner)


@router.get(
    "/",
    response_model=PartnerListResponse,
    dependencies=[require_role("admin", "owner")],
)
async def list_partners(
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: str | None = Query(default=None),
    region: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> PartnerListResponse:
    """List all design partners with pagination and filters (admin only)."""
    DesignPartner = _get_partner_model()

    base = select(DesignPartner)
    count_base = select(func.count(DesignPartner.id))

    if status:
        base = base.where(DesignPartner.status == status)
        count_base = count_base.where(DesignPartner.status == status)
    if region:
        base = base.where(func.lower(DesignPartner.region) == region.lower())
        count_base = count_base.where(
            func.lower(DesignPartner.region) == region.lower()
        )

    total_result = await db.execute(count_base)
    total = total_result.scalar() or 0
    total_pages = max(1, math.ceil(total / page_size))

    stmt = (
        base.order_by(DesignPartner.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()

    return PartnerListResponse(
        items=[_row_to_response(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/stats",
    response_model=PartnerStats,
    dependencies=[require_role("admin", "owner")],
)
async def get_partner_stats(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PartnerStats:
    """Aggregate partner program statistics (admin only)."""
    DesignPartner = _get_partner_model()

    total_result = await db.execute(select(func.count(DesignPartner.id)))
    total = total_result.scalar() or 0

    status_result = await db.execute(
        select(DesignPartner.status, func.count(DesignPartner.id)).group_by(
            DesignPartner.status
        )
    )
    by_status = {row[0]: row[1] for row in status_result.all()}

    region_result = await db.execute(
        select(
            func.lower(DesignPartner.region), func.count(DesignPartner.id)
        ).group_by(func.lower(DesignPartner.region))
    )
    by_region = {row[0]: row[1] for row in region_result.all()}

    industry_result = await db.execute(
        select(
            func.lower(DesignPartner.industry), func.count(DesignPartner.id)
        ).group_by(func.lower(DesignPartner.industry))
    )
    by_industry = {row[0]: row[1] for row in industry_result.all()}

    return PartnerStats(
        total=total,
        by_status=by_status,
        by_region=by_region,
        by_industry=by_industry,
    )


@router.get(
    "/{partner_id}",
    response_model=PartnerResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_partner_detail(
    partner_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PartnerResponse:
    """Get a single partner's full details (admin only)."""
    DesignPartner = _get_partner_model()

    result = await db.execute(
        select(DesignPartner).where(DesignPartner.id == partner_id)
    )
    partner = result.scalar_one_or_none()
    if partner is None:
        raise HTTPException(status_code=404, detail="Partner not found")
    return _row_to_response(partner)


@router.put(
    "/{partner_id}/status",
    response_model=PartnerResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_partner_status(
    partner_id: uuid.UUID,
    body: PartnerStatusUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PartnerResponse:
    """Update a partner's status (admin only)."""
    DesignPartner = _get_partner_model()

    result = await db.execute(
        select(DesignPartner).where(DesignPartner.id == partner_id)
    )
    partner = result.scalar_one_or_none()
    if partner is None:
        raise HTTPException(status_code=404, detail="Partner not found")

    partner.status = body.status.value
    if (
        body.status in (PartnerStatus.APPROVED, PartnerStatus.ACTIVE)
        and partner.partnership_start_date is None
    ):
        partner.partnership_start_date = datetime.now(timezone.utc)
    partner.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(partner)
    return _row_to_response(partner)


@router.put(
    "/{partner_id}/notes",
    response_model=PartnerResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_partner_notes(
    partner_id: uuid.UUID,
    body: PartnerNotesUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PartnerResponse:
    """Update notes on a partner record (admin only)."""
    DesignPartner = _get_partner_model()

    result = await db.execute(
        select(DesignPartner).where(DesignPartner.id == partner_id)
    )
    partner = result.scalar_one_or_none()
    if partner is None:
        raise HTTPException(status_code=404, detail="Partner not found")

    partner.notes = body.notes
    partner.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(partner)
    return _row_to_response(partner)
