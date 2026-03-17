"""Pydantic v2 schemas for the pathway service."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# ── Enrichment ───────────────────────────────────────────────────────


class EnrichmentRequest(BaseModel):
    """Pathway enrichment analysis request."""

    gene_list: list[str] = Field(
        ..., min_length=1, max_length=5000, description="List of gene symbols or IDs"
    )
    organism: str = Field(default="9606", description="NCBI taxonomy ID")
    databases: list[str] = Field(
        default=["kegg", "reactome"],
        description="Databases to search (kegg, reactome, go_bp, go_mf, go_cc)",
    )
    pvalue_threshold: float = Field(
        default=0.05, gt=0, le=1, description="P-value significance threshold"
    )
    correction_method: str = Field(
        default="benjamini_hochberg",
        description="Multiple testing correction method",
    )


class EnrichedPathway(BaseModel):
    """A single enriched pathway result."""

    pathway_id: str
    pathway_name: str
    database: str
    gene_count: int = Field(..., description="Number of input genes in this pathway")
    total_genes: int = Field(..., description="Total genes in this pathway")
    pvalue: float
    adjusted_pvalue: float
    fold_enrichment: float
    overlapping_genes: list[str]
    description: str | None = None


class EnrichmentResponse(BaseModel):
    """Pathway enrichment analysis results."""

    total_input_genes: int
    mapped_genes: int
    unmapped_genes: list[str] = Field(default_factory=list)
    enriched_pathways: list[EnrichedPathway]
    organism: str
    databases_searched: list[str]
    analysis_time_ms: float


# ── Pathway Detail ───────────────────────────────────────────────────


class PathwayGene(BaseModel):
    """A gene within a pathway."""

    gene_id: str
    gene_symbol: str
    gene_name: str | None = None
    position: str | None = None
    role: str | None = None


class PathwayReaction(BaseModel):
    """A reaction within a pathway."""

    reaction_id: str
    name: str
    substrates: list[str] = Field(default_factory=list)
    products: list[str] = Field(default_factory=list)
    enzymes: list[str] = Field(default_factory=list)


class PathwayDetail(BaseModel):
    """Detailed pathway information."""

    pathway_id: str
    name: str
    database: str
    organism: str
    description: str | None = None
    image_url: str | None = None
    url: str | None = None
    genes: list[PathwayGene] = Field(default_factory=list)
    reactions: list[PathwayReaction] = Field(default_factory=list)
    num_genes: int = 0
    num_reactions: int = 0
    category: str | None = None


# ── Interactions ─────────────────────────────────────────────────────


class InteractionRequest(BaseModel):
    """Protein-protein interaction query."""

    gene_list: list[str] = Field(..., min_length=1, max_length=500)
    organism: str = Field(default="9606")
    score_threshold: float = Field(
        default=0.7, ge=0, le=1, description="Minimum interaction confidence score"
    )
    network_type: str = Field(
        default="physical", description="Network type: physical or functional"
    )


class ProteinInteraction(BaseModel):
    """A single protein-protein interaction."""

    protein_a: str
    protein_b: str
    gene_a: str
    gene_b: str
    combined_score: float
    experimental_score: float | None = None
    database_score: float | None = None
    textmining_score: float | None = None
    coexpression_score: float | None = None


class InteractionResponse(BaseModel):
    """Protein-protein interaction network results."""

    total_interactions: int
    total_proteins: int
    interactions: list[ProteinInteraction]
    network_stats: dict[str, float] = Field(default_factory=dict)
    organism: str


# ── Drug Targets ─────────────────────────────────────────────────────


class DrugTargetRequest(BaseModel):
    """Drug target query for a set of genes."""

    gene_list: list[str] = Field(..., min_length=1, max_length=500)
    include_experimental: bool = Field(
        default=False, description="Include experimental/investigational drugs"
    )


class DrugInfo(BaseModel):
    """Information about a drug targeting a gene."""

    drug_id: str
    drug_name: str
    drug_type: str | None = None
    mechanism_of_action: str | None = None
    approval_status: str | None = None
    indication: str | None = None
    source: str | None = None


class GeneTarget(BaseModel):
    """A gene and its associated drugs."""

    gene_symbol: str
    gene_name: str | None = None
    uniprot_id: str | None = None
    drugs: list[DrugInfo] = Field(default_factory=list)
    is_druggable: bool = False


class DrugTargetResponse(BaseModel):
    """Drug target analysis results."""

    total_genes_queried: int
    druggable_genes: int
    total_drugs: int
    targets: list[GeneTarget]


# ── Phase 2: DB-backed Pathway Analysis ─────────────────────────────


class PathwayAnalysisCreateRequest(BaseModel):
    """Create a full pathway analysis (enrichment + interactions + drug targets)."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    gene_list: list[str] = Field(..., min_length=1, max_length=5000)
    organism: str = Field(default="Homo sapiens")
    databases: list[str] = Field(
        default=["kegg", "reactome"],
        description="Databases for enrichment analysis",
    )
    include_interactions: bool = Field(default=True, description="Include STRING PPI network")
    include_drug_targets: bool = Field(default=True, description="Include drug target analysis")
    pvalue_threshold: float = Field(default=0.05, gt=0, le=1)
    interaction_score_threshold: float = Field(default=0.7, ge=0, le=1)


class PathwayAnalysisResponse(BaseModel):
    """A stored pathway analysis record."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    gene_list: list[str]
    organism: str
    enrichment_results: dict | None = None
    interaction_network: dict | None = None
    drug_targets: dict | None = None
    summary: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class PathwayAnalysisListResponse(BaseModel):
    """Paginated list of pathway analyses."""

    items: list[PathwayAnalysisResponse]
    total: int
    page: int = 1
    page_size: int = 20
