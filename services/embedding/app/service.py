"""Embedding service business logic.

Coordinates embedding computation across modalities and manages Qdrant
vector collections for storage and retrieval.
"""

from __future__ import annotations

import logging
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import Distance, VectorParams

from .config import EmbeddingSettings
from .models import EmbeddingModelRegistry
from .schemas import (
    BatchEmbeddingRequest,
    BatchEmbeddingResponse,
    CollectionInitRequest,
    CollectionInitResponse,
    EmbeddingModality,
    EmbeddingRequest,
    EmbeddingResponse,
    ModelInfo,
    ModelsResponse,
)

logger = logging.getLogger(__name__)


# Mapping from modality to (collection_name_attr, dimension_attr) on settings
_COLLECTION_CONFIG: dict[EmbeddingModality, tuple[str, str]] = {
    EmbeddingModality.PROTEIN: ("qdrant_collection_protein", "protein_embedding_dim"),
    EmbeddingModality.DNA: ("qdrant_collection_dna", "dna_embedding_dim"),
    EmbeddingModality.LITERATURE: ("qdrant_collection_literature", "literature_embedding_dim"),
    EmbeddingModality.STRUCTURE: ("qdrant_collection_structure", "structure_embedding_dim"),
}


class EmbeddingService:
    """Orchestrates embedding computation and Qdrant collection management."""

    def __init__(self, settings: EmbeddingSettings) -> None:
        self.settings = settings
        self._registry = EmbeddingModelRegistry(device=settings.device)
        self._qdrant: AsyncQdrantClient | None = None

    async def _get_qdrant(self) -> AsyncQdrantClient:
        """Lazily create and cache the async Qdrant client."""
        if self._qdrant is None:
            self._qdrant = AsyncQdrantClient(
                host=self.settings.qdrant_host,
                port=self.settings.qdrant_port,
                api_key=self.settings.qdrant_api_key or None,
            )
        return self._qdrant

    # ── Embedding computation ────────────────────────────────────────

    async def compute_embedding(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Compute a single embedding for the given input and modality."""
        embedder = self._registry.get_embedder_with_override(
            modality=request.modality,
            model_name=request.model_name,
        )
        embedding = embedder.embed_single(request.input)

        return EmbeddingResponse(
            embedding=embedding,
            model_used=embedder.model_name,
            dimensions=len(embedding),
            modality=request.modality,
        )

    async def compute_batch_embeddings(
        self, request: BatchEmbeddingRequest
    ) -> BatchEmbeddingResponse:
        """Compute embeddings for a batch of inputs of the same modality.

        Inputs are processed in sub-batches according to the modality's
        configured batch size.
        """
        embedder = self._registry.get_embedder_with_override(
            modality=request.modality,
            model_name=request.model_name,
        )

        batch_size_map = {
            EmbeddingModality.PROTEIN: self.settings.protein_batch_size,
            EmbeddingModality.DNA: self.settings.dna_batch_size,
            EmbeddingModality.LITERATURE: self.settings.literature_batch_size,
            EmbeddingModality.STRUCTURE: self.settings.structure_batch_size,
        }
        sub_batch_size = batch_size_map[request.modality]

        all_embeddings: list[list[float]] = []
        for i in range(0, len(request.inputs), sub_batch_size):
            chunk = request.inputs[i : i + sub_batch_size]
            chunk_embeddings = embedder.embed_batch(chunk)
            all_embeddings.extend(chunk_embeddings)

        dimensions = len(all_embeddings[0]) if all_embeddings else embedder.dimensions

        return BatchEmbeddingResponse(
            embeddings=all_embeddings,
            model_used=embedder.model_name,
            dimensions=dimensions,
            modality=request.modality,
            count=len(all_embeddings),
        )

    # ── Model listing ────────────────────────────────────────────────

    async def list_models(self) -> ModelsResponse:
        """Return information about all available embedding models."""
        infos = self._registry.list_models()
        models = [
            ModelInfo(
                name=info["name"],
                modality=EmbeddingModality(info["modality"]),
                dimensions=info["dimensions"],
                max_input_length=info["max_input_length"],
                description=info["description"],
                available=info["available"],
            )
            for info in infos
        ]
        return ModelsResponse(models=models)

    # ── Qdrant collection management ─────────────────────────────────

    async def init_collections(
        self, request: CollectionInitRequest
    ) -> CollectionInitResponse:
        """Create or verify Qdrant collections for the requested modalities.

        Each modality gets its own collection with the appropriate vector
        dimensionality and cosine distance metric.
        """
        qdrant = await self._get_qdrant()
        created: list[str] = []
        already_existed: list[str] = []
        errors: dict[str, str] = {}

        for modality in request.modalities:
            coll_attr, dim_attr = _COLLECTION_CONFIG[modality]
            collection_name: str = getattr(self.settings, coll_attr)
            dimension: int = getattr(self.settings, dim_attr)

            try:
                # Check if collection already exists
                exists = False
                if not request.recreate:
                    try:
                        await qdrant.get_collection(collection_name)
                        exists = True
                    except (UnexpectedResponse, Exception):
                        exists = False

                if exists and not request.recreate:
                    already_existed.append(collection_name)
                    logger.info(
                        "Collection %s already exists, skipping.", collection_name
                    )
                    continue

                # Delete if recreating
                if request.recreate:
                    try:
                        await qdrant.delete_collection(collection_name)
                        logger.info("Deleted existing collection %s for recreation.", collection_name)
                    except Exception:
                        pass  # Collection may not exist yet

                # Create collection
                await qdrant.create_collection(
                    collection_name=collection_name,
                    vectors_config=VectorParams(
                        size=dimension,
                        distance=Distance.COSINE,
                    ),
                )
                created.append(collection_name)
                logger.info(
                    "Created Qdrant collection %s (dim=%d, cosine).",
                    collection_name,
                    dimension,
                )

            except Exception as exc:
                error_msg = f"Failed to initialize collection {collection_name}: {exc}"
                errors[collection_name] = error_msg
                logger.error(error_msg)

        return CollectionInitResponse(
            created=created,
            already_existed=already_existed,
            errors=errors,
        )

    async def close(self) -> None:
        """Clean up resources."""
        if self._qdrant is not None:
            await self._qdrant.close()
            self._qdrant = None
        self._registry.unload_all()
