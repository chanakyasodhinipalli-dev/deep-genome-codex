"""Input/output Pydantic models for CRISPR design tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Fetch gene info ─────────────────────────────────────────────────────────

class FetchGeneInfoInput(BaseModel):
    gene_symbol: str = Field(..., min_length=1, description="Gene symbol (e.g. BRCA1, TP53)")
    species: str = Field("human", description="Species: human, mouse, rat, zebrafish")


class ExonCoordinate(BaseModel):
    exon_number: int = Field(..., ge=1)
    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)
    length: int = Field(..., ge=0)


class GeneInfoResult(BaseModel):
    gene_id: str = Field(..., description="Ensembl gene ID")
    gene_symbol: str = Field(...)
    chromosome: str = Field(...)
    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)
    strand: str = Field(...)
    transcript_ids: list[str] = Field(default_factory=list)
    exon_coordinates: list[ExonCoordinate] = Field(default_factory=list)
    coding_sequence: str = Field("", description="CDS nucleotide sequence")


# ── Find PAM sites ─────────────────────────────────────────────────────────

class FindPAMSitesInput(BaseModel):
    sequence: str = Field(..., min_length=20, description="Target DNA sequence to scan for PAM sites")
    crispr_system: str = Field("SpCas9", description="CRISPR system: SpCas9, SaCas9, or Cas12a")
    strand: str = Field("both", description="Strand to search: both, sense, or antisense")


class PAMSite(BaseModel):
    position: int = Field(..., ge=0, description="0-based position of PAM in the sequence")
    pam_sequence: str = Field(..., description="PAM sequence found")
    guide_sequence: str = Field(..., description="20-nt guide sequence adjacent to PAM")
    strand: str = Field(..., description="Strand: sense (+) or antisense (-)")


class FindPAMSitesResult(BaseModel):
    crispr_system: str
    pam_pattern: str = Field(..., description="PAM pattern used for search")
    n_sites: int = Field(..., ge=0)
    pam_sites: list[PAMSite] = Field(default_factory=list)


# ── Score guide efficiency ──────────────────────────────────────────────────

class ScoreGuideEfficiencyInput(BaseModel):
    guides: list[str] = Field(
        ..., min_length=1,
        description="List of 20-nt guide RNA sequences to score",
    )
    crispr_system: str = Field("SpCas9", description="CRISPR system for scoring model")


class GuideScoreBreakdown(BaseModel):
    guide_sequence: str
    overall_score: float = Field(..., ge=0, le=1, description="Overall efficiency score (0-1)")
    gc_content: float = Field(..., ge=0, le=1)
    gc_score: float = Field(..., ge=0, le=1, description="Penalty/bonus for GC content")
    position_score: float = Field(..., ge=0, le=1, description="Position-specific nucleotide score")
    melting_temp: float = Field(..., description="Predicted melting temperature in Celsius")
    tm_score: float = Field(..., ge=0, le=1, description="Score based on Tm in optimal range")
    secondary_structure_penalty: float = Field(
        ..., ge=0, le=1,
        description="Penalty for predicted self-complementarity (0 = no penalty)",
    )


class ScoreGuideEfficiencyResult(BaseModel):
    crispr_system: str
    scores: list[GuideScoreBreakdown] = Field(default_factory=list)


# ── Predict off-targets ────────────────────────────────────────────────────

class PredictOffTargetsInput(BaseModel):
    guide_sequence: str = Field(..., min_length=17, max_length=25, description="Guide RNA sequence")
    genome: str = Field("hg38", description="Reference genome: hg38, mm10, rn6, danRer11")
    max_mismatches: int = Field(4, ge=0, le=6, description="Maximum number of mismatches to consider")
    crispr_system: str = Field("SpCas9", description="CRISPR system for PAM compatibility")


class OffTargetSite(BaseModel):
    chromosome: str = Field(...)
    position: int = Field(..., ge=0)
    strand: str = Field(...)
    sequence: str = Field(..., description="Off-target genomic sequence")
    n_mismatches: int = Field(..., ge=0)
    mismatch_positions: list[int] = Field(default_factory=list, description="0-based mismatch positions")
    gene_context: str = Field("", description="Gene name if site falls in a gene")
    region_type: str = Field("", description="intergenic, intronic, exonic, UTR")
    cfd_score: float = Field(..., ge=0, le=1, description="Cutting Frequency Determination score")


class PredictOffTargetsResult(BaseModel):
    guide_sequence: str
    genome: str
    max_mismatches: int
    n_off_targets: int = Field(..., ge=0)
    off_target_sites: list[OffTargetSite] = Field(default_factory=list)


# ── Score specificity ───────────────────────────────────────────────────────

class ScoreSpecificityInput(BaseModel):
    guide_sequence: str = Field(..., min_length=17, max_length=25)
    off_targets: list[OffTargetSite] = Field(
        ...,
        description="Off-target sites from predict_off_targets",
    )


class ScoreSpecificityResult(BaseModel):
    guide_sequence: str
    cfd_aggregate_score: float = Field(
        ..., ge=0, le=1,
        description="Aggregate CFD score (1 = perfectly specific, 0 = highly promiscuous)",
    )
    mit_specificity_score: float = Field(
        ..., ge=0, le=100,
        description="MIT specificity score (0-100, higher is more specific)",
    )
    n_off_targets_considered: int = Field(..., ge=0)


# ── Design repair template ─────────────────────────────────────────────────

class DesignRepairTemplateInput(BaseModel):
    target_sequence: str = Field(
        ..., min_length=40,
        description="Genomic target sequence containing the cut site",
    )
    edit_type: str = Field(
        ...,
        description="Type of edit: insertion, deletion, or substitution",
    )
    desired_edit: str = Field(
        ..., min_length=1,
        description="Sequence to insert, or new sequence for substitution",
    )
    cut_position: int = Field(
        ..., ge=0,
        description="0-based position of Cas nuclease cut in target_sequence",
    )
    homology_arm_length: int = Field(
        80, ge=50, le=800,
        description="Length of each homology arm in base pairs",
    )


class DesignRepairTemplateResult(BaseModel):
    template_sequence: str = Field(..., description="Full HDR/ssODN repair template")
    left_arm: str = Field(..., description="Left homology arm sequence")
    right_arm: str = Field(..., description="Right homology arm sequence")
    edit_region: str = Field(..., description="Central edited region")
    total_length: int = Field(..., ge=0)
    silent_mutations_for_pam_disruption: list[str] = Field(
        default_factory=list,
        description="Suggested silent mutations to prevent re-cutting",
    )
    edit_type: str


# ── Design primers ──────────────────────────────────────────────────────────

class DesignPrimersInput(BaseModel):
    target_region_sequence: str = Field(
        ..., min_length=100,
        description="Genomic sequence around the target region for primer design",
    )
    primer_type: str = Field(
        "genotyping",
        description="Primer purpose: genotyping, sequencing, or qpcr",
    )
    amplicon_size_range: list[int] = Field(
        default_factory=lambda: [200, 600],
        description="Desired amplicon size range [min, max] in base pairs",
    )


class DesignPrimersResult(BaseModel):
    forward_primer: str = Field(...)
    reverse_primer: str = Field(...)
    amplicon_size: int = Field(..., ge=0)
    tm_forward: float = Field(..., description="Forward primer melting temperature")
    tm_reverse: float = Field(..., description="Reverse primer melting temperature")
    gc_content_forward: float = Field(..., ge=0, le=1)
    gc_content_reverse: float = Field(..., ge=0, le=1)
    product_sequence: str = Field("", description="Predicted amplicon sequence")


# ── Design cloning oligos ──────────────────────────────────────────────────

class DesignOligosInput(BaseModel):
    guide_sequence: str = Field(
        ..., min_length=17, max_length=25,
        description="Guide RNA sequence (without PAM)",
    )
    vector_backbone: str = Field(
        "pX330",
        description="Cloning vector: pX330, pLentiCRISPRv2, or pAAV",
    )
    crispr_system: str = Field("SpCas9", description="CRISPR system")


class DesignOligosResult(BaseModel):
    sense_oligo: str = Field(..., description="Sense oligo with overhangs for cloning")
    antisense_oligo: str = Field(..., description="Antisense oligo with overhangs")
    guide_sequence: str
    vector_backbone: str
    overhang_enzyme: str = Field(..., description="Restriction enzyme for cloning (BbsI, BsmBI)")
    annealing_protocol: str = Field(
        ...,
        description="Step-by-step annealing protocol",
    )


# ── Design screening library ───────────────────────────────────────────────

class DesignScreeningLibraryInput(BaseModel):
    gene_list: list[str] = Field(
        ..., min_length=1,
        description="List of gene symbols to target",
    )
    crispr_system: str = Field("SpCas9", description="CRISPR system")
    guides_per_gene: int = Field(4, ge=1, le=10, description="Number of guides per gene")
    library_type: str = Field(
        "knockout",
        description="Library type: knockout, activation (CRISPRa), or repression (CRISPRi)",
    )


class GeneGuideSet(BaseModel):
    gene_symbol: str
    gene_id: str = Field("")
    guides: list[str] = Field(default_factory=list)
    scores: list[float] = Field(default_factory=list)


class LibraryStats(BaseModel):
    total_guides: int = Field(..., ge=0)
    mean_guides_per_gene: float = Field(..., ge=0)
    mean_gc_content: float = Field(..., ge=0, le=1)
    guides_with_poly_t: int = Field(0, ge=0, description="Guides containing TTTT (U6 terminator)")


class DesignScreeningLibraryResult(BaseModel):
    library_size: int = Field(..., ge=0, description="Total oligos in the library")
    guides_per_gene_sets: list[GeneGuideSet] = Field(default_factory=list)
    library_stats: LibraryStats
    oligo_pool_sequences: list[str] = Field(
        default_factory=list,
        description="Cloning-ready oligo pool sequences with adapters",
    )
    library_type: str


# ── Validate guide design ──────────────────────────────────────────────────

class ValidateGuideDesignInput(BaseModel):
    guide_sequence: str = Field(..., min_length=17, max_length=25, description="Guide RNA sequence")
    crispr_system: str = Field("SpCas9", description="CRISPR system")
    target_gene: str = Field(..., min_length=1, description="Target gene symbol")
    species: str = Field("human", description="Species")


class ValidateGuideDesignResult(BaseModel):
    is_valid: bool = Field(..., description="Whether the guide passes all validation checks")
    guide_sequence: str
    gc_content: float = Field(..., ge=0, le=1)
    gc_content_ok: bool = Field(..., description="GC content in acceptable range (30-70%)")
    poly_t_check: bool = Field(..., description="True if no TTTT stretch found (U6 safe)")
    secondary_structure_score: float = Field(
        ..., ge=0, le=1,
        description="Self-complementarity score (0 = no issues, 1 = severe hairpin)",
    )
    secondary_structure_ok: bool = Field(...)
    restriction_site_conflicts: list[str] = Field(
        default_factory=list,
        description="Restriction sites found that conflict with cloning",
    )
    restriction_sites_ok: bool = Field(...)
    validation_messages: list[str] = Field(
        default_factory=list,
        description="Detailed validation messages",
    )
