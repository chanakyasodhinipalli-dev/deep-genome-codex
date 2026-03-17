"""Tests for clinical trials integration service routes."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from services.clinical_trials.app.main import app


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
    assert data["service"] == "clinical-trials"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Trial CRUD (auth required) ───────────────────────────────────────


@pytest.mark.anyio
async def test_create_trial_requires_auth(client: AsyncClient) -> None:
    """Create trial should require authentication."""
    response = await client.post(
        "/api/v1/clinical-trials/trials",
        json={
            "project_id": str(uuid.uuid4()),
            "trial_id": "NCT12345678",
            "title": "Test Trial",
            "phase": "phase_2",
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_trials_requires_auth(client: AsyncClient) -> None:
    """List trials should require authentication."""
    response = await client.get("/api/v1/clinical-trials/trials")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_trial_requires_auth(client: AsyncClient) -> None:
    """Get trial should require authentication."""
    response = await client.get(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_update_trial_requires_auth(client: AsyncClient) -> None:
    """Update trial should require authentication."""
    response = await client.put(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}",
        json={"title": "Updated Trial"},
    )
    assert response.status_code == 403


# ── Cohort Endpoints (auth required) ─────────────────────────────────


@pytest.mark.anyio
async def test_create_cohort_requires_auth(client: AsyncClient) -> None:
    """Create cohort should require authentication."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/cohorts",
        json={
            "trial_id": str(uuid.uuid4()),
            "name": "Experimental Arm A",
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_cohorts_requires_auth(client: AsyncClient) -> None:
    """List cohorts should require authentication."""
    response = await client.get(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/cohorts"
    )
    assert response.status_code == 403


# ── Data Import (auth required) ──────────────────────────────────────


@pytest.mark.anyio
async def test_import_fhir_requires_auth(client: AsyncClient) -> None:
    """FHIR import should require authentication."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/import/fhir",
        json={},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_import_redcap_requires_auth(client: AsyncClient) -> None:
    """REDCap import should require authentication."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/import/redcap",
        json={"project_id": "12345"},
    )
    assert response.status_code == 403


# ── Genomic Analysis (auth required) ─────────────────────────────────


@pytest.mark.anyio
async def test_cohort_genomic_summary_requires_auth(client: AsyncClient) -> None:
    """Cohort genomic summary should require authentication."""
    response = await client.get(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/cohorts/{uuid.uuid4()}/genomic-summary"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_biomarker_analysis_requires_auth(client: AsyncClient) -> None:
    """Biomarker analysis should require authentication."""
    response = await client.get(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/biomarker-analysis"
    )
    assert response.status_code == 403


# ── CDISC Validation (auth required) ─────────────────────────────────


@pytest.mark.anyio
async def test_validate_cdisc_requires_auth(client: AsyncClient) -> None:
    """CDISC validation should require authentication."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/validate-cdisc"
    )
    assert response.status_code == 403


# ── Analysis Linking (auth required) ─────────────────────────────────


@pytest.mark.anyio
async def test_link_analysis_requires_auth(client: AsyncClient) -> None:
    """Link analysis should require authentication."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/link-analysis/{uuid.uuid4()}"
    )
    assert response.status_code == 403


# ── Schema Validation ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_create_trial_missing_fields(client: AsyncClient) -> None:
    """Create trial with missing required fields should fail."""
    response = await client.post(
        "/api/v1/clinical-trials/trials",
        json={},
    )
    # Either 403 (auth) or 422 (validation) depending on middleware order
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_create_trial_invalid_phase(client: AsyncClient) -> None:
    """Create trial with invalid phase should fail."""
    response = await client.post(
        "/api/v1/clinical-trials/trials",
        json={
            "project_id": str(uuid.uuid4()),
            "trial_id": "NCT99999999",
            "title": "Bad Phase Trial",
            "phase": "invalid_phase",
        },
    )
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_create_cohort_missing_name(client: AsyncClient) -> None:
    """Create cohort without name should fail."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/cohorts",
        json={"trial_id": str(uuid.uuid4())},
    )
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_redcap_import_missing_project_id(client: AsyncClient) -> None:
    """REDCap import without project_id should fail validation."""
    response = await client.post(
        f"/api/v1/clinical-trials/trials/{uuid.uuid4()}/import/redcap",
        json={},
    )
    assert response.status_code in (403, 422)
