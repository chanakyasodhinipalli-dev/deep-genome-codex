"""Dataset service business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import boto3
from celery import Celery
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import DatasetSettings
from .schemas import (
    DatasetCreate,
    DatasetDeleteResponse,
    DatasetFormat,
    DatasetListResponse,
    DatasetResponse,
    ProcessingStage,
    ProcessingStatus,
    UploadRequest,
    UploadResponse,
)

# ── ORM model ────────────────────────────────────────────────────────

from sqlalchemy import DateTime, Float, Integer, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base


class DatasetModel(Base):
    """Persisted dataset record."""

    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    format: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    s3_key: Mapped[str] = mapped_column(String(1000), nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, default=list)
    processing_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    record_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    processing_progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embeddings_generated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class DatasetService:
    """Handles dataset upload, processing, and management."""

    def __init__(self, settings: DatasetSettings) -> None:
        self.settings = settings
        self._s3_client: Any = None
        self._celery: Celery | None = None

    def _get_s3_client(self) -> Any:
        if self._s3_client is None:
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
                region_name=self.settings.s3_region,
            )
        return self._s3_client

    def _get_celery(self) -> Celery:
        if self._celery is None:
            self._celery = Celery(
                "dataset_tasks",
                broker=self.settings.celery_broker_url,
                backend=self.settings.celery_result_backend,
            )
        return self._celery

    def _model_to_response(self, ds: DatasetModel) -> DatasetResponse:
        return DatasetResponse(
            id=ds.id,
            project_id=ds.project_id,
            name=ds.name,
            description=ds.description,
            format=DatasetFormat(ds.format),
            filename=ds.filename,
            size_bytes=ds.size_bytes,
            s3_key=ds.s3_key,
            tags=ds.tags or [],
            processing_status=ProcessingStage(ds.processing_status),
            record_count=ds.record_count,
            metadata=ds.metadata_json,
            created_at=ds.created_at,
            updated_at=ds.updated_at,
        )

    # ── Upload ──────────────────────────────────────────────────────

    async def generate_upload_url(self, request: UploadRequest) -> UploadResponse:
        """Generate a presigned S3 URL for dataset upload."""
        dataset_id = uuid.uuid4()
        s3_key = f"datasets/{request.project_id}/{dataset_id}/{request.filename}"

        s3 = self._get_s3_client()
        presigned_url = s3.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.settings.s3_bucket_datasets,
                "Key": s3_key,
                "ContentType": request.content_type,
            },
            ExpiresIn=self.settings.upload_expiry_seconds,
        )

        return UploadResponse(
            presigned_url=presigned_url,
            dataset_id=dataset_id,
            expires_in_seconds=self.settings.upload_expiry_seconds,
        )

    # ── CRUD ────────────────────────────────────────────────────────

    async def create_dataset(
        self,
        data: DatasetCreate,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> DatasetResponse:
        """Create a dataset record after upload and trigger processing."""
        dataset = DatasetModel(
            project_id=data.project_id,
            org_id=org_id,
            name=data.name,
            description=data.description,
            format=data.format.value,
            filename=data.filename,
            size_bytes=data.size_bytes,
            s3_key=data.s3_key,
            tags=data.tags,
            processing_status=ProcessingStage.PENDING.value,
        )
        db.add(dataset)
        await db.flush()

        # Submit processing task
        celery = self._get_celery()
        celery.send_task(
            "dataset.process",
            args=[str(dataset.id)],
            kwargs={
                "s3_key": data.s3_key,
                "format": data.format.value,
                "s3_bucket": self.settings.s3_bucket_datasets,
                "auto_embed": self.settings.auto_embed,
                "embedding_batch_size": self.settings.embedding_batch_size,
            },
            queue=self.settings.celery_processing_queue,
        )

        return self._model_to_response(dataset)

    async def list_datasets(
        self,
        project_id: uuid.UUID,
        page: int,
        page_size: int,
        db: AsyncSession,
    ) -> DatasetListResponse:
        """List datasets for a project with pagination."""
        from sqlalchemy import func as sa_func

        # Get total count
        count_result = await db.execute(
            select(sa_func.count(DatasetModel.id)).where(
                DatasetModel.project_id == project_id
            )
        )
        total = count_result.scalar_one()

        # Get paginated results
        offset = (page - 1) * page_size
        result = await db.execute(
            select(DatasetModel)
            .where(DatasetModel.project_id == project_id)
            .order_by(DatasetModel.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        datasets = result.scalars().all()

        return DatasetListResponse(
            items=[self._model_to_response(ds) for ds in datasets],
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )

    async def get_dataset(
        self, dataset_id: uuid.UUID, db: AsyncSession
    ) -> DatasetResponse:
        """Get dataset details."""
        result = await db.execute(
            select(DatasetModel).where(DatasetModel.id == dataset_id)
        )
        dataset = result.scalar_one()
        return self._model_to_response(dataset)

    async def delete_dataset(
        self, dataset_id: uuid.UUID, db: AsyncSession
    ) -> DatasetDeleteResponse:
        """Delete a dataset and its S3 objects."""
        result = await db.execute(
            select(DatasetModel).where(DatasetModel.id == dataset_id)
        )
        dataset = result.scalar_one()

        # Delete S3 object
        s3 = self._get_s3_client()
        try:
            s3.delete_object(
                Bucket=self.settings.s3_bucket_datasets,
                Key=dataset.s3_key,
            )
        except Exception:
            pass  # S3 deletion failure is non-fatal

        # Delete database record
        await db.execute(
            delete(DatasetModel).where(DatasetModel.id == dataset_id)
        )

        return DatasetDeleteResponse(dataset_id=dataset_id)

    # ── Processing status ───────────────────────────────────────────

    async def get_processing_status(
        self, dataset_id: uuid.UUID, db: AsyncSession
    ) -> ProcessingStatus:
        """Get detailed processing status for a dataset."""
        result = await db.execute(
            select(DatasetModel).where(DatasetModel.id == dataset_id)
        )
        dataset = result.scalar_one()

        return ProcessingStatus(
            dataset_id=dataset.id,
            stage=ProcessingStage(dataset.processing_status),
            progress_percent=dataset.processing_progress,
            started_at=dataset.processing_started_at,
            completed_at=dataset.processing_completed_at,
            error_message=dataset.processing_error,
            records_processed=dataset.records_processed,
            total_records=dataset.record_count,
            embeddings_generated=dataset.embeddings_generated,
        )

    async def reprocess_dataset(
        self, dataset_id: uuid.UUID, db: AsyncSession
    ) -> ProcessingStatus:
        """Trigger reprocessing of a dataset."""
        result = await db.execute(
            select(DatasetModel).where(DatasetModel.id == dataset_id)
        )
        dataset = result.scalar_one()

        # Reset processing state
        await db.execute(
            update(DatasetModel)
            .where(DatasetModel.id == dataset_id)
            .values(
                processing_status=ProcessingStage.PENDING.value,
                processing_progress=0.0,
                processing_error=None,
                records_processed=0,
                embeddings_generated=0,
                processing_started_at=None,
                processing_completed_at=None,
                updated_at=datetime.now(UTC),
            )
        )

        # Resubmit processing task
        celery = self._get_celery()
        celery.send_task(
            "dataset.process",
            args=[str(dataset_id)],
            kwargs={
                "s3_key": dataset.s3_key,
                "format": dataset.format,
                "s3_bucket": self.settings.s3_bucket_datasets,
                "auto_embed": self.settings.auto_embed,
                "embedding_batch_size": self.settings.embedding_batch_size,
            },
            queue=self.settings.celery_processing_queue,
        )

        return ProcessingStatus(
            dataset_id=dataset_id,
            stage=ProcessingStage.PENDING,
            progress_percent=0.0,
        )
