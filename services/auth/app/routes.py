"""Auth service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

from .config import AuthSettings, settings
from .schemas import (
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    MemberInvite,
    MemberInviteResponse,
    MemberRemoveResponse,
    MemberResponse,
    MemberRoleUpdate,
    OrganizationCreate,
    OrganizationResponse,
    UserProfile,
    UserProfileUpdate,
)
from .service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_auth_service = AuthService(settings)


# ── Login / Logout ──────────────────────────────────────────────────


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    """Accept Auth0 callback, create/update local user record, return session."""
    try:
        return await _auth_service.login(body.auth0_token, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {exc}",
        ) from exc


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LogoutResponse:
    """Invalidate current session."""
    user_id = uuid.UUID(payload.sub)
    await _auth_service.logout(user_id, db)
    return LogoutResponse()


# ── User profile ────────────────────────────────────────────────────


@router.get("/me", response_model=UserProfile)
async def get_me(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """Return current user profile."""
    user_id = uuid.UUID(payload.sub)
    return await _auth_service.get_current_user(user_id, db)


@router.put("/me", response_model=UserProfile)
async def update_me(
    body: UserProfileUpdate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """Update current user profile."""
    user_id = uuid.UUID(payload.sub)
    return await _auth_service.update_profile(user_id, body, db)


# ── Organizations ───────────────────────────────────────────────────


@router.get("/organizations", response_model=list[OrganizationResponse])
async def list_organizations(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrganizationResponse]:
    """List organizations the current user belongs to."""
    user_id = uuid.UUID(payload.sub)
    return await _auth_service.list_organizations(user_id, db)


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    body: OrganizationCreate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """Create a new organization."""
    user_id = uuid.UUID(payload.sub)
    return await _auth_service.create_organization(user_id, body, db)


# ── Members ─────────────────────────────────────────────────────────


@router.get(
    "/organizations/{org_id}/members",
    response_model=list[MemberResponse],
)
async def list_members(
    org_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[MemberResponse]:
    """List members of an organization."""
    return await _auth_service.list_members(org_id, db)


@router.post(
    "/organizations/{org_id}/members",
    response_model=MemberInviteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    org_id: uuid.UUID,
    body: MemberInvite,
    db: AsyncSession = Depends(get_db),
) -> MemberInviteResponse:
    """Invite a new member to the organization."""
    return await _auth_service.invite_member(org_id, body.email, body.role, db)


@router.put(
    "/organizations/{org_id}/members/{user_id}/role",
    response_model=MemberResponse,
)
async def change_member_role(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    body: MemberRoleUpdate,
    db: AsyncSession = Depends(get_db),
) -> MemberResponse:
    """Change a member's role."""
    return await _auth_service.change_member_role(org_id, user_id, body.role, db)


@router.delete(
    "/organizations/{org_id}/members/{user_id}",
    response_model=MemberRemoveResponse,
)
async def remove_member(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> MemberRemoveResponse:
    """Remove a member from the organization."""
    return await _auth_service.remove_member(org_id, user_id, db)
