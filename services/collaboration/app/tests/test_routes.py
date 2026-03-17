"""Tests for collaboration service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.collaboration.app.main import app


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
    assert data["service"] == "collaboration"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_list_comments_requires_auth(client: AsyncClient) -> None:
    """List comments should require authentication."""
    response = await client.get(
        "/api/v1/collaboration/comments",
        params={"target_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_create_workspace_requires_auth(client: AsyncClient) -> None:
    """Create workspace should require authentication."""
    response = await client.post(
        "/api/v1/collaboration/workspaces",
        json={
            "project_id": "00000000-0000-0000-0000-000000000000",
            "name": "Test Workspace",
            "member_ids": ["00000000-0000-0000-0000-000000000001"],
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_configs_requires_auth(client: AsyncClient) -> None:
    """List config versions should require authentication."""
    response = await client.get(
        "/api/v1/collaboration/configs",
        params={"project_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert response.status_code == 403
