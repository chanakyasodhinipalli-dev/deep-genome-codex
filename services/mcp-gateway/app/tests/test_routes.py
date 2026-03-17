"""Tests for MCP gateway service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.mcp_gateway.app.main import app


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
    assert data["service"] == "mcp-gateway"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_list_servers(client: AsyncClient) -> None:
    """List servers should return the configured MCP servers."""
    response = await client.get("/api/v1/mcp/servers")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) > 0
    assert all("name" in server for server in data)


@pytest.mark.anyio
async def test_list_tools(client: AsyncClient) -> None:
    """List tools should return available tools (may be empty if servers not started)."""
    response = await client.get("/api/v1/mcp/tools")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


@pytest.mark.anyio
async def test_call_unknown_tool(client: AsyncClient) -> None:
    """Calling an unknown tool should return 404."""
    response = await client.post(
        "/api/v1/mcp/tools/nonexistent_tool/call",
        json={"arguments": {}},
    )
    assert response.status_code == 404
