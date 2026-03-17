"""HITRUST CSF compliance service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .schemas import (
    AssessmentCreate,
    AssessmentResponse,
    AssessmentUpdate,
    ComplianceDashboard,
    ControlMappingListResponse,
    ControlMappingResponse,
    ControlMappingUpdate,
    EvidenceCollectionRequest,
    EvidenceCollectionResponse,
    GapAnalysisResponse,
    HITRUSTComplianceReport,
    RemediationPlanResponse,
)
from .service import HITRUSTService

router = APIRouter(prefix="/api/v1/hitrust", tags=["hitrust"])

_hitrust_service = HITRUSTService(settings)


# ── Assessment Management ─────────────────────────────────────────────


@router.post(
    "/assessments",
    response_model=AssessmentResponse,
    dependencies=[require_role("admin", "owner")],
)
async def create_assessment(
    body: AssessmentCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssessmentResponse:
    """Create a HITRUST CSF assessment with all 19 domains pre-populated."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.create_assessment(org_id, body, db)


@router.get(
    "/assessments",
    response_model=AssessmentResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_assessment(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssessmentResponse:
    """Get the current HITRUST assessment for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.get_assessment(org_id, db)


@router.put(
    "/assessments",
    response_model=AssessmentResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_assessment(
    body: AssessmentUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssessmentResponse:
    """Update the current HITRUST assessment."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.update_assessment(org_id, body, db)


# ── Control Mapping Management ────────────────────────────────────────


@router.get(
    "/assessments/{assessment_id}/controls",
    response_model=ControlMappingListResponse,
    dependencies=[require_role("admin", "owner")],
)
async def list_control_mappings(
    assessment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    category: str | None = Query(default=None, description="Filter by domain ID (e.g., '01', '12')"),
    status: str | None = Query(default=None, alias="control_status", description="Filter by control status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ControlMappingListResponse:
    """List control mappings for an assessment with optional filtering."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.list_control_mappings(
        org_id=org_id,
        assessment_id=assessment_id,
        db=db,
        category=category,
        control_status=status,
        page=page,
        page_size=page_size,
    )


@router.put(
    "/controls/{mapping_id}",
    response_model=ControlMappingResponse,
    dependencies=[require_role("admin", "owner")],
)
async def update_control_mapping(
    mapping_id: uuid.UUID,
    body: ControlMappingUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ControlMappingResponse:
    """Update an individual HITRUST control mapping."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.update_control_mapping(org_id, mapping_id, body, db)


# ── Compliance Dashboard ──────────────────────────────────────────────


@router.get(
    "/dashboard",
    response_model=ComplianceDashboard,
    dependencies=[require_role("admin", "owner")],
)
async def get_compliance_dashboard(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ComplianceDashboard:
    """Get the HITRUST compliance dashboard with aggregated statistics."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.get_compliance_dashboard(org_id, db)


# ── Remediation Plan ─────────────────────────────────────────────────


@router.get(
    "/remediation-plan",
    response_model=RemediationPlanResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_remediation_plan(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RemediationPlanResponse:
    """Get the remediation plan for non-compliant controls."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.get_remediation_plan(org_id, db)


# ── Compliance Report ─────────────────────────────────────────────────


@router.post(
    "/reports/generate",
    response_model=HITRUSTComplianceReport,
    dependencies=[require_role("admin", "owner")],
)
async def generate_compliance_report(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HITRUSTComplianceReport:
    """Generate a full HITRUST CSF compliance report."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.generate_compliance_report(org_id, db)


# ── Evidence Collection ───────────────────────────────────────────────


@router.post(
    "/controls/{mapping_id}/evidence",
    response_model=EvidenceCollectionResponse,
    dependencies=[require_role("admin", "owner")],
)
async def collect_evidence(
    mapping_id: uuid.UUID,
    body: EvidenceCollectionRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvidenceCollectionResponse:
    """Collect evidence for a specific control mapping."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.collect_evidence(org_id, mapping_id, body, db)


# ── Gap Analysis ──────────────────────────────────────────────────────


@router.get(
    "/gap-analysis",
    response_model=GapAnalysisResponse,
    dependencies=[require_role("admin", "owner")],
)
async def get_gap_analysis(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GapAnalysisResponse:
    """Get a detailed gap analysis with severity ratings."""
    org_id = uuid.UUID(user.org_id)
    return await _hitrust_service.get_gap_analysis(org_id, db)
