"""Input/output Pydantic models for protein design MCP tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── ESM-3 Sequence Generation ────────────────────────────────────────


class DesignConstraint(BaseModel):
    """A constraint for protein design."""

    constraint_type: str = Field(..., description="fixed_residues, secondary_structure, etc.")
    positions: list[int] = Field(default_factory=list)
    values: list[str] = Field(default_factory=list)
    weight: float = Field(default=1.0, ge=0.0, le=10.0)


class TargetProperty(BaseModel):
    """A target property for design optimization."""

    name: str
    target_value: float
    weight: float = Field(default=1.0, ge=0.0, le=10.0)
    direction: str = Field(default="maximize")


class ESM3GenerateInput(BaseModel):
    """Input for ESM-3 protein sequence generation."""

    design_type: str = Field(
        default="sequence_generation",
        description="sequence_generation, scaffold_design, motif_scaffolding",
    )
    template_sequence: str | None = Field(
        None,
        description="Template sequence for conditional generation",
    )
    sequence_length: int | None = Field(
        None, ge=10, le=2048,
        description="Target length for generated sequences",
    )
    num_candidates: int = Field(default=10, ge=1, le=100)
    temperature: float = Field(default=1.0, ge=0.1, le=2.0)
    constraints: list[DesignConstraint] = Field(default_factory=list)
    target_properties: list[TargetProperty] = Field(default_factory=list)


class CandidateResult(BaseModel):
    """A single generated candidate sequence."""

    index: int
    sequence: str
    log_likelihood: float
    perplexity: float
    identity_to_template: float | None = None
    predicted_plddt: float | None = None
    property_scores: dict[str, float] = Field(default_factory=dict)
    constraint_satisfaction: float = Field(default=1.0, ge=0.0, le=1.0)


class ESM3GenerateResult(BaseModel):
    """Output from ESM-3 sequence generation."""

    candidates: list[CandidateResult] = Field(default_factory=list)
    quality_scores: dict[str, float] = Field(default_factory=dict)
    model_name: str = "ESM-3"


# ── ESM-3 Sequence Optimization ──────────────────────────────────────


class ESM3OptimizeInput(BaseModel):
    """Input for ESM-3 sequence optimization."""

    sequence: str = Field(
        ..., min_length=10, max_length=2048,
        description="Protein sequence to optimize",
    )
    optimization_targets: list[TargetProperty] = Field(
        ..., min_length=1,
        description="Properties to optimize",
    )
    fixed_positions: list[int] = Field(
        default_factory=list,
        description="Positions that must not change (1-indexed)",
    )
    max_mutations: int = Field(default=20, ge=1, le=100)
    num_candidates: int = Field(default=10, ge=1, le=100)


# ── Sequence Validation ──────────────────────────────────────────────


class SequenceValidateInput(BaseModel):
    """Input for validating a designed protein sequence."""

    sequence: str = Field(
        ..., min_length=5, max_length=2048,
        description="Protein sequence to validate",
    )
    check_structure: bool = Field(default=True)
    check_solubility: bool = Field(default=True)
    check_stability: bool = Field(default=True)
    check_aggregation: bool = Field(default=True)
    check_immunogenicity: bool = Field(default=True)


class ValidationCheck(BaseModel):
    """Result of a single validation check."""

    check_name: str
    passed: bool
    score: float = Field(default=0.0)
    details: str = Field(default="")
    threshold: float | None = None


class ValidationResult(BaseModel):
    """Comprehensive validation result."""

    checks: list[ValidationCheck] = Field(default_factory=list)
    predicted_structure_plddt: float | None = None
    predicted_solubility: float | None = None
    predicted_stability_ddg: float | None = None
    aggregation_propensity: float | None = None
    immunogenicity_score: float | None = None
    model_name: str = "ESM-3 Validation"


# ── Property Prediction ──────────────────────────────────────────────


class PropertyPredictInput(BaseModel):
    """Input for predicting protein properties."""

    sequence: str = Field(
        ..., min_length=5, max_length=2048,
    )
    properties: list[str] = Field(
        default_factory=lambda: ["stability", "solubility", "plddt"],
        description="Properties to predict",
    )


class PropertyPrediction(BaseModel):
    """A single property prediction."""

    property_name: str
    value: float
    confidence: float = Field(ge=0.0, le=1.0)
    unit: str = Field(default="")
    description: str = Field(default="")


class PropertyPredictResult(BaseModel):
    """Output from property prediction."""

    predictions: list[PropertyPrediction] = Field(default_factory=list)
    sequence_length: int = 0
    model_name: str = "ESM-3 Properties"
