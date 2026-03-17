"""Federated Learning service business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from fastapi import HTTPException, status
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    Uuid,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base

from .aggregation import (
    AggregatedWeights,
    FedMedian,
    FedProx,
    FederatedAveraging,
    ModelUpdateData,
    SecureAggregator,
)
from .config import FederatedLearningSettings
from .privacy import DifferentialPrivacyEngine
from .schemas import (
    AggregatedModelResponse,
    AggregationStrategy,
    FLJobCreate,
    FLJobListResponse,
    FLJobResponse,
    FLJobStatus,
    FLJobUpdate,
    FLMetricsSummary,
    ModelUpdate,
    ParticipantEnroll,
    ParticipantListResponse,
    ParticipantResponse,
    ParticipantStatus,
    PrivacyBudgetResponse,
    RoundListResponse,
    RoundPhase,
    RoundStatus,
)

logger = structlog.get_logger(__name__)


# ── ORM Models ───────────────────────────────────────────────────────


class FLJob(Base):
    """A federated learning job."""

    __tablename__ = "fl_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_type: Mapped[str] = mapped_column(String(50), nullable=False)
    base_model_uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    aggregation_strategy: Mapped[str] = mapped_column(String(50), nullable=False, default="fedavg")
    dp_epsilon: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    dp_delta: Mapped[float] = mapped_column(Float, nullable=False, default=1e-5)
    secure_aggregation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    min_participants: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    current_round: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created")
    participant_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hyperparameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    global_model_uri: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FLParticipant(Base):
    """A participant enrolled in a federated learning job."""

    __tablename__ = "fl_participants"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    local_dataset_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    local_sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    data_use_agreement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="enrolled")
    rounds_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FLRound(Base):
    """A training round in a federated learning job."""

    __tablename__ = "fl_rounds"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    participating_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submitted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    aggregation_method: Mapped[str] = mapped_column(String(50), nullable=False)
    round_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    phase: Mapped[str] = mapped_column(String(30), nullable=False, default="distributing")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FLModelUpdate(Base):
    """A model update submitted by a participant for a specific round."""

    __tablename__ = "fl_model_updates"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    model_weights_uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    local_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    local_sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


class FLAggregatedModel(Base):
    """An aggregated global model produced after a round."""

    __tablename__ = "fl_aggregated_models"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    global_model_uri: Mapped[str] = mapped_column(String(1024), nullable=False)
    aggregation_strategy: Mapped[str] = mapped_column(String(50), nullable=False)
    participant_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    global_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


# ── Service ──────────────────────────────────────────────────────────


class FederatedLearningService:
    """Manages the full lifecycle of federated learning jobs."""

    def __init__(self, settings: FederatedLearningSettings) -> None:
        self.settings = settings
        self._supported_types = [
            t.strip() for t in settings.fl_supported_model_types.split(",")
        ]

    # ── Helpers ───────────────────────────────────────────────────────

    async def _get_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FLJob:
        """Fetch a job or raise 404."""
        result = await db.execute(
            select(FLJob).where(FLJob.id == job_id, FLJob.org_id == org_id)
        )
        job = result.scalar_one_or_none()
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Federated learning job {job_id} not found.",
            )
        return job

    def _job_to_response(self, job: FLJob) -> FLJobResponse:
        return FLJobResponse(
            id=job.id,
            org_id=job.org_id,
            name=job.name,
            description=job.description,
            model_type=job.model_type,
            base_model_uri=job.base_model_uri,
            aggregation_strategy=job.aggregation_strategy,
            dp_epsilon=job.dp_epsilon,
            dp_delta=job.dp_delta,
            secure_aggregation=job.secure_aggregation,
            min_participants=job.min_participants,
            max_rounds=job.max_rounds,
            current_round=job.current_round,
            status=FLJobStatus(job.status),
            participant_count=job.participant_count,
            hyperparameters=job.hyperparameters,
            global_model_uri=job.global_model_uri,
            created_by=job.created_by,
            created_at=job.created_at,
            updated_at=job.updated_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
        )

    def _participant_to_response(self, p: FLParticipant) -> ParticipantResponse:
        return ParticipantResponse(
            id=p.id,
            job_id=p.job_id,
            org_id=p.org_id,
            local_dataset_hash=p.local_dataset_hash,
            local_sample_count=p.local_sample_count,
            data_use_agreement_id=p.data_use_agreement_id,
            status=ParticipantStatus(p.status),
            rounds_completed=p.rounds_completed,
            last_update_at=p.last_update_at,
            enrolled_at=p.enrolled_at,
            withdrawn_at=p.withdrawn_at,
        )

    # ── 1. Create Job ────────────────────────────────────────────────

    async def create_job(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: FLJobCreate,
        db: AsyncSession,
    ) -> FLJobResponse:
        """Create a new federated learning job."""
        # Validate model type
        if body.model_type not in self._supported_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported model type '{body.model_type}'. "
                    f"Supported types: {', '.join(self._supported_types)}"
                ),
            )

        # Check org job limit
        count_result = await db.execute(
            select(func.count()).where(
                FLJob.org_id == org_id,
                FLJob.status.notin_(["completed", "cancelled", "failed"]),
            )
        )
        active_count = count_result.scalar_one()
        if active_count >= self.settings.fl_max_jobs_per_org:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Organization has reached the maximum of "
                    f"{self.settings.fl_max_jobs_per_org} active FL jobs."
                ),
            )

        # Validate privacy budget is feasible for the requested rounds
        dp_engine = DifferentialPrivacyEngine(
            epsilon=body.dp_epsilon,
            delta=body.dp_delta,
        )
        sample_rate = 1.0 / max(body.min_participants, 1)
        if not dp_engine.validate_privacy_budget(body.max_rounds, sample_rate):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Privacy budget (epsilon={body.dp_epsilon}) is insufficient for "
                    f"{body.max_rounds} rounds. Increase epsilon or reduce max_rounds."
                ),
            )

        job = FLJob(
            org_id=org_id,
            name=body.name,
            description=body.description,
            model_type=body.model_type,
            base_model_uri=body.base_model_uri,
            aggregation_strategy=body.aggregation_strategy.value,
            dp_epsilon=body.dp_epsilon,
            dp_delta=body.dp_delta,
            secure_aggregation=body.secure_aggregation,
            min_participants=body.min_participants,
            max_rounds=body.max_rounds,
            current_round=0,
            status=FLJobStatus.CREATED.value,
            participant_count=0,
            hyperparameters=body.hyperparameters,
            created_by=user_id,
        )
        db.add(job)
        await db.flush()

        logger.info(
            "fl_job_created",
            org_id=str(org_id),
            job_id=str(job.id),
            model_type=body.model_type,
            aggregation_strategy=body.aggregation_strategy.value,
            dp_epsilon=body.dp_epsilon,
            max_rounds=body.max_rounds,
        )

        return self._job_to_response(job)

    # ── 2. List Jobs ─────────────────────────────────────────────────

    async def list_jobs(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> FLJobListResponse:
        """List federated learning jobs for the organization."""
        query = select(FLJob).where(FLJob.org_id == org_id)

        if status_filter:
            query = query.where(FLJob.status == status_filter)

        count_query = select(func.count()).select_from(query.subquery())
        count_result = await db.execute(count_query)
        total = count_result.scalar_one()

        offset = (page - 1) * page_size
        query = query.order_by(FLJob.created_at.desc()).offset(offset).limit(page_size)
        result = await db.execute(query)
        jobs = result.scalars().all()

        return FLJobListResponse(
            items=[self._job_to_response(j) for j in jobs],
            total=total,
            page=page,
            page_size=page_size,
        )

    # ── 3. Get Job ───────────────────────────────────────────────────

    async def get_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FLJobResponse:
        """Get a single federated learning job by ID."""
        job = await self._get_job(org_id, job_id, db)
        return self._job_to_response(job)

    # ── 4. Start Job ─────────────────────────────────────────────────

    async def start_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FLJobResponse:
        """Transition a job from CREATED to RECRUITING, then to TRAINING if ready."""
        job = await self._get_job(org_id, job_id, db)

        if job.status not in (FLJobStatus.CREATED.value, FLJobStatus.RECRUITING.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot start job in status '{job.status}'. "
                    f"Job must be in 'created' or 'recruiting' state."
                ),
            )

        # Count active participants
        participant_result = await db.execute(
            select(func.count()).where(
                FLParticipant.job_id == job_id,
                FLParticipant.status.in_(["enrolled", "active"]),
            )
        )
        participant_count = participant_result.scalar_one()

        now = datetime.now(UTC)

        if participant_count < job.min_participants:
            # Move to recruiting state if not enough participants yet
            await db.execute(
                update(FLJob)
                .where(FLJob.id == job_id)
                .values(status=FLJobStatus.RECRUITING.value, updated_at=now)
            )
            await db.flush()

            logger.info(
                "fl_job_recruiting",
                job_id=str(job_id),
                current_participants=participant_count,
                min_required=job.min_participants,
            )

            job = await self._get_job(org_id, job_id, db)
            return self._job_to_response(job)

        # Enough participants: start training
        await db.execute(
            update(FLJob)
            .where(FLJob.id == job_id)
            .values(
                status=FLJobStatus.TRAINING.value,
                started_at=now,
                current_round=1,
                updated_at=now,
            )
        )

        # Mark all enrolled participants as active
        await db.execute(
            update(FLParticipant)
            .where(
                FLParticipant.job_id == job_id,
                FLParticipant.status == ParticipantStatus.ENROLLED.value,
            )
            .values(status=ParticipantStatus.ACTIVE.value)
        )

        # Create the first round
        first_round = FLRound(
            job_id=job_id,
            round_number=1,
            participating_count=participant_count,
            aggregation_method=job.aggregation_strategy,
            phase=RoundPhase.LOCAL_TRAINING.value,
        )
        db.add(first_round)
        await db.flush()

        logger.info(
            "fl_job_started",
            job_id=str(job_id),
            participant_count=participant_count,
            round_number=1,
        )

        job = await self._get_job(org_id, job_id, db)
        return self._job_to_response(job)

    # ── 5. Cancel Job ────────────────────────────────────────────────

    async def cancel_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FLJobResponse:
        """Cancel a running or recruiting federated learning job."""
        job = await self._get_job(org_id, job_id, db)

        terminal_states = {
            FLJobStatus.COMPLETED.value,
            FLJobStatus.CANCELLED.value,
            FLJobStatus.FAILED.value,
        }
        if job.status in terminal_states:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel job in terminal state '{job.status}'.",
            )

        now = datetime.now(UTC)
        await db.execute(
            update(FLJob)
            .where(FLJob.id == job_id)
            .values(
                status=FLJobStatus.CANCELLED.value,
                completed_at=now,
                updated_at=now,
            )
        )

        # Withdraw all active participants
        await db.execute(
            update(FLParticipant)
            .where(
                FLParticipant.job_id == job_id,
                FLParticipant.status.in_(["enrolled", "active", "submitted"]),
            )
            .values(
                status=ParticipantStatus.WITHDRAWN.value,
                withdrawn_at=now,
            )
        )
        await db.flush()

        logger.info(
            "fl_job_cancelled",
            job_id=str(job_id),
            org_id=str(org_id),
            final_round=job.current_round,
        )

        job = await self._get_job(org_id, job_id, db)
        return self._job_to_response(job)

    # ── 6. Enroll Participant ────────────────────────────────────────

    async def enroll_participant(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        body: ParticipantEnroll,
        db: AsyncSession,
    ) -> ParticipantResponse:
        """Enroll an organization as a participant in a federated learning job."""
        job = await self._get_job(org_id, job_id, db)

        if job.status not in (FLJobStatus.CREATED.value, FLJobStatus.RECRUITING.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot enroll participants when job is in '{job.status}' state.",
            )

        # Check for duplicate enrollment
        existing_result = await db.execute(
            select(FLParticipant).where(
                FLParticipant.job_id == job_id,
                FLParticipant.org_id == body.org_id,
                FLParticipant.status != ParticipantStatus.WITHDRAWN.value,
            )
        )
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Organization {body.org_id} is already enrolled in this job.",
            )

        participant = FLParticipant(
            job_id=job_id,
            org_id=body.org_id,
            local_dataset_hash=body.local_dataset_hash,
            local_sample_count=body.local_sample_count,
            data_use_agreement_id=body.data_use_agreement_id,
            status=ParticipantStatus.ENROLLED.value,
        )
        db.add(participant)

        # Increment participant count on the job
        await db.execute(
            update(FLJob)
            .where(FLJob.id == job_id)
            .values(
                participant_count=FLJob.participant_count + 1,
                updated_at=datetime.now(UTC),
            )
        )
        await db.flush()

        logger.info(
            "fl_participant_enrolled",
            job_id=str(job_id),
            participant_id=str(participant.id),
            participant_org_id=str(body.org_id),
            local_sample_count=body.local_sample_count,
            data_use_agreement_id=str(body.data_use_agreement_id),
        )

        return self._participant_to_response(participant)

    # ── 7. List Participants ─────────────────────────────────────────

    async def list_participants(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> ParticipantListResponse:
        """List all participants enrolled in a federated learning job."""
        # Verify job exists and belongs to org
        await self._get_job(org_id, job_id, db)

        result = await db.execute(
            select(FLParticipant)
            .where(FLParticipant.job_id == job_id)
            .order_by(FLParticipant.enrolled_at.asc())
        )
        participants = result.scalars().all()

        return ParticipantListResponse(
            items=[self._participant_to_response(p) for p in participants],
            total=len(participants),
        )

    # ── 8. Withdraw Participant ──────────────────────────────────────

    async def withdraw_participant(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        participant_id: uuid.UUID,
        db: AsyncSession,
    ) -> ParticipantResponse:
        """Remove a participant from a federated learning job."""
        await self._get_job(org_id, job_id, db)

        result = await db.execute(
            select(FLParticipant).where(
                FLParticipant.id == participant_id,
                FLParticipant.job_id == job_id,
            )
        )
        participant = result.scalar_one_or_none()
        if participant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Participant {participant_id} not found in job {job_id}.",
            )

        if participant.status == ParticipantStatus.WITHDRAWN.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Participant has already been withdrawn.",
            )

        now = datetime.now(UTC)
        await db.execute(
            update(FLParticipant)
            .where(FLParticipant.id == participant_id)
            .values(
                status=ParticipantStatus.WITHDRAWN.value,
                withdrawn_at=now,
            )
        )

        # Decrement participant count
        await db.execute(
            update(FLJob)
            .where(FLJob.id == job_id)
            .values(
                participant_count=FLJob.participant_count - 1,
                updated_at=now,
            )
        )
        await db.flush()

        logger.info(
            "fl_participant_withdrawn",
            job_id=str(job_id),
            participant_id=str(participant_id),
            participant_org_id=str(participant.org_id),
        )

        # Re-fetch for updated state
        result = await db.execute(
            select(FLParticipant).where(FLParticipant.id == participant_id)
        )
        participant = result.scalar_one()
        return self._participant_to_response(participant)

    # ── 9. Submit Model Update ───────────────────────────────────────

    async def submit_model_update(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        body: ModelUpdate,
        db: AsyncSession,
    ) -> dict:
        """Submit a local model update for the current round."""
        job = await self._get_job(org_id, job_id, db)

        if job.status != FLJobStatus.TRAINING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot submit updates when job is in '{job.status}' state.",
            )

        # Verify the participant exists and is active
        participant_result = await db.execute(
            select(FLParticipant).where(
                FLParticipant.id == body.participant_id,
                FLParticipant.job_id == job_id,
                FLParticipant.status.in_(["active", "enrolled"]),
            )
        )
        participant = participant_result.scalar_one_or_none()
        if participant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Active participant {body.participant_id} not found in job {job_id}.",
            )

        # Verify round number matches the current round
        if body.round_number != job.current_round:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Round number mismatch: expected {job.current_round}, "
                    f"got {body.round_number}."
                ),
            )

        # Check for duplicate submission for this round
        dup_result = await db.execute(
            select(FLModelUpdate).where(
                FLModelUpdate.job_id == job_id,
                FLModelUpdate.participant_id == body.participant_id,
                FLModelUpdate.round_number == body.round_number,
            )
        )
        duplicate = dup_result.scalar_one_or_none()
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Participant {body.participant_id} has already submitted "
                    f"an update for round {body.round_number}."
                ),
            )

        model_update = FLModelUpdate(
            job_id=job_id,
            participant_id=body.participant_id,
            round_number=body.round_number,
            model_weights_uri=body.model_weights_uri,
            local_metrics=body.local_metrics,
            local_sample_count=body.local_sample_count,
        )
        db.add(model_update)

        # Update participant status
        now = datetime.now(UTC)
        await db.execute(
            update(FLParticipant)
            .where(FLParticipant.id == body.participant_id)
            .values(
                status=ParticipantStatus.SUBMITTED.value,
                last_update_at=now,
            )
        )

        # Update round submitted count
        await db.execute(
            update(FLRound)
            .where(
                FLRound.job_id == job_id,
                FLRound.round_number == body.round_number,
            )
            .values(submitted_count=FLRound.submitted_count + 1)
        )
        await db.flush()

        logger.info(
            "fl_model_update_submitted",
            job_id=str(job_id),
            participant_id=str(body.participant_id),
            round_number=body.round_number,
            local_sample_count=body.local_sample_count,
        )

        return {
            "status": "accepted",
            "job_id": str(job_id),
            "round_number": body.round_number,
            "participant_id": str(body.participant_id),
        }

    # ── 10. Advance Round ────────────────────────────────────────────

    async def advance_round(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FLJobResponse:
        """Aggregate model updates for the current round and advance to the next."""
        job = await self._get_job(org_id, job_id, db)

        if job.status != FLJobStatus.TRAINING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot advance round when job is in '{job.status}' state.",
            )

        current_round = job.current_round

        # Fetch all model updates for the current round
        updates_result = await db.execute(
            select(FLModelUpdate).where(
                FLModelUpdate.job_id == job_id,
                FLModelUpdate.round_number == current_round,
            )
        )
        updates = updates_result.scalars().all()

        if len(updates) < job.min_participants:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Not enough updates for aggregation: "
                    f"{len(updates)} submitted, {job.min_participants} required."
                ),
            )

        # Update job status to aggregating
        now = datetime.now(UTC)
        await db.execute(
            update(FLJob)
            .where(FLJob.id == job_id)
            .values(status=FLJobStatus.AGGREGATING.value, updated_at=now)
        )

        # Update round phase
        await db.execute(
            update(FLRound)
            .where(FLRound.job_id == job_id, FLRound.round_number == current_round)
            .values(phase=RoundPhase.AGGREGATING.value)
        )
        await db.flush()

        # Build ModelUpdateData for the aggregation engine
        # In production the actual weights are loaded from S3;
        # here we aggregate metrics and record the aggregation.
        update_data_list: list[ModelUpdateData] = []
        aggregated_metrics: dict[str, float] = {}
        total_samples = 0

        for u in updates:
            update_data_list.append(
                ModelUpdateData(
                    participant_id=str(u.participant_id),
                    weights=[],  # Weights are stored at model_weights_uri
                    sample_count=u.local_sample_count,
                    metrics=u.local_metrics or {},
                )
            )
            total_samples += u.local_sample_count

            # Weighted metric aggregation
            for key, value in (u.local_metrics or {}).items():
                if isinstance(value, (int, float)):
                    aggregated_metrics.setdefault(key, 0.0)
                    aggregated_metrics[key] += value * u.local_sample_count

        # Finalize weighted averages
        if total_samples > 0:
            for key in aggregated_metrics:
                aggregated_metrics[key] /= total_samples

        # Apply differential privacy noise to aggregated metrics
        dp_engine = DifferentialPrivacyEngine(
            epsilon=job.dp_epsilon,
            delta=job.dp_delta,
        )
        if aggregated_metrics:
            metric_values = list(aggregated_metrics.values())
            noised_values = dp_engine.add_noise_to_gradients([metric_values])[0]
            for idx, key in enumerate(aggregated_metrics):
                aggregated_metrics[key] = noised_values[idx]

        # Determine global model URI for this round
        global_model_uri = (
            f"s3://{self.settings.fl_model_registry_bucket}/"
            f"jobs/{job_id}/rounds/{current_round}/global_model.pt"
        )

        # Record aggregated model
        agg_model = FLAggregatedModel(
            job_id=job_id,
            round_number=current_round,
            global_model_uri=global_model_uri,
            aggregation_strategy=job.aggregation_strategy,
            participant_count=len(updates),
            total_samples=total_samples,
            global_metrics=aggregated_metrics,
        )
        db.add(agg_model)

        # Complete the current round
        await db.execute(
            update(FLRound)
            .where(FLRound.job_id == job_id, FLRound.round_number == current_round)
            .values(
                phase=RoundPhase.COMPLETED.value,
                completed_at=now,
                round_metrics=aggregated_metrics,
            )
        )

        # Update participant rounds_completed and reset status to active
        for u in updates:
            await db.execute(
                update(FLParticipant)
                .where(FLParticipant.id == u.participant_id)
                .values(
                    rounds_completed=FLParticipant.rounds_completed + 1,
                    status=ParticipantStatus.ACTIVE.value,
                )
            )

        # Check convergence: job complete if we've reached max rounds
        # or if loss has plateaued (check last 5 rounds)
        job_completed = current_round >= job.max_rounds
        convergence_detected = False

        if not job_completed and current_round >= 5:
            convergence_detected = await self._check_convergence(job_id, current_round, db)
            if convergence_detected:
                job_completed = True

        # Check privacy budget
        if not job_completed:
            sample_rate = 1.0 / max(len(updates), 1)
            consumed_eps, _ = dp_engine.compute_privacy_spent(
                current_round, sample_rate,
            )
            if consumed_eps >= job.dp_epsilon:
                job_completed = True
                logger.info(
                    "fl_privacy_budget_exhausted",
                    job_id=str(job_id),
                    consumed_epsilon=consumed_eps,
                    budget_epsilon=job.dp_epsilon,
                )

        if job_completed:
            final_status = (
                FLJobStatus.CONVERGED.value if convergence_detected
                else FLJobStatus.COMPLETED.value
            )
            await db.execute(
                update(FLJob)
                .where(FLJob.id == job_id)
                .values(
                    status=final_status,
                    global_model_uri=global_model_uri,
                    completed_at=now,
                    updated_at=now,
                )
            )
        else:
            # Advance to next round
            next_round = current_round + 1
            await db.execute(
                update(FLJob)
                .where(FLJob.id == job_id)
                .values(
                    status=FLJobStatus.TRAINING.value,
                    current_round=next_round,
                    global_model_uri=global_model_uri,
                    updated_at=now,
                )
            )

            # Create next round record
            active_count_result = await db.execute(
                select(func.count()).where(
                    FLParticipant.job_id == job_id,
                    FLParticipant.status == ParticipantStatus.ACTIVE.value,
                )
            )
            active_count = active_count_result.scalar_one()

            next_round_record = FLRound(
                job_id=job_id,
                round_number=next_round,
                participating_count=active_count,
                aggregation_method=job.aggregation_strategy,
                phase=RoundPhase.LOCAL_TRAINING.value,
            )
            db.add(next_round_record)

        await db.flush()

        logger.info(
            "fl_round_advanced",
            job_id=str(job_id),
            completed_round=current_round,
            job_completed=job_completed,
            convergence_detected=convergence_detected,
            total_samples=total_samples,
            participant_count=len(updates),
        )

        job = await self._get_job(org_id, job_id, db)
        return self._job_to_response(job)

    async def _check_convergence(
        self,
        job_id: uuid.UUID,
        current_round: int,
        db: AsyncSession,
    ) -> bool:
        """Detect convergence by checking loss trend over recent rounds.

        Returns True if the loss has not improved by more than 0.1%
        over the last 5 rounds.
        """
        result = await db.execute(
            select(FLRound)
            .where(
                FLRound.job_id == job_id,
                FLRound.round_number > current_round - 5,
                FLRound.round_number <= current_round,
                FLRound.round_metrics.isnot(None),
            )
            .order_by(FLRound.round_number.asc())
        )
        recent_rounds = result.scalars().all()

        if len(recent_rounds) < 5:
            return False

        losses = []
        for r in recent_rounds:
            if r.round_metrics and "loss" in r.round_metrics:
                losses.append(r.round_metrics["loss"])

        if len(losses) < 5:
            return False

        # Check if loss improvement is less than 0.1% over the window
        initial_loss = losses[0]
        final_loss = losses[-1]
        if initial_loss == 0:
            return True

        improvement = abs(initial_loss - final_loss) / abs(initial_loss)
        return improvement < 0.001

    # ── 11. Get Global Model ─────────────────────────────────────────

    async def get_global_model(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> AggregatedModelResponse:
        """Get the latest aggregated global model for a job."""
        job = await self._get_job(org_id, job_id, db)

        result = await db.execute(
            select(FLAggregatedModel)
            .where(FLAggregatedModel.job_id == job_id)
            .order_by(FLAggregatedModel.round_number.desc())
            .limit(1)
        )
        agg_model = result.scalar_one_or_none()

        if agg_model is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No aggregated model available yet. Complete at least one round.",
            )

        return AggregatedModelResponse(
            job_id=job_id,
            round_number=agg_model.round_number,
            global_model_uri=agg_model.global_model_uri,
            aggregation_strategy=agg_model.aggregation_strategy,
            participant_count=agg_model.participant_count,
            total_samples=agg_model.total_samples,
            global_metrics=agg_model.global_metrics,
            created_at=agg_model.created_at,
        )

    # ── 12. Get Privacy Budget ───────────────────────────────────────

    async def get_privacy_budget(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> PrivacyBudgetResponse:
        """Check the remaining differential privacy budget for a job."""
        job = await self._get_job(org_id, job_id, db)

        dp_engine = DifferentialPrivacyEngine(
            epsilon=job.dp_epsilon,
            delta=job.dp_delta,
        )

        # Count active participants for sample rate estimation
        participant_result = await db.execute(
            select(func.count()).where(
                FLParticipant.job_id == job_id,
                FLParticipant.status.in_(["active", "enrolled", "submitted"]),
            )
        )
        active_participants = max(participant_result.scalar_one(), 1)
        sample_rate = 1.0 / active_participants

        consumed_epsilon, consumed_delta = dp_engine.compute_privacy_spent(
            job.current_round, sample_rate,
        )

        remaining_epsilon = max(0.0, job.dp_epsilon - consumed_epsilon)
        remaining_delta = max(0.0, job.dp_delta - consumed_delta)

        # Estimate remaining rounds
        if consumed_epsilon > 0 and job.current_round > 0:
            eps_per_round = consumed_epsilon / job.current_round
            estimated_remaining = int(remaining_epsilon / eps_per_round) if eps_per_round > 0 else 0
        else:
            estimated_remaining = job.max_rounds - job.current_round

        return PrivacyBudgetResponse(
            job_id=job_id,
            total_epsilon=job.dp_epsilon,
            consumed_epsilon=round(consumed_epsilon, 6),
            remaining_epsilon=round(remaining_epsilon, 6),
            total_delta=job.dp_delta,
            consumed_delta=consumed_delta,
            remaining_delta=remaining_delta,
            rounds_completed=job.current_round,
            estimated_rounds_remaining=max(0, estimated_remaining),
        )

    # ── 13. Get Round History ────────────────────────────────────────

    async def get_round_history(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> RoundListResponse:
        """Get metrics and status for all completed rounds."""
        await self._get_job(org_id, job_id, db)

        result = await db.execute(
            select(FLRound)
            .where(FLRound.job_id == job_id)
            .order_by(FLRound.round_number.asc())
        )
        rounds = result.scalars().all()

        items = [
            RoundStatus(
                round_number=r.round_number,
                participating_count=r.participating_count,
                submitted_count=r.submitted_count,
                aggregation_method=r.aggregation_method,
                round_metrics=r.round_metrics,
                started_at=r.started_at,
                completed_at=r.completed_at,
                phase=RoundPhase(r.phase),
            )
            for r in rounds
        ]

        return RoundListResponse(items=items, total=len(items))

    # ── 14. Get Metrics Summary ──────────────────────────────────────

    async def get_metrics_summary(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FLMetricsSummary:
        """Get convergence metrics and per-round training summary."""
        job = await self._get_job(org_id, job_id, db)

        # Fetch all completed rounds with metrics
        result = await db.execute(
            select(FLRound)
            .where(
                FLRound.job_id == job_id,
                FLRound.phase == RoundPhase.COMPLETED.value,
            )
            .order_by(FLRound.round_number.asc())
        )
        completed_rounds = result.scalars().all()

        # Build per-round metrics
        global_metrics_per_round: list[dict] = []
        losses: list[float] = []
        accuracies: list[float] = []
        total_samples_processed = 0

        for r in completed_rounds:
            round_data: dict = {
                "round_number": r.round_number,
                "participating_count": r.participating_count,
                "submitted_count": r.submitted_count,
            }
            if r.round_metrics:
                round_data.update(r.round_metrics)
                if "loss" in r.round_metrics:
                    losses.append(r.round_metrics["loss"])
                if "accuracy" in r.round_metrics:
                    accuracies.append(r.round_metrics["accuracy"])
            global_metrics_per_round.append(round_data)

        # Get total samples from aggregated models
        agg_result = await db.execute(
            select(func.sum(FLAggregatedModel.total_samples)).where(
                FLAggregatedModel.job_id == job_id
            )
        )
        total_samples_processed = agg_result.scalar_one() or 0

        # Compute convergence metrics
        convergence_metrics: dict[str, Any] = {}

        if losses:
            convergence_metrics["loss_trend"] = losses
            convergence_metrics["final_loss"] = losses[-1] if losses else None
            convergence_metrics["best_loss"] = min(losses) if losses else None

            # Rounds since best loss
            best_idx = losses.index(min(losses))
            convergence_metrics["rounds_since_improvement"] = len(losses) - 1 - best_idx

            # Check convergence (loss improvement < 0.1% over last 5 rounds)
            if len(losses) >= 5:
                recent = losses[-5:]
                improvement = abs(recent[0] - recent[-1]) / abs(recent[0]) if recent[0] != 0 else 0
                convergence_metrics["has_converged"] = improvement < 0.001
            else:
                convergence_metrics["has_converged"] = False

        if accuracies:
            convergence_metrics["accuracy_trend"] = accuracies
            convergence_metrics["final_accuracy"] = accuracies[-1]
            convergence_metrics["best_accuracy"] = max(accuracies)

        # Total participants
        participant_result = await db.execute(
            select(func.count()).where(FLParticipant.job_id == job_id)
        )
        total_participants = participant_result.scalar_one()

        return FLMetricsSummary(
            job_id=job_id,
            global_metrics_per_round=global_metrics_per_round,
            convergence_metrics=convergence_metrics,
            total_rounds=len(completed_rounds),
            total_participants=total_participants,
            total_samples_processed=total_samples_processed,
        )
