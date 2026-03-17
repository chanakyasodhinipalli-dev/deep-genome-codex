"""Structure service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    Boltz2PredictionRequest,
    Boltz2PredictionResponse,
    PDBDownloadResponse,
    PredictionRequest,
    PredictionResponse,
    QualityAssessmentRequest,
    QualityAssessmentResponse,
    StructureAnnotations,
    StructureCompareRequest,
    StructureCompareResponse,
    StructureListResponse,
    StructurePredictionRequest,
    StructurePredictionResponse,
)
from .service import StructureService

router = APIRouter(prefix="/api/v1/structures", tags=["structures"])

_structure_service = StructureService(settings)


# ── Legacy Celery-backed endpoints ───────────────────────────────────


@router.post("/predict", response_model=PredictionResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_prediction(body: PredictionRequest) -> PredictionResponse:
    """Submit a structure prediction job."""
    if len(body.sequences) > settings.max_sequences_per_request:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.max_sequences_per_request} sequences per request",
        )
    for seq in body.sequences:
        if len(seq.sequence) > settings.max_sequence_length:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Sequence '{seq.id}' exceeds maximum length of {settings.max_sequence_length}",
            )
    return await _structure_service.submit_prediction(body)


@router.get("/{job_id}/legacy", response_model=PredictionResponse)
async def get_prediction_legacy(job_id: uuid.UUID) -> PredictionResponse:
    """Get Celery-based prediction job status and results."""
    return await _structure_service.get_prediction(job_id)


@router.get("/{job_id}/pdb", response_model=PDBDownloadResponse)
async def download_pdb(job_id: uuid.UUID) -> PDBDownloadResponse:
    """Download the predicted PDB file."""
    try:
        return await _structure_service.get_pdb_download(job_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"PDB file not found for job {job_id}: {exc}",
        ) from exc


@router.post("/quality", response_model=QualityAssessmentResponse)
async def assess_quality(body: QualityAssessmentRequest) -> QualityAssessmentResponse:
    """Assess structure quality metrics for a PDB file."""
    return await _structure_service.assess_quality(body)


# ── Phase 2: DB-backed endpoints ────────────────────────────────────


@router.post(
    "",
    response_model=StructurePredictionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_prediction(
    body: StructurePredictionRequest,
    db: AsyncSession = Depends(get_db),
) -> StructurePredictionResponse:
    """Create a structure prediction stored in the database.

    Dispatches the prediction to the MCP server / Celery for async
    GPU processing and immediately returns the pending record.
    """
    return await _structure_service.create_prediction(body, db)


@router.get("/{prediction_id}", response_model=StructurePredictionResponse)
async def get_prediction_by_id(
    prediction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> StructurePredictionResponse:
    """Retrieve a structure prediction with quality metrics."""
    try:
        return await _structure_service.get_prediction_by_id(prediction_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Structure prediction not found: {prediction_id}",
        ) from exc


@router.get("", response_model=StructureListResponse)
async def list_predictions(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> StructureListResponse:
    """List structure predictions for a project."""
    return await _structure_service.list_predictions(project_id, db, page, page_size)


@router.post("/compare", response_model=StructureCompareResponse)
async def compare_structures(
    body: StructureCompareRequest,
    db: AsyncSession = Depends(get_db),
) -> StructureCompareResponse:
    """Compare two predicted structures (RMSD, TM-score)."""
    try:
        return await _structure_service.compare_structures(body, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Structure comparison failed: {exc}",
        ) from exc


@router.post(
    "/boltz2",
    response_model=Boltz2PredictionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_boltz2_prediction(
    body: Boltz2PredictionRequest,
    db: AsyncSession = Depends(get_db),
) -> Boltz2PredictionResponse:
    """Submit a Boltz-2 structure prediction with optional binding affinity analysis.

    Boltz-2 excels at multi-chain complex prediction with ligand and nucleic acid
    support. When binding_affinity_mode is enabled, the service also predicts
    dissociation constants and interaction interfaces between chains.
    """
    return await _structure_service.boltz2_predict(body, db)


@router.get("/{prediction_id}/annotations", response_model=StructureAnnotations)
async def get_annotations(
    prediction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> StructureAnnotations:
    """Get AI-generated annotations for a predicted structure."""
    try:
        return await _structure_service.get_annotations(prediction_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Structure prediction not found: {prediction_id}",
        ) from exc
