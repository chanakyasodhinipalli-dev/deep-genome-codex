"""Protein design service configuration."""

from services.core.config import BaseServiceSettings


class ProteinDesignSettings(BaseServiceSettings):
    """Settings specific to the protein design (ESM-3) service."""

    service_name: str = "protein-design"
    service_port: int = 8013

    # ESM-3 / EvolutionaryScale Forge
    esm3_endpoint: str = "https://forge.evolutionaryscale.ai/api/v1"
    esm3_api_key: str = ""
    esm3_model: str = "esm3-open-2024-03"

    # Protein design MCP server
    protein_design_mcp_url: str = "http://localhost:8106"

    # Design constraints
    max_sequence_length: int = 2048
    max_candidates: int = 100
    default_num_candidates: int = 10

    # Validation thresholds
    min_plddt_threshold: float = 70.0
    min_identity_threshold: float = 0.3

    # S3 storage
    design_storage_prefix: str = "protein-design/jobs"


settings = ProteinDesignSettings()
