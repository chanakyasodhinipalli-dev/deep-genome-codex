"""Auth service business logic."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from jose import jwt
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import Organization, User, UserRole

from .config import AuthSettings
from .schemas import (
    LoginResponse,
    MemberInviteResponse,
    MemberRemoveResponse,
    MemberResponse,
    OrganizationCreate,
    OrganizationResponse,
    UserProfile,
    UserProfileUpdate,
)


class AuthService:
    """Handles authentication, user, and organization management."""

    def __init__(self, settings: AuthSettings) -> None:
        self.settings = settings

    # ── helpers ──────────────────────────────────────────────────────

    def _create_access_token(self, user_id: str, org_id: str) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": user_id,
            "org": org_id,
            "iat": now,
            "exp": now + timedelta(minutes=self.settings.access_token_expire_minutes),
            "type": "access",
        }
        return jwt.encode(payload, self.settings.session_secret_key, algorithm="HS256")

    def _create_refresh_token(self, user_id: str) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": user_id,
            "iat": now,
            "exp": now + timedelta(days=self.settings.refresh_token_expire_days),
            "type": "refresh",
        }
        return jwt.encode(payload, self.settings.session_secret_key, algorithm="HS256")

    @staticmethod
    def _slugify(name: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        return slug or "org"

    def _user_to_profile(self, user: User) -> UserProfile:
        return UserProfile(
            id=user.id,
            email=user.email,
            name=user.name,
            avatar_url=user.avatar_url,
            role=user.role,
            org_id=user.org_id,
            is_active=user.is_active,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def _org_to_response(self, org: Organization) -> OrganizationResponse:
        return OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            plan=org.plan,
            created_at=org.created_at,
            updated_at=org.updated_at,
        )

    # ── Auth0 verification ──────────────────────────────────────────

    async def _verify_auth0_token(self, auth0_token: str) -> dict:
        """Verify Auth0 token and return user info from Auth0 /userinfo endpoint."""
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"https://{self.settings.auth0_domain}/userinfo",
                headers={"Authorization": f"Bearer {auth0_token}"},
            )
            resp.raise_for_status()
            return resp.json()

    # ── Login / Logout ──────────────────────────────────────────────

    async def login(self, auth0_token: str, db: AsyncSession) -> LoginResponse:
        """Authenticate with Auth0 token, create/update local user, return session."""
        userinfo = await self._verify_auth0_token(auth0_token)
        auth0_id: str = userinfo["sub"]
        email: str = userinfo.get("email", "")
        name: str = userinfo.get("name", email.split("@")[0])
        avatar_url: str | None = userinfo.get("picture")

        result = await db.execute(select(User).where(User.auth0_id == auth0_id))
        user = result.scalar_one_or_none()

        if user is None:
            # First login — create organization and user
            org = Organization(
                name=f"{name}'s Organization",
                slug=self._slugify(name),
                plan="starter",
            )
            db.add(org)
            await db.flush()

            user = User(
                email=email,
                name=name,
                avatar_url=avatar_url,
                org_id=org.id,
                role=UserRole.OWNER,
                auth0_id=auth0_id,
                is_active=True,
                last_login_at=datetime.now(UTC),
            )
            db.add(user)
            await db.flush()
        else:
            # Returning user — update last login
            user.last_login_at = datetime.now(UTC)
            user.name = name
            user.avatar_url = avatar_url
            await db.flush()

        result = await db.execute(select(Organization).where(Organization.id == user.org_id))
        org = result.scalar_one()

        access_token = self._create_access_token(str(user.id), str(user.org_id))
        refresh_token = self._create_refresh_token(str(user.id))

        return LoginResponse(
            user=self._user_to_profile(user),
            organization=self._org_to_response(org),
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=self.settings.access_token_expire_minutes * 60,
        )

    async def logout(self, user_id: uuid.UUID, db: AsyncSession) -> None:
        """Invalidate session for user. In production, this would blacklist the token."""
        await db.execute(
            update(User).where(User.id == user_id).values(updated_at=datetime.now(UTC))
        )

    # ── User profile ────────────────────────────────────────────────

    async def get_current_user(self, user_id: uuid.UUID, db: AsyncSession) -> UserProfile:
        """Return the current user's profile."""
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one()
        return self._user_to_profile(user)

    async def update_profile(
        self, user_id: uuid.UUID, data: UserProfileUpdate, db: AsyncSession
    ) -> UserProfile:
        """Update the current user's profile fields."""
        update_values: dict = {}
        if data.name is not None:
            update_values["name"] = data.name
        if data.avatar_url is not None:
            update_values["avatar_url"] = data.avatar_url

        if update_values:
            update_values["updated_at"] = datetime.now(UTC)
            await db.execute(update(User).where(User.id == user_id).values(**update_values))

        return await self.get_current_user(user_id, db)

    # ── Organizations ───────────────────────────────────────────────

    async def list_organizations(
        self, user_id: uuid.UUID, db: AsyncSession
    ) -> list[OrganizationResponse]:
        """List organizations the user belongs to."""
        result = await db.execute(
            select(Organization)
            .join(User, User.org_id == Organization.id)
            .where(User.id == user_id)
        )
        orgs = result.scalars().all()
        return [self._org_to_response(org) for org in orgs]

    async def create_organization(
        self, user_id: uuid.UUID, data: OrganizationCreate, db: AsyncSession
    ) -> OrganizationResponse:
        """Create a new organization and make the user the owner."""
        slug = data.slug or self._slugify(data.name)
        org = Organization(name=data.name, slug=slug, plan="starter")
        db.add(org)
        await db.flush()

        # Update the user to be the owner of the new org
        await db.execute(
            update(User).where(User.id == user_id).values(
                org_id=org.id,
                role=UserRole.OWNER,
                updated_at=datetime.now(UTC),
            )
        )
        return self._org_to_response(org)

    # ── Members ─────────────────────────────────────────────────────

    async def list_members(
        self, org_id: uuid.UUID, db: AsyncSession
    ) -> list[MemberResponse]:
        """List all members of an organization."""
        result = await db.execute(
            select(User).where(User.org_id == org_id, User.is_active.is_(True))
        )
        users = result.scalars().all()
        return [
            MemberResponse(
                user_id=u.id,
                email=u.email,
                name=u.name,
                role=u.role,
                avatar_url=u.avatar_url,
                joined_at=u.created_at,
            )
            for u in users
        ]

    async def invite_member(
        self, org_id: uuid.UUID, email: str, role: str, db: AsyncSession
    ) -> MemberInviteResponse:
        """Invite a new member to the organization.

        If the user already exists, add them to the org. Otherwise create a
        placeholder record that will be activated on first login.
        """
        result = await db.execute(select(User).where(User.email == email))
        existing = result.scalar_one_or_none()

        invite_id = uuid.uuid4()

        if existing is not None:
            existing.org_id = org_id
            existing.role = UserRole(role)
            existing.updated_at = datetime.now(UTC)
        else:
            placeholder = User(
                email=email,
                name=email.split("@")[0],
                org_id=org_id,
                role=UserRole(role),
                auth0_id=f"pending:{invite_id}",
                is_active=False,
            )
            db.add(placeholder)

        return MemberInviteResponse(
            message=f"Invitation sent to {email}",
            email=email,
            role=role,
            invite_id=invite_id,
        )

    async def change_member_role(
        self, org_id: uuid.UUID, user_id: uuid.UUID, role: str, db: AsyncSession
    ) -> MemberResponse:
        """Change a member's role within the organization."""
        await db.execute(
            update(User)
            .where(User.id == user_id, User.org_id == org_id)
            .values(role=UserRole(role), updated_at=datetime.now(UTC))
        )
        result = await db.execute(
            select(User).where(User.id == user_id, User.org_id == org_id)
        )
        user = result.scalar_one()
        return MemberResponse(
            user_id=user.id,
            email=user.email,
            name=user.name,
            role=user.role,
            avatar_url=user.avatar_url,
            joined_at=user.created_at,
        )

    async def remove_member(
        self, org_id: uuid.UUID, user_id: uuid.UUID, db: AsyncSession
    ) -> MemberRemoveResponse:
        """Remove a member from the organization."""
        await db.execute(
            delete(User).where(User.id == user_id, User.org_id == org_id)
        )
        return MemberRemoveResponse(
            message="Member removed from organization",
            user_id=user_id,
        )
