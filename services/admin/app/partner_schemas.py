"""Pydantic v2 schemas for the design partner program."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class PartnerStatus(str, Enum):
    """Design partner lifecycle statuses."""

    APPLIED = "applied"
    APPROVED = "approved"
    ACTIVE = "active"
    GRADUATED = "graduated"
    DECLINED = "declined"


class PartnerApplication(BaseModel):
    """Public-facing application form for the design partner program."""

    company_name: str = Field(..., min_length=1, max_length=255)
    contact_name: str = Field(..., min_length=1, max_length=255)
    contact_email: EmailStr
    industry: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="e.g. pharma, biotech, academic, clinical",
    )
    company_size: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="e.g. 1-10, 11-50, 51-200, 201-500, 500+",
    )
    region: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="e.g. india, us, eu, apac",
    )
    use_case_description: str = Field(
        ...,
        min_length=10,
        max_length=5000,
        description="Describe how you plan to use the platform",
    )


class PartnerResponse(BaseModel):
    """Full design partner record returned to admins."""

    id: uuid.UUID
    company_name: str
    contact_name: str
    contact_email: str
    industry: str
    company_size: str
    status: PartnerStatus
    region: str
    partnership_start_date: datetime | None = None
    notes: str | None = None
    use_case_summary: str | None = None
    created_at: datetime
    updated_at: datetime


class PartnerListResponse(BaseModel):
    """Paginated list of design partners."""

    items: list[PartnerResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class PartnerStatusUpdate(BaseModel):
    """Request to change a partner's status."""

    status: PartnerStatus


class PartnerNotesUpdate(BaseModel):
    """Request to update the notes on a partner record."""

    notes: str = Field(..., max_length=10000)


class PartnerStats(BaseModel):
    """Aggregate statistics for the design partner program."""

    total: int
    by_status: dict[str, int]
    by_region: dict[str, int]
    by_industry: dict[str, int]
