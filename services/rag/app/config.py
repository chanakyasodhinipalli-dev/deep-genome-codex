"""RAG service configuration."""

from services.core.config import BaseServiceSettings


class RAGSettings(BaseServiceSettings):
    """Settings specific to the RAG chatbot service."""

    service_name: str = "rag"
    service_port: int = 8005

    # Qdrant dense retrieval
    qdrant_collection_literature: str = "literature_embeddings"
    qdrant_collection_datasets: str = "dataset_embeddings"
    qdrant_collection_protein: str = "protein_embeddings"
    qdrant_collection_structure: str = "structure_embeddings"
    qdrant_collection_dna: str = "dna_embeddings"
    dense_top_k: int = 20

    # Elasticsearch sparse retrieval
    elasticsearch_index_literature: str = "literature"
    elasticsearch_index_datasets: str = "datasets"
    sparse_top_k: int = 20

    # Hybrid retrieval
    hybrid_alpha: float = 0.6  # Weight for dense vs sparse (0=all sparse, 1=all dense)
    rerank_top_k: int = 10

    # Cross-encoder reranking
    cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-12-v2"
    cross_encoder_top_k: int = 5
    cross_encoder_enabled: bool = True

    # Embedding service URL (for computing query embeddings via the embedding service)
    embedding_service_url: str = "http://localhost:8010"

    # Claude generation
    max_context_tokens: int = 100000
    max_output_tokens: int = 4096
    system_prompt_template: str = (
        "You are a bioinformatics research assistant for the Deep Genome Research platform. "
        "Answer questions using the provided context from scientific literature and datasets. "
        "Always cite your sources with [Source N] notation. If the context doesn't contain "
        "enough information, say so clearly."
    )

    # Conversation limits
    max_conversation_messages: int = 100
    max_message_length: int = 10000


settings = RAGSettings()
