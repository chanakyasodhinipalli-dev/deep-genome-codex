"""Tests for API marketplace service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.marketplace.app.main import app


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
    assert data["service"] == "marketplace"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_create_api_key_requires_auth(client: AsyncClient) -> None:
    """Create API key should require authentication."""
    response = await client.post(
        "/api/v1/marketplace/api-keys",
        json={"name": "Test Key"},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_webhooks_requires_auth(client: AsyncClient) -> None:
    """List webhooks should require authentication."""
    response = await client.get("/api/v1/marketplace/webhooks")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_api_usage_requires_auth(client: AsyncClient) -> None:
    """API usage should require authentication."""
    response = await client.get("/api/v1/marketplace/usage")
    assert response.status_code == 403
