"""Input/output Pydantic models for variant annotation tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ── Common variant input ────────────────────────────────────────────────────

class VariantPosition(BaseModel):
    chrom: str = Field(..., description="Chromosome (e.g. '1', 'X', 'chr1')")
    pos: int = Field(..., gt=0, description="1-based genomic position")
    ref: str = Field(..., min_length=1, description="Reference allele")
    alt: str = Field(..., min_length=1, description="Alternate allele")


# ── ClinVar annotation ──────────────────────────────────────────────────────

class AnnotateVariantsInput(BaseModel):
    variants: list[VariantPosition] = Field(..., min_length=1)
    genome: Literal["GRCh37", "GRCh38"] = Field(
        "GRCh38", description="Reference genome assembly"
    )


class AnnotatedVariant(BaseModel):
    chrom: str
    pos: int
    ref: str
    alt: str
    clinical_significance: str = Field("", description="ClinVar clinical significance")
    review_status: str = Field("", description="ClinVar review status (star level)")
    conditions: list[str] = Field(default_factory=list)
    clinvar_id: str = Field("", description="ClinVar variation ID")


class AnnotatedVariants(BaseModel):
    genome: str
    variants: list[AnnotatedVariant]


# ── AlphaMissense pathogenicity ─────────────────────────────────────────────

class PredictPathogenicityInput(BaseModel):
    variants: list[VariantPosition] = Field(..., min_length=1)


class PathogenicityVariant(BaseModel):
    chrom: str
    pos: int
    ref: str
    alt: str
    pathogenicity_score: float = Field(..., ge=0, le=1)
    pathogenicity_class: Literal["benign", "ambiguous", "pathogenic"]
    protein_change: str = Field("", description="HGVS protein notation (e.g. 'p.Val600Glu')")


class PathogenicityScores(BaseModel):
    model: str = "AlphaMissense"
    variants: list[PathogenicityVariant]


# ── gnomAD population frequency ────────────────────────────────────────────

class PopulationFrequencyInput(BaseModel):
    variant: VariantPosition
    genome: Literal["GRCh37", "GRCh38"] = "GRCh38"


class PopulationData(BaseModel):
    chrom: str
    pos: int
    ref: str
    alt: str
    total_af: float | None = Field(None, description="Total allele frequency")
    population_frequencies: dict[str, float] = Field(
        default_factory=dict,
        description="Allele frequency per population (e.g. 'afr', 'eas', 'nfe')",
    )
    homozygote_count: int = Field(0, description="Number of homozygous individuals")


# ── ESM-1v variant effect prediction ──────────────────────────────────────


class ESM1vVariantInput(BaseModel):
    gene: str = Field("", description="Gene symbol for UniProt sequence lookup")
    protein_sequence: str = Field(
        "",
        description="Wild-type protein sequence. If empty, fetched from UniProt using gene symbol",
    )
    variants: list[dict] = Field(
        ...,
        min_length=1,
        description=(
            "List of variant dicts with 'position' (1-based residue index), "
            "'ref_aa' (wild-type amino acid), 'alt_aa' (mutant amino acid), "
            "or 'hgvs_p' (e.g. 'p.R175H')"
        ),
    )


class ESM1vPrediction(BaseModel):
    position: int = Field(..., description="1-based residue position")
    ref_aa: str = Field(..., description="Wild-type amino acid")
    alt_aa: str = Field(..., description="Mutant amino acid")
    esm1v_score: float = Field(
        ...,
        description=(
            "Log-likelihood ratio (negative = likely deleterious, "
            "positive = likely benign)"
        ),
    )
    esm1v_rank: float = Field(
        0.0,
        ge=0,
        le=1,
        description="Percentile rank among all possible substitutions at this position",
    )
    interpretation: str = Field(
        "",
        description="Interpretation: deleterious, uncertain, or benign",
    )


class ESM1vResults(BaseModel):
    gene: str
    sequence_length: int
    predictions: list[ESM1vPrediction]
    model_version: str = "esm1v_t33_650M_UR90S"
