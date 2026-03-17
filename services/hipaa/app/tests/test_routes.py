"""Tests for HIPAA compliance service routes."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from services.hipaa.app.main import app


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
    assert data["service"] == "hipaa"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_baa_requires_auth(client: AsyncClient) -> None:
    """BAA endpoints should require authentication."""
    response = await client.get("/api/v1/hipaa/baa")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_compliance_status_requires_auth(client: AsyncClient) -> None:
    """Compliance status should require authentication."""
    response = await client.get("/api/v1/hipaa/compliance-status")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_phi_access_log_requires_auth(client: AsyncClient) -> None:
    """PHI access log should require authentication."""
    response = await client.get("/api/v1/hipaa/phi-access-log")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_encryption_status_requires_auth(client: AsyncClient) -> None:
    """Encryption status should require authentication."""
    response = await client.get("/api/v1/hipaa/encryption-status")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_breach_report_requires_auth(client: AsyncClient) -> None:
    """Breach report should require authentication."""
    response = await client.post(
        "/api/v1/hipaa/breach-report",
        json={
            "description": "Test breach report",
            "severity": "low",
            "phi_types_affected": ["genomic"],
            "estimated_records_affected": 0,
            "discovery_date": "2026-03-17T00:00:00Z",
            "reporter_name": "Test User",
            "reporter_email": "test@example.com",
        },
    )
    assert response.status_code == 403
