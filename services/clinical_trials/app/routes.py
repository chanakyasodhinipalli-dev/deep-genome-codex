"""Clinical trials integration service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

from .config import settings
from .schemas import (
    BiomarkerAnalysisResult,
    CDISCValidationReport,
    ClinicalTrialPhase,
    CohortCreate,
    CohortGenomicSummary,
    CohortListResponse,
    CohortResponse,
    FHIRImportRequest,
    FHIRImportResponse,
    REDCapImportRequest,
    REDCapImportResponse,
    TrialCreate,
    TrialListResponse,
    TrialResponse,
    TrialStatus,
    TrialUpdate,
)
from .service import ClinicalTrialService

router = APIRouter(prefix="/api/v1/clinical-trials", tags=["clinical-trials"])

_trial_service = ClinicalTrialService(settings)


# ── Trial CRUD ───────────────────────────────────────────────────────


@router.post(
    "/trials",
    response_model=TrialResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new clinical trial",
)
async def create_trial(
    body: TrialCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrialResponse:
    """Register a new clinical trial with genomic data collection parameters."""
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _trial_service.create_trial(org_id, user_id, body, db)


@router.get(
    "/trials",
    response_model=TrialListResponse,
    summary="List clinical trials",
)
async def list_trials(
    user: JWTPayload = Depends(get_current_user),
    project_id: uuid.UUID | None = Query(default=None),
    phase: ClinicalTrialPhase | None = Query(default=None),
    trial_status: TrialStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> TrialListResponse:
    """List clinical trials with optional filtering."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.list_trials(
        org_id=org_id,
        project_id=project_id,
        db=db,
        phase_filter=phase,
        status_filter=trial_status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/trials/{trial_id}",
    response_model=TrialResponse,
    summary="Get trial details",
)
async def get_trial(
    trial_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrialResponse:
    """Retrieve a single clinical trial by its internal ID."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.get_trial(org_id, trial_id, db)


@router.put(
    "/trials/{trial_id}",
    response_model=TrialResponse,
    summary="Update trial details",
)
async def update_trial(
    trial_id: uuid.UUID,
    body: TrialUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrialResponse:
    """Update mutable fields of a clinical trial."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.update_trial(org_id, trial_id, body, db)


# ── Cohorts ──────────────────────────────────────────────────────────


@router.post(
    "/trials/{trial_id}/cohorts",
    response_model=CohortResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a trial cohort",
)
async def create_cohort(
    trial_id: uuid.UUID,
    body: CohortCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CohortResponse:
    """Create a cohort / treatment arm within a trial."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.create_cohort(org_id, trial_id, body, db)


@router.get(
    "/trials/{trial_id}/cohorts",
    response_model=CohortListResponse,
    summary="List trial cohorts",
)
async def list_cohorts(
    trial_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CohortListResponse:
    """List all cohorts for a trial."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.list_cohorts(org_id, trial_id, db)


# ── Data Import ──────────────────────────────────────────────────────


@router.post(
    "/trials/{trial_id}/import/fhir",
    response_model=FHIRImportResponse,
    summary="Import FHIR data",
)
async def import_fhir_data(
    trial_id: uuid.UUID,
    body: FHIRImportRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FHIRImportResponse:
    """Import patient, genomic, and clinical data from a FHIR R4 endpoint."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.import_fhir_data(org_id, trial_id, body, db)


@router.post(
    "/trials/{trial_id}/import/redcap",
    response_model=REDCapImportResponse,
    summary="Import REDCap data",
)
async def import_redcap_data(
    trial_id: uuid.UUID,
    body: REDCapImportRequest,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> REDCapImportResponse:
    """Import clinical data from a REDCap project."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.import_redcap_data(org_id, trial_id, body, db)


# ── Genomic Analysis ─────────────────────────────────────────────────


@router.get(
    "/trials/{trial_id}/cohorts/{cohort_id}/genomic-summary",
    response_model=CohortGenomicSummary,
    summary="Get cohort genomic summary",
)
async def get_cohort_genomic_summary(
    trial_id: uuid.UUID,
    cohort_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CohortGenomicSummary:
    """Genomic analysis of a cohort: variant frequencies, biomarker
    distributions, top mutated genes.
    """
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.get_cohort_genomic_summary(
        org_id, trial_id, cohort_id, db
    )


@router.get(
    "/trials/{trial_id}/biomarker-analysis",
    response_model=BiomarkerAnalysisResult,
    summary="Get biomarker analysis",
)
async def get_biomarker_analysis(
    trial_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BiomarkerAnalysisResult:
    """Biomarker distribution analysis across all trial cohorts."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.get_biomarker_analysis(org_id, trial_id, db)


# ── CDISC Validation ─────────────────────────────────────────────────


@router.post(
    "/trials/{trial_id}/validate-cdisc",
    response_model=CDISCValidationReport,
    summary="Run CDISC validation",
)
async def validate_cdisc(
    trial_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CDISCValidationReport:
    """Run CDISC SDTM/ADaM validation across all applicable domains."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.validate_cdisc(org_id, trial_id, db)


# ── Genomic Analysis Linking ─────────────────────────────────────────


@router.post(
    "/trials/{trial_id}/link-analysis/{analysis_id}",
    response_model=TrialResponse,
    summary="Link genomic analysis to trial",
)
async def link_genomic_analysis(
    trial_id: uuid.UUID,
    analysis_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrialResponse:
    """Link a computational genomic analysis to this clinical trial."""
    org_id = uuid.UUID(user.org_id)
    return await _trial_service.link_genomic_analysis(
        org_id, trial_id, analysis_id, db
    )
