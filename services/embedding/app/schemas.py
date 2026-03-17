"""Pydantic v2 schemas for the embedding service."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class EmbeddingModality(str, Enum):
    """Supported embedding modalities."""

    PROTEIN = "protein"
    DNA = "dna"
    LITERATURE = "literature"
    STRUCTURE = "structure"


class EmbeddingRequest(BaseModel):
    """Request to compute an embedding for a single input."""

    input: str = Field(
        ...,
        min_length=1,
        max_length=100_000,
        description=(
            "Input text or sequence. For protein: amino acid sequence (e.g. MKTLLILAVL...). "
            "For DNA: nucleotide sequence (e.g. ATCGATCG...). "
            "For literature: free-text passage. "
            "For structure: PDB-format coordinate block or semicolon-separated CA coordinates."
        ),
    )
    modality: EmbeddingModality = Field(
        ..., description="The modality of the input data."
    )
    model_name: str | None = Field(
        default=None,
        description="Override the default model for this modality.",
    )


class EmbeddingResponse(BaseModel):
    """Response containing the computed embedding."""

    embedding: list[float] = Field(..., description="The embedding vector.")
    model_used: str = Field(..., description="Name of the model that produced the embedding.")
    dimensions: int = Field(..., description="Dimensionality of the embedding vector.")
    modality: EmbeddingModality


class BatchEmbeddingRequest(BaseModel):
    """Request to compute embeddings for multiple inputs of the same modality."""

    inputs: list[str] = Field(
        ...,
        min_length=1,
        max_length=256,
        description="List of input texts or sequences.",
    )
    modality: EmbeddingModality = Field(
        ..., description="The modality for all inputs in this batch."
    )
    model_name: str | None = Field(
        default=None,
        description="Override the default model for this modality.",
    )


class BatchEmbeddingResponse(BaseModel):
    """Response containing batch embeddings."""

    embeddings: list[list[float]] = Field(..., description="List of embedding vectors.")
    model_used: str = Field(..., description="Name of the model that produced the embeddings.")
    dimensions: int = Field(..., description="Dimensionality of each embedding vector.")
    modality: EmbeddingModality
    count: int = Field(..., description="Number of embeddings in the response.")


class ModelInfo(BaseModel):
    """Information about an available embedding model."""

    name: str
    modality: EmbeddingModality
    dimensions: int
    max_input_length: int
    description: str
    available: bool = Field(
        default=True, description="Whether the model is currently loaded and ready."
    )


class ModelsResponse(BaseModel):
    """Response listing all available embedding models."""

    models: list[ModelInfo]


class CollectionInitRequest(BaseModel):
    """Request to initialize Qdrant collections for embedding storage."""

    modalities: list[EmbeddingModality] = Field(
        default_factory=lambda: list(EmbeddingModality),
        description="Which modality collections to initialize. Defaults to all.",
    )
    recreate: bool = Field(
        default=False,
        description="If True, drop and recreate existing collections.",
    )


class CollectionInitResponse(BaseModel):
    """Response after initializing Qdrant collections."""

    created: list[str] = Field(default_factory=list)
    already_existed: list[str] = Field(default_factory=list)
    errors: dict[str, str] = Field(default_factory=dict)
