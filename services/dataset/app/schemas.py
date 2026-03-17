"""Pydantic v2 schemas for the dataset service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DatasetFormat(str, Enum):
    """Recognized dataset formats."""

    FASTA = "fasta"
    FASTQ = "fastq"
    VCF = "vcf"
    BAM = "bam"
    BED = "bed"
    GFF = "gff"
    CSV = "csv"
    TSV = "tsv"
    PDB = "pdb"
    CIF = "cif"
    JSON = "json"
    OTHER = "other"


class ProcessingStage(str, Enum):
    """Dataset processing stages."""

    PENDING = "pending"
    UPLOADING = "uploading"
    VALIDATING = "validating"
    PARSING = "parsing"
    EMBEDDING = "embedding"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"


# ── Upload ───────────────────────────────────────────────────────────


class UploadRequest(BaseModel):
    """Request a presigned URL for dataset upload."""

    filename: str = Field(..., min_length=1, max_length=500)
    content_type: str = Field(default="application/octet-stream")
    size_bytes: int = Field(..., gt=0, le=10 * 1024 * 1024 * 1024)
    project_id: uuid.UUID


class UploadResponse(BaseModel):
    """Presigned upload URL and dataset ID."""

    presigned_url: str
    dataset_id: uuid.UUID
    expires_in_seconds: int = 3600
    upload_fields: dict[str, str] = Field(
        default_factory=dict, description="Additional fields for multipart upload"
    )


# ── Dataset CRUD ─────────────────────────────────────────────────────


class DatasetCreate(BaseModel):
    """Create a dataset record after upload is complete."""

    project_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    format: DatasetFormat = DatasetFormat.OTHER
    filename: str = Field(..., min_length=1, max_length=500)
    size_bytes: int = Field(..., gt=0)
    s3_key: str = Field(..., description="S3 object key from upload")
    tags: list[str] = Field(default_factory=list)


class DatasetResponse(BaseModel):
    """Full dataset information."""

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None = None
    format: DatasetFormat
    filename: str
    size_bytes: int
    s3_key: str
    tags: list[str] = Field(default_factory=list)
    processing_status: ProcessingStage
    record_count: int | None = None
    metadata: dict | None = None
    created_at: datetime
    updated_at: datetime


class DatasetListResponse(BaseModel):
    """Paginated dataset list."""

    items: list[DatasetResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


class DatasetDeleteResponse(BaseModel):
    """Confirmation of dataset deletion."""

    message: str = "Dataset deleted"
    dataset_id: uuid.UUID


# ── Processing status ────────────────────────────────────────────────


class ProcessingStatus(BaseModel):
    """Detailed processing status for a dataset."""

    dataset_id: uuid.UUID
    stage: ProcessingStage
    progress_percent: float = 0.0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    records_processed: int = 0
    total_records: int | None = None
    embeddings_generated: int = 0
