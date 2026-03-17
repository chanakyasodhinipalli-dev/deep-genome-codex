"""Pydantic v2 schemas for the Federated Learning service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, computed_field


# ── Enums ─────────────────────────────────────────────────────────────


class FLJobStatus(str, Enum):
    """Lifecycle states of a federated learning job."""

    CREATED = "created"
    RECRUITING = "recruiting"
    TRAINING = "training"
    AGGREGATING = "aggregating"
    CONVERGED = "converged"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class AggregationStrategy(str, Enum):
    """Supported aggregation strategies."""

    FEDAVG = "fedavg"
    FEDPROX = "fedprox"
    FEDMEDIAN = "fedmedian"


class ParticipantStatus(str, Enum):
    """Participant lifecycle states."""

    ENROLLED = "enrolled"
    ACTIVE = "active"
    SUBMITTED = "submitted"
    WITHDRAWN = "withdrawn"


class RoundPhase(str, Enum):
    """Phase of a training round."""

    DISTRIBUTING = "distributing"
    LOCAL_TRAINING = "local_training"
    COLLECTING = "collecting"
    AGGREGATING = "aggregating"
    COMPLETED = "completed"


# ── FL Job ────────────────────────────────────────────────────────────


class FLJobCreate(BaseModel):
    """Request to create a federated learning job."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    model_type: str = Field(
        ...,
        max_length=50,
        description="Model architecture: esm2, dnabert2, scbert, or custom",
    )
    base_model_uri: str = Field(
        ...,
        max_length=1024,
        description="S3 URI of the pre-trained base model checkpoint",
    )
    aggregation_strategy: AggregationStrategy = Field(
        default=AggregationStrategy.FEDAVG,
    )
    dp_epsilon: float = Field(
        default=1.0,
        gt=0.0,
        le=100.0,
        description="Differential privacy epsilon (lower = more private)",
    )
    dp_delta: float = Field(
        default=1e-5,
        gt=0.0,
        lt=1.0,
        description="Differential privacy delta",
    )
    secure_aggregation: bool = Field(
        default=True,
        description="Enable cryptographic secure aggregation",
    )
    min_participants: int = Field(
        default=3,
        ge=2,
        le=100,
        description="Minimum participants required to start training",
    )
    max_rounds: int = Field(
        default=100,
        ge=1,
        le=10000,
        description="Maximum number of training rounds",
    )
    hyperparameters: dict | None = Field(
        default=None,
        description="Model-specific hyperparameters (learning_rate, batch_size, etc.)",
    )


class FLJobResponse(BaseModel):
    """Full representation of a federated learning job."""

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str
    model_type: str
    base_model_uri: str
    aggregation_strategy: str
    dp_epsilon: float
    dp_delta: float
    secure_aggregation: bool
    min_participants: int
    max_rounds: int
    current_round: int
    status: FLJobStatus
    participant_count: int
    hyperparameters: dict | None = None
    global_model_uri: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @computed_field
    @property
    def progress_pct(self) -> float:
        """Percentage of training rounds completed."""
        if self.max_rounds == 0:
            return 0.0
        return round((self.current_round / self.max_rounds) * 100.0, 1)


class FLJobUpdate(BaseModel):
    """Request to update a federated learning job."""

    name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    max_rounds: int | None = Field(default=None, ge=1, le=10000)
    dp_epsilon: float | None = Field(default=None, gt=0.0, le=100.0)
    dp_delta: float | None = Field(default=None, gt=0.0, lt=1.0)
    hyperparameters: dict | None = None


class FLJobListResponse(BaseModel):
    """Paginated list of federated learning jobs."""

    items: list[FLJobResponse]
    total: int
    page: int
    page_size: int


# ── Participants ──────────────────────────────────────────────────────


class ParticipantEnroll(BaseModel):
    """Request to enroll an organization as a participant."""

    org_id: uuid.UUID = Field(
        ...,
        description="Organization ID of the participating institution",
    )
    local_dataset_hash: str = Field(
        ...,
        min_length=64,
        max_length=128,
        description="SHA-256 hash of the local training dataset for integrity verification",
    )
    local_sample_count: int = Field(
        ...,
        ge=1,
        description="Number of samples in the local training dataset",
    )
    data_use_agreement_id: uuid.UUID = Field(
        ...,
        description="ID of the signed data use agreement",
    )


class ParticipantResponse(BaseModel):
    """A participant in a federated learning job."""

    id: uuid.UUID
    job_id: uuid.UUID
    org_id: uuid.UUID
    local_dataset_hash: str
    local_sample_count: int
    data_use_agreement_id: uuid.UUID
    status: ParticipantStatus
    rounds_completed: int
    last_update_at: datetime | None = None
    enrolled_at: datetime
    withdrawn_at: datetime | None = None


class ParticipantListResponse(BaseModel):
    """List of participants for a federated learning job."""

    items: list[ParticipantResponse]
    total: int


# ── Rounds ────────────────────────────────────────────────────────────


class RoundStatus(BaseModel):
    """Status and metrics for a single training round."""

    round_number: int
    participating_count: int
    submitted_count: int
    aggregation_method: str
    round_metrics: dict | None = None
    started_at: datetime
    completed_at: datetime | None = None
    phase: RoundPhase


class RoundListResponse(BaseModel):
    """List of training rounds for a federated learning job."""

    items: list[RoundStatus]
    total: int


# ── Model Updates ─────────────────────────────────────────────────────


class ModelUpdate(BaseModel):
    """Submission of a local model update from a participant."""

    participant_id: uuid.UUID = Field(
        ...,
        description="ID of the enrolled participant submitting the update",
    )
    round_number: int = Field(
        ...,
        ge=0,
        description="Round number this update corresponds to",
    )
    model_weights_uri: str = Field(
        ...,
        max_length=1024,
        description="S3 URI of the locally-trained model weights",
    )
    local_metrics: dict = Field(
        default_factory=dict,
        description="Training metrics from local training (loss, accuracy, etc.)",
    )
    local_sample_count: int = Field(
        ...,
        ge=1,
        description="Number of samples used in this local training round",
    )


class AggregatedModelResponse(BaseModel):
    """Response containing the aggregated global model."""

    job_id: uuid.UUID
    round_number: int
    global_model_uri: str
    aggregation_strategy: str
    participant_count: int
    total_samples: int
    global_metrics: dict | None = None
    created_at: datetime


# ── Privacy Budget ────────────────────────────────────────────────────


class PrivacyBudgetResponse(BaseModel):
    """Differential privacy budget tracking for a federated learning job."""

    job_id: uuid.UUID
    total_epsilon: float
    consumed_epsilon: float
    remaining_epsilon: float
    total_delta: float
    consumed_delta: float
    remaining_delta: float
    rounds_completed: int
    estimated_rounds_remaining: int


# ── Metrics Summary ──────────────────────────────────────────────────


class FLMetricsSummary(BaseModel):
    """Convergence metrics and training progress summary."""

    job_id: uuid.UUID
    global_metrics_per_round: list[dict]
    convergence_metrics: dict = Field(
        default_factory=dict,
        description="Convergence indicators: loss_trend, accuracy_trend, "
        "rounds_since_improvement, has_converged",
    )
    total_rounds: int
    total_participants: int
    total_samples_processed: int
