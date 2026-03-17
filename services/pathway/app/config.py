"""Pathway service configuration."""

from services.core.config import BaseServiceSettings


class PathwaySettings(BaseServiceSettings):
    """Settings specific to the pathway analysis service."""

    service_name: str = "pathway"
    service_port: int = 8004

    # MCP gateway for external tool calls
    mcp_gateway_url: str = "http://localhost:8007"

    # External database APIs (used via MCP servers)
    kegg_base_url: str = "https://rest.kegg.jp"
    reactome_base_url: str = "https://reactome.org/ContentService"
    string_base_url: str = "https://string-db.org/api"
    string_api_version: str = "11.5"

    # Enrichment defaults
    default_organism: str = "9606"  # Homo sapiens NCBI taxonomy ID
    enrichment_pvalue_threshold: float = 0.05
    max_gene_list_size: int = 5000
    default_enrichment_databases: list[str] = ["kegg", "reactome", "go_bp", "go_mf", "go_cc"]


settings = PathwaySettings()
