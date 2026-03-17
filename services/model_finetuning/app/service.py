"""Fine-tuning service business logic.

Provides the FineTuningService class with methods for managing the full
lifecycle of model fine-tuning jobs: creation, validation, training,
evaluation, deployment, and deletion.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import structlog
from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import set_tenant_context
from services.core.models import Organization
from services.core.s3 import S3Client

from .config import FineTuningSettings
from .schemas import (
    BaseModelInfo,
    BaseModelListResponse,
    CostEstimate,
    CostEstimateRequest,
    DatasetFormat,
    DatasetValidation,
    DatasetValidationRequest,
    EvaluationResults,
    FineTuneJobCreate,
    FineTuneJobListResponse,
    FineTuneJobResponse,
    FineTuningJobStatus,
    ModelDeployRequest,
    ModelDeployResponse,
    PerClassMetric,
    TrainingMetrics,
    TrainingMetricsHistory,
)
from .training import TrainingPipelineOrchestrator

logger = structlog.get_logger(__name__)


class FineTuningService:
    """Manages the full lifecycle of custom model fine-tuning jobs."""

    def __init__(self, settings: FineTuningSettings) -> None:
        self.settings = settings
        self.orchestrator = TrainingPipelineOrchestrator(settings)
        self.s3 = S3Client(settings)

    # ── 1. List base models ──────────────────────────────────────────

    async def list_base_models(self) -> BaseModelListResponse:
        """Return the catalog of available base models for fine-tuning."""
        models = self.orchestrator.get_available_base_models()
        return BaseModelListResponse(models=models)

    # ── 2. Validate dataset ──────────────────────────────────────────

    async def validate_dataset(
        self,
        org_id: uuid.UUID,
        body: DatasetValidationRequest,
        db: AsyncSession,
    ) -> DatasetValidation:
        """Validate a dataset for fine-tuning compatibility.

        Checks that the dataset exists, conforms to the expected format,
        and is compatible with the selected base model.
        """
        await set_tenant_context(db, str(org_id))

        # Verify base model is supported
        model_info = self.orchestrator.get_base_model_info(body.base_model)
        if not model_info:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported base model: {body.base_model}. "
                f"Supported models: {', '.join(self.settings.supported_base_models_list)}",
            )

        validation = await self.orchestrator.validate_dataset(
            dataset_uri=body.dataset_uri,
            dataset_format=body.dataset_format,
            base_model=body.base_model,
        )

        logger.info(
            "dataset_validated",
            org_id=str(org_id),
            dataset_uri=body.dataset_uri,
            valid=validation.valid,
            num_samples=validation.num_samples,
            issues_count=len(validation.issues),
        )

        return validation

    # ── 3. Estimate cost ─────────────────────────────────────────────

    async def estimate_cost(
        self,
        org_id: uuid.UUID,
        body: CostEstimateRequest,
    ) -> CostEstimate:
        """Return an estimated cost breakdown for a fine-tuning job."""
        model_info = self.orchestrator.get_base_model_info(body.base_model)
        if not model_info:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported base model: {body.base_model}.",
            )

        estimate = self.orchestrator.estimate_cost(
            base_model=body.base_model,
            num_epochs=body.num_epochs,
            dataset_size_gb=body.dataset_size_gb,
            gpu_type=body.gpu_type,
            gpu_count=body.gpu_count,
            use_lora=body.use_lora,
        )

        logger.info(
            "cost_estimated",
            org_id=str(org_id),
            base_model=body.base_model,
            total_estimated_cost=estimate.total_estimated_cost,
        )

        return estimate

    # ── 4. Create job ────────────────────────────────────────────────

    async def create_job(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: FineTuneJobCreate,
        db: AsyncSession,
    ) -> FineTuneJobResponse:
        """Create a new fine-tuning job with full validation.

        Checks org job limits, validates the base model, and persists
        the job record in the database.
        """
        await set_tenant_context(db, str(org_id))

        # Validate base model
        model_info = self.orchestrator.get_base_model_info(body.base_model)
        if not model_info:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported base model: {body.base_model}.",
            )

        # Validate target task is supported by the base model
        if body.target_task.value not in model_info.supported_tasks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Task '{body.target_task.value}' is not supported by "
                    f"model '{body.base_model}'. Supported tasks: "
                    f"{', '.join(model_info.supported_tasks)}"
                ),
            )

        # Enforce per-org job limit
        from services.core.models import FineTuningJob

        count_result = await db.execute(
            select(func.count(FineTuningJob.id)).where(
                FineTuningJob.org_id == org_id,
            )
        )
        total_jobs = count_result.scalar_one()
        if total_jobs >= self.settings.finetuning_max_jobs_per_org:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Organisation has reached the maximum of "
                    f"{self.settings.finetuning_max_jobs_per_org} fine-tuning jobs. "
                    f"Delete completed jobs to create new ones."
                ),
            )

        # Enforce max concurrent running jobs
        running_result = await db.execute(
            select(func.count(FineTuningJob.id)).where(
                FineTuningJob.org_id == org_id,
                FineTuningJob.status.in_([
                    FineTuningJobStatus.TRAINING.value,
                    FineTuningJobStatus.QUEUED.value,
                    FineTuningJobStatus.PREPARING.value,
                ]),
            )
        )
        running_count = running_result.scalar_one()
        if running_count >= self.settings.finetuning_max_concurrent_jobs:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Maximum concurrent training jobs "
                    f"({self.settings.finetuning_max_concurrent_jobs}) reached. "
                    f"Wait for a running job to complete or cancel one."
                ),
            )

        # Cap epochs
        num_epochs = min(body.num_epochs, self.settings.finetuning_max_epochs)

        now = datetime.now(UTC)
        job = FineTuningJob(
            org_id=org_id,
            created_by=user_id,
            name=body.name,
            description=body.description,
            base_model=body.base_model,
            target_task=body.target_task.value,
            dataset_uri=body.dataset_uri,
            dataset_format=body.dataset_format.value,
            training_config=body.training_config,
            validation_split=body.validation_split,
            test_split=body.test_split,
            num_epochs=num_epochs,
            batch_size=body.batch_size,
            learning_rate=body.learning_rate,
            gpu_type=body.gpu_type,
            gpu_count=body.gpu_count,
            early_stopping_patience=body.early_stopping_patience,
            warmup_steps=body.warmup_steps,
            weight_decay=body.weight_decay,
            max_sequence_length=body.max_sequence_length,
            lora_rank=body.lora_rank,
            lora_alpha=body.lora_alpha,
            use_lora=body.use_lora,
            status=FineTuningJobStatus.CREATED.value,
        )
        db.add(job)
        await db.flush()

        logger.info(
            "finetuning_job_created",
            job_id=str(job.id),
            org_id=str(org_id),
            base_model=body.base_model,
            target_task=body.target_task.value,
        )

        return self._to_response(job)

    # ── 5. List jobs ─────────────────────────────────────────────────

    async def list_jobs(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> FineTuneJobListResponse:
        """List fine-tuning jobs for an organisation with optional status filter."""
        await set_tenant_context(db, str(org_id))
        from services.core.models import FineTuningJob

        query = select(FineTuningJob).where(FineTuningJob.org_id == org_id)
        count_query = select(func.count(FineTuningJob.id)).where(
            FineTuningJob.org_id == org_id
        )

        if status_filter:
            query = query.where(FineTuningJob.status == status_filter)
            count_query = count_query.where(FineTuningJob.status == status_filter)

        query = query.order_by(FineTuningJob.created_at.desc())
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)

        total_result = await db.execute(count_query)
        total = total_result.scalar_one()

        result = await db.execute(query)
        jobs = result.scalars().all()

        return FineTuneJobListResponse(
            items=[self._to_response(j) for j in jobs],
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )

    # ── 6. Get job ───────────────────────────────────────────────────

    async def get_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FineTuneJobResponse:
        """Get full details of a specific fine-tuning job."""
        job = await self._get_job_or_404(org_id, job_id, db)

        # If job is training, update live progress from GPU cluster
        if job.status == FineTuningJobStatus.TRAINING.value and job.execution_id:
            status_info = await self.orchestrator.check_training_status(job.execution_id)
            response = self._to_response(job)
            response.progress_pct = status_info.get("progress_pct", 0.0)
            response.elapsed_time = status_info.get("elapsed_seconds", 0.0)
            response.estimated_remaining = status_info.get("estimated_remaining_seconds", 0.0)
            response.current_epoch = status_info.get("current_epoch", 0)
            if status_info.get("best_val_loss") is not None:
                response.best_val_loss = status_info["best_val_loss"]
            return response

        return self._to_response(job)

    # ── 7. Start job ─────────────────────────────────────────────────

    async def start_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FineTuneJobResponse:
        """Start training for a created/validated fine-tuning job.

        Generates the training config, submits to the GPU cluster,
        and transitions the job to QUEUED status.
        """
        job = await self._get_job_or_404(org_id, job_id, db)
        from services.core.models import FineTuningJob

        allowed_start_statuses = {
            FineTuningJobStatus.CREATED.value,
            FineTuningJobStatus.VALIDATED.value,
        }
        if job.status not in allowed_start_statuses:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Job cannot be started from status '{job.status}'. "
                    f"Allowed statuses: {', '.join(allowed_start_statuses)}."
                ),
            )

        # Generate training configuration
        job_dict = {
            "id": str(job.id),
            "base_model": job.base_model,
            "target_task": job.target_task,
            "dataset_uri": job.dataset_uri,
            "dataset_format": job.dataset_format,
            "validation_split": job.validation_split,
            "test_split": job.test_split,
            "num_epochs": job.num_epochs,
            "batch_size": job.batch_size,
            "learning_rate": job.learning_rate,
            "gpu_type": job.gpu_type,
            "gpu_count": job.gpu_count,
            "early_stopping_patience": job.early_stopping_patience,
            "warmup_steps": job.warmup_steps,
            "weight_decay": job.weight_decay,
            "max_sequence_length": job.max_sequence_length,
            "lora_rank": job.lora_rank,
            "lora_alpha": job.lora_alpha,
            "use_lora": job.use_lora,
            "training_config": job.training_config or {},
        }

        config = self.orchestrator.prepare_training_config(job_dict)

        try:
            execution_id = await self.orchestrator.launch_training_job(job.id, config)
        except RuntimeError as exc:
            await db.execute(
                update(FineTuningJob)
                .where(FineTuningJob.id == job_id)
                .values(
                    status=FineTuningJobStatus.FAILED.value,
                    error_message=str(exc),
                )
            )
            await db.flush()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to launch training job: {exc}",
            ) from exc

        now = datetime.now(UTC)
        await db.execute(
            update(FineTuningJob)
            .where(FineTuningJob.id == job_id)
            .values(
                status=FineTuningJobStatus.QUEUED.value,
                execution_id=execution_id,
                training_config=config,
                started_at=now,
            )
        )
        await db.flush()

        logger.info(
            "finetuning_job_started",
            job_id=str(job_id),
            execution_id=execution_id,
        )

        # Refresh and return
        return await self.get_job(org_id, job_id, db)

    # ── 8. Cancel job ────────────────────────────────────────────────

    async def cancel_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> FineTuneJobResponse:
        """Cancel a running or queued fine-tuning job."""
        job = await self._get_job_or_404(org_id, job_id, db)
        from services.core.models import FineTuningJob

        cancellable_statuses = {
            FineTuningJobStatus.QUEUED.value,
            FineTuningJobStatus.PREPARING.value,
            FineTuningJobStatus.TRAINING.value,
            FineTuningJobStatus.VALIDATING.value,
        }
        if job.status not in cancellable_statuses:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Job cannot be cancelled from status '{job.status}'. "
                    f"Cancellable statuses: {', '.join(cancellable_statuses)}."
                ),
            )

        # Cancel on GPU cluster if there is an execution_id
        if job.execution_id:
            cancelled = await self.orchestrator.cancel_training(job.execution_id)
            if not cancelled:
                logger.warning(
                    "gpu_cancel_failed_proceeding",
                    job_id=str(job_id),
                    execution_id=job.execution_id,
                )

        now = datetime.now(UTC)
        await db.execute(
            update(FineTuningJob)
            .where(FineTuningJob.id == job_id)
            .values(
                status=FineTuningJobStatus.CANCELLED.value,
                completed_at=now,
            )
        )
        await db.flush()

        logger.info("finetuning_job_cancelled", job_id=str(job_id))

        return await self.get_job(org_id, job_id, db)

    # ── 9. Get training metrics ──────────────────────────────────────

    async def get_training_metrics(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> TrainingMetricsHistory:
        """Return the full training metrics history for a job.

        Fetches real-time metrics from the GPU cluster for running jobs,
        or returns stored metrics for completed jobs.
        """
        job = await self._get_job_or_404(org_id, job_id, db)

        metrics_history: list[TrainingMetrics] = []
        best_epoch: int | None = None
        best_val_loss: float | None = None

        if job.execution_id:
            status_info = await self.orchestrator.check_training_status(job.execution_id)
            raw_metrics = status_info.get("metrics", {})

            # Metrics from the cluster are stored as epoch -> metrics dict
            epoch_metrics = raw_metrics.get("epochs", [])
            for epoch_data in epoch_metrics:
                metrics_history.append(
                    TrainingMetrics(
                        epoch=epoch_data.get("epoch", 0),
                        train_loss=epoch_data.get("train_loss", 0.0),
                        val_loss=epoch_data.get("val_loss"),
                        train_accuracy=epoch_data.get("train_accuracy"),
                        val_accuracy=epoch_data.get("val_accuracy"),
                        learning_rate_current=epoch_data.get("learning_rate", 0.0),
                        gpu_memory_used_gb=epoch_data.get("gpu_memory_used_gb", 0.0),
                        throughput_samples_per_sec=epoch_data.get(
                            "throughput_samples_per_sec", 0.0
                        ),
                        timestamp=epoch_data.get("timestamp"),
                    )
                )

            best_val_loss = status_info.get("best_val_loss")

        # If metrics are stored in the job's training_config (post-completion)
        stored_metrics = (job.training_config or {}).get("completed_metrics", {})
        if stored_metrics and not metrics_history:
            for epoch_data in stored_metrics.get("epochs", []):
                metrics_history.append(
                    TrainingMetrics(
                        epoch=epoch_data.get("epoch", 0),
                        train_loss=epoch_data.get("train_loss", 0.0),
                        val_loss=epoch_data.get("val_loss"),
                        train_accuracy=epoch_data.get("train_accuracy"),
                        val_accuracy=epoch_data.get("val_accuracy"),
                        learning_rate_current=epoch_data.get("learning_rate", 0.0),
                        gpu_memory_used_gb=epoch_data.get("gpu_memory_used_gb", 0.0),
                        throughput_samples_per_sec=epoch_data.get(
                            "throughput_samples_per_sec", 0.0
                        ),
                        timestamp=epoch_data.get("timestamp"),
                    )
                )
            best_val_loss = stored_metrics.get("best_val_loss")

        # Determine best epoch from val_loss
        if metrics_history:
            val_losses = [
                (m.epoch, m.val_loss)
                for m in metrics_history
                if m.val_loss is not None
            ]
            if val_losses:
                best_epoch, best_val_loss = min(val_losses, key=lambda x: x[1])

        return TrainingMetricsHistory(
            job_id=job.id,
            base_model=job.base_model,
            target_task=job.target_task,
            epochs=metrics_history,
            best_epoch=best_epoch,
            best_val_loss=best_val_loss,
        )

    # ── 10. Get evaluation results ───────────────────────────────────

    async def get_evaluation_results(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> EvaluationResults:
        """Return post-training evaluation metrics on the held-out test set.

        Only available for completed jobs that have been evaluated.
        """
        job = await self._get_job_or_404(org_id, job_id, db)

        if job.status != FineTuningJobStatus.COMPLETED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Evaluation results are only available for completed jobs. "
                    f"Current status: {job.status}."
                ),
            )

        # Evaluation results are stored in the training_config JSON
        eval_data = (job.training_config or {}).get("evaluation_results", {})
        if not eval_data:
            # Try fetching from S3 artifact
            artifact_key = f"evaluations/{job_id}/results.json"
            try:
                import json

                raw = await self.s3.download_file(
                    self.settings.finetuning_output_bucket, artifact_key
                )
                eval_data = json.loads(raw)
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Evaluation results not yet available for this job.",
                )

        per_class = [
            PerClassMetric(**pc) for pc in eval_data.get("per_class_metrics", [])
        ]

        return EvaluationResults(
            job_id=job.id,
            test_loss=eval_data.get("test_loss", 0.0),
            test_accuracy=eval_data.get("test_accuracy"),
            test_f1=eval_data.get("test_f1"),
            test_precision=eval_data.get("test_precision"),
            test_recall=eval_data.get("test_recall"),
            confusion_matrix=eval_data.get("confusion_matrix"),
            per_class_metrics=per_class,
            roc_auc=eval_data.get("roc_auc"),
            spearman_correlation=eval_data.get("spearman_correlation"),
            pearson_correlation=eval_data.get("pearson_correlation"),
            additional_metrics=eval_data.get("additional_metrics", {}),
        )

    # ── 11. Deploy model ─────────────────────────────────────────────

    async def deploy_model(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        body: ModelDeployRequest,
        db: AsyncSession,
    ) -> ModelDeployResponse:
        """Deploy a completed fine-tuned model to an inference endpoint."""
        job = await self._get_job_or_404(org_id, job_id, db)

        if job.status != FineTuningJobStatus.COMPLETED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Only completed fine-tuning jobs can be deployed. "
                    f"Current status: {job.status}."
                ),
            )

        if not job.model_artifact_uri:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No model artifact found for this job. The model may not have been exported.",
            )

        try:
            deploy_response = await self.orchestrator.deploy_model(
                job_id=job.id,
                model_artifact_uri=job.model_artifact_uri,
                deploy_config=body,
            )
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to deploy model: {exc}",
            ) from exc

        logger.info(
            "model_deployed",
            job_id=str(job_id),
            deployment_id=deploy_response.deployment_id,
            endpoint_name=deploy_response.endpoint_name,
        )

        return deploy_response

    # ── 12. Delete job ───────────────────────────────────────────────

    async def delete_job(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> dict[str, str]:
        """Delete a fine-tuning job and its associated artifacts.

        Running jobs must be cancelled before deletion.
        """
        job = await self._get_job_or_404(org_id, job_id, db)
        from services.core.models import FineTuningJob

        non_deletable = {
            FineTuningJobStatus.TRAINING.value,
            FineTuningJobStatus.QUEUED.value,
            FineTuningJobStatus.PREPARING.value,
        }
        if job.status in non_deletable:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot delete a job with status '{job.status}'. "
                    f"Cancel the job first."
                ),
            )

        # Clean up S3 artifacts
        if job.model_artifact_uri:
            bucket, key = self.orchestrator._parse_s3_uri(job.model_artifact_uri)
            if bucket and key:
                try:
                    await self.s3.delete_file(bucket, key)
                except Exception as exc:
                    logger.warning(
                        "artifact_cleanup_failed",
                        job_id=str(job_id),
                        artifact_uri=job.model_artifact_uri,
                        error=str(exc),
                    )

        # Clean up checkpoints
        checkpoint_prefix = f"checkpoints/{job_id}"
        try:
            await self.s3.delete_file(
                self.settings.finetuning_output_bucket,
                checkpoint_prefix,
            )
        except Exception:
            pass  # Best effort cleanup

        await db.execute(
            delete(FineTuningJob).where(
                FineTuningJob.id == job_id,
                FineTuningJob.org_id == org_id,
            )
        )
        await db.flush()

        logger.info("finetuning_job_deleted", job_id=str(job_id), org_id=str(org_id))

        return {"status": "deleted", "job_id": str(job_id)}

    # ── 13. Download model ───────────────────────────────────────────

    async def download_model(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> dict[str, str]:
        """Generate a presigned URL for downloading the fine-tuned model.

        Returns a time-limited URL that can be used to download
        the model artifacts directly from S3.
        """
        job = await self._get_job_or_404(org_id, job_id, db)

        if job.status != FineTuningJobStatus.COMPLETED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Model download is only available for completed jobs. "
                    f"Current status: {job.status}."
                ),
            )

        if not job.model_artifact_uri:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No model artifact found for this job.",
            )

        bucket, key = self.orchestrator._parse_s3_uri(job.model_artifact_uri)
        if not bucket or not key:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invalid model artifact URI.",
            )

        download_url = await self.s3.generate_presigned_download(
            bucket=bucket,
            key=key,
            expires_in=3600,
        )

        logger.info(
            "model_download_url_generated",
            job_id=str(job_id),
            org_id=str(org_id),
        )

        return {
            "job_id": str(job_id),
            "download_url": download_url,
            "expires_in_seconds": 3600,
        }

    # ── Private helpers ──────────────────────────────────────────────

    async def _get_job_or_404(
        self,
        org_id: uuid.UUID,
        job_id: uuid.UUID,
        db: AsyncSession,
    ) -> Any:
        """Fetch a FineTuningJob row or raise 404."""
        await set_tenant_context(db, str(org_id))
        from services.core.models import FineTuningJob

        result = await db.execute(
            select(FineTuningJob).where(
                FineTuningJob.id == job_id,
                FineTuningJob.org_id == org_id,
            )
        )
        job = result.scalar_one_or_none()
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Fine-tuning job {job_id} not found.",
            )
        return job

    @staticmethod
    def _to_response(job: Any) -> FineTuneJobResponse:
        """Convert a FineTuningJob ORM instance to a response schema."""
        return FineTuneJobResponse(
            id=job.id,
            org_id=job.org_id,
            created_by=job.created_by,
            name=job.name,
            description=job.description or "",
            base_model=job.base_model,
            target_task=job.target_task,
            dataset_uri=job.dataset_uri,
            dataset_format=job.dataset_format,
            training_config=job.training_config or {},
            validation_split=job.validation_split,
            test_split=job.test_split,
            num_epochs=job.num_epochs,
            batch_size=job.batch_size,
            learning_rate=job.learning_rate,
            gpu_type=job.gpu_type,
            gpu_count=job.gpu_count,
            early_stopping_patience=job.early_stopping_patience,
            warmup_steps=job.warmup_steps,
            weight_decay=job.weight_decay,
            max_sequence_length=job.max_sequence_length,
            lora_rank=job.lora_rank,
            lora_alpha=job.lora_alpha,
            use_lora=job.use_lora,
            status=FineTuningJobStatus(job.status),
            execution_id=job.execution_id,
            model_artifact_uri=job.model_artifact_uri,
            error_message=job.error_message,
            progress_pct=getattr(job, "progress_pct", 0.0) or 0.0,
            elapsed_time=0.0,
            estimated_remaining=0.0,
            current_epoch=getattr(job, "current_epoch", 0) or 0,
            best_val_loss=getattr(job, "best_val_loss", None),
            created_at=job.created_at,
            updated_at=job.updated_at,
            started_at=getattr(job, "started_at", None),
            completed_at=getattr(job, "completed_at", None),
        )
