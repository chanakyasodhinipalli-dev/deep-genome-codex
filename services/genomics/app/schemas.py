"""Pydantic v2 schemas for the genomics service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────


class AnalysisType(str, Enum):
    """Types of genomic analysis supported by Evo 2."""

    VARIANT_EFFECT = "variant_effect"
    REGULATORY_ELEMENT = "regulatory_element"
    GENE_FUNCTION = "gene_function"
    CONSERVATION = "conservation"
    PATHOGENICITY = "pathogenicity"


class GenerationStrategy(str, Enum):
    """DNA generation strategies."""

    UNCONDITIONAL = "unconditional"
    CONDITIONAL = "conditional"
    INFILLING = "infilling"
    VARIANT_SCANNING = "variant_scanning"


class ComparativeAnalysisType(str, Enum):
    """Types of comparative genomics analysis."""

    WHOLE_GENOME_ALIGNMENT = "whole_genome_alignment"
    SYNTENY = "synteny"
    ORTHOLOG_DETECTION = "ortholog_detection"
    PHYLOGENETICS = "phylogenetics"


class OmicsType(str, Enum):
    """Supported omics data types for multi-omics integration."""

    GENOMICS = "genomics"
    TRANSCRIPTOMICS = "transcriptomics"
    PROTEOMICS = "proteomics"
    EPIGENOMICS = "epigenomics"
    METABOLOMICS = "metabolomics"


class IntegrationMethod(str, Enum):
    """Multi-omics integration methods."""

    CONCATENATION = "concatenation"
    MOFA = "mofa"
    CANONICAL_CORRELATION = "canonical_correlation"
    NETWORK_FUSION = "network_fusion"


# ── Evo 2 Analysis ──────────────────────────────────────────────────


class GenomicVariant(BaseModel):
    """A genomic variant to analyze."""

    chromosome: str = Field(..., description="Chromosome identifier (e.g., 'chr1')")
    position: int = Field(..., ge=1, description="1-based genomic position")
    reference: str = Field(..., min_length=1, description="Reference allele")
    alternate: str = Field(..., min_length=1, description="Alternate allele")


class Evo2AnalysisRequest(BaseModel):
    """Request for Evo 2 genomic sequence analysis."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    sequence: str = Field(..., min_length=10, description="DNA sequence to analyze")
    analysis_type: AnalysisType = AnalysisType.GENE_FUNCTION
    variants: list[GenomicVariant] = Field(
        default_factory=list,
        description="Optional variants for variant effect prediction",
    )
    context_window: int = Field(
        default=8192, ge=256, le=131072,
        description="Sequence context window size for Evo 2",
    )
    species: str = Field(default="homo_sapiens", description="Species for reference genome")


class VariantEffect(BaseModel):
    """Predicted effect of a single genomic variant."""

    variant: GenomicVariant
    log_likelihood_ratio: float = Field(..., description="Log-likelihood ratio (ref vs alt)")
    effect_category: str = Field(..., description="benign, likely_pathogenic, pathogenic, uncertain")
    functional_impact: str = Field(default="", description="Description of functional impact")
    confidence: float = Field(..., ge=0.0, le=1.0)


class RegulatoryElement(BaseModel):
    """A predicted regulatory element in the sequence."""

    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)
    element_type: str = Field(..., description="promoter, enhancer, silencer, insulator")
    score: float = Field(..., ge=0.0, le=1.0)
    strand: str = Field(default="+", description="+ or -")


class Evo2AnalysisResponse(BaseModel):
    """Response from Evo 2 genomic analysis."""

    job_id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    analysis_type: AnalysisType
    sequence_length: int
    species: str
    variant_effects: list[VariantEffect] = Field(default_factory=list)
    regulatory_elements: list[RegulatoryElement] = Field(default_factory=list)
    gene_function_scores: dict[str, float] = Field(default_factory=dict)
    conservation_scores: list[float] = Field(
        default_factory=list, description="Per-base conservation scores",
    )
    summary: str = Field(default="", description="AI-generated summary of findings")
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


# ── Evo 2 Generation ────────────────────────────────────────────────


class Evo2GenerationRequest(BaseModel):
    """Request for Evo 2 DNA sequence generation."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    strategy: GenerationStrategy = GenerationStrategy.UNCONDITIONAL
    prompt_sequence: str | None = Field(
        None,
        description="Conditioning sequence for conditional or infilling generation",
    )
    generation_length: int = Field(
        default=1000, ge=10, le=131072,
        description="Length of DNA to generate",
    )
    num_sequences: int = Field(default=5, ge=1, le=50, description="Number of sequences to generate")
    temperature: float = Field(default=1.0, ge=0.1, le=2.0, description="Sampling temperature")
    top_k: int = Field(default=50, ge=1, le=500, description="Top-K sampling parameter")
    mask_positions: list[int] = Field(
        default_factory=list,
        description="Positions to infill (for infilling strategy)",
    )
    target_gc_content: float | None = Field(
        None, ge=0.0, le=1.0,
        description="Target GC content for generated sequences",
    )


class GeneratedSequence(BaseModel):
    """A single generated DNA sequence."""

    index: int
    sequence: str
    log_likelihood: float = Field(..., description="Log-likelihood of the generated sequence")
    gc_content: float = Field(..., ge=0.0, le=1.0)
    repeat_fraction: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Fraction of sequence that is repetitive",
    )
    quality_score: float = Field(default=0.0, ge=0.0, le=1.0)


class Evo2GenerationResponse(BaseModel):
    """Response from Evo 2 DNA generation."""

    job_id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    strategy: GenerationStrategy
    generated_sequences: list[GeneratedSequence] = Field(default_factory=list)
    generation_length: int
    num_requested: int
    prompt_length: int | None = None
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


# ── Comparative Genomics ─────────────────────────────────────────────


class ComparativeGenomicsRequest(BaseModel):
    """Request for comparative genomics analysis."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    reference_genome: str = Field(..., description="Reference genome identifier (e.g., 'GRCh38')")
    query_genomes: list[str] = Field(
        ..., min_length=1, max_length=20,
        description="Query genome identifiers for comparison",
    )
    analysis_type: ComparativeAnalysisType = ComparativeAnalysisType.WHOLE_GENOME_ALIGNMENT
    parameters: dict = Field(default_factory=dict, description="Analysis-specific parameters")
    regions_of_interest: list[str] = Field(
        default_factory=list,
        description="Specific genomic regions to focus on (e.g., 'chr1:1000000-2000000')",
    )


class SyntenyBlock(BaseModel):
    """A syntenic block between two genomes."""

    reference_chr: str
    reference_start: int
    reference_end: int
    query_genome: str
    query_chr: str
    query_start: int
    query_end: int
    orientation: str = Field(default="+", description="+ for same strand, - for inverted")
    identity_pct: float = Field(..., ge=0.0, le=100.0)


class OrthologGroup(BaseModel):
    """A group of orthologous genes."""

    group_id: str
    gene_ids: dict[str, str] = Field(..., description="Genome -> gene ID mapping")
    gene_names: dict[str, str] = Field(default_factory=dict, description="Genome -> gene name")
    identity_matrix: dict[str, dict[str, float]] = Field(default_factory=dict)
    conservation_score: float = Field(..., ge=0.0, le=1.0)


class ComparativeGenomicsResponse(BaseModel):
    """Response from comparative genomics analysis."""

    job_id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    reference_genome: str
    query_genomes: list[str]
    analysis_type: ComparativeAnalysisType
    synteny_blocks: list[SyntenyBlock] = Field(default_factory=list)
    ortholog_groups: list[OrthologGroup] = Field(default_factory=list)
    conserved_regions: list[dict] = Field(default_factory=list)
    divergent_regions: list[dict] = Field(default_factory=list)
    phylogenetic_tree: str | None = Field(None, description="Newick-format phylogenetic tree")
    summary: str = Field(default="")
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


# ── Multi-Omics Integration ─────────────────────────────────────────


class MultiOmicsDataset(BaseModel):
    """Reference to an omics dataset for integration."""

    dataset_id: uuid.UUID
    omics_type: OmicsType
    label: str = Field(default="", description="Human-readable label for the dataset")


class MultiOmicsRequest(BaseModel):
    """Request for multi-omics data integration."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    datasets: list[MultiOmicsDataset] = Field(
        ..., min_length=2, max_length=10,
        description="At least 2 datasets from different omics types",
    )
    integration_method: IntegrationMethod = IntegrationMethod.CONCATENATION
    parameters: dict = Field(default_factory=dict, description="Method-specific parameters")
    target_genes: list[str] = Field(
        default_factory=list,
        description="Optional gene list to focus integration on",
    )


class EnrichmentResult(BaseModel):
    """A pathway or gene set enrichment result."""

    term: str
    source: str = Field(..., description="KEGG, GO, Reactome, etc.")
    p_value: float
    adjusted_p_value: float
    overlap_genes: list[str]
    overlap_ratio: float = Field(..., ge=0.0, le=1.0)


class KeyFinding(BaseModel):
    """A key finding from multi-omics integration."""

    finding_type: str = Field(..., description="correlation, enrichment, network_hub, etc.")
    description: str
    evidence_score: float = Field(..., ge=0.0, le=1.0)
    involved_genes: list[str] = Field(default_factory=list)
    omics_types: list[OmicsType] = Field(default_factory=list)


class MultiOmicsResponse(BaseModel):
    """Response from multi-omics integration."""

    job_id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    datasets: list[MultiOmicsDataset]
    integration_method: IntegrationMethod
    correlation_matrix: dict | None = None
    enrichment_results: list[EnrichmentResult] = Field(default_factory=list)
    pathway_overlaps: dict | None = None
    key_findings: list[KeyFinding] = Field(default_factory=list)
    visualization_data: dict | None = None
    summary: str = Field(default="")
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
