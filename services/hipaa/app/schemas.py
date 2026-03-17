"""Pydantic v2 schemas for the HIPAA compliance service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────


class BAAStatus(str, Enum):
    """BAA agreement statuses."""

    DRAFT = "draft"
    SENT = "sent"
    SIGNED = "signed"
    EXPIRED = "expired"
    REVOKED = "revoked"


class ComplianceLevel(str, Enum):
    """Overall HIPAA compliance levels."""

    COMPLIANT = "compliant"
    PARTIAL = "partial"
    NON_COMPLIANT = "non_compliant"


class PHIDataType(str, Enum):
    """Types of Protected Health Information."""

    GENOMIC = "genomic"
    PROTEOMIC = "proteomic"
    CLINICAL = "clinical"
    DIAGNOSTIC = "diagnostic"
    DEMOGRAPHIC = "demographic"


class BreachSeverity(str, Enum):
    """Breach severity levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ── BAA (Business Associate Agreement) ───────────────────────────────


class BAACreate(BaseModel):
    """Request to create a BAA agreement."""

    covered_entity_name: str = Field(..., min_length=1, max_length=500)
    covered_entity_contact: str = Field(..., max_length=320)
    phi_types_authorized: list[str] = Field(
        default_factory=lambda: ["genomic", "proteomic"],
        description="Types of PHI authorized under the BAA",
    )
    permitted_uses: list[str] = Field(
        default_factory=lambda: ["research", "analysis"],
        description="Permitted uses of PHI",
    )
    encryption_requirements: dict | None = Field(
        default=None,
        description="Custom encryption requirements",
    )
    breach_notification_contact: str | None = Field(
        default=None,
        max_length=320,
        description="Email for breach notifications",
    )
    breach_notification_timeline_hours: int = Field(
        default=24,
        ge=1,
        le=72,
    )


class BAAUpdate(BaseModel):
    """Request to update a BAA agreement."""

    covered_entity_name: str | None = Field(default=None, max_length=500)
    covered_entity_contact: str | None = Field(default=None, max_length=320)
    status: BAAStatus | None = None
    phi_types_authorized: list[str] | None = None
    permitted_uses: list[str] | None = None
    encryption_requirements: dict | None = None
    breach_notification_contact: str | None = None
    breach_notification_timeline_hours: int | None = Field(default=None, ge=1, le=72)
    signed_date: datetime | None = None
    expiry_date: datetime | None = None


class BAAResponse(BaseModel):
    """A BAA agreement record."""

    id: uuid.UUID
    org_id: uuid.UUID
    covered_entity_name: str
    covered_entity_contact: str
    baa_document_s3_key: str | None = None
    signed_date: datetime | None = None
    expiry_date: datetime | None = None
    status: str
    phi_types_authorized: list[str] | None = None
    permitted_uses: list[str] | None = None
    encryption_requirements: dict | None = None
    breach_notification_contact: str | None = None
    breach_notification_timeline_hours: int = 24
    created_at: datetime
    updated_at: datetime


# ── PHI Access ────────────────────────────────────────────────────────


class PHIAccessRequest(BaseModel):
    """Request to record a PHI access event."""

    user_id: uuid.UUID
    action: str = Field(..., max_length=100)
    phi_type: str = Field(..., max_length=100)
    resource_type: str = Field(..., max_length=100)
    resource_id: str = Field(..., max_length=255)
    access_reason: str = Field(..., max_length=2000)
    data_classification: str = Field(default="restricted", max_length=50)
    ip_address: str | None = Field(default=None, max_length=45)
    user_agent: str | None = None


class PHIAccessLogEntry(BaseModel):
    """A PHI access log entry."""

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    action: str
    phi_type: str
    resource_type: str
    resource_id: str
    access_reason: str
    data_classification: str
    ip_address: str | None = None
    user_agent: str | None = None
    encryption_used: bool = True
    cmk_key_id: str | None = None
    created_at: datetime


class PHIAccessLogResponse(BaseModel):
    """Paginated PHI access log."""

    items: list[PHIAccessLogEntry]
    total: int
    page: int
    page_size: int


# ── Compliance Status ─────────────────────────────────────────────────


class ComplianceCheck(BaseModel):
    """A single compliance requirement check."""

    requirement: str
    description: str
    status: str = Field(..., description="pass, fail, or warning")
    details: str | None = None
    last_checked_at: datetime


class HIPAAComplianceStatus(BaseModel):
    """Overall HIPAA compliance status for an organization."""

    org_id: uuid.UUID
    overall_status: ComplianceLevel
    hipaa_mode_enabled: bool
    baa_status: str | None = None
    encryption_status: str
    audit_logging_status: str
    access_control_status: str
    checks: list[ComplianceCheck]
    last_assessment_at: datetime
    next_assessment_at: datetime | None = None


# ── Encryption ────────────────────────────────────────────────────────


class EncryptionKeyInfo(BaseModel):
    """Encryption key status information."""

    org_id: uuid.UUID
    cmk_arn: str | None = None
    cmk_key_id: str | None = None
    cmk_status: str = Field(default="not_configured", description="active, rotating, disabled, not_configured")
    cmk_creation_date: datetime | None = None
    cmk_last_rotated: datetime | None = None
    phi_encryption_enabled: bool
    encryption_algorithm: str = "AES-256-GCM"
    data_key_count: int = 0


# ── PHI Data Inventory ───────────────────────────────────────────────


class PHIDataCategory(BaseModel):
    """A category of PHI data stored for the organization."""

    data_type: str
    record_count: int
    storage_location: str
    encryption_status: str
    retention_days: int
    last_accessed_at: datetime | None = None
    classification: str = "restricted"


class PHIDataInventoryResponse(BaseModel):
    """Inventory of PHI data for an organization."""

    org_id: uuid.UUID
    total_phi_records: int
    categories: list[PHIDataCategory]
    last_inventory_at: datetime
    storage_encrypted: bool = True
    transit_encrypted: bool = True


# ── Breach Reporting ──────────────────────────────────────────────────


class BreachReportRequest(BaseModel):
    """Request to report a potential PHI breach."""

    description: str = Field(..., min_length=10, max_length=5000)
    severity: BreachSeverity
    phi_types_affected: list[str] = Field(..., min_length=1)
    estimated_records_affected: int = Field(..., ge=0)
    discovery_date: datetime
    reporter_name: str = Field(..., max_length=255)
    reporter_email: str = Field(..., max_length=320)
    containment_actions: str | None = Field(default=None, max_length=5000)
    root_cause: str | None = Field(default=None, max_length=2000)


class BreachReportResponse(BaseModel):
    """Response after filing a breach report."""

    id: uuid.UUID
    org_id: uuid.UUID
    severity: str
    status: str = "reported"
    incident_number: str
    phi_types_affected: list[str]
    estimated_records_affected: int
    notification_deadline: datetime
    hhs_reporting_required: bool
    created_at: datetime
    next_steps: list[str] = Field(default_factory=list)
