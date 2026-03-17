"""Tests for pipeline service routes."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from services.pipeline.app.main import app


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
    assert data["service"] == "pipeline"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_submit_run_missing_pipeline(client: AsyncClient) -> None:
    """Submit run without pipeline_id or pipeline_url should return 400."""
    response = await client.post(
        "/api/v1/pipelines/run",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 400
    assert "pipeline_id or pipeline_url" in response.json()["detail"]


@pytest.mark.anyio
async def test_list_runs_requires_project(client: AsyncClient) -> None:
    """List runs without project_id should return 422."""
    response = await client.get("/api/v1/pipelines/runs")
    assert response.status_code == 422


@pytest.mark.anyio
async def test_register_pipeline_missing_fields(client: AsyncClient) -> None:
    """Register pipeline without required fields should return 422."""
    response = await client.post("/api/v1/pipelines", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_get_nonexistent_run(client: AsyncClient) -> None:
    """Get a non-existent run should return 404."""
    fake_id = str(uuid.uuid4())
    response = await client.get(f"/api/v1/pipelines/runs/{fake_id}")
    assert response.status_code == 404
