"""Input/output Pydantic models for genomics MCP tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Evo 2 Analysis ──────────────────────────────────────────────────


class GenomicVariant(BaseModel):
    """A genomic variant for analysis."""

    chromosome: str = Field(..., description="Chromosome identifier")
    position: int = Field(..., ge=1)
    reference: str = Field(..., min_length=1)
    alternate: str = Field(..., min_length=1)


class Evo2AnalyzeInput(BaseModel):
    """Input for Evo 2 genomic sequence analysis."""

    sequence: str = Field(
        ..., min_length=10,
        description="DNA sequence to analyze (ACGT)",
    )
    analysis_type: str = Field(
        default="gene_function",
        description="Type of analysis: variant_effect, regulatory_element, gene_function, conservation, pathogenicity",
    )
    variants: list[GenomicVariant] = Field(
        default_factory=list,
        description="Variants for variant effect prediction",
    )
    context_window: int = Field(
        default=8192, ge=256, le=131072,
        description="Sequence context window for Evo 2",
    )
    species: str = Field(default="homo_sapiens")


class VariantEffectResult(BaseModel):
    """Predicted effect of a variant."""

    variant: GenomicVariant
    log_likelihood_ratio: float
    effect_category: str = Field(description="benign, likely_pathogenic, pathogenic, uncertain")
    functional_impact: str = ""
    confidence: float = Field(ge=0.0, le=1.0)


class RegulatoryElementResult(BaseModel):
    """A predicted regulatory element."""

    start: int
    end: int
    element_type: str
    score: float = Field(ge=0.0, le=1.0)
    strand: str = "+"


class Evo2AnalysisResult(BaseModel):
    """Output from Evo 2 genomic analysis."""

    variant_effects: list[VariantEffectResult] = Field(default_factory=list)
    regulatory_elements: list[RegulatoryElementResult] = Field(default_factory=list)
    gene_function_scores: dict[str, float] = Field(default_factory=dict)
    conservation_scores: list[float] = Field(default_factory=list)
    summary: str = ""
    model_name: str = "Evo 2"


# ── Evo 2 Generation ────────────────────────────────────────────────


class Evo2GenerateInput(BaseModel):
    """Input for Evo 2 DNA sequence generation."""

    strategy: str = Field(
        default="unconditional",
        description="Generation strategy: unconditional, conditional, infilling, variant_scanning",
    )
    prompt_sequence: str | None = Field(
        None,
        description="Conditioning sequence for conditional/infilling generation",
    )
    generation_length: int = Field(
        default=1000, ge=10, le=131072,
    )
    num_sequences: int = Field(default=5, ge=1, le=50)
    temperature: float = Field(default=1.0, ge=0.1, le=2.0)
    top_k: int = Field(default=50, ge=1, le=500)
    mask_positions: list[int] = Field(
        default_factory=list,
        description="Positions to infill (for infilling strategy)",
    )
    target_gc_content: float | None = Field(None, ge=0.0, le=1.0)


class GeneratedDNASequence(BaseModel):
    """A single generated DNA sequence."""

    index: int
    sequence: str
    log_likelihood: float
    gc_content: float = Field(ge=0.0, le=1.0)
    repeat_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    quality_score: float = Field(default=0.0, ge=0.0, le=1.0)


class Evo2GenerationResult(BaseModel):
    """Output from Evo 2 DNA generation."""

    generated_sequences: list[GeneratedDNASequence] = Field(default_factory=list)
    model_name: str = "Evo 2"


# ── Genome Alignment ────────────────────────────────────────────────


class GenomeAlignInput(BaseModel):
    """Input for genome alignment and comparative analysis."""

    reference_genome: str = Field(..., description="Reference genome ID (e.g., 'GRCh38')")
    query_genomes: list[str] = Field(
        ..., min_length=1,
        description="Query genome IDs for comparison",
    )
    analysis_type: str = Field(
        default="whole_genome_alignment",
        description="whole_genome_alignment, synteny, ortholog_detection, phylogenetics",
    )
    parameters: dict = Field(default_factory=dict)
    regions_of_interest: list[str] = Field(default_factory=list)


class SyntenyBlockResult(BaseModel):
    """A syntenic block from genome alignment."""

    reference_chr: str
    reference_start: int
    reference_end: int
    query_genome: str
    query_chr: str
    query_start: int
    query_end: int
    orientation: str = "+"
    identity_pct: float = Field(ge=0.0, le=100.0)


class GenomeAlignResult(BaseModel):
    """Output from genome alignment."""

    alignment_summary: dict = Field(default_factory=dict)
    synteny_blocks: list[SyntenyBlockResult] = Field(default_factory=list)
    conserved_regions: list[dict] = Field(default_factory=list)
    divergent_regions: list[dict] = Field(default_factory=list)
    phylogenetic_tree: str | None = None
    summary: str = ""
    model_name: str = "genome_alignment"


# ── Ortholog Groups ─────────────────────────────────────────────────


class OrtholGroupInput(BaseModel):
    """Input for ortholog group detection."""

    reference_genome: str = Field(...)
    query_genomes: list[str] = Field(..., min_length=1)
    alignment_data: dict = Field(
        default_factory=dict,
        description="Alignment summary from prior alignment step",
    )


class OrthologGroupResult(BaseModel):
    """A group of orthologous genes."""

    group_id: str
    gene_ids: dict[str, str]
    gene_names: dict[str, str] = Field(default_factory=dict)
    identity_matrix: dict[str, dict[str, float]] = Field(default_factory=dict)
    conservation_score: float = Field(ge=0.0, le=1.0)


class OrtholGroupDetectionResult(BaseModel):
    """Output from ortholog group detection."""

    ortholog_groups: list[OrthologGroupResult] = Field(default_factory=list)
    total_genes_analyzed: int = 0
    model_name: str = "ortholog_detection"
