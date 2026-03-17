"""Tests for genomics service routes."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from services.genomics.app.main import app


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
    assert data["service"] == "genomics"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_analyze_missing_sequence(client: AsyncClient) -> None:
    """Analyze without sequence should return 422."""
    response = await client.post("/api/v1/genomics/evo2/analyze", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_analyze_sequence_too_long(client: AsyncClient) -> None:
    """Analyze with excessively long sequence should return 400."""
    response = await client.post(
        "/api/v1/genomics/evo2/analyze",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
            "sequence": "A" * 200_000,
            "analysis_type": "gene_function",
        },
    )
    assert response.status_code == 400
    assert "exceeds maximum" in response.json()["detail"]


@pytest.mark.anyio
async def test_generate_missing_fields(client: AsyncClient) -> None:
    """Generate without required fields should return 422."""
    response = await client.post("/api/v1/genomics/evo2/generate", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_generate_length_too_long(client: AsyncClient) -> None:
    """Generate with length exceeding max should return 400."""
    response = await client.post(
        "/api/v1/genomics/evo2/generate",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
            "generation_length": 200_000,
        },
    )
    assert response.status_code == 400


@pytest.mark.anyio
async def test_comparative_too_many_genomes(client: AsyncClient) -> None:
    """Comparative analysis with too many query genomes should return 400."""
    response = await client.post(
        "/api/v1/genomics/comparative",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
            "reference_genome": "GRCh38",
            "query_genomes": [f"genome_{i}" for i in range(25)],
        },
    )
    assert response.status_code == 400


@pytest.mark.anyio
async def test_multi_omics_needs_diversity(client: AsyncClient) -> None:
    """Multi-omics with only one omics type should return 400."""
    ds_id_1 = str(uuid.uuid4())
    ds_id_2 = str(uuid.uuid4())
    response = await client.post(
        "/api/v1/genomics/multi-omics",
        json={
            "org_id": str(uuid.uuid4()),
            "project_id": str(uuid.uuid4()),
            "datasets": [
                {"dataset_id": ds_id_1, "omics_type": "genomics", "label": "ds1"},
                {"dataset_id": ds_id_2, "omics_type": "genomics", "label": "ds2"},
            ],
        },
    )
    assert response.status_code == 400
    assert "different omics types" in response.json()["detail"]
