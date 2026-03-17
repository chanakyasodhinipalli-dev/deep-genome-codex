"""Sequence service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status

from .config import settings
from .schemas import (
    BlastJobResponse,
    BlastSubmitRequest,
    SequenceAnnotateRequest,
    SequenceAnnotation,
    SequenceSearchRequest,
    SequenceSearchResponse,
    SequenceValidateRequest,
    SequenceValidationResult,
)
from .service import SequenceService

router = APIRouter(prefix="/api/v1/sequences", tags=["sequences"])

_sequence_service = SequenceService(settings)


@router.post("/search", response_model=SequenceSearchResponse)
async def search_sequences(body: SequenceSearchRequest) -> SequenceSearchResponse:
    """Protein/DNA similarity search via vector embeddings."""
    return await _sequence_service.similarity_search(body)


@router.post("/blast", response_model=BlastJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_blast(body: BlastSubmitRequest) -> BlastJobResponse:
    """Submit a BLAST search job."""
    return await _sequence_service.submit_blast(body)


@router.get("/blast/{job_id}", response_model=BlastJobResponse)
async def get_blast_status(job_id: uuid.UUID) -> BlastJobResponse:
    """Get BLAST job status and results."""
    result = await _sequence_service.get_blast_status(job_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return result


@router.post("/validate", response_model=SequenceValidationResult)
async def validate_sequence(body: SequenceValidateRequest) -> SequenceValidationResult:
    """Validate and detect sequence type."""
    return await _sequence_service.validate_sequence(body.sequence)


@router.post("/annotate", response_model=SequenceAnnotation)
async def annotate_sequence(body: SequenceAnnotateRequest) -> SequenceAnnotation:
    """Get basic sequence annotations (length, MW, composition)."""
    return await _sequence_service.annotate_sequence(body.sequence, body.sequence_type)
