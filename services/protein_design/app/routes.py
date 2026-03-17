"""Protein design service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    DesignListResponse,
    DesignRequest,
    DesignResponse,
    OptimizeRequest,
    SelectCandidatesRequest,
    ValidationResponse,
)
from .service import ProteinDesignService

router = APIRouter(prefix="/api/v1/protein-design", tags=["protein-design"])

_design_service = ProteinDesignService(settings)


@router.post(
    "/generate",
    response_model=DesignResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_sequences(
    body: DesignRequest,
    db: AsyncSession = Depends(get_db),
) -> DesignResponse:
    """Generate novel protein sequences using ESM-3.

    Creates candidate sequences based on design constraints and target
    properties. Supports unconditional generation, template-based design,
    scaffold design, and motif scaffolding.
    """
    if body.num_candidates > settings.max_candidates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.max_candidates} candidates per request",
        )
    if body.template_sequence and len(body.template_sequence) > settings.max_sequence_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Template sequence exceeds maximum length of {settings.max_sequence_length}",
        )
    return await _design_service.generate_sequences(body, db)


@router.post(
    "/optimize",
    response_model=DesignResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def optimize_sequence(
    body: OptimizeRequest,
    db: AsyncSession = Depends(get_db),
) -> DesignResponse:
    """Optimize an existing protein sequence using ESM-3.

    Generates variants with improved target properties (stability,
    solubility, binding affinity) while respecting fixed positions
    and maximum mutation count constraints.
    """
    if len(body.sequence) > settings.max_sequence_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Sequence exceeds maximum length of {settings.max_sequence_length}",
        )
    return await _design_service.optimize_sequence(body, db)


@router.get(
    "/{job_id}",
    response_model=DesignResponse,
)
async def get_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DesignResponse:
    """Retrieve a protein design job by ID."""
    try:
        return await _design_service.get_job(job_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Protein design job not found: {job_id}",
        ) from exc


@router.get(
    "",
    response_model=DesignListResponse,
)
async def list_jobs(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> DesignListResponse:
    """List protein design jobs for a project."""
    return await _design_service.list_jobs(project_id, db, page, page_size)


@router.post(
    "/{job_id}/validate",
    response_model=ValidationResponse,
)
async def validate_candidates(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ValidationResponse:
    """Validate candidates from a protein design job.

    Runs structural viability checks, solubility prediction, stability
    assessment, aggregation propensity, and immunogenicity scoring on
    all generated candidates.
    """
    try:
        return await _design_service.validate_candidates(job_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Protein design job not found: {job_id}",
        ) from exc


@router.post(
    "/{job_id}/select",
    response_model=DesignResponse,
)
async def select_candidates(
    job_id: uuid.UUID,
    body: SelectCandidatesRequest,
    db: AsyncSession = Depends(get_db),
) -> DesignResponse:
    """Select specific candidates from a design job for downstream use.

    Marks the specified candidate indices as selected and records the
    selection rationale.
    """
    try:
        return await _design_service.select_candidates(job_id, body, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Protein design job not found: {job_id}",
        ) from exc
