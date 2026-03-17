"""Pydantic v2 schemas for the auth service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class UserRole(str, Enum):
    """Roles a user can hold within an organisation."""

    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class PlanType(str, Enum):
    """Subscription plan tiers."""

    ACADEMIC = "academic"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


# ── Login ────────────────────────────────────────────────────────────


class LoginRequest(BaseModel):
    """Auth0 token exchange request."""

    auth0_token: str = Field(..., description="Auth0 ID token or authorization code")


class UserProfile(BaseModel):
    """Public user profile."""

    id: uuid.UUID
    email: str
    name: str
    avatar_url: str | None = None
    role: UserRole
    org_id: uuid.UUID
    is_active: bool = True
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class OrganizationResponse(BaseModel):
    """Organization summary."""

    id: uuid.UUID
    name: str
    slug: str
    plan: PlanType
    created_at: datetime
    updated_at: datetime


class LoginResponse(BaseModel):
    """Successful login response."""

    user: UserProfile
    organization: OrganizationResponse
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(default=3600, description="Access token lifetime in seconds")


class LogoutResponse(BaseModel):
    """Logout confirmation."""

    message: str = "Successfully logged out"


# ── User profile ────────────────────────────────────────────────────


class UserProfileUpdate(BaseModel):
    """Fields a user can update on their own profile."""

    name: str | None = None
    avatar_url: str | None = None


# ── Organization ─────────────────────────────────────────────────────


class OrganizationCreate(BaseModel):
    """Create a new organization."""

    name: str = Field(..., min_length=2, max_length=255)
    slug: str | None = Field(
        default=None,
        min_length=2,
        max_length=255,
        pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$",
        description="URL-safe slug; auto-generated from name if omitted",
    )


# ── Members ──────────────────────────────────────────────────────────


class MemberResponse(BaseModel):
    """Organization member summary."""

    user_id: uuid.UUID
    email: str
    name: str
    role: UserRole
    avatar_url: str | None = None
    joined_at: datetime


class MemberInvite(BaseModel):
    """Invite a new member to the organization."""

    email: EmailStr
    role: UserRole = UserRole.MEMBER


class MemberRoleUpdate(BaseModel):
    """Change a member's role."""

    role: UserRole


class MemberInviteResponse(BaseModel):
    """Confirmation of member invitation."""

    message: str
    email: str
    role: UserRole
    invite_id: uuid.UUID


class MemberRemoveResponse(BaseModel):
    """Confirmation of member removal."""

    message: str
    user_id: uuid.UUID
