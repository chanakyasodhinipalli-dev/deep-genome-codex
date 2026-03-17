"""Pathway service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    DrugTargetRequest,
    DrugTargetResponse,
    EnrichmentRequest,
    EnrichmentResponse,
    InteractionRequest,
    InteractionResponse,
    PathwayAnalysisCreateRequest,
    PathwayAnalysisListResponse,
    PathwayAnalysisResponse,
    PathwayDetail,
)
from .service import PathwayService

router = APIRouter(prefix="/api/v1/pathways", tags=["pathways"])

_pathway_service = PathwayService(settings)


# ── Direct MCP-backed endpoints ─────────────────────────────────────


@router.post("/enrichment", response_model=EnrichmentResponse)
async def enrichment_analysis(body: EnrichmentRequest) -> EnrichmentResponse:
    """Pathway enrichment analysis for a gene list."""
    if len(body.gene_list) > settings.max_gene_list_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Gene list exceeds maximum size of {settings.max_gene_list_size}",
        )
    return await _pathway_service.enrichment_analysis(body)


@router.get("/detail/{pathway_id}", response_model=PathwayDetail)
async def get_pathway(pathway_id: str) -> PathwayDetail:
    """Get detailed pathway information."""
    try:
        return await _pathway_service.get_pathway_detail(pathway_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pathway not found: {pathway_id}",
        ) from exc


@router.post("/interactions", response_model=InteractionResponse)
async def get_interactions(body: InteractionRequest) -> InteractionResponse:
    """Get protein-protein interactions for a set of genes."""
    return await _pathway_service.get_interactions(body)


@router.post("/drug-targets", response_model=DrugTargetResponse)
async def get_drug_targets(body: DrugTargetRequest) -> DrugTargetResponse:
    """Get drug target information for a set of genes."""
    return await _pathway_service.get_drug_targets(body)


# ── Phase 2: DB-backed pathway analysis CRUD ────────────────────────


@router.post(
    "/analyses",
    response_model=PathwayAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_analysis(
    body: PathwayAnalysisCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> PathwayAnalysisResponse:
    """Run a full pathway analysis (enrichment + interactions + drug targets).

    Stores the results in the database for later retrieval.
    """
    if len(body.gene_list) > settings.max_gene_list_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Gene list exceeds maximum size of {settings.max_gene_list_size}",
        )
    return await _pathway_service.create_analysis(body, db)


@router.get("/analyses/{analysis_id}", response_model=PathwayAnalysisResponse)
async def get_analysis(
    analysis_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> PathwayAnalysisResponse:
    """Retrieve a stored pathway analysis by ID."""
    try:
        return await _pathway_service.get_analysis(analysis_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pathway analysis not found: {analysis_id}",
        ) from exc


@router.get("/analyses", response_model=PathwayAnalysisListResponse)
async def list_analyses(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PathwayAnalysisListResponse:
    """List pathway analyses for a project."""
    return await _pathway_service.list_analyses(project_id, db, page, page_size)
