"""Genomics service configuration."""

from services.core.config import BaseServiceSettings


class GenomicsSettings(BaseServiceSettings):
    """Settings specific to the genomics (Evo 2) service."""

    service_name: str = "genomics"
    service_port: int = 8012

    # Evo 2 NIM endpoints
    evo2_endpoint: str = "http://localhost:8102"
    evo2_max_sequence_length: int = 131072
    evo2_default_generation_length: int = 1000

    # Genomics MCP server
    genomics_mcp_url: str = "http://localhost:8105"

    # Comparative genomics
    max_query_genomes: int = 20
    alignment_timeout_seconds: float = 600.0

    # Multi-omics
    max_datasets_per_integration: int = 10
    supported_omics_types: list[str] = [
        "genomics",
        "transcriptomics",
        "proteomics",
        "epigenomics",
        "metabolomics",
    ]

    # S3 storage
    genomics_storage_prefix: str = "genomics/analyses"


settings = GenomicsSettings()
