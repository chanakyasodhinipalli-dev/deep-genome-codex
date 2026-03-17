"""Pipeline service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    PipelineListResponse,
    PipelineLogsResponse,
    PipelineRunListResponse,
    PipelineRunRequest,
    PipelineRunResponse,
    PipelineTemplate,
    RegisterPipelineRequest,
)
from .service import PipelineService

router = APIRouter(prefix="/api/v1/pipelines", tags=["pipelines"])

_pipeline_service = PipelineService(settings)


# ── Pipeline Registration ────────────────────────────────────────────


@router.get("", response_model=PipelineListResponse)
async def list_pipelines(
    org_id: uuid.UUID | None = Query(None, description="Filter by organization"),
    db: AsyncSession = Depends(get_db),
) -> PipelineListResponse:
    """List available Nextflow pipelines.

    Returns public pipelines and organization-specific custom pipelines.
    Includes nf-core pipelines (rnaseq, sarek, chipseq, atacseq, viralrecon)
    and any custom-registered pipelines.
    """
    return await _pipeline_service.list_pipelines(db, org_id)


@router.post(
    "",
    response_model=PipelineTemplate,
    status_code=status.HTTP_201_CREATED,
)
async def register_pipeline(
    body: RegisterPipelineRequest,
    db: AsyncSession = Depends(get_db),
) -> PipelineTemplate:
    """Register a custom Nextflow pipeline.

    Adds a new pipeline template that can be used for subsequent runs.
    The pipeline URL must point to a valid Git repository containing
    a Nextflow pipeline (main.nf or nextflow.config).
    """
    return await _pipeline_service.register_pipeline(body, db)


# ── Pipeline Runs ────────────────────────────────────────────────────


@router.post(
    "/run",
    response_model=PipelineRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_run(
    body: PipelineRunRequest,
    db: AsyncSession = Depends(get_db),
) -> PipelineRunResponse:
    """Submit a pipeline run.

    Launches a Nextflow pipeline either via Nextflow Tower (Seqera Platform)
    or as a local subprocess. The run is tracked in the database and can
    be monitored via the status endpoint.
    """
    if not body.pipeline_id and not body.pipeline_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either pipeline_id or pipeline_url must be provided",
        )
    try:
        return await _pipeline_service.submit_run(body, db)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get(
    "/runs",
    response_model=PipelineRunListResponse,
)
async def list_runs(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PipelineRunListResponse:
    """List pipeline runs for a project with pagination."""
    return await _pipeline_service.list_runs(project_id, db, page, page_size)


@router.get(
    "/runs/{run_id}",
    response_model=PipelineRunResponse,
)
async def get_run(
    run_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> PipelineRunResponse:
    """Get pipeline run status and details.

    If the run is still active, refreshes the status from Nextflow Tower
    or the local subprocess before returning.
    """
    try:
        return await _pipeline_service.get_run(run_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pipeline run not found: {run_id}",
        ) from exc


@router.post(
    "/runs/{run_id}/cancel",
    response_model=PipelineRunResponse,
)
async def cancel_run(
    run_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> PipelineRunResponse:
    """Cancel a running pipeline.

    Sends a termination signal to the Nextflow process (local) or
    cancellation request to Tower API. The run status is updated to
    'cancelled'.
    """
    try:
        return await _pipeline_service.cancel_run(run_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pipeline run not found: {run_id}",
        ) from exc


@router.get(
    "/runs/{run_id}/logs",
    response_model=PipelineLogsResponse,
)
async def get_run_logs(
    run_id: uuid.UUID,
    max_lines: int = Query(default=1000, ge=1, le=10000),
    db: AsyncSession = Depends(get_db),
) -> PipelineLogsResponse:
    """Get execution logs for a pipeline run.

    Returns parsed log entries from the Nextflow execution log file
    or Tower API. Supports pagination via max_lines parameter.
    """
    try:
        return await _pipeline_service.get_run_logs(run_id, db, max_lines)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pipeline run not found: {run_id}",
        ) from exc
