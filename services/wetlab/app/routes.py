"""Wet-lab integration service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

from .config import settings
from .schemas import (
    BenchlingSyncResult,
    ExperimentCreate,
    ExperimentListResponse,
    ExperimentResponse,
    ExperimentResults,
    ExperimentStatus,
    ExperimentUpdate,
    PlatformConnection,
    ProtocolDefinition,
    ProtocolValidationResult,
    RobotStatus,
    WetlabPlatformType,
)
from .service import WetlabService

router = APIRouter(prefix="/api/v1/wetlab", tags=["wetlab"])

_wetlab_service = WetlabService(settings)


# ── Platform Connectivity ────────────────────────────────────────────


@router.get(
    "/platforms",
    response_model=list[PlatformConnection],
    summary="List configured lab platforms",
)
async def list_platforms(
    user: JWTPayload = Depends(get_current_user),
) -> list[PlatformConnection]:
    """List all configured laboratory automation platforms with their
    current connectivity status.
    """
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.list_available_platforms(org_id)


@router.get(
    "/platforms/{platform_type}/status",
    response_model=PlatformConnection,
    summary="Check platform connectivity",
)
async def check_platform(
    platform_type: WetlabPlatformType,
    user: JWTPayload = Depends(get_current_user),
) -> PlatformConnection:
    """Check connectivity to a specific lab platform."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.check_platform_connectivity(org_id, platform_type)


# ── Protocol Validation ──────────────────────────────────────────────


@router.post(
    "/protocols/validate",
    response_model=ProtocolValidationResult,
    summary="Validate a protocol for a platform",
)
async def validate_protocol(
    protocol: ProtocolDefinition,
    platform_type: WetlabPlatformType = Query(...),
    user: JWTPayload = Depends(get_current_user),
) -> ProtocolValidationResult:
    """Validate a protocol definition against the capabilities of a
    target platform.
    """
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.validate_protocol(org_id, protocol, platform_type)


# ── Experiment CRUD ──────────────────────────────────────────────────


@router.post(
    "/experiments",
    response_model=ExperimentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new experiment",
)
async def create_experiment(
    body: ExperimentCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Create a new wet-lab experiment with protocol, plate layout,
    and sample manifest.
    """
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _wetlab_service.create_experiment(org_id, user_id, body, db)


@router.get(
    "/experiments",
    response_model=ExperimentListResponse,
    summary="List experiments",
)
async def list_experiments(
    project_id: uuid.UUID = Query(...),
    user: JWTPayload = Depends(get_current_user),
    status_filter: ExperimentStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ExperimentListResponse:
    """List experiments for a project with optional status filtering."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.list_experiments(
        org_id=org_id,
        project_id=project_id,
        db=db,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/experiments/{experiment_id}",
    response_model=ExperimentResponse,
    summary="Get experiment details",
)
async def get_experiment(
    experiment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Retrieve a single experiment by ID."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.get_experiment(org_id, experiment_id, db)


# ── Experiment Execution ─────────────────────────────────────────────


@router.post(
    "/experiments/{experiment_id}/submit",
    response_model=ExperimentResponse,
    summary="Submit experiment to robot",
)
async def submit_experiment(
    experiment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Submit an experiment to its configured robot platform for execution."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.submit_experiment(org_id, experiment_id, db)


@router.post(
    "/experiments/{experiment_id}/cancel",
    response_model=ExperimentResponse,
    summary="Cancel a running experiment",
)
async def cancel_experiment(
    experiment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Cancel a submitted or running experiment."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.cancel_experiment(org_id, experiment_id, db)


@router.get(
    "/experiments/{experiment_id}/status",
    response_model=RobotStatus,
    summary="Get real-time robot status",
)
async def get_experiment_status(
    experiment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RobotStatus:
    """Get real-time execution status from the robot platform."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.get_experiment_status(org_id, experiment_id, db)


@router.get(
    "/experiments/{experiment_id}/results",
    response_model=ExperimentResults,
    summary="Get experiment results",
)
async def get_experiment_results(
    experiment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExperimentResults:
    """Retrieve and parse results from a completed experiment."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.get_experiment_results(org_id, experiment_id, db)


# ── Analysis Linking ─────────────────────────────────────────────────


@router.post(
    "/experiments/{experiment_id}/link-analysis/{analysis_id}",
    response_model=ExperimentResponse,
    summary="Link analysis to experiment",
)
async def link_analysis(
    experiment_id: uuid.UUID,
    analysis_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExperimentResponse:
    """Link wet-lab experiment results to a computational analysis."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.link_analysis(org_id, experiment_id, analysis_id, db)


# ── Benchling Sync ───────────────────────────────────────────────────


@router.post(
    "/experiments/{experiment_id}/sync-benchling",
    response_model=BenchlingSyncResult,
    summary="Sync experiment to Benchling LIMS",
)
async def sync_to_benchling(
    experiment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BenchlingSyncResult:
    """Synchronise experiment data to Benchling LIMS."""
    org_id = uuid.UUID(user.org_id)
    return await _wetlab_service.sync_to_benchling(org_id, experiment_id, db)
