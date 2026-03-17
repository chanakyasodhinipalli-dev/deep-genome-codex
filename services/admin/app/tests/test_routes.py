"""Tests for admin console service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.admin.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "admin"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_list_users_requires_auth(client: AsyncClient) -> None:
    """List users endpoint should require authentication."""
    response = await client.get("/api/v1/admin/users")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_billing_requires_auth(client: AsyncClient) -> None:
    """Billing endpoint should require authentication."""
    response = await client.get("/api/v1/admin/billing")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_usage_requires_auth(client: AsyncClient) -> None:
    """Usage endpoint should require authentication."""
    response = await client.get("/api/v1/admin/usage")
    assert response.status_code == 403
