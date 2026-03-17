"""Tests for protein design service routes."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from services.protein_design.app.main import app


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
    assert data["service"] == "protein-design"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_generate_missing_fields(client: AsyncClient) -> None:
    """Generate without required fields should return 422."""
    response = await client.post("/api/v1/protein-design/generate", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_generate_too_many_candidates(client: AsyncClient) -> None:
    """Generate with too many candidates should return 400."""
    response = await client.post(
        "/api/v1/protein-design/generate",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
            "num_candidates": 200,
        },
    )
    assert response.status_code == 400
    assert "Maximum" in response.json()["detail"]


@pytest.mark.anyio
async def test_optimize_missing_sequence(client: AsyncClient) -> None:
    """Optimize without sequence should return 422."""
    response = await client.post("/api/v1/protein-design/optimize", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_optimize_sequence_too_long(client: AsyncClient) -> None:
    """Optimize with sequence exceeding max length should return 400."""
    response = await client.post(
        "/api/v1/protein-design/optimize",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
            "sequence": "M" * 3000,
            "optimization_targets": [
                {"name": "stability", "target_value": 0.9}
            ],
        },
    )
    assert response.status_code == 400
    assert "exceeds maximum" in response.json()["detail"]


@pytest.mark.anyio
async def test_list_jobs_requires_project(client: AsyncClient) -> None:
    """List jobs without project_id should return 422."""
    response = await client.get("/api/v1/protein-design")
    assert response.status_code == 422
