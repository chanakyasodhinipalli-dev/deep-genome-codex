"""Training pipeline orchestration for model fine-tuning.

Manages the full lifecycle: dataset validation, training config generation,
cost estimation, GPU job submission via Kubernetes/Triton, progress tracking,
model export, and deployment to inference endpoints.
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog

from services.core.s3 import S3Client

from .config import FineTuningSettings
from .schemas import (
    BaseModelInfo,
    CostEstimate,
    DatasetFormat,
    DatasetValidation,
    ModelDeployRequest,
    ModelDeployResponse,
)

logger = structlog.get_logger(__name__)

# ── Base Model Catalog ───────────────────────────────────────────────

_BASE_MODEL_CATALOG: dict[str, BaseModelInfo] = {
    "esm2-8m": BaseModelInfo(
        name="esm2-8m",
        display_name="ESM-2 8M",
        parameters="8M",
        architecture="transformer_encoder",
        supported_tasks=[
            "sequence_classification",
            "token_classification",
            "regression",
            "contact_prediction",
        ],
        default_hyperparameters={
            "learning_rate": 1e-4,
            "batch_size": 64,
            "num_epochs": 20,
            "warmup_steps": 200,
            "weight_decay": 0.01,
            "lora_rank": 8,
            "lora_alpha": 16.0,
        },
        max_sequence_length=1024,
        description=(
            "ESM-2 8M parameter protein language model. Lightweight variant suitable "
            "for rapid prototyping, subcellular localisation, and secondary structure "
            "prediction tasks."
        ),
    ),
    "esm2-35m": BaseModelInfo(
        name="esm2-35m",
        display_name="ESM-2 35M",
        parameters="35M",
        architecture="transformer_encoder",
        supported_tasks=[
            "sequence_classification",
            "token_classification",
            "regression",
            "contact_prediction",
        ],
        default_hyperparameters={
            "learning_rate": 5e-5,
            "batch_size": 32,
            "num_epochs": 15,
            "warmup_steps": 500,
            "weight_decay": 0.01,
            "lora_rank": 16,
            "lora_alpha": 32.0,
        },
        max_sequence_length=1024,
        description=(
            "ESM-2 35M parameter protein language model. Balanced performance and "
            "efficiency for protein function prediction, family classification, "
            "and stability prediction."
        ),
    ),
    "esm2-150m": BaseModelInfo(
        name="esm2-150m",
        display_name="ESM-2 150M",
        parameters="150M",
        architecture="transformer_encoder",
        supported_tasks=[
            "sequence_classification",
            "token_classification",
            "regression",
            "contact_prediction",
        ],
        default_hyperparameters={
            "learning_rate": 3e-5,
            "batch_size": 16,
            "num_epochs": 10,
            "warmup_steps": 1000,
            "weight_decay": 0.01,
            "lora_rank": 16,
            "lora_alpha": 32.0,
        },
        max_sequence_length=1024,
        description=(
            "ESM-2 150M parameter protein language model. Strong performance on "
            "remote homology detection, fold prediction, and binding site "
            "classification tasks."
        ),
    ),
    "esm2-650m": BaseModelInfo(
        name="esm2-650m",
        display_name="ESM-2 650M",
        parameters="650M",
        architecture="transformer_encoder",
        supported_tasks=[
            "sequence_classification",
            "token_classification",
            "regression",
            "contact_prediction",
        ],
        default_hyperparameters={
            "learning_rate": 1e-5,
            "batch_size": 8,
            "num_epochs": 10,
            "warmup_steps": 2000,
            "weight_decay": 0.01,
            "lora_rank": 32,
            "lora_alpha": 64.0,
        },
        max_sequence_length=1024,
        description=(
            "ESM-2 650M parameter protein language model. State-of-the-art "
            "representations for protein engineering, variant effect prediction, "
            "enzyme activity regression, and contact map prediction."
        ),
    ),
    "dnabert2": BaseModelInfo(
        name="dnabert2",
        display_name="DNABERT-2",
        parameters="117M",
        architecture="transformer_encoder",
        supported_tasks=[
            "sequence_classification",
            "token_classification",
            "variant_effect",
        ],
        default_hyperparameters={
            "learning_rate": 3e-5,
            "batch_size": 32,
            "num_epochs": 15,
            "warmup_steps": 500,
            "weight_decay": 0.01,
            "lora_rank": 16,
            "lora_alpha": 32.0,
        },
        max_sequence_length=2048,
        description=(
            "DNABERT-2 for genomic sequence understanding. Uses BPE tokenisation "
            "across multi-species genomes. Excels at promoter prediction, splice "
            "site detection, variant effect prediction, and regulatory element "
            "classification."
        ),
    ),
    "scbert": BaseModelInfo(
        name="scbert",
        display_name="scBERT",
        parameters="50M",
        architecture="transformer_encoder",
        supported_tasks=[
            "sequence_classification",
            "gene_expression",
            "regression",
        ],
        default_hyperparameters={
            "learning_rate": 5e-5,
            "batch_size": 16,
            "num_epochs": 20,
            "warmup_steps": 300,
            "weight_decay": 0.01,
            "lora_rank": 8,
            "lora_alpha": 16.0,
        },
        max_sequence_length=2048,
        description=(
            "scBERT for single-cell RNA-seq gene expression analysis. Pre-trained "
            "on large-scale single-cell atlases. Fine-tune for cell type annotation, "
            "gene expression imputation, perturbation response prediction, and "
            "batch effect correction."
        ),
    ),
    "protgpt2": BaseModelInfo(
        name="protgpt2",
        display_name="ProtGPT2",
        parameters="738M",
        architecture="transformer_decoder",
        supported_tasks=[
            "generation",
            "sequence_classification",
        ],
        default_hyperparameters={
            "learning_rate": 1e-5,
            "batch_size": 4,
            "num_epochs": 10,
            "warmup_steps": 1000,
            "weight_decay": 0.01,
            "lora_rank": 32,
            "lora_alpha": 64.0,
        },
        max_sequence_length=1024,
        description=(
            "ProtGPT2 is a language model for protein sequence generation trained "
            "on UniRef50. Fine-tune for directed evolution, de novo protein design, "
            "and conditional sequence generation with desired properties."
        ),
    ),
    "evo2-small": BaseModelInfo(
        name="evo2-small",
        display_name="Evo 2 Small",
        parameters="300M",
        architecture="striped_hyena",
        supported_tasks=[
            "sequence_classification",
            "generation",
            "variant_effect",
        ],
        default_hyperparameters={
            "learning_rate": 2e-5,
            "batch_size": 16,
            "num_epochs": 15,
            "warmup_steps": 1000,
            "weight_decay": 0.01,
            "lora_rank": 16,
            "lora_alpha": 32.0,
        },
        max_sequence_length=8192,
        description=(
            "Evo 2 small variant (StripedHyena architecture) trained on 9.3 trillion "
            "DNA tokens across prokaryotic and eukaryotic genomes. Supports long-range "
            "genomic sequence modelling, regulatory element prediction, and variant "
            "effect scoring at single-nucleotide resolution."
        ),
    ),
}


# ── Parameter size mapping for throughput estimation ─────────────────

_PARAM_SIZE_MAP: dict[str, float] = {
    "esm2-8m": 8e6,
    "esm2-35m": 35e6,
    "esm2-150m": 150e6,
    "esm2-650m": 650e6,
    "dnabert2": 117e6,
    "scbert": 50e6,
    "protgpt2": 738e6,
    "evo2-small": 300e6,
}


class TrainingPipelineOrchestrator:
    """Orchestrates the full model fine-tuning pipeline.

    Handles dataset validation, config generation, cost estimation,
    GPU job lifecycle (launch, monitor, cancel), and model deployment.
    """

    def __init__(self, settings: FineTuningSettings) -> None:
        self.settings = settings
        self.s3 = S3Client(settings)

    # ── Base model catalog ───────────────────────────────────────────

    def get_available_base_models(self) -> list[BaseModelInfo]:
        """Return the catalog of supported base models with descriptions."""
        allowed = set(self.settings.supported_base_models_list)
        return [
            model
            for name, model in _BASE_MODEL_CATALOG.items()
            if name in allowed
        ]

    def get_base_model_info(self, model_name: str) -> BaseModelInfo | None:
        """Retrieve metadata for a specific base model."""
        return _BASE_MODEL_CATALOG.get(model_name)

    # ── Dataset validation ───────────────────────────────────────────

    async def validate_dataset(
        self,
        dataset_uri: str,
        dataset_format: DatasetFormat,
        base_model: str,
    ) -> DatasetValidation:
        """Validate a dataset for compatibility with the target base model.

        Checks format, size limits, sequence lengths, class distributions,
        and model-specific constraints.
        """
        issues: list[str] = []
        model_info = self.get_base_model_info(base_model)
        if not model_info:
            return DatasetValidation(
                valid=False,
                format=dataset_format.value,
                issues=[f"Unsupported base model: {base_model}"],
            )

        # Parse S3 URI
        bucket, key = self._parse_s3_uri(dataset_uri)
        if not bucket or not key:
            return DatasetValidation(
                valid=False,
                format=dataset_format.value,
                issues=["Invalid S3 URI format. Expected s3://bucket/key"],
            )

        # Check file exists and get size
        file_exists = await self.s3.file_exists(bucket, key)
        if not file_exists:
            return DatasetValidation(
                valid=False,
                format=dataset_format.value,
                issues=[f"Dataset not found at {dataset_uri}"],
            )

        # Download the dataset to analyse it
        data = await self.s3.download_file(bucket, key)
        dataset_size_gb = len(data) / (1024 ** 3)

        if dataset_size_gb > self.settings.finetuning_max_dataset_size_gb:
            issues.append(
                f"Dataset size ({dataset_size_gb:.2f} GB) exceeds maximum "
                f"({self.settings.finetuning_max_dataset_size_gb} GB)."
            )

        # Parse dataset based on format and compute statistics
        num_samples = 0
        num_features = 0
        class_distribution: dict[str, int] = {}
        avg_seq_len = 0.0
        max_seq_len = 0

        if dataset_format in (DatasetFormat.CSV, DatasetFormat.TSV):
            delimiter = "," if dataset_format == DatasetFormat.CSV else "\t"
            lines = data.decode("utf-8", errors="replace").strip().split("\n")
            if len(lines) < 2:
                issues.append("Dataset must contain a header row and at least one data row.")
            else:
                header = lines[0].split(delimiter)
                num_features = len(header)
                num_samples = len(lines) - 1

                # Look for label/class column
                label_col_idx = None
                for idx, col_name in enumerate(header):
                    if col_name.strip().lower() in ("label", "class", "target", "y"):
                        label_col_idx = idx
                        break

                # Look for sequence column
                seq_col_idx = None
                for idx, col_name in enumerate(header):
                    if col_name.strip().lower() in ("sequence", "seq", "text", "input"):
                        seq_col_idx = idx
                        break

                seq_lengths: list[int] = []
                for line in lines[1:]:
                    fields = line.split(delimiter)
                    if label_col_idx is not None and label_col_idx < len(fields):
                        label = fields[label_col_idx].strip()
                        class_distribution[label] = class_distribution.get(label, 0) + 1
                    if seq_col_idx is not None and seq_col_idx < len(fields):
                        seq_len = len(fields[seq_col_idx].strip())
                        seq_lengths.append(seq_len)

                if seq_lengths:
                    avg_seq_len = sum(seq_lengths) / len(seq_lengths)
                    max_seq_len = max(seq_lengths)

        elif dataset_format == DatasetFormat.FASTA:
            text = data.decode("utf-8", errors="replace")
            sequences: list[str] = []
            current_seq = ""
            for line in text.strip().split("\n"):
                if line.startswith(">"):
                    if current_seq:
                        sequences.append(current_seq)
                        current_seq = ""
                else:
                    current_seq += line.strip()
            if current_seq:
                sequences.append(current_seq)

            num_samples = len(sequences)
            num_features = 1
            if sequences:
                seq_lengths_fasta = [len(s) for s in sequences]
                avg_seq_len = sum(seq_lengths_fasta) / len(seq_lengths_fasta)
                max_seq_len = max(seq_lengths_fasta)

        elif dataset_format == DatasetFormat.JSONL:
            import json

            lines = data.decode("utf-8", errors="replace").strip().split("\n")
            seq_lengths_jsonl: list[int] = []
            for line in lines:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                    num_samples += 1
                    if num_features == 0:
                        num_features = len(record)
                    label = record.get("label") or record.get("class") or record.get("target")
                    if label is not None:
                        label_str = str(label)
                        class_distribution[label_str] = class_distribution.get(label_str, 0) + 1
                    seq = record.get("sequence") or record.get("seq") or record.get("text") or ""
                    if seq:
                        seq_lengths_jsonl.append(len(seq))
                except json.JSONDecodeError:
                    issues.append(f"Invalid JSON at line {num_samples + 1}.")

            if seq_lengths_jsonl:
                avg_seq_len = sum(seq_lengths_jsonl) / len(seq_lengths_jsonl)
                max_seq_len = max(seq_lengths_jsonl)

        elif dataset_format == DatasetFormat.PARQUET:
            # Parquet files require pyarrow; estimate from file size
            num_samples = max(1, int(dataset_size_gb * 1e6))
            num_features = 2
            issues.append(
                "Parquet file detected. Full schema validation will occur "
                "during the training preparation step."
            )

        elif dataset_format == DatasetFormat.H5AD:
            # AnnData files for single-cell data require scanpy; estimate
            num_samples = max(1, int(dataset_size_gb * 5e5))
            num_features = 2000
            issues.append(
                "h5ad file detected. Full validation including gene vocabulary "
                "overlap will occur during training preparation."
            )

        # Validate against model constraints
        if num_samples < 10:
            issues.append(
                f"Dataset contains only {num_samples} samples. A minimum of "
                f"100 samples is recommended for meaningful fine-tuning."
            )
        elif num_samples < 100:
            issues.append(
                f"Dataset contains {num_samples} samples. Consider using LoRA "
                f"with a small rank to mitigate overfitting on small datasets."
            )

        if max_seq_len > model_info.max_sequence_length:
            issues.append(
                f"Maximum sequence length ({max_seq_len}) exceeds model limit "
                f"({model_info.max_sequence_length}). Sequences will be truncated."
            )

        # Check for class imbalance
        if class_distribution:
            counts = list(class_distribution.values())
            if max(counts) > 10 * min(counts):
                issues.append(
                    "Severe class imbalance detected (>10:1 ratio). Consider "
                    "oversampling the minority class or using weighted loss."
                )

        valid = not any(
            issue.startswith("Invalid")
            or issue.startswith("Dataset not found")
            or issue.startswith("Unsupported")
            or issue.startswith("Dataset must contain")
            for issue in issues
        )

        return DatasetValidation(
            valid=valid,
            format=dataset_format.value,
            num_samples=num_samples,
            num_features=num_features,
            class_distribution=class_distribution,
            avg_sequence_length=round(avg_seq_len, 1),
            max_sequence_length=max_seq_len,
            dataset_size_gb=round(dataset_size_gb, 4),
            issues=issues,
        )

    # ── Training config preparation ──────────────────────────────────

    def prepare_training_config(self, job: dict[str, Any]) -> dict[str, Any]:
        """Generate the full training configuration dict for a fine-tuning job.

        Merges model defaults with user-supplied overrides and computes
        derived parameters for LoRA or full fine-tuning.
        """
        model_info = self.get_base_model_info(job["base_model"])
        if not model_info:
            raise ValueError(f"Unknown base model: {job['base_model']}")

        defaults = dict(model_info.default_hyperparameters)

        use_lora = job.get("use_lora", True)
        config: dict[str, Any] = {
            "base_model": job["base_model"],
            "base_model_bucket": self.settings.finetuning_base_model_bucket,
            "output_bucket": self.settings.finetuning_output_bucket,
            "target_task": job["target_task"],
            "dataset_uri": job["dataset_uri"],
            "dataset_format": job["dataset_format"],
            # Data splits
            "validation_split": job.get("validation_split", 0.1),
            "test_split": job.get("test_split", 0.1),
            # Training hyperparameters
            "num_epochs": min(
                job.get("num_epochs", defaults.get("num_epochs", 10)),
                self.settings.finetuning_max_epochs,
            ),
            "batch_size": job.get("batch_size", defaults.get("batch_size", 16)),
            "learning_rate": job.get("learning_rate", defaults.get("learning_rate", 5e-5)),
            "warmup_steps": job.get("warmup_steps", defaults.get("warmup_steps", 500)),
            "weight_decay": job.get("weight_decay", defaults.get("weight_decay", 0.01)),
            "early_stopping_patience": job.get("early_stopping_patience", 5),
            "max_sequence_length": min(
                job.get("max_sequence_length", model_info.max_sequence_length),
                model_info.max_sequence_length,
            ),
            # GPU configuration
            "gpu_type": job.get("gpu_type", "a100"),
            "gpu_count": job.get("gpu_count", 1),
            # Checkpointing
            "checkpoint_interval_epochs": self.settings.finetuning_checkpoint_interval_epochs,
            "checkpoint_bucket": self.settings.finetuning_output_bucket,
            "checkpoint_prefix": f"checkpoints/{job.get('id', 'unknown')}",
            # Mixed precision
            "fp16": True,
            "bf16": job.get("gpu_type", "a100") in ("a100", "h100"),
            "gradient_accumulation_steps": self._compute_gradient_accumulation(
                job.get("batch_size", defaults.get("batch_size", 16)),
                job.get("gpu_count", 1),
                effective_batch_target=64,
            ),
            # Training strategy
            "use_lora": use_lora,
        }

        if use_lora:
            config.update({
                "lora_rank": job.get("lora_rank", defaults.get("lora_rank", 16)),
                "lora_alpha": job.get("lora_alpha", defaults.get("lora_alpha", 32.0)),
                "lora_dropout": 0.05,
                "lora_target_modules": self._get_lora_target_modules(job["base_model"]),
            })
        else:
            # Full fine-tuning — use lower learning rate and gradient clipping
            config["learning_rate"] = min(config["learning_rate"], 1e-5)
            config["max_grad_norm"] = 1.0
            config["gradient_checkpointing"] = True

        # Model-specific configuration
        config.update(self._get_model_specific_config(job["base_model"], job["target_task"]))

        # Merge any user-supplied training_config overrides
        user_overrides = job.get("training_config", {})
        config.update(user_overrides)

        return config

    # ── Cost estimation ──────────────────────────────────────────────

    def estimate_cost(
        self,
        base_model: str,
        num_epochs: int,
        dataset_size_gb: float,
        gpu_type: str,
        gpu_count: int,
        use_lora: bool = True,
    ) -> CostEstimate:
        """Estimate the total cost of a fine-tuning job.

        Uses model size, dataset size, epoch count, and GPU pricing to
        produce a breakdown of compute and storage costs.
        """
        gpu_cost_map: dict[str, float] = {
            "a100": self.settings.gpu_cost_p4d / 8.0,  # per-GPU from 8-GPU instance
            "h100": self.settings.gpu_cost_p5 / 8.0,
            "a10g": self.settings.gpu_cost_g5,
            "v100": self.settings.gpu_cost_p3 / 4.0,
        }
        gpu_cost_per_hour = gpu_cost_map.get(gpu_type.lower(), self.settings.gpu_cost_p4d / 8.0)

        param_count = _PARAM_SIZE_MAP.get(base_model, 100e6)
        lora_factor = 0.3 if use_lora else 1.0

        # Estimate throughput: samples per second per GPU
        # Rough model: throughput inversely proportional to param count
        base_throughput = 500.0 / (param_count / 1e6)  # samples/sec baseline
        effective_throughput = base_throughput * gpu_count * (1.0 if use_lora else 0.6)

        # Estimate total samples from dataset size
        # Assume ~1KB per sample as rough average for bio-sequence data
        estimated_samples = int(dataset_size_gb * 1e6)
        samples_per_epoch = max(estimated_samples, 100)

        # Total training time
        total_samples = samples_per_epoch * num_epochs
        training_seconds = total_samples / max(effective_throughput, 0.1)
        training_hours = training_seconds / 3600.0

        # Add overhead for data loading, evaluation, and checkpointing
        overhead_factor = 1.25
        gpu_hours = training_hours * gpu_count * overhead_factor * lora_factor

        total_gpu_cost = gpu_hours * gpu_cost_per_hour

        # Storage: base model + fine-tuned weights + checkpoints
        model_size_gb = param_count * 4 / (1024 ** 3)  # FP32 size
        if use_lora:
            output_size_gb = model_size_gb * 0.05  # LoRA adapters are ~5% of full model
        else:
            output_size_gb = model_size_gb

        checkpoint_count = max(1, num_epochs // self.settings.finetuning_checkpoint_interval_epochs)
        total_storage_gb = output_size_gb * (1 + checkpoint_count) + dataset_size_gb
        storage_cost = total_storage_gb * self.settings.storage_cost_per_gb_month

        total_estimated_cost = total_gpu_cost + storage_cost

        return CostEstimate(
            gpu_hours=round(gpu_hours, 2),
            gpu_cost_per_hour=round(gpu_cost_per_hour, 2),
            total_gpu_cost=round(total_gpu_cost, 2),
            storage_cost=round(storage_cost, 2),
            total_estimated_cost=round(total_estimated_cost, 2),
            breakdown={
                "compute": round(total_gpu_cost, 2),
                "storage": round(storage_cost, 2),
                "estimated_training_hours": round(training_hours * lora_factor, 2),
                "estimated_samples": estimated_samples,
                "effective_throughput_samples_per_sec": round(effective_throughput, 1),
                "model_artifact_size_gb": round(output_size_gb, 4),
            },
        )

    # ── GPU job lifecycle ────────────────────────────────────────────

    async def launch_training_job(
        self,
        job_id: uuid.UUID,
        config: dict[str, Any],
    ) -> str:
        """Submit a training job to the GPU cluster via Triton/Kubernetes.

        Returns an execution_id that can be used to track the job.
        """
        execution_id = f"ft-{job_id.hex[:12]}-{uuid.uuid4().hex[:8]}"

        job_manifest: dict[str, Any] = {
            "execution_id": execution_id,
            "job_id": str(job_id),
            "config": config,
            "resources": {
                "gpu_type": config.get("gpu_type", "a100"),
                "gpu_count": config.get("gpu_count", 1),
                "memory_gb": self._estimate_memory_requirement(config),
                "storage_gb": 100,
            },
            "image": self._get_training_image(config["base_model"]),
            "priority": "normal",
            "timeout_hours": config.get("num_epochs", 10) * 2,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.settings.triton_inference_url}/v2/repository/models/finetuning/load",
                    json=job_manifest,
                )
                response.raise_for_status()
                result = response.json()
                logger.info(
                    "training_job_launched",
                    execution_id=execution_id,
                    job_id=str(job_id),
                    gpu_type=config.get("gpu_type"),
                    gpu_count=config.get("gpu_count"),
                )
                return result.get("execution_id", execution_id)
        except httpx.HTTPError as exc:
            logger.error(
                "training_job_launch_failed",
                job_id=str(job_id),
                error=str(exc),
            )
            raise RuntimeError(
                f"Failed to launch training job on GPU cluster: {exc}"
            ) from exc

    async def check_training_status(
        self,
        execution_id: str,
    ) -> dict[str, Any]:
        """Query the GPU cluster for the current status of a training job.

        Returns a dict with status, metrics, and progress information.
        """
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    f"{self.settings.triton_inference_url}/v2/repository/models/finetuning/status",
                    params={"execution_id": execution_id},
                )
                response.raise_for_status()
                data = response.json()
                return {
                    "status": data.get("status", "unknown"),
                    "progress_pct": data.get("progress_pct", 0.0),
                    "current_epoch": data.get("current_epoch", 0),
                    "total_epochs": data.get("total_epochs", 0),
                    "elapsed_seconds": data.get("elapsed_seconds", 0.0),
                    "estimated_remaining_seconds": data.get("estimated_remaining_seconds", 0.0),
                    "metrics": data.get("metrics", {}),
                    "best_val_loss": data.get("best_val_loss"),
                }
        except httpx.HTTPError as exc:
            logger.warning(
                "training_status_check_failed",
                execution_id=execution_id,
                error=str(exc),
            )
            return {
                "status": "unknown",
                "progress_pct": 0.0,
                "current_epoch": 0,
                "elapsed_seconds": 0.0,
                "estimated_remaining_seconds": 0.0,
                "metrics": {},
                "error": str(exc),
            }

    async def cancel_training(self, execution_id: str) -> bool:
        """Cancel a running training job on the GPU cluster."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{self.settings.triton_inference_url}/v2/repository/models/finetuning/cancel",
                    json={"execution_id": execution_id},
                )
                response.raise_for_status()
                logger.info("training_job_cancelled", execution_id=execution_id)
                return True
        except httpx.HTTPError as exc:
            logger.error(
                "training_cancel_failed",
                execution_id=execution_id,
                error=str(exc),
            )
            return False

    async def export_model(
        self,
        job_id: uuid.UUID,
        output_uri: str | None = None,
    ) -> str:
        """Export the fine-tuned model artifacts to S3.

        Returns the S3 URI of the exported model.
        """
        if output_uri:
            bucket, key = self._parse_s3_uri(output_uri)
        else:
            bucket = self.settings.finetuning_output_bucket
            key = f"models/{job_id}/final"

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.settings.triton_inference_url}/v2/repository/models/finetuning/export",
                    json={
                        "job_id": str(job_id),
                        "output_bucket": bucket,
                        "output_key": key,
                    },
                )
                response.raise_for_status()
                result = response.json()
                artifact_uri = result.get("artifact_uri", f"s3://{bucket}/{key}")
                logger.info(
                    "model_exported",
                    job_id=str(job_id),
                    artifact_uri=artifact_uri,
                )
                return artifact_uri
        except httpx.HTTPError as exc:
            logger.error(
                "model_export_failed",
                job_id=str(job_id),
                error=str(exc),
            )
            raise RuntimeError(
                f"Failed to export model artifacts: {exc}"
            ) from exc

    # ── Model deployment ─────────────────────────────────────────────

    async def deploy_model(
        self,
        job_id: uuid.UUID,
        model_artifact_uri: str,
        deploy_config: ModelDeployRequest,
    ) -> ModelDeployResponse:
        """Deploy a fine-tuned model to a Triton inference endpoint.

        Creates a new model repository entry and loads it into Triton,
        returning the endpoint URL and deployment metadata.
        """
        deployment_id = f"dep-{job_id.hex[:8]}-{uuid.uuid4().hex[:8]}"
        endpoint_name = deploy_config.endpoint_name

        deploy_manifest: dict[str, Any] = {
            "deployment_id": deployment_id,
            "model_name": deploy_config.model_name,
            "endpoint_name": endpoint_name,
            "model_artifact_uri": model_artifact_uri,
            "instance_type": deploy_config.instance_type,
            "min_replicas": deploy_config.min_replicas,
            "max_replicas": deploy_config.max_replicas,
            "scaling_metric": "gpu_utilization",
            "scaling_target_value": 70,
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.settings.triton_inference_url}/v2/repository/models/{endpoint_name}/load",
                    json=deploy_manifest,
                )
                response.raise_for_status()
                result = response.json()

                endpoint_url = result.get(
                    "endpoint_url",
                    f"{self.settings.triton_inference_url}/v2/models/{endpoint_name}",
                )

                logger.info(
                    "model_deployed",
                    deployment_id=deployment_id,
                    endpoint_name=endpoint_name,
                    endpoint_url=endpoint_url,
                )

                return ModelDeployResponse(
                    deployment_id=deployment_id,
                    endpoint_url=endpoint_url,
                    endpoint_name=endpoint_name,
                    model_name=deploy_config.model_name,
                    instance_type=deploy_config.instance_type,
                    min_replicas=deploy_config.min_replicas,
                    max_replicas=deploy_config.max_replicas,
                    status="deploying",
                )
        except httpx.HTTPError as exc:
            logger.error(
                "model_deploy_failed",
                deployment_id=deployment_id,
                error=str(exc),
            )
            raise RuntimeError(
                f"Failed to deploy model to inference endpoint: {exc}"
            ) from exc

    # ── Private helpers ──────────────────────────────────────────────

    @staticmethod
    def _parse_s3_uri(uri: str) -> tuple[str, str]:
        """Parse an s3://bucket/key URI into (bucket, key) components."""
        if not uri.startswith("s3://"):
            return "", ""
        path = uri[5:]
        parts = path.split("/", 1)
        if len(parts) < 2:
            return parts[0], ""
        return parts[0], parts[1]

    @staticmethod
    def _compute_gradient_accumulation(
        batch_size: int,
        gpu_count: int,
        effective_batch_target: int = 64,
    ) -> int:
        """Compute gradient accumulation steps to reach an effective batch size."""
        effective_per_step = batch_size * gpu_count
        if effective_per_step >= effective_batch_target:
            return 1
        return max(1, math.ceil(effective_batch_target / effective_per_step))

    @staticmethod
    def _get_lora_target_modules(base_model: str) -> list[str]:
        """Return the recommended LoRA target modules for a given architecture."""
        modules_map: dict[str, list[str]] = {
            "esm2-8m": ["query", "key", "value", "dense"],
            "esm2-35m": ["query", "key", "value", "dense"],
            "esm2-150m": ["query", "key", "value", "dense"],
            "esm2-650m": ["query", "key", "value", "dense"],
            "dnabert2": ["query", "key", "value", "output.dense"],
            "scbert": ["query", "key", "value", "output.dense"],
            "protgpt2": ["c_attn", "c_proj", "c_fc"],
            "evo2-small": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj"],
        }
        return modules_map.get(base_model, ["query", "key", "value"])

    @staticmethod
    def _get_model_specific_config(base_model: str, target_task: str) -> dict[str, Any]:
        """Return model-specific training configuration overrides."""
        config: dict[str, Any] = {}

        if base_model.startswith("esm2"):
            config["tokenizer"] = "facebook/esm2_t33_650M_UR50D"
            config["model_family"] = "esm2"
            if target_task == "contact_prediction":
                config["num_labels"] = 1
                config["loss_function"] = "binary_cross_entropy"
            elif target_task == "regression":
                config["num_labels"] = 1
                config["loss_function"] = "mse"
            elif target_task in ("sequence_classification", "token_classification"):
                config["loss_function"] = "cross_entropy"

        elif base_model == "dnabert2":
            config["tokenizer"] = "zhihan1996/DNABERT-2-117M"
            config["model_family"] = "dnabert2"
            if target_task == "variant_effect":
                config["num_labels"] = 1
                config["loss_function"] = "mse"
                config["output_type"] = "regression"
            elif target_task == "sequence_classification":
                config["loss_function"] = "cross_entropy"

        elif base_model == "scbert":
            config["tokenizer"] = "custom_gene_vocab"
            config["model_family"] = "scbert"
            config["gene_vocab_size"] = 25426
            if target_task == "gene_expression":
                config["loss_function"] = "mse"
                config["output_type"] = "regression"
            elif target_task == "sequence_classification":
                config["loss_function"] = "cross_entropy"
                config["output_type"] = "classification"

        elif base_model == "protgpt2":
            config["tokenizer"] = "nferruz/ProtGPT2"
            config["model_family"] = "protgpt2"
            config["generation_config"] = {
                "max_new_tokens": 512,
                "temperature": 1.0,
                "top_k": 950,
                "repetition_penalty": 1.2,
                "do_sample": True,
            }
            if target_task == "generation":
                config["loss_function"] = "cross_entropy"
                config["is_generative"] = True
            elif target_task == "sequence_classification":
                config["loss_function"] = "cross_entropy"
                config["is_generative"] = False

        elif base_model == "evo2-small":
            config["tokenizer"] = "arcinstitute/evo2-small"
            config["model_family"] = "evo2"
            config["architecture"] = "striped_hyena"
            if target_task == "variant_effect":
                config["num_labels"] = 1
                config["loss_function"] = "mse"
            elif target_task == "generation":
                config["loss_function"] = "cross_entropy"
                config["is_generative"] = True
            elif target_task == "sequence_classification":
                config["loss_function"] = "cross_entropy"

        return config

    @staticmethod
    def _estimate_memory_requirement(config: dict[str, Any]) -> int:
        """Estimate GPU memory requirement in GB for the training configuration."""
        base_model = config.get("base_model", "esm2-8m")
        param_count = _PARAM_SIZE_MAP.get(base_model, 100e6)
        use_lora = config.get("use_lora", True)
        batch_size = config.get("batch_size", 16)
        max_seq_len = config.get("max_sequence_length", 1024)

        # Model weights (FP16)
        model_mem_gb = param_count * 2 / (1024 ** 3)

        # Optimizer states (Adam: 2x model params for momentum + variance)
        if use_lora:
            optimizer_mem_gb = model_mem_gb * 0.1  # Only LoRA params
        else:
            optimizer_mem_gb = model_mem_gb * 2.0

        # Activation memory (rough estimate based on batch and seq length)
        activation_mem_gb = (batch_size * max_seq_len * 4096 * 2) / (1024 ** 3)

        total_gb = model_mem_gb + optimizer_mem_gb + activation_mem_gb
        return max(16, int(math.ceil(total_gb * 1.3)))  # 30% headroom

    @staticmethod
    def _get_training_image(base_model: str) -> str:
        """Return the Docker image URI for the training job."""
        family_map: dict[str, str] = {
            "esm2-8m": "dgr-training/esm2:latest",
            "esm2-35m": "dgr-training/esm2:latest",
            "esm2-150m": "dgr-training/esm2:latest",
            "esm2-650m": "dgr-training/esm2:latest",
            "dnabert2": "dgr-training/dnabert2:latest",
            "scbert": "dgr-training/scbert:latest",
            "protgpt2": "dgr-training/protgpt2:latest",
            "evo2-small": "dgr-training/evo2:latest",
        }
        return family_map.get(base_model, "dgr-training/generic:latest")
