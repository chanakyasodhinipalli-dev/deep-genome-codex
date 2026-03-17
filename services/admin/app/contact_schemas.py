"""Pydantic v2 schemas for contact / demo request management."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class ContactFormSubmission(BaseModel):
    """Public contact / demo request form submission."""

    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    company: str = Field(..., min_length=1, max_length=255)
    job_title: str = Field(..., min_length=1, max_length=255)
    company_size: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="e.g. 1-10, 11-50, 51-200, 201-500, 500+",
    )
    message: str = Field(..., min_length=1, max_length=5000)
    request_type: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="e.g. demo, partnership, general, enterprise",
    )


class ContactFormResponse(BaseModel):
    """Acknowledgement returned after submitting a contact request."""

    id: uuid.UUID
    message: str = "Thank you! We'll be in touch within 24 hours."
    estimated_response_time: str = "24 hours"


class ContactRequestDetail(BaseModel):
    """Full contact request record for admin views."""

    id: uuid.UUID
    first_name: str
    last_name: str
    email: str
    company: str
    job_title: str
    company_size: str
    message: str
    request_type: str
    status: str
    created_at: datetime
    updated_at: datetime


class ContactRequestList(BaseModel):
    """Paginated list of contact requests for admin views."""

    items: list[ContactRequestDetail]
    total: int
    page: int
    page_size: int


class ContactStatusUpdate(BaseModel):
    """Request to update a contact request's status."""

    status: str = Field(
        ...,
        description="e.g. new, contacted, qualified, closed",
        pattern="^(new|contacted|qualified|closed)$",
    )
