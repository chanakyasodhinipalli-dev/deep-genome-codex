"""Model fine-tuning microservice API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .schemas import (
    BaseModelListResponse,
    CostEstimate,
    CostEstimateRequest,
    DatasetValidation,
    DatasetValidationRequest,
    EvaluationResults,
    FineTuneJobCreate,
    FineTuneJobListResponse,
    FineTuneJobResponse,
    ModelDeployRequest,
    ModelDeployResponse,
    TrainingMetricsHistory,
)
from .service import FineTuningService

router = APIRouter(prefix="/api/v1/finetuning", tags=["model-finetuning"])

_finetuning_service = FineTuningService(settings)


# ── Base Models (public catalog) ─────────────────────────────────────


@router.get("/models", response_model=BaseModelListResponse)
async def list_base_models(
    user: JWTPayload = Depends(get_current_user),
) -> BaseModelListResponse:
    """Return the catalog of supported base models available for fine-tuning."""
    return await _finetuning_service.list_base_models()


# ── Dataset Validation ───────────────────────────────────────────────


@router.post("/validate-dataset", response_model=DatasetValidation)
async def validate_dataset(
    body: DatasetValidationRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DatasetValidation:
    """Validate a dataset for compatibility with a base model before fine-tuning."""
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.validate_dataset(org_id, body, db)


# ── Cost Estimation ──────────────────────────────────────────────────


@router.post("/estimate-cost", response_model=CostEstimate)
async def estimate_cost(
    body: CostEstimateRequest,
    user: JWTPayload = Depends(get_current_user),
) -> CostEstimate:
    """Estimate the cost of a fine-tuning job before committing resources."""
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.estimate_cost(org_id, body)


# ── Job CRUD ─────────────────────────────────────────────────────────


@router.post(
    "/jobs",
    response_model=FineTuneJobResponse,
    status_code=201,
)
async def create_job(
    body: FineTuneJobCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FineTuneJobResponse:
    """Create a new model fine-tuning job.

    The job is created in CREATED status and must be explicitly started
    via the POST /jobs/{job_id}/start endpoint.
    """
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _finetuning_service.create_job(org_id, user_id, body, db)


@router.get("/jobs", response_model=FineTuneJobListResponse)
async def list_jobs(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    status_filter: str | None = Query(
        None, alias="status", description="Filter by job status."
    ),
    page: int = Query(1, ge=1, description="Page number."),
    page_size: int = Query(20, ge=1, le=100, description="Items per page."),
) -> FineTuneJobListResponse:
    """List fine-tuning jobs for the authenticated user's organisation."""
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.list_jobs(
        org_id, db, status_filter=status_filter, page=page, page_size=page_size
    )


@router.get("/jobs/{job_id}", response_model=FineTuneJobResponse)
async def get_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FineTuneJobResponse:
    """Get full details of a specific fine-tuning job.

    For running jobs, includes live progress from the GPU cluster.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.get_job(org_id, job_id, db)


@router.delete("/jobs/{job_id}")
async def delete_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a fine-tuning job and its associated artifacts.

    Running or queued jobs must be cancelled before deletion.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.delete_job(org_id, job_id, db)


# ── Job Lifecycle ────────────────────────────────────────────────────


@router.post("/jobs/{job_id}/start", response_model=FineTuneJobResponse)
async def start_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FineTuneJobResponse:
    """Start training for a created fine-tuning job.

    Generates the full training configuration, submits the job to the
    GPU cluster, and transitions the status to QUEUED.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.start_job(org_id, job_id, db)


@router.post("/jobs/{job_id}/cancel", response_model=FineTuneJobResponse)
async def cancel_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FineTuneJobResponse:
    """Cancel a running or queued fine-tuning job."""
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.cancel_job(org_id, job_id, db)


# ── Training Metrics ─────────────────────────────────────────────────


@router.get(
    "/jobs/{job_id}/metrics",
    response_model=TrainingMetricsHistory,
)
async def get_training_metrics(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrainingMetricsHistory:
    """Return the full training metrics history for a fine-tuning job.

    For running jobs, includes real-time metrics from the GPU cluster.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.get_training_metrics(org_id, job_id, db)


# ── Evaluation ───────────────────────────────────────────────────────


@router.get(
    "/jobs/{job_id}/evaluation",
    response_model=EvaluationResults,
)
async def get_evaluation_results(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvaluationResults:
    """Return post-training evaluation results on the held-out test set.

    Only available after the training job has completed successfully.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.get_evaluation_results(org_id, job_id, db)


# ── Model Deployment ─────────────────────────────────────────────────


@router.post(
    "/jobs/{job_id}/deploy",
    response_model=ModelDeployResponse,
    dependencies=[require_role("admin", "owner")],
)
async def deploy_model(
    job_id: uuid.UUID,
    body: ModelDeployRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ModelDeployResponse:
    """Deploy a completed fine-tuned model to a Triton inference endpoint.

    Requires admin or owner role.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.deploy_model(org_id, job_id, body, db)


# ── Model Download ───────────────────────────────────────────────────


@router.get("/jobs/{job_id}/download")
async def download_model(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Generate a presigned URL for downloading the fine-tuned model artifacts.

    The URL is valid for 1 hour.
    """
    org_id = uuid.UUID(user.org_id)
    return await _finetuning_service.download_model(org_id, job_id, db)
