"""Tests for structure service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.structure.app.main import app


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
    assert data["service"] == "structure"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_predict_missing_sequences(client: AsyncClient) -> None:
    """Predict without sequences should return 422."""
    response = await client.post("/api/v1/structures/predict", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_quality_assessment(client: AsyncClient) -> None:
    """Quality assessment with minimal PDB should succeed."""
    pdb_content = (
        "ATOM      1  N   ALA A   1       1.000   2.000   3.000  1.00 85.00           N\n"
        "ATOM      2  CA  ALA A   1       2.000   3.000   4.000  1.00 90.00           C\n"
        "END\n"
    )
    response = await client.post(
        "/api/v1/structures/quality",
        json={"pdb_content": pdb_content},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["num_residues"] >= 1
    assert data["quality"]["plddt_mean"] > 0
