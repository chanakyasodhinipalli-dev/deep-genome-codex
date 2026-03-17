"""Pydantic v2 schemas for the clinical trials integration service."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────


class ClinicalTrialPhase(str, Enum):
    """Standard clinical trial phases."""

    PRECLINICAL = "preclinical"
    PHASE_1 = "phase_1"
    PHASE_1B = "phase_1b"
    PHASE_2 = "phase_2"
    PHASE_2B = "phase_2b"
    PHASE_3 = "phase_3"
    PHASE_4 = "phase_4"


class TrialStatus(str, Enum):
    """Clinical trial lifecycle status."""

    PLANNING = "planning"
    RECRUITING = "recruiting"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    COMPLETED = "completed"
    TERMINATED = "terminated"
    WITHDRAWN = "withdrawn"


class ArmType(str, Enum):
    """Trial arm / cohort types."""

    EXPERIMENTAL = "experimental"
    ACTIVE_COMPARATOR = "active_comparator"
    PLACEBO_COMPARATOR = "placebo_comparator"
    NO_INTERVENTION = "no_intervention"
    OTHER = "other"


class CDISCDomain(str, Enum):
    """CDISC SDTM domains relevant to genomic trials."""

    DM = "DM"  # Demographics
    AE = "AE"  # Adverse Events
    CM = "CM"  # Concomitant Medications
    LB = "LB"  # Laboratory Results
    VS = "VS"  # Vital Signs
    EX = "EX"  # Exposure
    RS = "RS"  # Disease Response
    TR = "TR"  # Tumor Results
    TU = "TU"  # Tumor Identification
    BE = "BE"  # Biospecimen Events
    GF = "GF"  # Genomic Findings
    PF = "PF"  # Protein Findings


class VariantClassification(str, Enum):
    """Clinical variant classification (ACMG/AMP)."""

    PATHOGENIC = "pathogenic"
    LIKELY_PATHOGENIC = "likely_pathogenic"
    UNCERTAIN_SIGNIFICANCE = "uncertain_significance"
    LIKELY_BENIGN = "likely_benign"
    BENIGN = "benign"


# ── Trial CRUD ───────────────────────────────────────────────────────


class TrialCreate(BaseModel):
    """Request body for creating a new clinical trial."""

    project_id: uuid.UUID
    trial_id: str = Field(
        ..., min_length=1, max_length=64,
        description="External trial identifier (e.g., NCT number)",
    )
    title: str = Field(..., min_length=1, max_length=512)
    description: str = Field(default="", max_length=8000)
    phase: ClinicalTrialPhase
    sponsor: str = Field(default="", max_length=256)
    principal_investigator: str = Field(default="", max_length=256)
    start_date: date | None = None
    estimated_end_date: date | None = None
    indication: str = Field(default="", max_length=512, description="Disease or condition")
    target_enrollment: int = Field(default=0, ge=0)
    genomic_data_types: list[str] = Field(
        default_factory=list,
        description="Types of genomic data collected (e.g., WGS, WES, RNA-seq, panel)",
    )
    biomarker_panel: list[str] = Field(
        default_factory=list,
        description="Biomarker genes/analytes in the trial panel",
    )


class TrialUpdate(BaseModel):
    """Fields that may be updated on an existing trial."""

    title: str | None = Field(None, min_length=1, max_length=512)
    description: str | None = Field(None, max_length=8000)
    status: TrialStatus | None = None
    estimated_end_date: date | None = None
    target_enrollment: int | None = Field(None, ge=0)
    genomic_data_types: list[str] | None = None
    biomarker_panel: list[str] | None = None


class TrialResponse(BaseModel):
    """Full trial representation returned by the API."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    trial_id: str
    title: str
    description: str
    phase: ClinicalTrialPhase
    status: TrialStatus
    sponsor: str
    principal_investigator: str
    start_date: date | None = None
    estimated_end_date: date | None = None
    indication: str
    target_enrollment: int
    current_enrollment: int = 0
    genomic_data_types: list[str] = Field(default_factory=list)
    biomarker_panel: list[str] = Field(default_factory=list)
    linked_analyses: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TrialListResponse(BaseModel):
    """Paginated list of trials."""

    items: list[TrialResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


# ── Cohort ───────────────────────────────────────────────────────────


class CohortCreate(BaseModel):
    """Request body for creating a trial cohort."""

    trial_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=256)
    description: str = Field(default="", max_length=4000)
    criteria: dict = Field(
        default_factory=dict,
        description="Inclusion/exclusion criteria as structured data",
    )
    arm_type: ArmType = ArmType.EXPERIMENTAL
    biomarker_criteria: dict = Field(
        default_factory=dict,
        description="Biomarker-based eligibility criteria",
    )
    genomic_inclusion_criteria: dict = Field(
        default_factory=dict,
        description="Genomic variant-based inclusion criteria",
    )


class CohortResponse(BaseModel):
    """Full cohort representation."""

    id: uuid.UUID
    org_id: uuid.UUID
    trial_id: uuid.UUID
    name: str
    description: str
    criteria: dict = Field(default_factory=dict)
    arm_type: ArmType
    biomarker_criteria: dict = Field(default_factory=dict)
    genomic_inclusion_criteria: dict = Field(default_factory=dict)
    patient_count: int = 0
    created_at: datetime
    updated_at: datetime


class CohortListResponse(BaseModel):
    """Paginated list of cohorts."""

    items: list[CohortResponse]
    total: int


# ── FHIR ─────────────────────────────────────────────────────────────


class FHIRPatientSummary(BaseModel):
    """Summarised patient data from a FHIR R4 endpoint."""

    patient_id: str
    demographics: dict = Field(
        default_factory=dict,
        description="Age, gender, ethnicity (de-identified as configured)",
    )
    conditions: list[dict] = Field(
        default_factory=list, description="Active medical conditions"
    )
    medications: list[dict] = Field(
        default_factory=list, description="Active medications"
    )
    observations: list[dict] = Field(
        default_factory=list, description="Lab observations / vitals"
    )
    genomic_data_refs: list[str] = Field(
        default_factory=list,
        description="References to MolecularSequence / DiagnosticReport resources",
    )


class FHIRImportRequest(BaseModel):
    """Request to import patient data from a FHIR endpoint."""

    fhir_endpoint: str = Field(
        default="",
        description="Override FHIR endpoint URL; uses default if empty",
    )
    resource_types: list[str] = Field(
        default_factory=lambda: [
            "Patient", "Condition", "MedicationRequest",
            "Observation", "MolecularSequence", "DiagnosticReport",
        ],
    )
    date_range: dict = Field(
        default_factory=dict,
        description="Date range filter {'start': 'YYYY-MM-DD', 'end': 'YYYY-MM-DD'}",
    )
    cohort_filter: dict = Field(
        default_factory=dict,
        description="Filter criteria to match patients to a cohort",
    )


class FHIRImportResponse(BaseModel):
    """Result of a FHIR data import."""

    imported_count: int
    resource_breakdown: dict[str, int] = Field(
        default_factory=dict,
        description="Count of imported resources by type",
    )
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    import_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    imported_at: datetime


# ── REDCap ───────────────────────────────────────────────────────────


class REDCapImportRequest(BaseModel):
    """Request to import clinical data from REDCap."""

    project_id: str = Field(..., description="REDCap project ID")
    forms: list[str] = Field(
        default_factory=list,
        description="Specific instrument/form names to import (empty = all)",
    )
    events: list[str] = Field(
        default_factory=list,
        description="Specific event names to import (empty = all)",
    )
    filter_logic: str = Field(
        default="",
        description="REDCap filter logic string (e.g., '[age] >= 18')",
    )


class REDCapImportResponse(BaseModel):
    """Result of a REDCap data import."""

    imported_count: int
    form_breakdown: dict[str, int] = Field(
        default_factory=dict,
        description="Count of imported records by form",
    )
    errors: list[str] = Field(default_factory=list)
    import_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    imported_at: datetime


# ── Genomic Biomarkers ───────────────────────────────────────────────


class GenomicBiomarkerResult(BaseModel):
    """A single genomic biomarker measurement for a patient."""

    patient_id: str
    biomarker: str = Field(..., description="Biomarker name or analyte")
    value: float | str = Field(..., description="Measured value")
    unit: str = Field(default="", description="Unit of measurement")
    method: str = Field(default="", description="Assay method (e.g., NGS, qPCR, IHC)")
    gene: str = Field(default="", description="Associated gene symbol")
    variant: str = Field(
        default="",
        description="Variant descriptor (e.g., 'p.V600E', 'c.1799T>A')",
    )
    classification: VariantClassification | None = None


class CohortGenomicSummary(BaseModel):
    """Aggregated genomic analysis of a trial cohort."""

    cohort_id: uuid.UUID
    total_patients: int
    variant_frequencies: dict[str, float] = Field(
        default_factory=dict,
        description="Variant -> frequency across cohort (0.0 to 1.0)",
    )
    biomarker_distributions: dict[str, dict] = Field(
        default_factory=dict,
        description="Biomarker -> {mean, median, std, min, max, n}",
    )
    top_mutated_genes: list[dict] = Field(
        default_factory=list,
        description="Genes ranked by mutation frequency",
    )
    actionable_variants: list[GenomicBiomarkerResult] = Field(
        default_factory=list,
        description="Clinically actionable variants found in the cohort",
    )
    generated_at: datetime


# ── CDISC Validation ─────────────────────────────────────────────────


class CDISCIssue(BaseModel):
    """A single CDISC validation issue."""

    rule_id: str = Field(..., description="CDISC validation rule identifier")
    severity: str = Field(..., description="error, warning, info")
    message: str
    variable: str = Field(default="", description="Affected SDTM variable")
    record_id: str = Field(default="")


class CDISCValidationResult(BaseModel):
    """Outcome of CDISC SDTM/ADaM validation for a trial."""

    dataset: str = Field(..., description="Dataset name being validated")
    domain: CDISCDomain
    issues: list[CDISCIssue] = Field(default_factory=list)
    is_valid: bool
    total_records: int = 0
    validated_at: datetime


class CDISCValidationReport(BaseModel):
    """Complete CDISC validation report across all domains."""

    trial_id: uuid.UUID
    results: list[CDISCValidationResult] = Field(default_factory=list)
    overall_valid: bool
    total_errors: int = 0
    total_warnings: int = 0
    validated_at: datetime


# ── Biomarker Analysis ───────────────────────────────────────────────


class BiomarkerAnalysisResult(BaseModel):
    """Comprehensive biomarker distribution analysis for a trial."""

    trial_id: uuid.UUID
    total_patients: int
    biomarker_summaries: dict[str, dict] = Field(
        default_factory=dict,
        description="Biomarker -> distribution summary",
    )
    stratification_by_arm: dict[str, dict] = Field(
        default_factory=dict,
        description="Arm name -> biomarker distributions",
    )
    correlation_matrix: dict[str, dict[str, float]] = Field(
        default_factory=dict,
        description="Pairwise biomarker correlations",
    )
    generated_at: datetime
