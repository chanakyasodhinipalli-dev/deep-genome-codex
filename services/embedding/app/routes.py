"""Embedding service API routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from .config import settings
from .schemas import (
    BatchEmbeddingRequest,
    BatchEmbeddingResponse,
    CollectionInitRequest,
    CollectionInitResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelsResponse,
)
from .service import EmbeddingService

router = APIRouter(tags=["embeddings"])

_embedding_service = EmbeddingService(settings)


@router.post(
    "/api/v1/embeddings",
    response_model=EmbeddingResponse,
    summary="Compute a single embedding",
    description=(
        "Compute an embedding vector for a single input. The input type "
        "is determined by the `modality` field: protein sequence, DNA sequence, "
        "scientific text, or 3D structural coordinates."
    ),
)
async def compute_embedding(body: EmbeddingRequest) -> EmbeddingResponse:
    """Compute embedding for a single input."""
    try:
        return await _embedding_service.compute_embedding(body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Embedding computation failed: {exc}",
        ) from exc


@router.post(
    "/api/v1/embeddings/batch",
    response_model=BatchEmbeddingResponse,
    summary="Compute batch embeddings",
    description=(
        "Compute embedding vectors for a batch of inputs sharing the same modality. "
        "Inputs are processed in sub-batches to manage GPU memory."
    ),
)
async def compute_batch_embeddings(
    body: BatchEmbeddingRequest,
) -> BatchEmbeddingResponse:
    """Compute embeddings for a batch of inputs."""
    try:
        return await _embedding_service.compute_batch_embeddings(body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch embedding computation failed: {exc}",
        ) from exc


@router.get(
    "/api/v1/embeddings/models",
    response_model=ModelsResponse,
    summary="List available embedding models",
    description="Return metadata about all supported embedding models and their availability.",
)
async def list_models() -> ModelsResponse:
    """List available embedding models with their metadata."""
    return await _embedding_service.list_models()


@router.post(
    "/api/v1/embeddings/collections/init",
    response_model=CollectionInitResponse,
    summary="Initialize Qdrant collections",
    description=(
        "Create Qdrant vector collections with the correct dimensionality and "
        "distance metric for each embedding modality. Idempotent unless `recreate` "
        "is set to true."
    ),
)
async def init_collections(
    body: CollectionInitRequest,
) -> CollectionInitResponse:
    """Initialize Qdrant collections for embedding storage."""
    try:
        return await _embedding_service.init_collections(body)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Collection initialization failed: {exc}",
        ) from exc
