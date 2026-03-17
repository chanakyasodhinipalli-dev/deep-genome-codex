"""Pydantic v2 schemas for the HITRUST CSF compliance service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────


class HITRUSTControlStatus(str, Enum):
    """Status of an individual HITRUST CSF control mapping."""

    NOT_ASSESSED = "not_assessed"
    IN_PROGRESS = "in_progress"
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PARTIALLY_COMPLIANT = "partially_compliant"
    NOT_APPLICABLE = "not_applicable"


class MaturityLevel(str, Enum):
    """HITRUST CSF maturity levels (PRISMA-based)."""

    LEVEL_1_POLICY = "1_policy"
    LEVEL_2_PROCEDURE = "2_procedure"
    LEVEL_3_IMPLEMENTED = "3_implemented"
    LEVEL_4_MEASURED = "4_measured"
    LEVEL_5_MANAGED = "5_managed"


class AssessmentType(str, Enum):
    """HITRUST assessment types."""

    E1 = "e1"  # essentials 1-year
    I1 = "i1"  # implemented 1-year
    R2 = "r2"  # risk-based 2-year


class AssessmentStatus(str, Enum):
    """Assessment lifecycle statuses."""

    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    UNDER_REVIEW = "under_review"
    SUBMITTED = "submitted"
    CERTIFIED = "certified"
    EXPIRED = "expired"


class GapSeverity(str, Enum):
    """Severity of a compliance gap."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EvidenceType(str, Enum):
    """Types of evidence that can be collected."""

    POLICY_DOCUMENT = "policy_document"
    SCREENSHOT = "screenshot"
    LOG_EXPORT = "log_export"
    CONFIGURATION_SNAPSHOT = "configuration_snapshot"
    AUDIT_REPORT = "audit_report"
    TRAINING_RECORD = "training_record"
    VENDOR_ATTESTATION = "vendor_attestation"
    AUTOMATED_SCAN = "automated_scan"


# ── Assessment ────────────────────────────────────────────────────────


class AssessmentCreate(BaseModel):
    """Request to create a HITRUST CSF assessment."""

    assessment_type: AssessmentType = Field(
        ...,
        description="Type of HITRUST assessment (e1, i1, r2)",
    )
    assessor_org: str = Field(
        default="",
        max_length=500,
        description="External assessor organization name",
    )
    assessor_contact_email: str = Field(
        default="",
        max_length=320,
        description="Assessor contact email address",
    )
    target_certification_date: datetime | None = Field(
        default=None,
        description="Target date for achieving certification",
    )
    scope_description: str = Field(
        default="Deep Genome Research SaaS platform - genomic and proteomic data processing",
        max_length=5000,
        description="Description of systems and data in scope",
    )
    facility_count: int = Field(
        default=1,
        ge=1,
        le=100,
        description="Number of facilities in scope",
    )


class AssessmentUpdate(BaseModel):
    """Request to update a HITRUST CSF assessment."""

    status: AssessmentStatus | None = None
    assessor_org: str | None = Field(default=None, max_length=500)
    assessor_contact_email: str | None = Field(default=None, max_length=320)
    target_certification_date: datetime | None = None
    scope_description: str | None = Field(default=None, max_length=5000)
    facility_count: int | None = Field(default=None, ge=1, le=100)


class AssessmentResponse(BaseModel):
    """A HITRUST CSF assessment record."""

    id: uuid.UUID
    org_id: uuid.UUID
    assessment_type: str
    status: str
    csf_version: str
    assessor_org: str
    assessor_contact_email: str
    scope_description: str
    facility_count: int
    target_certification_date: datetime | None = None
    certification_date: datetime | None = None
    expiry_date: datetime | None = None
    total_controls: int = 0
    assessed_controls: int = 0
    compliant_controls: int = 0
    created_at: datetime
    updated_at: datetime


class AssessmentListResponse(BaseModel):
    """List of HITRUST CSF assessments."""

    items: list[AssessmentResponse]
    total: int


# ── Control Mapping ───────────────────────────────────────────────────


class ControlMappingCreate(BaseModel):
    """Request to create a control mapping within an assessment."""

    domain_id: str = Field(..., max_length=10, description="CSF domain ID (e.g., '01')")
    domain_name: str = Field(..., max_length=200, description="CSF domain name")
    control_ref: str = Field(..., max_length=50, description="Control reference ID (e.g., '01.a')")
    control_name: str = Field(..., max_length=500, description="Control name")
    control_objective: str = Field(..., max_length=5000, description="Control objective description")
    implementation_group: int = Field(default=1, ge=1, le=3, description="Implementation group (1, 2, or 3)")


class ControlMappingUpdate(BaseModel):
    """Request to update a control mapping."""

    status: HITRUSTControlStatus | None = None
    maturity_level: MaturityLevel | None = None
    implementation_notes: str | None = Field(default=None, max_length=10000)
    evidence_description: str | None = Field(default=None, max_length=5000)
    remediation_deadline: datetime | None = None
    assigned_to: str | None = Field(default=None, max_length=320)
    risk_score: float | None = Field(default=None, ge=0.0, le=100.0)


class ControlMappingResponse(BaseModel):
    """A control mapping record within an assessment."""

    id: uuid.UUID
    assessment_id: uuid.UUID
    org_id: uuid.UUID
    domain_id: str
    domain_name: str
    control_ref: str
    control_name: str
    control_objective: str
    implementation_group: int
    status: str
    maturity_level: str | None = None
    implementation_notes: str | None = None
    evidence_description: str | None = None
    evidence_artifacts: list[dict] | None = None
    remediation_deadline: datetime | None = None
    assigned_to: str | None = None
    risk_score: float | None = None
    created_at: datetime
    updated_at: datetime


class ControlMappingListResponse(BaseModel):
    """Paginated list of control mappings."""

    items: list[ControlMappingResponse]
    total: int
    page: int
    page_size: int


# ── Compliance Dashboard ──────────────────────────────────────────────


class ControlsByStatus(BaseModel):
    """Count of controls grouped by status."""

    not_assessed: int = 0
    in_progress: int = 0
    compliant: int = 0
    non_compliant: int = 0
    partially_compliant: int = 0
    not_applicable: int = 0


class MaturityDistribution(BaseModel):
    """Count of controls grouped by maturity level."""

    level_1_policy: int = 0
    level_2_procedure: int = 0
    level_3_implemented: int = 0
    level_4_measured: int = 0
    level_5_managed: int = 0
    unassessed: int = 0


class ComplianceDashboard(BaseModel):
    """Aggregated HITRUST compliance dashboard."""

    org_id: uuid.UUID
    assessment_id: uuid.UUID | None = None
    assessment_type: str | None = None
    csf_version: str
    overall_score: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        description="Weighted compliance score (0-100)",
    )
    controls_by_status: ControlsByStatus
    maturity_distribution: MaturityDistribution
    gaps_count: int = Field(default=0, description="Total non-compliant or partially compliant controls")
    critical_gaps: int = Field(default=0, description="Controls with risk_score >= 80")
    total_controls: int = 0
    assessed_controls: int = 0
    domains_summary: list[DomainSummary] = Field(default_factory=list)
    last_updated_at: datetime


class DomainSummary(BaseModel):
    """Summary of a single CSF domain."""

    domain_id: str
    domain_name: str
    total_controls: int
    compliant_controls: int
    non_compliant_controls: int
    compliance_percentage: float = Field(ge=0.0, le=100.0)


# Rebuild ComplianceDashboard to resolve forward reference
ComplianceDashboard.model_rebuild()


# ── Remediation Plan ──────────────────────────────────────────────────


class RemediationPlanEntry(BaseModel):
    """A single remediation item for a non-compliant control."""

    control_mapping_id: uuid.UUID
    domain_id: str
    domain_name: str
    control_ref: str
    control_name: str
    current_status: str
    current_maturity: str | None = None
    target_maturity: str
    gap_severity: str
    risk_score: float | None = None
    remediation_deadline: datetime | None = None
    assigned_to: str | None = None
    recommended_actions: list[str]
    estimated_effort_hours: int
    days_until_deadline: int | None = None


class RemediationPlanResponse(BaseModel):
    """Complete remediation plan for an organization."""

    org_id: uuid.UUID
    assessment_id: uuid.UUID | None = None
    total_items: int
    critical_items: int
    high_items: int
    medium_items: int
    low_items: int
    total_estimated_hours: int
    entries: list[RemediationPlanEntry]
    generated_at: datetime


# ── Evidence Collection ───────────────────────────────────────────────


class EvidenceCollectionRequest(BaseModel):
    """Request to collect evidence for a control mapping."""

    evidence_type: EvidenceType = Field(
        ...,
        description="Type of evidence to collect",
    )
    source_system: str = Field(
        default="platform",
        max_length=200,
        description="Source system for evidence (e.g., 'aws_cloudtrail', 'platform', 'manual')",
    )
    description: str = Field(
        ...,
        min_length=5,
        max_length=5000,
        description="Description of the evidence being collected",
    )
    collector_email: str = Field(
        ...,
        max_length=320,
        description="Email of the person collecting the evidence",
    )
    artifact_url: str | None = Field(
        default=None,
        max_length=2000,
        description="URL or S3 key of the evidence artifact",
    )


class EvidenceCollectionResponse(BaseModel):
    """Response after collecting evidence for a control."""

    id: uuid.UUID
    control_mapping_id: uuid.UUID
    evidence_type: str
    source_system: str
    description: str
    collector_email: str
    artifact_url: str | None = None
    collection_status: str = "collected"
    validation_status: str = "pending_review"
    collected_at: datetime
    auto_collected: bool = False


# ── Gap Analysis ──────────────────────────────────────────────────────


class GapAnalysisEntry(BaseModel):
    """A single gap identified in the assessment."""

    control_mapping_id: uuid.UUID
    domain_id: str
    domain_name: str
    control_ref: str
    control_name: str
    current_status: str
    current_maturity: str | None = None
    required_maturity: str
    gap_severity: str
    risk_score: float | None = None
    gap_description: str
    regulatory_references: list[str]
    impact_if_unresolved: str


class GapAnalysisResponse(BaseModel):
    """Complete gap analysis for an assessment."""

    org_id: uuid.UUID
    assessment_id: uuid.UUID | None = None
    csf_version: str
    total_gaps: int
    critical_gaps: int
    high_gaps: int
    medium_gaps: int
    low_gaps: int
    overall_risk_rating: str
    entries: list[GapAnalysisEntry]
    analyzed_at: datetime


# ── Compliance Report ─────────────────────────────────────────────────


class ReportSection(BaseModel):
    """A section within the compliance report."""

    section_title: str
    section_content: str
    controls_referenced: list[str] = Field(default_factory=list)


class HITRUSTComplianceReport(BaseModel):
    """Full HITRUST CSF compliance report."""

    id: uuid.UUID
    org_id: uuid.UUID
    assessment_id: uuid.UUID | None = None
    report_title: str
    csf_version: str
    assessment_type: str | None = None
    overall_score: float
    overall_status: str
    executive_summary: str
    scope_description: str
    methodology: str
    sections: list[ReportSection]
    domains_summary: list[DomainSummary]
    total_controls: int
    compliant_controls: int
    non_compliant_controls: int
    partially_compliant_controls: int
    not_assessed_controls: int
    critical_findings: list[str]
    recommendations: list[str]
    generated_at: datetime
    generated_by: str
