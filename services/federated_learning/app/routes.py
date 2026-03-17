"""Federated Learning service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .schemas import (
    AggregatedModelResponse,
    FLJobCreate,
    FLJobListResponse,
    FLJobResponse,
    FLJobUpdate,
    FLMetricsSummary,
    ModelUpdate,
    ParticipantEnroll,
    ParticipantListResponse,
    ParticipantResponse,
    PrivacyBudgetResponse,
    RoundListResponse,
)
from .service import FederatedLearningService

router = APIRouter(prefix="/api/v1/federated-learning", tags=["federated-learning"])

_fl_service = FederatedLearningService(settings)


# ── Job CRUD ─────────────────────────────────────────────────────────


@router.post(
    "/jobs",
    response_model=FLJobResponse,
    status_code=201,
)
async def create_job(
    body: FLJobCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FLJobResponse:
    """Create a new federated learning job."""
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _fl_service.create_job(org_id, user_id, body, db)


@router.get(
    "/jobs",
    response_model=FLJobListResponse,
)
async def list_jobs(
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> FLJobListResponse:
    """List federated learning jobs for the organization."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.list_jobs(org_id, db, status_filter, page, page_size)


@router.get(
    "/jobs/{job_id}",
    response_model=FLJobResponse,
)
async def get_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FLJobResponse:
    """Get a federated learning job by ID."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.get_job(org_id, job_id, db)


# ── Job Lifecycle ────────────────────────────────────────────────────


@router.post(
    "/jobs/{job_id}/start",
    response_model=FLJobResponse,
)
async def start_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FLJobResponse:
    """Start a federated learning job (transition to recruiting/training)."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.start_job(org_id, job_id, db)


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=FLJobResponse,
)
async def cancel_job(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FLJobResponse:
    """Cancel a running federated learning job."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.cancel_job(org_id, job_id, db)


# ── Participants ─────────────────────────────────────────────────────


@router.post(
    "/jobs/{job_id}/participants",
    response_model=ParticipantResponse,
    status_code=201,
)
async def enroll_participant(
    job_id: uuid.UUID,
    body: ParticipantEnroll,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParticipantResponse:
    """Enroll an organization as a participant in a federated learning job."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.enroll_participant(org_id, job_id, body, db)


@router.get(
    "/jobs/{job_id}/participants",
    response_model=ParticipantListResponse,
)
async def list_participants(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParticipantListResponse:
    """List all participants enrolled in a federated learning job."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.list_participants(org_id, job_id, db)


@router.delete(
    "/jobs/{job_id}/participants/{participant_id}",
    response_model=ParticipantResponse,
)
async def withdraw_participant(
    job_id: uuid.UUID,
    participant_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ParticipantResponse:
    """Withdraw a participant from a federated learning job."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.withdraw_participant(org_id, job_id, participant_id, db)


# ── Model Updates & Aggregation ──────────────────────────────────────


@router.post(
    "/jobs/{job_id}/updates",
)
async def submit_model_update(
    job_id: uuid.UUID,
    body: ModelUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Submit a local model update for the current training round."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.submit_model_update(org_id, job_id, body, db)


@router.post(
    "/jobs/{job_id}/advance-round",
    response_model=FLJobResponse,
    dependencies=[require_role("admin", "owner")],
)
async def advance_round(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FLJobResponse:
    """Aggregate updates and advance to the next training round."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.advance_round(org_id, job_id, db)


@router.get(
    "/jobs/{job_id}/global-model",
    response_model=AggregatedModelResponse,
)
async def get_global_model(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AggregatedModelResponse:
    """Download the latest aggregated global model."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.get_global_model(org_id, job_id, db)


# ── Privacy & Metrics ────────────────────────────────────────────────


@router.get(
    "/jobs/{job_id}/privacy-budget",
    response_model=PrivacyBudgetResponse,
)
async def get_privacy_budget(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PrivacyBudgetResponse:
    """Check remaining differential privacy budget for a job."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.get_privacy_budget(org_id, job_id, db)


@router.get(
    "/jobs/{job_id}/rounds",
    response_model=RoundListResponse,
)
async def get_round_history(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoundListResponse:
    """Get metrics for all completed training rounds."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.get_round_history(org_id, job_id, db)


@router.get(
    "/jobs/{job_id}/metrics",
    response_model=FLMetricsSummary,
)
async def get_metrics_summary(
    job_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FLMetricsSummary:
    """Get convergence metrics and training summary charts data."""
    org_id = uuid.UUID(user.org_id)
    return await _fl_service.get_metrics_summary(org_id, job_id, db)
