"""Input/output Pydantic models for clinical data tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── FHIR Patient Query ──────────────────────────────────────────────────────

class QueryFHIRPatientsInput(BaseModel):
    endpoint: str = Field(
        ..., min_length=1,
        description="FHIR R4 server base URL (e.g. https://fhir.example.org/r4)",
    )
    search_params: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "FHIR search parameters: name, birthdate, identifier, gender, "
            "_count, _offset, etc."
        ),
    )


class PatientDemographics(BaseModel):
    resource_id: str = Field(..., description="FHIR Patient resource ID")
    identifier: str = Field("", description="Primary patient identifier (MRN)")
    family_name: str = Field("")
    given_name: str = Field("")
    birth_date: str = Field("", description="Date of birth (YYYY-MM-DD)")
    gender: str = Field("", description="male, female, other, unknown")
    active: bool = Field(True)
    address_city: str = Field("")
    address_state: str = Field("")
    address_country: str = Field("")
    phone: str = Field("")
    email: str = Field("")


class QueryFHIRPatientsResult(BaseModel):
    total: int = Field(..., ge=0, description="Total matching patients")
    patients: list[PatientDemographics] = Field(default_factory=list)
    next_link: str = Field("", description="FHIR pagination next link")


# ── Patient Genomic Data ────────────────────────────────────────────────────

class GetPatientGenomicDataInput(BaseModel):
    endpoint: str = Field(
        ..., min_length=1,
        description="FHIR R4 server base URL",
    )
    patient_id: str = Field(
        ..., min_length=1,
        description="FHIR Patient resource ID",
    )


class MolecularSequenceResource(BaseModel):
    resource_id: str = Field(...)
    type: str = Field("", description="dna, rna, aa")
    coordinate_system: int = Field(0, description="0-based or 1-based")
    reference_seq_id: str = Field("", description="Reference sequence identifier")
    chromosome: str = Field("")
    window_start: int = Field(0, ge=0)
    window_end: int = Field(0, ge=0)
    observed_seq: str = Field("")
    quality_score: float = Field(0.0, ge=0)


class GenomicVariant(BaseModel):
    variant_id: str = Field("")
    gene_symbol: str = Field("")
    hgvs: str = Field("", description="HGVS notation")
    significance: str = Field("", description="pathogenic, likely_pathogenic, benign, etc.")
    zygosity: str = Field("", description="heterozygous, homozygous")
    allele_frequency: float = Field(0.0, ge=0, le=1)


class DiagnosticReportResource(BaseModel):
    resource_id: str = Field(...)
    status: str = Field("", description="registered, partial, preliminary, final")
    category: str = Field("", description="Report category (e.g. GE for genetics)")
    issued: str = Field("", description="Report issue date")
    conclusion: str = Field("")
    variants: list[GenomicVariant] = Field(default_factory=list)
    performing_lab: str = Field("")


class GetPatientGenomicDataResult(BaseModel):
    patient_id: str
    molecular_sequences: list[MolecularSequenceResource] = Field(default_factory=list)
    diagnostic_reports: list[DiagnosticReportResource] = Field(default_factory=list)
    n_variants_total: int = Field(0, ge=0)


# ── REDCap Export ───────────────────────────────────────────────────────────

class ExportREDCapRecordsInput(BaseModel):
    api_url: str = Field(
        ..., min_length=1,
        description="REDCap API endpoint URL",
    )
    token: str = Field(
        ..., min_length=1,
        description="REDCap API token for authentication",
    )
    project_id: str = Field("", description="REDCap project ID (optional if token is project-scoped)")
    forms: list[str] = Field(
        default_factory=list,
        description="Instrument/form names to export (empty = all forms)",
    )
    events: list[str] = Field(
        default_factory=list,
        description="Event names for longitudinal projects (empty = all events)",
    )
    filter_logic: str = Field(
        "",
        description="REDCap filter logic expression (e.g. [age] > 18)",
    )


class ExportREDCapRecordsResult(BaseModel):
    n_records: int = Field(..., ge=0)
    n_fields: int = Field(..., ge=0)
    forms_exported: list[str] = Field(default_factory=list)
    records: list[dict] = Field(
        default_factory=list,
        description="Exported records as list of field-value dictionaries",
    )
    metadata: dict = Field(
        default_factory=dict,
        description="Project metadata (name, created, etc.)",
    )


# ── CDISC SDTM Validation ──────────────────────────────────────────────────

class ValidateCDISCSDTMInput(BaseModel):
    dataset: list[dict] = Field(
        ..., min_length=1,
        description="Dataset rows as list of dictionaries with SDTM variable names",
    )
    domain: str = Field(
        ..., min_length=2, max_length=4,
        description="SDTM domain code: DM, AE, LB, CM, EX, VS, MH, etc.",
    )


class ValidationIssue(BaseModel):
    severity: str = Field(..., description="ERROR, WARNING, or INFO")
    rule_id: str = Field("", description="Validation rule identifier")
    variable: str = Field("", description="Variable that triggered the issue")
    row: int = Field(0, ge=0, description="Row number (0 = header/general)")
    message: str = Field(...)


class ValidateCDISCSDTMResult(BaseModel):
    domain: str
    n_records: int = Field(..., ge=0)
    n_variables: int = Field(..., ge=0)
    validation_results: list[ValidationIssue] = Field(default_factory=list)
    n_errors: int = Field(0, ge=0)
    n_warnings: int = Field(0, ge=0)
    n_info: int = Field(0, ge=0)
    is_compliant: bool = Field(
        ...,
        description="True if no ERROR-level issues found",
    )


# ── Biomarker Analysis ──────────────────────────────────────────────────────

class AnalyzeBiomarkersInput(BaseModel):
    cohort_data: list[dict] = Field(
        ..., min_length=1,
        description="Patient-level data with biomarker measurements and grouping variables",
    )
    biomarker_panel: list[str] = Field(
        ..., min_length=1,
        description="List of biomarker variable names to analyze",
    )


class BiomarkerDistribution(BaseModel):
    biomarker: str
    n_measured: int = Field(..., ge=0)
    mean: float
    median: float
    std: float
    min: float
    max: float
    q25: float
    q75: float
    n_missing: int = Field(0, ge=0)


class StatisticalTest(BaseModel):
    biomarker: str
    test_name: str = Field(..., description="e.g. t-test, ANOVA, Kruskal-Wallis")
    statistic: float
    p_value: float = Field(..., ge=0)
    significant: bool = Field(..., description="p < 0.05")
    groups_compared: list[str] = Field(default_factory=list)


class StratificationResult(BaseModel):
    biomarker: str
    group: str
    n_patients: int = Field(..., ge=0)
    mean: float
    median: float
    std: float


class AnalyzeBiomarkersResult(BaseModel):
    distributions: list[BiomarkerDistribution] = Field(default_factory=list)
    statistical_tests: list[StatisticalTest] = Field(default_factory=list)
    stratification_results: list[StratificationResult] = Field(default_factory=list)
    n_patients: int = Field(..., ge=0)


# ── Variant-to-Clinical Mapping ─────────────────────────────────────────────

class VariantInput(BaseModel):
    chromosome: str = Field(...)
    position: int = Field(..., ge=0)
    reference: str = Field(..., min_length=1)
    alternate: str = Field(..., min_length=1)
    gene_symbol: str = Field("")


class MapVariantsToClinicalInput(BaseModel):
    variants: list[VariantInput] = Field(
        ..., min_length=1,
        description="Genomic variants to map to clinical significance",
    )
    clinical_database: str = Field(
        "ClinVar",
        description="Clinical database: ClinVar or PharmGKB",
    )


class DrugAnnotation(BaseModel):
    drug_name: str = Field(...)
    interaction_type: str = Field("", description="efficacy, toxicity, dosage, metabolism")
    evidence_level: str = Field("", description="1A, 1B, 2A, 2B, 3, 4")
    phenotype: str = Field("")


class ClinicalAnnotation(BaseModel):
    variant_id: str = Field(...)
    chromosome: str
    position: int = Field(..., ge=0)
    reference: str
    alternate: str
    gene_symbol: str = Field("")
    clinical_significance: str = Field(
        "", description="pathogenic, likely_pathogenic, uncertain, likely_benign, benign",
    )
    review_status: str = Field("", description="ClinVar review status stars")
    condition: str = Field("", description="Associated condition/disease")
    accession: str = Field("", description="ClinVar accession or PharmGKB ID")
    drug_annotations: list[DrugAnnotation] = Field(
        default_factory=list,
        description="Pharmacogenomic drug annotations (PharmGKB)",
    )
    citations: list[str] = Field(default_factory=list, description="PubMed IDs")


class MapVariantsToClinicalResult(BaseModel):
    database: str
    n_variants_queried: int = Field(..., ge=0)
    n_variants_annotated: int = Field(0, ge=0)
    clinical_annotations: list[ClinicalAnnotation] = Field(default_factory=list)
