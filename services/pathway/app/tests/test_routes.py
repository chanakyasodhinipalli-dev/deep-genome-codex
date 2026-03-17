"""Tests for pathway service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.pathway.app.main import app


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
    assert data["service"] == "pathway"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_enrichment_missing_genes(client: AsyncClient) -> None:
    """Enrichment without gene list should return 422."""
    response = await client.post("/api/v1/pathways/enrichment", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_interactions_missing_genes(client: AsyncClient) -> None:
    """Interactions without gene list should return 422."""
    response = await client.post("/api/v1/pathways/interactions", json={})
    assert response.status_code == 422
