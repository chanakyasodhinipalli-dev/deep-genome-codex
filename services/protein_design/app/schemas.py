"""Pydantic v2 schemas for the protein design service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────


class DesignType(str, Enum):
    """Types of protein design tasks."""

    SEQUENCE_GENERATION = "sequence_generation"
    SEQUENCE_OPTIMIZATION = "sequence_optimization"
    SCAFFOLD_DESIGN = "scaffold_design"
    MOTIF_SCAFFOLDING = "motif_scaffolding"


class DesignConstraintType(str, Enum):
    """Types of constraints for protein design."""

    FIXED_RESIDUES = "fixed_residues"
    SECONDARY_STRUCTURE = "secondary_structure"
    CONTACT_MAP = "contact_map"
    BINDING_SITE = "binding_site"
    STABILITY = "stability"
    SOLUBILITY = "solubility"


# ── Design Request / Response ────────────────────────────────────────


class DesignConstraint(BaseModel):
    """A constraint for protein sequence design."""

    constraint_type: DesignConstraintType
    positions: list[int] = Field(default_factory=list, description="Residue positions (1-indexed)")
    values: list[str] = Field(default_factory=list, description="Residue identities or SS types")
    weight: float = Field(default=1.0, ge=0.0, le=10.0, description="Constraint weight")
    description: str = Field(default="")


class TargetProperty(BaseModel):
    """A target property for designed sequences."""

    name: str = Field(..., description="Property name (e.g., 'stability', 'solubility')")
    target_value: float = Field(..., description="Target value for the property")
    weight: float = Field(default=1.0, ge=0.0, le=10.0)
    direction: str = Field(default="maximize", description="maximize or minimize")


class DesignRequest(BaseModel):
    """Request to generate novel protein sequences using ESM-3."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    design_type: DesignType = DesignType.SEQUENCE_GENERATION
    template_sequence: str | None = Field(
        None,
        max_length=2048,
        description="Template/reference sequence for optimization or scaffolding",
    )
    constraints: list[DesignConstraint] = Field(
        default_factory=list,
        description="Design constraints to apply",
    )
    target_properties: list[TargetProperty] = Field(
        default_factory=list,
        description="Target properties for designed sequences",
    )
    num_candidates: int = Field(
        default=10, ge=1, le=100,
        description="Number of candidate sequences to generate",
    )
    temperature: float = Field(
        default=1.0, ge=0.1, le=2.0,
        description="Sampling temperature for sequence generation",
    )
    sequence_length: int | None = Field(
        None, ge=10, le=2048,
        description="Target length for generated sequences (if no template)",
    )


class CandidateSequence(BaseModel):
    """A candidate protein sequence from design."""

    index: int
    sequence: str
    log_likelihood: float = Field(..., description="Log-likelihood from ESM-3")
    perplexity: float = Field(..., description="Sequence perplexity")
    identity_to_template: float | None = Field(
        None, ge=0.0, le=1.0,
        description="Sequence identity to template (if applicable)",
    )
    predicted_plddt: float | None = Field(
        None, ge=0.0, le=100.0,
        description="Predicted pLDDT from ESM-3",
    )
    property_scores: dict[str, float] = Field(
        default_factory=dict,
        description="Predicted property scores (stability, solubility, etc.)",
    )
    constraint_satisfaction: float = Field(
        default=1.0, ge=0.0, le=1.0,
        description="Fraction of constraints satisfied",
    )
    selected: bool = Field(default=False, description="Whether this candidate was selected")


class DesignResponse(BaseModel):
    """Response from protein design job."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    design_type: DesignType
    template_sequence: str | None = None
    num_candidates: int
    candidates: list[CandidateSequence] = Field(default_factory=list)
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


# ── Optimization Request ─────────────────────────────────────────────


class OptimizeRequest(BaseModel):
    """Request to optimize an existing protein sequence."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    sequence: str = Field(..., min_length=10, max_length=2048, description="Sequence to optimize")
    optimization_targets: list[TargetProperty] = Field(
        ..., min_length=1,
        description="Properties to optimize",
    )
    fixed_positions: list[int] = Field(
        default_factory=list,
        description="Positions that must not change (1-indexed)",
    )
    max_mutations: int = Field(
        default=20, ge=1, le=100,
        description="Maximum number of mutations from original",
    )
    num_candidates: int = Field(default=10, ge=1, le=100)


# ── Validation ───────────────────────────────────────────────────────


class ValidationCheck(BaseModel):
    """Result of a single validation check."""

    check_name: str
    passed: bool
    score: float = Field(default=0.0)
    details: str = Field(default="")
    threshold: float | None = None


class ValidationResult(BaseModel):
    """Comprehensive validation result for a candidate sequence."""

    candidate_index: int
    sequence: str
    overall_pass: bool
    checks: list[ValidationCheck] = Field(default_factory=list)
    predicted_structure_plddt: float | None = None
    predicted_solubility: float | None = None
    predicted_stability_ddg: float | None = None
    aggregation_propensity: float | None = None
    immunogenicity_score: float | None = None


class ValidationResponse(BaseModel):
    """Response from validation of design candidates."""

    job_id: uuid.UUID
    validation_results: list[ValidationResult] = Field(default_factory=list)
    num_passed: int = 0
    num_failed: int = 0
    status: str
    error_message: str | None = None


# ── Selection ────────────────────────────────────────────────────────


class SelectCandidatesRequest(BaseModel):
    """Request to select specific candidates from a design job."""

    candidate_indices: list[int] = Field(
        ..., min_length=1,
        description="Indices of candidates to select",
    )
    notes: str = Field(default="", description="Selection rationale")


class DesignListResponse(BaseModel):
    """Paginated list of design jobs."""

    items: list[DesignResponse]
    total: int
    page: int = 1
    page_size: int = 20
