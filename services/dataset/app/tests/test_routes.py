"""Tests for dataset service routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from services.dataset.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Helpers ────────────────────────────────────────────────────────────


def _mock_db_session() -> AsyncMock:
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    return session


def _fake_dataset_response() -> dict:
    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid.uuid4()),
        "project_id": str(uuid.uuid4()),
        "name": "Hemoglobin variants",
        "description": "VCF file with hemoglobin variants",
        "format": "vcf",
        "filename": "hb_variants.vcf",
        "size_bytes": 1024000,
        "s3_key": "datasets/proj1/ds1/hb_variants.vcf",
        "tags": ["hemoglobin", "variants"],
        "processing_status": "pending",
        "record_count": None,
        "metadata": None,
        "created_at": now,
        "updated_at": now,
    }


# ── Health / Readiness ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "dataset"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Upload URL ─────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_upload_missing_fields(client: AsyncClient) -> None:
    """Upload request without required fields should return 422."""
    response = await client.post("/api/v1/datasets/upload", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_upload_url_generation_success(client: AsyncClient) -> None:
    """POST /upload generates a presigned URL."""
    project_id = str(uuid.uuid4())
    dataset_id = uuid.uuid4()
    upload_resp = {
        "presigned_url": "https://s3.example.com/upload?signed=true",
        "dataset_id": dataset_id,
        "expires_in_seconds": 3600,
        "upload_fields": {},
    }

    from services.dataset.app.schemas import UploadResponse

    with patch(
        "services.dataset.app.routes._dataset_service.generate_upload_url",
        new=AsyncMock(return_value=UploadResponse(**upload_resp)),
    ):
        response = await client.post(
            "/api/v1/datasets/upload",
            json={
                "filename": "sequences.fasta",
                "content_type": "application/octet-stream",
                "size_bytes": 5000,
                "project_id": project_id,
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert "presigned_url" in data
    assert data["presigned_url"].startswith("https://")
    assert "dataset_id" in data
    assert data["expires_in_seconds"] == 3600


@pytest.mark.anyio
async def test_upload_zero_size_rejected(client: AsyncClient) -> None:
    """Upload with zero size_bytes is rejected."""
    response = await client.post(
        "/api/v1/datasets/upload",
        json={
            "filename": "empty.fasta",
            "size_bytes": 0,
            "project_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_upload_exceeds_max_size_rejected(client: AsyncClient) -> None:
    """Upload exceeding 10 GB limit is rejected."""
    response = await client.post(
        "/api/v1/datasets/upload",
        json={
            "filename": "huge.bam",
            "size_bytes": 11 * 1024 * 1024 * 1024,
            "project_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 422


# ── List Datasets ──────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_list_datasets_requires_project(client: AsyncClient) -> None:
    """Listing datasets requires a project_id query parameter."""
    response = await client.get("/api/v1/datasets")
    assert response.status_code == 422


@pytest.mark.anyio
async def test_list_datasets_success(client: AsyncClient) -> None:
    """GET /datasets?project_id=... returns paginated list."""
    project_id = str(uuid.uuid4())
    ds = _fake_dataset_response()

    from services.dataset.app.schemas import DatasetListResponse, DatasetResponse

    list_resp = DatasetListResponse(
        items=[DatasetResponse(**ds)],
        total=1,
        page=1,
        page_size=20,
        has_more=False,
    )

    with (
        patch(
            "services.dataset.app.routes._dataset_service.list_datasets",
            new=AsyncMock(return_value=list_resp),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            f"/api/v1/datasets?project_id={project_id}",
        )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "Hemoglobin variants"
    assert data["has_more"] is False


@pytest.mark.anyio
async def test_list_datasets_pagination(client: AsyncClient) -> None:
    """Pagination parameters are accepted."""
    project_id = str(uuid.uuid4())

    from services.dataset.app.schemas import DatasetListResponse

    list_resp = DatasetListResponse(
        items=[],
        total=50,
        page=3,
        page_size=10,
        has_more=True,
    )

    with (
        patch(
            "services.dataset.app.routes._dataset_service.list_datasets",
            new=AsyncMock(return_value=list_resp),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(
            f"/api/v1/datasets?project_id={project_id}&page=3&page_size=10",
        )

    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 3
    assert data["page_size"] == 10
    assert data["has_more"] is True


@pytest.mark.anyio
async def test_list_datasets_invalid_page_size(client: AsyncClient) -> None:
    """page_size > 100 is rejected by validation."""
    project_id = str(uuid.uuid4())
    response = await client.get(
        f"/api/v1/datasets?project_id={project_id}&page_size=200",
    )
    assert response.status_code == 422


# ── Delete Dataset ─────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_delete_dataset_success(client: AsyncClient) -> None:
    """DELETE /datasets/{id} removes the dataset."""
    dataset_id = uuid.uuid4()

    from services.dataset.app.schemas import DatasetDeleteResponse

    delete_resp = DatasetDeleteResponse(
        message="Dataset deleted",
        dataset_id=dataset_id,
    )

    with (
        patch(
            "services.dataset.app.routes._dataset_service.delete_dataset",
            new=AsyncMock(return_value=delete_resp),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.delete(f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Dataset deleted"
    assert data["dataset_id"] == str(dataset_id)


@pytest.mark.anyio
async def test_delete_dataset_not_found(client: AsyncClient) -> None:
    """DELETE /datasets/{id} returns 404 when dataset not found."""
    dataset_id = uuid.uuid4()

    with (
        patch(
            "services.dataset.app.routes._dataset_service.delete_dataset",
            new=AsyncMock(side_effect=Exception("Not found")),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.delete(f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 404
    assert "Dataset not found" in response.json()["detail"]


# ── Get Dataset ────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_dataset_success(client: AsyncClient) -> None:
    """GET /datasets/{id} returns dataset details."""
    ds = _fake_dataset_response()
    dataset_id = ds["id"]

    from services.dataset.app.schemas import DatasetResponse

    with (
        patch(
            "services.dataset.app.routes._dataset_service.get_dataset",
            new=AsyncMock(return_value=DatasetResponse(**ds)),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Hemoglobin variants"
    assert data["format"] == "vcf"


@pytest.mark.anyio
async def test_get_dataset_not_found(client: AsyncClient) -> None:
    """GET /datasets/{id} returns 404 for non-existent dataset."""
    dataset_id = uuid.uuid4()

    with (
        patch(
            "services.dataset.app.routes._dataset_service.get_dataset",
            new=AsyncMock(side_effect=Exception("Not found")),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 404


# ── Processing Status ──────────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_processing_status(client: AsyncClient) -> None:
    """GET /datasets/{id}/status returns processing status."""
    dataset_id = uuid.uuid4()

    from services.dataset.app.schemas import ProcessingStatus

    status_resp = ProcessingStatus(
        dataset_id=dataset_id,
        stage="embedding",
        progress_percent=65.5,
        records_processed=150,
        total_records=230,
        embeddings_generated=100,
    )

    with (
        patch(
            "services.dataset.app.routes._dataset_service.get_processing_status",
            new=AsyncMock(return_value=status_resp),
        ),
        patch("services.core.database.get_db") as mock_get_db,
    ):
        mock_get_db.return_value = _mock_db_session()
        response = await client.get(f"/api/v1/datasets/{dataset_id}/status")

    assert response.status_code == 200
    data = response.json()
    assert data["stage"] == "embedding"
    assert data["progress_percent"] == 65.5
    assert data["records_processed"] == 150
