"""Tests for auth service routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from services.auth.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Helpers ────────────────────────────────────────────────────────────


def _fake_user_profile() -> dict:
    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid.uuid4()),
        "email": "researcher@aimed.ai",
        "name": "Jane Researcher",
        "avatar_url": None,
        "role": "owner",
        "org_id": str(uuid.uuid4()),
        "is_active": True,
        "last_login_at": now,
        "created_at": now,
        "updated_at": now,
    }


def _fake_org() -> dict:
    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid.uuid4()),
        "name": "AIMeD Lab",
        "slug": "aimed-lab",
        "plan": "starter",
        "created_at": now,
        "updated_at": now,
    }


def _fake_login_response() -> dict:
    return {
        "user": _fake_user_profile(),
        "organization": _fake_org(),
        "access_token": "fake-access-token",
        "refresh_token": "fake-refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
    }


def _auth_headers() -> dict[str, str]:
    return {"Authorization": "Bearer fake-jwt-token"}


def _mock_db_session() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    return session


# ── Health / Readiness ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "auth"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Login ──────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_login_missing_token(client: AsyncClient) -> None:
    """Login without a valid body should return 422."""
    response = await client.post("/api/v1/auth/login", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_login_success(client: AsyncClient) -> None:
    """Login with valid Auth0 token returns user profile and tokens."""
    mock_login_resp = _fake_login_response()
    mock_service = AsyncMock(return_value=MagicMock(**mock_login_resp))

    with (
        patch("services.auth.app.routes._auth_service.login", new=AsyncMock()) as mock_login,
        patch("services.core.database.get_db") as mock_get_db,
    ):
        from services.auth.app.schemas import LoginResponse, OrganizationResponse, UserProfile

        profile = UserProfile(**mock_login_resp["user"])
        org = OrganizationResponse(**mock_login_resp["organization"])
        mock_login.return_value = LoginResponse(
            user=profile,
            organization=org,
            access_token="fake-access-token",
            refresh_token="fake-refresh-token",
            expires_in=3600,
        )
        mock_get_db.return_value = _mock_db_session()

        response = await client.post(
            "/api/v1/auth/login",
            json={"auth0_token": "valid-auth0-token"},
        )

    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "researcher@aimed.ai"
    assert data["organization"]["name"] == "AIMeD Lab"


@pytest.mark.anyio
async def test_login_invalid_token_returns_401(client: AsyncClient) -> None:
    """Login with an invalid Auth0 token returns 401."""
    with (
        patch(
            "services.auth.app.routes._auth_service.login",
            new=AsyncMock(side_effect=Exception("Token verification failed")),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            "/api/v1/auth/login",
            json={"auth0_token": "bad-token"},
        )

    assert response.status_code == 401
    assert "Authentication failed" in response.json()["detail"]


# ── Get Me ─────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_me_requires_auth(client: AsyncClient) -> None:
    """GET /me without an Authorization header returns 403."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_me_success(client: AsyncClient) -> None:
    """GET /me with valid JWT returns the current user profile."""
    profile_data = _fake_user_profile()

    from services.auth.app.schemas import UserProfile
    from services.core.auth import JWTPayload

    payload = JWTPayload(sub=profile_data["id"], email=profile_data["email"], org_id=profile_data["org_id"])

    with (
        patch("services.core.auth.get_current_user", return_value=payload),
        patch(
            "services.auth.app.routes._auth_service.get_current_user",
            new=AsyncMock(return_value=UserProfile(**profile_data)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get("/api/v1/auth/me", headers=_auth_headers())

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "researcher@aimed.ai"
    assert data["name"] == "Jane Researcher"


# ── Update Me ──────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_update_me_requires_auth(client: AsyncClient) -> None:
    """PUT /me without auth returns 403."""
    response = await client.put("/api/v1/auth/me", json={"name": "Updated"})
    assert response.status_code == 403


@pytest.mark.anyio
async def test_update_me_success(client: AsyncClient) -> None:
    """PUT /me with valid data updates the user profile."""
    profile_data = _fake_user_profile()
    profile_data["name"] = "Updated Name"

    from services.auth.app.schemas import UserProfile
    from services.core.auth import JWTPayload

    payload = JWTPayload(sub=profile_data["id"], email=profile_data["email"], org_id=profile_data["org_id"])

    with (
        patch("services.core.auth.get_current_user", return_value=payload),
        patch(
            "services.auth.app.routes._auth_service.update_profile",
            new=AsyncMock(return_value=UserProfile(**profile_data)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.put(
            "/api/v1/auth/me",
            json={"name": "Updated Name"},
            headers=_auth_headers(),
        )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated Name"


# ── Organizations ──────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_list_organizations_requires_auth(client: AsyncClient) -> None:
    """GET /organizations without auth returns 403."""
    response = await client.get("/api/v1/auth/organizations")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_organizations_success(client: AsyncClient) -> None:
    """GET /organizations returns a list of organizations."""
    org = _fake_org()

    from services.auth.app.schemas import OrganizationResponse
    from services.core.auth import JWTPayload

    payload = JWTPayload(sub=str(uuid.uuid4()), email="user@test.com", org_id=org["id"])

    with (
        patch("services.core.auth.get_current_user", return_value=payload),
        patch(
            "services.auth.app.routes._auth_service.list_organizations",
            new=AsyncMock(return_value=[OrganizationResponse(**org)]),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            "/api/v1/auth/organizations",
            headers=_auth_headers(),
        )

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["name"] == "AIMeD Lab"


@pytest.mark.anyio
async def test_create_organization_success(client: AsyncClient) -> None:
    """POST /organizations creates a new organization."""
    org = _fake_org()

    from services.auth.app.schemas import OrganizationResponse
    from services.core.auth import JWTPayload

    payload = JWTPayload(sub=str(uuid.uuid4()), email="user@test.com", org_id=org["id"])

    with (
        patch("services.core.auth.get_current_user", return_value=payload),
        patch(
            "services.auth.app.routes._auth_service.create_organization",
            new=AsyncMock(return_value=OrganizationResponse(**org)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            "/api/v1/auth/organizations",
            json={"name": "AIMeD Lab"},
            headers=_auth_headers(),
        )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "AIMeD Lab"
    assert data["slug"] == "aimed-lab"


@pytest.mark.anyio
async def test_create_organization_short_name_rejected(client: AsyncClient) -> None:
    """Organization name shorter than 2 characters is rejected."""
    from services.core.auth import JWTPayload

    payload = JWTPayload(sub=str(uuid.uuid4()), email="user@test.com", org_id=str(uuid.uuid4()))

    with (
        patch("services.core.auth.get_current_user", return_value=payload),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            "/api/v1/auth/organizations",
            json={"name": "A"},
            headers=_auth_headers(),
        )

    assert response.status_code == 422


# ── Members ────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_list_members_success(client: AsyncClient) -> None:
    """GET /organizations/{org_id}/members returns member list."""
    org_id = uuid.uuid4()
    now = datetime.now(UTC).isoformat()
    member = {
        "user_id": str(uuid.uuid4()),
        "email": "member@aimed.ai",
        "name": "Lab Member",
        "role": "member",
        "avatar_url": None,
        "joined_at": now,
    }

    from services.auth.app.schemas import MemberResponse

    with (
        patch(
            "services.auth.app.routes._auth_service.list_members",
            new=AsyncMock(return_value=[MemberResponse(**member)]),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(f"/api/v1/auth/organizations/{org_id}/members")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["email"] == "member@aimed.ai"
    assert data[0]["role"] == "member"


@pytest.mark.anyio
async def test_invite_member_success(client: AsyncClient) -> None:
    """POST /organizations/{org_id}/members invites a new member."""
    org_id = uuid.uuid4()
    invite_resp = {
        "message": "Invitation sent to newbie@aimed.ai",
        "email": "newbie@aimed.ai",
        "role": "member",
        "invite_id": str(uuid.uuid4()),
    }

    from services.auth.app.schemas import MemberInviteResponse

    with (
        patch(
            "services.auth.app.routes._auth_service.invite_member",
            new=AsyncMock(return_value=MemberInviteResponse(**invite_resp)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            f"/api/v1/auth/organizations/{org_id}/members",
            json={"email": "newbie@aimed.ai", "role": "member"},
        )

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newbie@aimed.ai"
    assert "invite_id" in data


@pytest.mark.anyio
async def test_invite_member_invalid_email(client: AsyncClient) -> None:
    """Inviting with invalid email returns 422."""
    org_id = uuid.uuid4()
    with patch("services.core.database.get_db") as mock_get_db:
        mock_get_db.return_value = _mock_db_session()
        response = await client.post(
            f"/api/v1/auth/organizations/{org_id}/members",
            json={"email": "not-an-email", "role": "member"},
        )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_change_member_role_success(client: AsyncClient) -> None:
    """PUT /organizations/{org_id}/members/{user_id}/role changes a member role."""
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    now = datetime.now(UTC).isoformat()
    member = {
        "user_id": str(user_id),
        "email": "member@aimed.ai",
        "name": "Lab Member",
        "role": "admin",
        "avatar_url": None,
        "joined_at": now,
    }

    from services.auth.app.schemas import MemberResponse

    with (
        patch(
            "services.auth.app.routes._auth_service.change_member_role",
            new=AsyncMock(return_value=MemberResponse(**member)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.put(
            f"/api/v1/auth/organizations/{org_id}/members/{user_id}/role",
            json={"role": "admin"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "admin"


@pytest.mark.anyio
async def test_remove_member_success(client: AsyncClient) -> None:
    """DELETE /organizations/{org_id}/members/{user_id} removes a member."""
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    remove_resp = {
        "message": "Member removed from organization",
        "user_id": str(user_id),
    }

    from services.auth.app.schemas import MemberRemoveResponse

    with (
        patch(
            "services.auth.app.routes._auth_service.remove_member",
            new=AsyncMock(return_value=MemberRemoveResponse(**remove_resp)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.delete(
            f"/api/v1/auth/organizations/{org_id}/members/{user_id}",
        )

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Member removed from organization"
    assert data["user_id"] == str(user_id)
