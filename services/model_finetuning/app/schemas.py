"""Pydantic v2 schemas for the model fine-tuning microservice."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────


class FineTuningJobStatus(str, enum.Enum):
    """Lifecycle statuses for a fine-tuning job."""

    CREATED = "created"
    VALIDATING = "validating"
    VALIDATED = "validated"
    QUEUED = "queued"
    PREPARING = "preparing"
    TRAINING = "training"
    EVALUATING = "evaluating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TargetTask(str, enum.Enum):
    """Supported downstream tasks for fine-tuning."""

    SEQUENCE_CLASSIFICATION = "sequence_classification"
    TOKEN_CLASSIFICATION = "token_classification"
    REGRESSION = "regression"
    GENERATION = "generation"
    VARIANT_EFFECT = "variant_effect"
    CONTACT_PREDICTION = "contact_prediction"
    GENE_EXPRESSION = "gene_expression"


class DatasetFormat(str, enum.Enum):
    """Supported dataset formats."""

    CSV = "csv"
    TSV = "tsv"
    FASTA = "fasta"
    JSONL = "jsonl"
    PARQUET = "parquet"
    H5AD = "h5ad"


# ── Base Model Info ──────────────────────────────────────────────────


class BaseModelInfo(BaseModel):
    """Metadata about a supported base model for fine-tuning."""

    name: str = Field(..., description="Unique model identifier (e.g. esm2-650m).")
    display_name: str = Field(..., description="Human-readable model name.")
    parameters: str = Field(..., description="Number of parameters (e.g. 650M).")
    architecture: str = Field(..., description="Model architecture family.")
    supported_tasks: list[str] = Field(
        ..., description="List of downstream tasks supported by this model."
    )
    default_hyperparameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Recommended default hyperparameters for fine-tuning.",
    )
    max_sequence_length: int = Field(
        ..., description="Maximum input sequence length in tokens."
    )
    description: str = Field("", description="Brief model description.")


class BaseModelListResponse(BaseModel):
    """Response listing all available base models."""

    models: list[BaseModelInfo]


# ── Dataset Validation ───────────────────────────────────────────────


class DatasetValidationRequest(BaseModel):
    """Request to validate a dataset before launching fine-tuning."""

    dataset_uri: str = Field(..., description="S3 URI of the dataset.")
    dataset_format: DatasetFormat = Field(..., description="Format of the dataset.")
    base_model: str = Field(..., description="Target base model identifier.")


class DatasetValidation(BaseModel):
    """Result of dataset validation."""

    valid: bool = Field(..., description="Whether the dataset is valid for training.")
    format: str = Field(..., description="Detected dataset format.")
    num_samples: int = Field(0, description="Number of samples in the dataset.")
    num_features: int = Field(0, description="Number of features per sample.")
    class_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="Class label distribution for classification tasks.",
    )
    avg_sequence_length: float = Field(
        0.0, description="Average sequence length across samples."
    )
    max_sequence_length: int = Field(
        0, description="Maximum sequence length found in dataset."
    )
    dataset_size_gb: float = Field(0.0, description="Dataset size in gigabytes.")
    issues: list[str] = Field(
        default_factory=list,
        description="List of validation issues or warnings.",
    )


# ── Fine-tuning Job ─────────────────────────────────────────────────


class FineTuneJobCreate(BaseModel):
    """Request body to create a new fine-tuning job."""

    name: str = Field(
        ..., min_length=1, max_length=255, description="Human-readable job name."
    )
    description: str = Field(
        "", max_length=2000, description="Job description or research notes."
    )
    base_model: str = Field(
        ..., description="Identifier of the base model to fine-tune."
    )
    target_task: TargetTask = Field(
        ..., description="Downstream task the model will be trained for."
    )
    dataset_uri: str = Field(
        ..., description="S3 URI pointing to the training dataset."
    )
    dataset_format: DatasetFormat = Field(
        ..., description="Format of the training dataset."
    )
    training_config: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional training configuration overrides.",
    )
    validation_split: float = Field(
        0.1, ge=0.0, le=0.5, description="Fraction of data reserved for validation."
    )
    test_split: float = Field(
        0.1, ge=0.0, le=0.5, description="Fraction of data reserved for testing."
    )
    num_epochs: int = Field(
        10, ge=1, le=200, description="Maximum number of training epochs."
    )
    batch_size: int = Field(
        16, ge=1, le=512, description="Training batch size per GPU."
    )
    learning_rate: float = Field(
        5e-5, gt=0, le=1.0, description="Peak learning rate."
    )
    gpu_type: str = Field(
        "a100", description="GPU type for training (a100, h100, a10g)."
    )
    gpu_count: int = Field(
        1, ge=1, le=64, description="Number of GPUs to use."
    )
    early_stopping_patience: int = Field(
        5, ge=0, le=50, description="Epochs to wait for improvement before stopping."
    )
    warmup_steps: int = Field(
        500, ge=0, description="Number of warmup steps for the learning rate scheduler."
    )
    weight_decay: float = Field(
        0.01, ge=0.0, le=1.0, description="L2 weight decay coefficient."
    )
    max_sequence_length: int = Field(
        1024, ge=32, le=8192, description="Maximum token sequence length."
    )
    lora_rank: int = Field(
        16, ge=1, le=256, description="LoRA decomposition rank."
    )
    lora_alpha: float = Field(
        32.0, ge=1.0, le=512.0, description="LoRA scaling alpha."
    )
    use_lora: bool = Field(
        True, description="Whether to use LoRA (low-rank adaptation) for fine-tuning."
    )


class FineTuneJobResponse(BaseModel):
    """Full representation of a fine-tuning job."""

    id: uuid.UUID
    org_id: uuid.UUID
    created_by: uuid.UUID
    name: str
    description: str
    base_model: str
    target_task: str
    dataset_uri: str
    dataset_format: str
    training_config: dict[str, Any]
    validation_split: float
    test_split: float
    num_epochs: int
    batch_size: int
    learning_rate: float
    gpu_type: str
    gpu_count: int
    early_stopping_patience: int
    warmup_steps: int
    weight_decay: float
    max_sequence_length: int
    lora_rank: int
    lora_alpha: float
    use_lora: bool
    status: FineTuningJobStatus
    execution_id: str | None = None
    model_artifact_uri: str | None = None
    error_message: str | None = None
    progress_pct: float = Field(
        0.0, description="Percentage of training progress (0-100)."
    )
    elapsed_time: float = Field(
        0.0, description="Elapsed training time in seconds."
    )
    estimated_remaining: float = Field(
        0.0, description="Estimated remaining training time in seconds."
    )
    current_epoch: int = 0
    best_val_loss: float | None = None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class FineTuneJobListResponse(BaseModel):
    """Paginated list of fine-tuning jobs."""

    items: list[FineTuneJobResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


# ── Training Metrics ─────────────────────────────────────────────────


class TrainingMetrics(BaseModel):
    """Metrics snapshot for a single training epoch."""

    epoch: int
    train_loss: float
    val_loss: float | None = None
    train_accuracy: float | None = None
    val_accuracy: float | None = None
    learning_rate_current: float
    gpu_memory_used_gb: float
    throughput_samples_per_sec: float
    timestamp: datetime | None = None


class TrainingMetricsHistory(BaseModel):
    """Full training metrics history for a fine-tuning job."""

    job_id: uuid.UUID
    base_model: str
    target_task: str
    epochs: list[TrainingMetrics]
    best_epoch: int | None = None
    best_val_loss: float | None = None


# ── Evaluation Results ───────────────────────────────────────────────


class PerClassMetric(BaseModel):
    """Metrics for a single class label."""

    label: str
    precision: float
    recall: float
    f1: float
    support: int


class EvaluationResults(BaseModel):
    """Post-training evaluation metrics on the held-out test set."""

    job_id: uuid.UUID
    test_loss: float
    test_accuracy: float | None = None
    test_f1: float | None = None
    test_precision: float | None = None
    test_recall: float | None = None
    confusion_matrix: list[list[int]] | None = None
    per_class_metrics: list[PerClassMetric] = Field(default_factory=list)
    roc_auc: float | None = None
    spearman_correlation: float | None = None
    pearson_correlation: float | None = None
    additional_metrics: dict[str, Any] = Field(default_factory=dict)


# ── Model Deployment ─────────────────────────────────────────────────


class ModelDeployRequest(BaseModel):
    """Request to deploy a fine-tuned model to an inference endpoint."""

    model_name: str = Field(
        ..., min_length=1, max_length=255, description="Deployment model name."
    )
    endpoint_name: str = Field(
        ..., min_length=1, max_length=255, description="Inference endpoint name."
    )
    instance_type: str = Field(
        "g5.xlarge", description="Instance type for the inference endpoint."
    )
    min_replicas: int = Field(1, ge=1, le=10, description="Minimum replica count.")
    max_replicas: int = Field(
        3, ge=1, le=50, description="Maximum replica count for auto-scaling."
    )


class ModelDeployResponse(BaseModel):
    """Response after deploying a fine-tuned model."""

    deployment_id: str
    endpoint_url: str
    endpoint_name: str
    model_name: str
    instance_type: str
    min_replicas: int
    max_replicas: int
    status: str


# ── Cost Estimation ──────────────────────────────────────────────────


class CostEstimateRequest(BaseModel):
    """Request parameters for cost estimation."""

    base_model: str
    num_epochs: int = Field(10, ge=1, le=200)
    dataset_size_gb: float = Field(..., gt=0)
    gpu_type: str = Field("a100")
    gpu_count: int = Field(1, ge=1, le=64)
    use_lora: bool = True


class CostEstimate(BaseModel):
    """Estimated cost breakdown for a fine-tuning job."""

    gpu_hours: float = Field(..., description="Estimated total GPU hours.")
    gpu_cost_per_hour: float = Field(
        ..., description="Cost per GPU hour in USD."
    )
    total_gpu_cost: float = Field(
        ..., description="Total GPU compute cost in USD."
    )
    storage_cost: float = Field(
        ..., description="Estimated storage cost in USD for model artifacts."
    )
    total_estimated_cost: float = Field(
        ..., description="Total estimated cost in USD."
    )
    breakdown: dict[str, float] = Field(
        default_factory=dict, description="Itemised cost breakdown."
    )
