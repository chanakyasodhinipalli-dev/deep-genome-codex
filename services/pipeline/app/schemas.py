"""Pydantic v2 schemas for the pipeline service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────


class PipelineType(str, Enum):
    """Pipeline origin types."""

    NF_CORE = "nf-core"
    CUSTOM = "custom"
    COMMUNITY = "community"


class RunStatus(str, Enum):
    """Pipeline run lifecycle statuses."""

    SUBMITTED = "submitted"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskState(str, Enum):
    """Individual Nextflow task states."""

    PENDING = "pending"
    SUBMITTED = "submitted"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CACHED = "cached"
    ABORTED = "aborted"


# ── Pipeline Templates ──────────────────────────────────────────────


class PipelineTemplate(BaseModel):
    """A registered Nextflow pipeline template."""

    id: uuid.UUID | None = None
    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="")
    pipeline_url: str = Field(..., description="Git repository URL for the pipeline")
    revision: str = Field(default="main", description="Git branch/tag/commit")
    pipeline_type: PipelineType = PipelineType.NF_CORE
    default_params: dict = Field(default_factory=dict)
    resource_requirements: dict | None = Field(
        None,
        description="CPU, memory, GPU requirements",
    )
    is_public: bool = Field(default=False)
    org_id: uuid.UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RegisterPipelineRequest(BaseModel):
    """Request to register a custom pipeline."""

    org_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="")
    pipeline_url: str = Field(..., description="Git repository URL")
    revision: str = Field(default="main")
    pipeline_type: PipelineType = PipelineType.CUSTOM
    default_params: dict = Field(default_factory=dict)
    resource_requirements: dict | None = None
    is_public: bool = False


# ── Pipeline Runs ────────────────────────────────────────────────────


class PipelineRunRequest(BaseModel):
    """Request to submit a pipeline run."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    pipeline_id: uuid.UUID | None = Field(
        None, description="Registered pipeline ID (use this or pipeline_url)",
    )
    pipeline_url: str | None = Field(
        None, description="Direct pipeline URL (alternative to pipeline_id)",
    )
    pipeline_name: str = Field(default="", description="Human-readable name")
    revision: str = Field(default="main")
    params: dict = Field(default_factory=dict, description="Nextflow pipeline parameters")
    config_overrides: dict = Field(
        default_factory=dict,
        description="Nextflow config overrides (process resources, etc.)",
    )
    resume: bool = Field(default=False, description="Resume a previous run from cache")
    profile: str = Field(default="docker", description="Nextflow profile to use")
    started_by: uuid.UUID | None = None


class PipelineTaskStatus(BaseModel):
    """Status of an individual Nextflow task/process."""

    task_id: int
    process_name: str
    status: TaskState
    exit_code: int | None = None
    cpus: int = 1
    memory_gb: float = 0.0
    duration_seconds: float | None = None
    realtime_seconds: float | None = None
    attempt: int = 1
    work_dir: str = ""
    error_message: str | None = None


class OutputFile(BaseModel):
    """A pipeline output file."""

    filename: str
    path: str
    size_bytes: int = 0
    content_type: str = "application/octet-stream"
    s3_key: str | None = None
    checksum: str | None = None


class PipelineRunResponse(BaseModel):
    """Response for a pipeline run (submitted or retrieved)."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    pipeline_id: uuid.UUID | None = None
    pipeline_name: str
    pipeline_url: str
    revision: str
    params: dict = Field(default_factory=dict)
    status: RunStatus
    session_id: str | None = None
    work_dir: str | None = None
    output_dir: str | None = None
    log_url: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None
    cpu_hours: float | None = None
    memory_gb_hours: float | None = None
    error_message: str | None = None
    task_counts: dict | None = Field(
        None,
        description="Counts by task state: {completed: N, failed: N, ...}",
    )
    tasks: list[PipelineTaskStatus] = Field(default_factory=list)
    output_files: list[OutputFile] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PipelineRunStatus(BaseModel):
    """Lightweight status response for polling."""

    id: uuid.UUID
    status: RunStatus
    progress_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    task_counts: dict | None = None
    error_message: str | None = None
    duration_seconds: float | None = None


class PipelineRunListResponse(BaseModel):
    """Paginated list of pipeline runs."""

    items: list[PipelineRunResponse]
    total: int
    page: int = 1
    page_size: int = 20


class PipelineListResponse(BaseModel):
    """List of available pipelines."""

    items: list[PipelineTemplate]
    total: int


class PipelineLogEntry(BaseModel):
    """A line from the pipeline execution log."""

    timestamp: str
    level: str = "INFO"
    message: str
    process: str | None = None


class PipelineLogsResponse(BaseModel):
    """Response containing pipeline run logs."""

    run_id: uuid.UUID
    entries: list[PipelineLogEntry] = Field(default_factory=list)
    total_lines: int = 0
    truncated: bool = False
