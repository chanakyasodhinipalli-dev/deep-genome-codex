"""Sequence service configuration."""

from services.core.config import BaseServiceSettings


class SequenceSettings(BaseServiceSettings):
    """Settings specific to the sequence service."""

    service_name: str = "sequence"
    service_port: int = 8002

    # Qdrant collection for sequence embeddings
    qdrant_collection_protein: str = "protein_embeddings"
    qdrant_collection_dna: str = "dna_embeddings"
    embedding_dimension: int = 1280  # ESM-2 650M output dim
    dna_embedding_dimension: int = 768  # DNABERT-2 output dim

    # Triton Inference Server
    triton_host: str = "localhost"
    triton_http_port: int = 8000
    triton_grpc_port: int = 8001
    triton_timeout_seconds: float = 60.0

    # Model names on Triton
    triton_protein_model: str = "esm2_t33_650M_UR50D"
    triton_dna_model: str = "dnabert2"

    # BLAST configuration
    blast_database_path: str = "/data/blast/db"
    blast_max_evalue: float = 0.001
    blast_max_results: int = 100

    # Celery queue for BLAST jobs
    celery_blast_queue: str = "blast_jobs"

    # Sequence limits
    max_sequence_length: int = 50000


settings = SequenceSettings()
