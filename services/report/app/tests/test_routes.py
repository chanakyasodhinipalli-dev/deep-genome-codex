"""Tests for report service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.report.app.main import app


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
    assert data["service"] == "report"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_create_report_missing_fields(client: AsyncClient) -> None:
    """Create report without required fields should return 422."""
    response = await client.post("/api/v1/reports", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_list_reports_requires_project(client: AsyncClient) -> None:
    """Listing reports requires a project_id query parameter."""
    response = await client.get("/api/v1/reports")
    assert response.status_code == 422
