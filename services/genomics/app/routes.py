"""Genomics service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    ComparativeGenomicsRequest,
    ComparativeGenomicsResponse,
    Evo2AnalysisRequest,
    Evo2AnalysisResponse,
    Evo2GenerationRequest,
    Evo2GenerationResponse,
    MultiOmicsRequest,
    MultiOmicsResponse,
)
from .service import GenomicsService

router = APIRouter(prefix="/api/v1/genomics", tags=["genomics"])

_genomics_service = GenomicsService(settings)


# ── Evo 2 Analysis ──────────────────────────────────────────────────


@router.post(
    "/evo2/analyze",
    response_model=Evo2AnalysisResponse,
    status_code=status.HTTP_200_OK,
)
async def analyze_sequence(body: Evo2AnalysisRequest) -> Evo2AnalysisResponse:
    """Analyze a genomic sequence using Evo 2.

    Performs variant effect prediction, regulatory element detection,
    gene function scoring, and conservation analysis depending on the
    specified analysis_type.
    """
    if len(body.sequence) > settings.evo2_max_sequence_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Sequence length {len(body.sequence)} exceeds maximum "
                f"of {settings.evo2_max_sequence_length}"
            ),
        )
    return await _genomics_service.analyze_sequence(body)


# ── Evo 2 DNA Generation ────────────────────────────────────────────


@router.post(
    "/evo2/generate",
    response_model=Evo2GenerationResponse,
    status_code=status.HTTP_200_OK,
)
async def generate_dna(body: Evo2GenerationRequest) -> Evo2GenerationResponse:
    """Generate DNA sequences using Evo 2.

    Supports unconditional generation, conditional generation with a
    prompt sequence, infilling at masked positions, and systematic
    variant scanning across a sequence.
    """
    if body.generation_length > settings.evo2_max_sequence_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Generation length {body.generation_length} exceeds maximum "
                f"of {settings.evo2_max_sequence_length}"
            ),
        )
    return await _genomics_service.generate_dna(body)


# ── Comparative Genomics ─────────────────────────────────────────────


@router.post(
    "/comparative",
    response_model=ComparativeGenomicsResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_comparative_analysis(
    body: ComparativeGenomicsRequest,
    db: AsyncSession = Depends(get_db),
) -> ComparativeGenomicsResponse:
    """Submit a comparative genomics analysis.

    Compares a reference genome against one or more query genomes using
    whole-genome alignment, synteny detection, ortholog grouping, or
    phylogenetic analysis.
    """
    if len(body.query_genomes) > settings.max_query_genomes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.max_query_genomes} query genomes allowed",
        )
    return await _genomics_service.submit_comparative_analysis(body, db)


@router.get(
    "/comparative/{job_id}",
    response_model=ComparativeGenomicsResponse,
)
async def get_comparative_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ComparativeGenomicsResponse:
    """Retrieve a comparative genomics analysis job by ID."""
    try:
        return await _genomics_service.get_comparative_job(job_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Comparative genomics job not found: {job_id}",
        ) from exc


# ── Multi-Omics Integration ─────────────────────────────────────────


@router.post(
    "/multi-omics",
    response_model=MultiOmicsResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_multi_omics(
    body: MultiOmicsRequest,
    db: AsyncSession = Depends(get_db),
) -> MultiOmicsResponse:
    """Submit a multi-omics data integration analysis.

    Integrates datasets from multiple omics modalities (genomics,
    transcriptomics, proteomics, epigenomics, metabolomics) using
    the specified integration method.
    """
    if len(body.datasets) > settings.max_datasets_per_integration:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.max_datasets_per_integration} datasets per integration",
        )

    # Validate omics type diversity
    omics_types = {ds.omics_type for ds in body.datasets}
    if len(omics_types) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multi-omics integration requires at least 2 different omics types",
        )

    return await _genomics_service.submit_multi_omics(body, db)


@router.get(
    "/multi-omics/{job_id}",
    response_model=MultiOmicsResponse,
)
async def get_multi_omics_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> MultiOmicsResponse:
    """Retrieve a multi-omics integration job by ID."""
    try:
        return await _genomics_service.get_multi_omics_job(job_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Multi-omics job not found: {job_id}",
        ) from exc
