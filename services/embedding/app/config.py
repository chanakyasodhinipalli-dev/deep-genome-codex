"""Embedding service configuration."""

from services.core.config import BaseServiceSettings


class EmbeddingSettings(BaseServiceSettings):
    """Settings specific to the multi-modal embedding service."""

    service_name: str = "embedding"
    service_port: int = 8010

    # Triton Inference Server
    triton_url: str = "localhost:8001"
    triton_timeout_seconds: float = 60.0
    use_triton: bool = False  # Set True in production with GPU nodes

    # Device for local model inference
    device: str = "cpu"  # "cpu" or "cuda"

    # Model names per modality
    protein_model_name: str = "facebook/esm2_t33_650M_UR50D"
    dna_model_name: str = "zhihan1996/DNABERT-2-117M"
    literature_model_name: str = "microsoft/BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext"
    structure_model_name: str = "gvp-structural-embedder"

    # Triton model identifiers (used when use_triton=True)
    triton_protein_model: str = "esm2_t33_650M_UR50D"
    triton_dna_model: str = "dnabert2"
    triton_literature_model: str = "pubmedbert"
    triton_structure_model: str = "gvp_embedder"

    # Batch sizes per modality
    protein_batch_size: int = 8
    dna_batch_size: int = 16
    literature_batch_size: int = 32
    structure_batch_size: int = 4

    # Embedding dimensions per modality (read-only reference)
    protein_embedding_dim: int = 1280
    dna_embedding_dim: int = 768
    literature_embedding_dim: int = 768
    structure_embedding_dim: int = 384

    # Qdrant collection names
    qdrant_collection_protein: str = "protein_embeddings"
    qdrant_collection_dna: str = "dna_embeddings"
    qdrant_collection_literature: str = "literature_embeddings"
    qdrant_collection_structure: str = "structure_embeddings"

    # Sequence length limits
    max_protein_length: int = 2048
    max_dna_length: int = 6000
    max_literature_tokens: int = 512
    max_structure_residues: int = 5000

    # Cache
    embedding_cache_ttl: int = 3600  # seconds


settings = EmbeddingSettings()
