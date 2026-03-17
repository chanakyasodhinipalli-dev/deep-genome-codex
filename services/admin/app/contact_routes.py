"""API routes for contact / demo request management."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import require_role, get_current_user, JWTPayload
from services.core.database import get_db

from .contact_schemas import (
    ContactFormResponse,
    ContactFormSubmission,
    ContactRequestDetail,
    ContactRequestList,
    ContactStatusUpdate,
)

router = APIRouter(prefix="/api/v1/contact", tags=["contact"])


def _get_contact_model():
    """Lazily import the ContactRequest ORM model."""
    from services.core.models import ContactRequest
    return ContactRequest


def _row_to_detail(row) -> ContactRequestDetail:
    """Map a ContactRequest ORM row to its Pydantic response."""
    return ContactRequestDetail(
        id=row.id,
        first_name=row.first_name,
        last_name=row.last_name,
        email=row.email,
        company=row.company,
        job_title=row.job_title,
        company_size=row.company_size,
        message=row.message,
        request_type=row.request_type,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.post("/", response_model=ContactFormResponse, status_code=201)
async def submit_contact_request(
    body: ContactFormSubmission,
    db: AsyncSession = Depends(get_db),
) -> ContactFormResponse:
    """Public endpoint: submit a contact / demo request."""
    ContactRequestModel = _get_contact_model()

    contact = ContactRequestModel(
        id=uuid.uuid4(),
        first_name=body.first_name,
        last_name=body.last_name,
        email=body.email,
        company=body.company,
        job_title=body.job_title,
        company_size=body.company_size,
        message=body.message,
        request_type=body.request_type,
        status="new",
    )
    db.add(contact)
    await db.commit()
    await db.refresh(contact)

    return ContactFormResponse(id=contact.id)


@router.get(
    "/",
    response_model=ContactRequestList,
    dependencies=[require_role("admin", "owner")],
)
async def list_contact_requests(
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> ContactRequestList:
    """List contact requests with pagination (admin only)."""
    ContactRequestModel = _get_contact_model()

    base = select(ContactRequestModel)
    count_base = select(func.count(ContactRequestModel.id))

    if status:
        base = base.where(ContactRequestModel.status == status)
        count_base = count_base.where(ContactRequestModel.status == status)

    total_result = await db.execute(count_base)
    total = total_result.scalar() or 0

    stmt = (
        base.order_by(ContactRequestModel.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()

    return ContactRequestList(
        items=[_row_to_detail(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put(
    "/{request_id}/status",
    response_model=ContactRequestDetail,
    dependencies=[require_role("admin", "owner")],
)
async def update_contact_status(
    request_id: uuid.UUID,
    body: ContactStatusUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContactRequestDetail:
    """Update a contact request's status (admin only)."""
    ContactRequestModel = _get_contact_model()

    result = await db.execute(
        select(ContactRequestModel).where(ContactRequestModel.id == request_id)
    )
    contact = result.scalar_one_or_none()
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact request not found")

    contact.status = body.status
    contact.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(contact)
    return _row_to_detail(contact)
