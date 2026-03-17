"""Dataset service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

from .config import settings
from .schemas import (
    DatasetCreate,
    DatasetDeleteResponse,
    DatasetResponse,
    DatasetListResponse,
    ProcessingStatus,
    UploadRequest,
    UploadResponse,
)
from .service import DatasetService

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])

_dataset_service = DatasetService(settings)


@router.post("/upload", response_model=UploadResponse)
async def get_upload_url(body: UploadRequest) -> UploadResponse:
    """Get a presigned URL for dataset upload."""
    return await _dataset_service.generate_upload_url(body)


@router.post(
    "",
    response_model=DatasetResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_dataset(
    body: DatasetCreate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DatasetResponse:
    """Create a dataset record after upload is complete."""
    org_id = uuid.UUID(payload.org_id)
    return await _dataset_service.create_dataset(body, org_id, db)


@router.get("", response_model=DatasetListResponse)
async def list_datasets(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> DatasetListResponse:
    """List datasets for a project."""
    return await _dataset_service.list_datasets(project_id, page, page_size, db)


@router.get("/{dataset_id}", response_model=DatasetResponse)
async def get_dataset(
    dataset_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DatasetResponse:
    """Get dataset details."""
    try:
        return await _dataset_service.get_dataset(dataset_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset not found: {dataset_id}",
        ) from exc


@router.delete("/{dataset_id}", response_model=DatasetDeleteResponse)
async def delete_dataset(
    dataset_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DatasetDeleteResponse:
    """Delete a dataset."""
    try:
        return await _dataset_service.delete_dataset(dataset_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset not found: {dataset_id}",
        ) from exc


@router.get("/{dataset_id}/status", response_model=ProcessingStatus)
async def get_processing_status(
    dataset_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ProcessingStatus:
    """Get dataset processing status."""
    try:
        return await _dataset_service.get_processing_status(dataset_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset not found: {dataset_id}",
        ) from exc


@router.post("/{dataset_id}/reprocess", response_model=ProcessingStatus)
async def reprocess_dataset(
    dataset_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ProcessingStatus:
    """Trigger reprocessing of a dataset."""
    try:
        return await _dataset_service.reprocess_dataset(dataset_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset not found: {dataset_id}",
        ) from exc
