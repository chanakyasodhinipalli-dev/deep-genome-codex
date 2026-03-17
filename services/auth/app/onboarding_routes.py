"""Onboarding API routes for new user setup."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

router = APIRouter(prefix="/api/v1/onboarding", tags=["onboarding"])


# ── Schemas ────────────────────────────────────────────────────────────


class OnboardingCompleteRequest(BaseModel):
    """Payload submitted when user finishes the onboarding wizard."""

    role: str = Field(
        ...,
        description="User role: Principal Investigator, Postdoc, Graduate Student, etc.",
    )
    organization_name: str = Field(..., min_length=1, max_length=255)
    organization_type: str = Field(
        ...,
        description="Organization type: University/Academic, Biotech Startup, etc.",
    )
    research_areas: list[str] = Field(
        default_factory=list,
        description="Selected research focus areas.",
    )
    project_name: str = Field(..., min_length=1, max_length=255)
    project_description: str = Field(default="", max_length=2000)
    primary_organism: str = Field(default="", max_length=100)


class OnboardingCompleteResponse(BaseModel):
    """Response after completing onboarding."""

    message: str = "Onboarding completed successfully"
    organization_id: uuid.UUID
    project_id: uuid.UUID


class OnboardingStatusResponse(BaseModel):
    """Whether the user has completed onboarding."""

    completed: bool
    completed_at: Optional[datetime] = None


# ── Helpers ────────────────────────────────────────────────────────────


def _slugify(name: str) -> str:
    """Convert an organization name to a URL-safe slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    slug = slug.strip("-")
    if len(slug) < 2:
        slug = f"org-{uuid.uuid4().hex[:8]}"
    return slug


# ── Routes ─────────────────────────────────────────────────────────────


@router.get("/status", response_model=OnboardingStatusResponse)
async def get_onboarding_status(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OnboardingStatusResponse:
    """Check whether the current user has completed onboarding."""
    user_id = uuid.UUID(payload.sub)

    result = await db.execute(
        text(
            "SELECT onboarding_completed_at FROM users WHERE id = :user_id"
        ),
        {"user_id": user_id},
    )
    row = result.fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    completed_at = row[0]
    return OnboardingStatusResponse(
        completed=completed_at is not None,
        completed_at=completed_at,
    )


@router.post(
    "/complete",
    response_model=OnboardingCompleteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def complete_onboarding(
    body: OnboardingCompleteRequest,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OnboardingCompleteResponse:
    """Complete the onboarding wizard.

    Creates or updates the organization, creates the first project,
    stores user preferences, and marks onboarding as complete.
    """
    user_id = uuid.UUID(payload.sub)
    now = datetime.now(timezone.utc)

    # 1. Create or retrieve organization
    org_slug = _slugify(body.organization_name)
    org_id = uuid.uuid4()

    # Check if user already belongs to an org
    existing_org = await db.execute(
        text("SELECT org_id FROM users WHERE id = :user_id"),
        {"user_id": user_id},
    )
    existing_org_row = existing_org.fetchone()

    if existing_org_row and existing_org_row[0]:
        org_id = existing_org_row[0]
        # Update org details
        await db.execute(
            text(
                """
                UPDATE organizations
                SET name = :name,
                    slug = :slug,
                    organization_type = :org_type,
                    updated_at = :now
                WHERE id = :org_id
                """
            ),
            {
                "name": body.organization_name,
                "slug": org_slug,
                "org_type": body.organization_type,
                "now": now,
                "org_id": org_id,
            },
        )
    else:
        # Create new organization
        await db.execute(
            text(
                """
                INSERT INTO organizations (id, name, slug, organization_type, created_at, updated_at)
                VALUES (:id, :name, :slug, :org_type, :now, :now)
                """
            ),
            {
                "id": org_id,
                "name": body.organization_name,
                "slug": org_slug,
                "org_type": body.organization_type,
                "now": now,
            },
        )

        # Link user to organization
        await db.execute(
            text("UPDATE users SET org_id = :org_id WHERE id = :user_id"),
            {"org_id": org_id, "user_id": user_id},
        )

    # 2. Update user profile with role and research areas
    await db.execute(
        text(
            """
            UPDATE users
            SET role = :role,
                research_areas = :research_areas,
                primary_organism = :primary_organism,
                onboarding_completed_at = :now,
                updated_at = :now
            WHERE id = :user_id
            """
        ),
        {
            "role": body.role,
            "research_areas": body.research_areas,
            "primary_organism": body.primary_organism,
            "now": now,
            "user_id": user_id,
        },
    )

    # 3. Create first project
    project_id = uuid.uuid4()
    await db.execute(
        text(
            """
            INSERT INTO projects (id, name, description, org_id, owner_id, status, created_at, updated_at)
            VALUES (:id, :name, :description, :org_id, :owner_id, 'active', :now, :now)
            """
        ),
        {
            "id": project_id,
            "name": body.project_name,
            "description": body.project_description,
            "org_id": org_id,
            "owner_id": user_id,
            "now": now,
        },
    )

    await db.commit()

    return OnboardingCompleteResponse(
        organization_id=org_id,
        project_id=project_id,
    )
