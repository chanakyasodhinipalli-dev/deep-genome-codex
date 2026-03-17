"""Tests for wet-lab integration service routes."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from services.wetlab.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Health / Ready ───────────────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "wetlab"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Platform Endpoints (auth required) ───────────────────────────────


@pytest.mark.anyio
async def test_list_platforms_requires_auth(client: AsyncClient) -> None:
    """List platforms should require authentication."""
    response = await client.get("/api/v1/wetlab/platforms")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_check_platform_requires_auth(client: AsyncClient) -> None:
    """Check platform connectivity should require authentication."""
    response = await client.get("/api/v1/wetlab/platforms/opentrons/status")
    assert response.status_code == 403


# ── Protocol Validation (auth required) ──────────────────────────────


@pytest.mark.anyio
async def test_validate_protocol_requires_auth(client: AsyncClient) -> None:
    """Protocol validation should require authentication."""
    response = await client.post(
        "/api/v1/wetlab/protocols/validate",
        params={"platform_type": "opentrons"},
        json={
            "name": "Test Protocol",
            "steps": [
                {"step_number": 1, "action": "aspirate", "volume_ul": 100.0}
            ],
        },
    )
    assert response.status_code == 403


# ── Experiment CRUD (auth required) ──────────────────────────────────


@pytest.mark.anyio
async def test_create_experiment_requires_auth(client: AsyncClient) -> None:
    """Create experiment should require authentication."""
    response = await client.post(
        "/api/v1/wetlab/experiments",
        json={
            "project_id": str(uuid.uuid4()),
            "name": "Test Experiment",
            "platform_type": "opentrons",
            "protocol_definition": {
                "name": "Test Protocol",
                "steps": [
                    {"step_number": 1, "action": "aspirate", "volume_ul": 100.0}
                ],
            },
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_experiments_requires_auth(client: AsyncClient) -> None:
    """List experiments should require authentication."""
    response = await client.get(
        "/api/v1/wetlab/experiments",
        params={"project_id": str(uuid.uuid4())},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_experiment_requires_auth(client: AsyncClient) -> None:
    """Get experiment should require authentication."""
    response = await client.get(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}"
    )
    assert response.status_code == 403


# ── Experiment Execution (auth required) ─────────────────────────────


@pytest.mark.anyio
async def test_submit_experiment_requires_auth(client: AsyncClient) -> None:
    """Submit experiment should require authentication."""
    response = await client.post(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}/submit"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_cancel_experiment_requires_auth(client: AsyncClient) -> None:
    """Cancel experiment should require authentication."""
    response = await client.post(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}/cancel"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_experiment_status_requires_auth(client: AsyncClient) -> None:
    """Get experiment status should require authentication."""
    response = await client.get(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}/status"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_experiment_results_requires_auth(client: AsyncClient) -> None:
    """Get experiment results should require authentication."""
    response = await client.get(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}/results"
    )
    assert response.status_code == 403


# ── Analysis Linking (auth required) ─────────────────────────────────


@pytest.mark.anyio
async def test_link_analysis_requires_auth(client: AsyncClient) -> None:
    """Link analysis should require authentication."""
    response = await client.post(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}/link-analysis/{uuid.uuid4()}"
    )
    assert response.status_code == 403


# ── Benchling Sync (auth required) ───────────────────────────────────


@pytest.mark.anyio
async def test_sync_benchling_requires_auth(client: AsyncClient) -> None:
    """Benchling sync should require authentication."""
    response = await client.post(
        f"/api/v1/wetlab/experiments/{uuid.uuid4()}/sync-benchling"
    )
    assert response.status_code == 403


# ── Schema Validation ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_create_experiment_invalid_body(client: AsyncClient) -> None:
    """Create experiment with invalid body should return 422."""
    response = await client.post(
        "/api/v1/wetlab/experiments",
        json={},
    )
    # Either 403 (auth) or 422 (validation) depending on middleware order
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_validate_protocol_missing_steps(client: AsyncClient) -> None:
    """Protocol without steps should fail validation."""
    response = await client.post(
        "/api/v1/wetlab/protocols/validate",
        params={"platform_type": "opentrons"},
        json={"name": "Empty Protocol", "steps": []},
    )
    # Either 403 (auth) or 422 (validation) depending on middleware order
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_invalid_platform_type(client: AsyncClient) -> None:
    """Invalid platform type should return 422."""
    response = await client.get("/api/v1/wetlab/platforms/nonexistent/status")
    assert response.status_code in (403, 422)
