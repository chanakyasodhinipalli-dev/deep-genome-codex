"""Comprehensive tests for the model fine-tuning microservice."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.model_finetuning.app.config import FineTuningSettings
from services.model_finetuning.app.schemas import (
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
    TargetTask,
    TrainingMetricsHistory,
)
from services.model_finetuning.app.service import FineTuningService
from services.model_finetuning.app.training import TrainingPipelineOrchestrator

# ── Test Constants ───────────────────────────────────────────────────

TEST_ORG_ID = uuid.uuid4()
TEST_USER_ID = uuid.uuid4()
TEST_JOB_ID = uuid.uuid4()


def _make_settings(**overrides: Any) -> FineTuningSettings:
    """Create test settings with sensible defaults."""
    defaults: dict[str, Any] = {
        "finetuning_max_concurrent_jobs": 4,
        "finetuning_max_jobs_per_org": 20,
        "finetuning_max_epochs": 50,
        "finetuning_max_dataset_size_gb": 50.0,
        "triton_inference_url": "http://localhost:8000",
    }
    defaults.update(overrides)
    return FineTuningSettings(**defaults)


def _make_job_mock(
    job_id: uuid.UUID = TEST_JOB_ID,
    org_id: uuid.UUID = TEST_ORG_ID,
    status: str = "created",
    base_model: str = "esm2-650m",
    execution_id: str | None = None,
    model_artifact_uri: str | None = None,
) -> MagicMock:
    """Create a mock FineTuningJob row."""
    job = MagicMock()
    job.id = job_id
    job.org_id = org_id
    job.created_by = TEST_USER_ID
    job.name = "Test Fine-tuning Job"
    job.description = "Test description"
    job.base_model = base_model
    job.target_task = "sequence_classification"
    job.dataset_uri = "s3://dgr-datasets-dev/test/dataset.csv"
    job.dataset_format = "csv"
    job.training_config = {}
    job.validation_split = 0.1
    job.test_split = 0.1
    job.num_epochs = 10
    job.batch_size = 16
    job.learning_rate = 5e-5
    job.gpu_type = "a100"
    job.gpu_count = 1
    job.early_stopping_patience = 5
    job.warmup_steps = 500
    job.weight_decay = 0.01
    job.max_sequence_length = 1024
    job.lora_rank = 16
    job.lora_alpha = 32.0
    job.use_lora = True
    job.status = status
    job.execution_id = execution_id
    job.model_artifact_uri = model_artifact_uri
    job.error_message = None
    job.progress_pct = 0.0
    job.current_epoch = 0
    job.best_val_loss = None
    job.created_at = datetime.now(UTC) - timedelta(hours=1)
    job.updated_at = datetime.now(UTC)
    job.started_at = None
    job.completed_at = None
    return job


def _mock_scalar_one_or_none(return_value: Any) -> MagicMock:
    """Create a mock db.execute() result with scalar_one_or_none."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = return_value
    return result


def _mock_scalar_one(return_value: Any) -> MagicMock:
    """Create a mock db.execute() result with scalar_one."""
    result = MagicMock()
    result.scalar_one.return_value = return_value
    return result


def _mock_scalars_all(return_value: list[Any]) -> MagicMock:
    """Create a mock db.execute() result with scalars().all()."""
    result = MagicMock()
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = return_value
    result.scalars.return_value = scalars_mock
    return result


# ── Test: List Base Models ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_base_models() -> None:
    """Verify all supported base models are returned with correct metadata."""
    settings = _make_settings()
    service = FineTuningService(settings)

    response = await service.list_base_models()

    assert isinstance(response, BaseModelListResponse)
    assert len(response.models) == 8

    model_names = [m.name for m in response.models]
    assert "esm2-650m" in model_names
    assert "dnabert2" in model_names
    assert "scbert" in model_names
    assert "protgpt2" in model_names
    assert "evo2-small" in model_names

    # Verify ESM-2 650M details
    esm2_650m = next(m for m in response.models if m.name == "esm2-650m")
    assert esm2_650m.parameters == "650M"
    assert esm2_650m.architecture == "transformer_encoder"
    assert "sequence_classification" in esm2_650m.supported_tasks
    assert "regression" in esm2_650m.supported_tasks
    assert esm2_650m.max_sequence_length == 1024
    assert esm2_650m.default_hyperparameters.get("learning_rate") == 1e-5

    # Verify DNABERT-2 details
    dnabert2 = next(m for m in response.models if m.name == "dnabert2")
    assert dnabert2.parameters == "117M"
    assert "variant_effect" in dnabert2.supported_tasks
    assert dnabert2.max_sequence_length == 2048

    # Verify ProtGPT2 details
    protgpt2 = next(m for m in response.models if m.name == "protgpt2")
    assert protgpt2.architecture == "transformer_decoder"
    assert "generation" in protgpt2.supported_tasks

    # Verify Evo 2 details
    evo2 = next(m for m in response.models if m.name == "evo2-small")
    assert evo2.architecture == "striped_hyena"
    assert evo2.max_sequence_length == 8192


# ── Test: Cost Estimation ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_estimate_cost_esm2() -> None:
    """Verify cost estimation for ESM-2 650M fine-tuning."""
    settings = _make_settings()
    service = FineTuningService(settings)

    body = CostEstimateRequest(
        base_model="esm2-650m",
        num_epochs=10,
        dataset_size_gb=1.0,
        gpu_type="a100",
        gpu_count=1,
        use_lora=True,
    )

    result = await service.estimate_cost(TEST_ORG_ID, body)

    assert isinstance(result, CostEstimate)
    assert result.gpu_hours > 0
    assert result.gpu_cost_per_hour > 0
    assert result.total_gpu_cost > 0
    assert result.storage_cost >= 0
    assert result.total_estimated_cost > 0
    assert result.total_estimated_cost == round(result.total_gpu_cost + result.storage_cost, 2)
    assert "compute" in result.breakdown
    assert "storage" in result.breakdown


@pytest.mark.asyncio
async def test_estimate_cost_lora_cheaper_than_full() -> None:
    """Verify that LoRA fine-tuning is cheaper than full fine-tuning."""
    settings = _make_settings()
    service = FineTuningService(settings)

    lora_body = CostEstimateRequest(
        base_model="esm2-650m",
        num_epochs=10,
        dataset_size_gb=1.0,
        gpu_type="a100",
        gpu_count=1,
        use_lora=True,
    )
    full_body = CostEstimateRequest(
        base_model="esm2-650m",
        num_epochs=10,
        dataset_size_gb=1.0,
        gpu_type="a100",
        gpu_count=1,
        use_lora=False,
    )

    lora_estimate = await service.estimate_cost(TEST_ORG_ID, lora_body)
    full_estimate = await service.estimate_cost(TEST_ORG_ID, full_body)

    assert lora_estimate.total_estimated_cost < full_estimate.total_estimated_cost


@pytest.mark.asyncio
async def test_estimate_cost_unsupported_model() -> None:
    """Verify 400 for unsupported base model."""
    settings = _make_settings()
    service = FineTuningService(settings)

    body = CostEstimateRequest(
        base_model="nonexistent-model",
        num_epochs=10,
        dataset_size_gb=1.0,
        gpu_type="a100",
        gpu_count=1,
    )

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await service.estimate_cost(TEST_ORG_ID, body)

    assert exc_info.value.status_code == 400


# ── Test: Create Job ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_job() -> None:
    """Verify fine-tuning job creation with valid parameters."""
    settings = _make_settings()
    service = FineTuningService(settings)

    body = FineTuneJobCreate(
        name="ESM-2 Stability Prediction",
        description="Fine-tune ESM-2 650M for protein stability prediction.",
        base_model="esm2-650m",
        target_task=TargetTask.REGRESSION,
        dataset_uri="s3://dgr-datasets-dev/org1/stability.csv",
        dataset_format=DatasetFormat.CSV,
        num_epochs=10,
        batch_size=8,
        learning_rate=1e-5,
        gpu_type="a100",
        gpu_count=1,
        use_lora=True,
    )

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # set_tenant_context
            return MagicMock()
        elif call_count == 2:
            # count total jobs
            return _mock_scalar_one(5)
        elif call_count == 3:
            # count running jobs
            return _mock_scalar_one(1)
        return MagicMock()

    db.execute = AsyncMock(side_effect=mock_execute)
    db.add = MagicMock()
    db.flush = AsyncMock()

    # Patch the FineTuningJob model import
    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        # We need to mock the model class in the import
        mock_job_class = MagicMock()
        mock_job_instance = _make_job_mock(status="created")
        mock_job_class.return_value = mock_job_instance
        mock_job_class.id = MagicMock()
        mock_job_class.org_id = MagicMock()
        mock_job_class.status = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_job_class)},
        ):
            # Since the import is inside the method, we patch it differently
            result = await service.create_job(TEST_ORG_ID, TEST_USER_ID, body, db)

    # The job was added to the session
    db.add.assert_called_once()
    db.flush.assert_called_once()


@pytest.mark.asyncio
async def test_create_job_unsupported_task() -> None:
    """Verify 400 when target task is not supported by the base model."""
    settings = _make_settings()
    service = FineTuningService(settings)

    body = FineTuneJobCreate(
        name="Invalid Task Test",
        base_model="dnabert2",
        target_task=TargetTask.GENERATION,  # DNABERT-2 does not support generation
        dataset_uri="s3://test/data.csv",
        dataset_format=DatasetFormat.CSV,
    )

    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock())

    from fastapi import HTTPException

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        with pytest.raises(HTTPException) as exc_info:
            await service.create_job(TEST_ORG_ID, TEST_USER_ID, body, db)

    assert exc_info.value.status_code == 400
    assert "not supported" in exc_info.value.detail


# ── Test: List Jobs ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_jobs() -> None:
    """Verify job listing returns paginated results."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_jobs = [_make_job_mock(job_id=uuid.uuid4()) for _ in range(3)]

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()  # set_tenant_context
        elif call_count == 2:
            return _mock_scalar_one(3)  # total count
        elif call_count == 3:
            return _mock_scalars_all(mock_jobs)
        return MagicMock()

    db.execute = AsyncMock(side_effect=mock_execute)

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.org_id = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.status = MagicMock()
        mock_ft_job.created_at = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            result = await service.list_jobs(TEST_ORG_ID, db)

    assert isinstance(result, FineTuneJobListResponse)
    assert result.total == 3
    assert len(result.items) == 3
    assert result.page == 1
    assert result.page_size == 20
    assert result.has_more is False


# ── Test: Get Job ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_job() -> None:
    """Verify getting a specific job by ID."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(status="completed")
    mock_job.model_artifact_uri = "s3://dgr-finetuned-models/models/test/final"

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()  # set_tenant_context
        elif call_count == 2:
            return _mock_scalar_one_or_none(mock_job)
        return MagicMock()

    db.execute = AsyncMock(side_effect=mock_execute)

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            result = await service.get_job(TEST_ORG_ID, TEST_JOB_ID, db)

    assert isinstance(result, FineTuneJobResponse)
    assert result.status == FineTuningJobStatus.COMPLETED
    assert result.base_model == "esm2-650m"


@pytest.mark.asyncio
async def test_get_job_not_found() -> None:
    """Verify 404 when job does not exist."""
    settings = _make_settings()
    service = FineTuningService(settings)

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(None)

    db.execute = AsyncMock(side_effect=mock_execute)

    from fastapi import HTTPException

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.get_job(TEST_ORG_ID, uuid.uuid4(), db)

    assert exc_info.value.status_code == 404


# ── Test: Cancel Job ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cancel_running_job() -> None:
    """Verify cancelling a running job calls the GPU cluster."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(
        status="training",
        execution_id="ft-abc123-def456",
    )
    cancelled_job = _make_job_mock(status="cancelled")

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count in (1, 4):
            return MagicMock()  # set_tenant_context
        elif call_count == 2:
            return _mock_scalar_one_or_none(mock_job)  # get_job_or_404
        elif call_count == 3:
            return MagicMock()  # update status
        elif call_count == 5:
            return _mock_scalar_one_or_none(cancelled_job)  # get_job after cancel
        return MagicMock()

    db.execute = AsyncMock(side_effect=mock_execute)
    db.flush = AsyncMock()

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with patch.object(
                service.orchestrator, "cancel_training", new_callable=AsyncMock
            ) as mock_cancel:
                mock_cancel.return_value = True
                result = await service.cancel_job(TEST_ORG_ID, TEST_JOB_ID, db)

                mock_cancel.assert_called_once_with("ft-abc123-def456")

    assert isinstance(result, FineTuneJobResponse)
    assert result.status == FineTuningJobStatus.CANCELLED


@pytest.mark.asyncio
async def test_cancel_completed_job_fails() -> None:
    """Verify 409 when trying to cancel a completed job."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(status="completed")

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(mock_job)

    db.execute = AsyncMock(side_effect=mock_execute)

    from fastapi import HTTPException

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.cancel_job(TEST_ORG_ID, TEST_JOB_ID, db)

    assert exc_info.value.status_code == 409


# ── Test: Delete Job ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_completed_job() -> None:
    """Verify deleting a completed job cleans up artifacts."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(
        status="completed",
        model_artifact_uri="s3://dgr-finetuned-models/models/test/final",
    )

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        elif call_count == 2:
            return _mock_scalar_one_or_none(mock_job)
        return MagicMock()

    db.execute = AsyncMock(side_effect=mock_execute)
    db.flush = AsyncMock()

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with patch.object(
                service.s3, "delete_file", new_callable=AsyncMock
            ) as mock_delete:
                result = await service.delete_job(TEST_ORG_ID, TEST_JOB_ID, db)

    assert result["status"] == "deleted"
    assert result["job_id"] == str(TEST_JOB_ID)


@pytest.mark.asyncio
async def test_delete_training_job_fails() -> None:
    """Verify 409 when trying to delete a training job."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(status="training")

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(mock_job)

    db.execute = AsyncMock(side_effect=mock_execute)

    from fastapi import HTTPException

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.delete_job(TEST_ORG_ID, TEST_JOB_ID, db)

    assert exc_info.value.status_code == 409


# ── Test: Deploy Model ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_deploy_model() -> None:
    """Verify deployment of a completed fine-tuned model."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(
        status="completed",
        model_artifact_uri="s3://dgr-finetuned-models/models/test/final",
    )

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(mock_job)

    db.execute = AsyncMock(side_effect=mock_execute)

    deploy_body = ModelDeployRequest(
        model_name="esm2-stability-v1",
        endpoint_name="stability-predictor",
        instance_type="g5.xlarge",
        min_replicas=1,
        max_replicas=3,
    )

    expected_response = ModelDeployResponse(
        deployment_id="dep-abc12345-xyz",
        endpoint_url="http://localhost:8000/v2/models/stability-predictor",
        endpoint_name="stability-predictor",
        model_name="esm2-stability-v1",
        instance_type="g5.xlarge",
        min_replicas=1,
        max_replicas=3,
        status="deploying",
    )

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with patch.object(
                service.orchestrator,
                "deploy_model",
                new_callable=AsyncMock,
                return_value=expected_response,
            ):
                result = await service.deploy_model(
                    TEST_ORG_ID, TEST_JOB_ID, deploy_body, db
                )

    assert isinstance(result, ModelDeployResponse)
    assert result.endpoint_name == "stability-predictor"
    assert result.status == "deploying"
    assert result.min_replicas == 1
    assert result.max_replicas == 3


@pytest.mark.asyncio
async def test_deploy_non_completed_job_fails() -> None:
    """Verify 409 when trying to deploy a non-completed job."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(status="training")

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(mock_job)

    db.execute = AsyncMock(side_effect=mock_execute)

    deploy_body = ModelDeployRequest(
        model_name="test",
        endpoint_name="test-endpoint",
    )

    from fastapi import HTTPException

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.deploy_model(
                    TEST_ORG_ID, TEST_JOB_ID, deploy_body, db
                )

    assert exc_info.value.status_code == 409


# ── Test: Download Model ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_download_model() -> None:
    """Verify presigned URL generation for model download."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(
        status="completed",
        model_artifact_uri="s3://dgr-finetuned-models/models/test/final",
    )

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(mock_job)

    db.execute = AsyncMock(side_effect=mock_execute)

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with patch.object(
                service.s3,
                "generate_presigned_download",
                new_callable=AsyncMock,
                return_value="https://s3.amazonaws.com/dgr-finetuned-models/models/test/final?signed=1",
            ):
                result = await service.download_model(TEST_ORG_ID, TEST_JOB_ID, db)

    assert "download_url" in result
    assert "expires_in_seconds" in result
    assert result["expires_in_seconds"] == 3600
    assert "s3.amazonaws.com" in result["download_url"]


@pytest.mark.asyncio
async def test_download_non_completed_job_fails() -> None:
    """Verify 409 when trying to download from a non-completed job."""
    settings = _make_settings()
    service = FineTuningService(settings)

    mock_job = _make_job_mock(status="training")

    db = AsyncMock()
    call_count = 0

    async def mock_execute(query, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return MagicMock()
        return _mock_scalar_one_or_none(mock_job)

    db.execute = AsyncMock(side_effect=mock_execute)

    from fastapi import HTTPException

    with patch("services.model_finetuning.app.service.set_tenant_context", new_callable=AsyncMock):
        mock_ft_job = MagicMock()
        mock_ft_job.id = MagicMock()
        mock_ft_job.org_id = MagicMock()

        with patch.dict(
            "sys.modules",
            {"services.core.models": MagicMock(FineTuningJob=mock_ft_job)},
        ):
            with pytest.raises(HTTPException) as exc_info:
                await service.download_model(TEST_ORG_ID, TEST_JOB_ID, db)

    assert exc_info.value.status_code == 409


# ── Test: Training Pipeline Orchestrator ─────────────────────────────


@pytest.mark.asyncio
async def test_training_config_lora() -> None:
    """Verify training config generation for LoRA fine-tuning."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    job_dict = {
        "id": str(uuid.uuid4()),
        "base_model": "esm2-650m",
        "target_task": "sequence_classification",
        "dataset_uri": "s3://test/data.csv",
        "dataset_format": "csv",
        "validation_split": 0.1,
        "test_split": 0.1,
        "num_epochs": 10,
        "batch_size": 8,
        "learning_rate": 1e-5,
        "gpu_type": "a100",
        "gpu_count": 1,
        "early_stopping_patience": 5,
        "warmup_steps": 500,
        "weight_decay": 0.01,
        "max_sequence_length": 1024,
        "lora_rank": 32,
        "lora_alpha": 64.0,
        "use_lora": True,
        "training_config": {},
    }

    config = orchestrator.prepare_training_config(job_dict)

    assert config["use_lora"] is True
    assert config["lora_rank"] == 32
    assert config["lora_alpha"] == 64.0
    assert config["lora_dropout"] == 0.05
    assert "lora_target_modules" in config
    assert "query" in config["lora_target_modules"]
    assert config["fp16"] is True
    assert config["bf16"] is True  # A100 supports bf16
    assert config["model_family"] == "esm2"
    assert config["tokenizer"] == "facebook/esm2_t33_650M_UR50D"
    assert config["loss_function"] == "cross_entropy"
    assert config["checkpoint_interval_epochs"] == 5


@pytest.mark.asyncio
async def test_training_config_full_finetune() -> None:
    """Verify training config for full fine-tuning (no LoRA)."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    job_dict = {
        "id": str(uuid.uuid4()),
        "base_model": "dnabert2",
        "target_task": "variant_effect",
        "dataset_uri": "s3://test/variants.jsonl",
        "dataset_format": "jsonl",
        "validation_split": 0.15,
        "test_split": 0.1,
        "num_epochs": 15,
        "batch_size": 32,
        "learning_rate": 3e-5,
        "gpu_type": "a100",
        "gpu_count": 2,
        "early_stopping_patience": 5,
        "warmup_steps": 1000,
        "weight_decay": 0.01,
        "max_sequence_length": 2048,
        "lora_rank": 16,
        "lora_alpha": 32.0,
        "use_lora": False,
        "training_config": {},
    }

    config = orchestrator.prepare_training_config(job_dict)

    assert config["use_lora"] is False
    assert "lora_rank" not in config
    assert config["gradient_checkpointing"] is True
    assert config["max_grad_norm"] == 1.0
    assert config["learning_rate"] <= 1e-5  # Capped for full fine-tuning
    assert config["model_family"] == "dnabert2"
    assert config["num_labels"] == 1
    assert config["loss_function"] == "mse"


@pytest.mark.asyncio
async def test_training_config_protgpt2_generation() -> None:
    """Verify training config for ProtGPT2 protein generation."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    job_dict = {
        "id": str(uuid.uuid4()),
        "base_model": "protgpt2",
        "target_task": "generation",
        "dataset_uri": "s3://test/proteins.fasta",
        "dataset_format": "fasta",
        "validation_split": 0.1,
        "test_split": 0.1,
        "num_epochs": 10,
        "batch_size": 4,
        "learning_rate": 1e-5,
        "gpu_type": "a100",
        "gpu_count": 1,
        "early_stopping_patience": 5,
        "warmup_steps": 1000,
        "weight_decay": 0.01,
        "max_sequence_length": 1024,
        "lora_rank": 32,
        "lora_alpha": 64.0,
        "use_lora": True,
        "training_config": {},
    }

    config = orchestrator.prepare_training_config(job_dict)

    assert config["model_family"] == "protgpt2"
    assert config["is_generative"] is True
    assert "generation_config" in config
    assert config["generation_config"]["max_new_tokens"] == 512
    assert config["generation_config"]["do_sample"] is True
    assert "c_attn" in config["lora_target_modules"]


@pytest.mark.asyncio
async def test_training_config_evo2() -> None:
    """Verify training config for Evo 2 small."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    job_dict = {
        "id": str(uuid.uuid4()),
        "base_model": "evo2-small",
        "target_task": "sequence_classification",
        "dataset_uri": "s3://test/genomic.csv",
        "dataset_format": "csv",
        "validation_split": 0.1,
        "test_split": 0.1,
        "num_epochs": 15,
        "batch_size": 16,
        "learning_rate": 2e-5,
        "gpu_type": "h100",
        "gpu_count": 1,
        "early_stopping_patience": 5,
        "warmup_steps": 1000,
        "weight_decay": 0.01,
        "max_sequence_length": 8192,
        "lora_rank": 16,
        "lora_alpha": 32.0,
        "use_lora": True,
        "training_config": {},
    }

    config = orchestrator.prepare_training_config(job_dict)

    assert config["model_family"] == "evo2"
    assert config["architecture"] == "striped_hyena"
    assert config["loss_function"] == "cross_entropy"
    assert "q_proj" in config["lora_target_modules"]
    assert config["max_sequence_length"] == 8192


@pytest.mark.asyncio
async def test_training_config_scbert() -> None:
    """Verify training config for scBERT single-cell analysis."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    job_dict = {
        "id": str(uuid.uuid4()),
        "base_model": "scbert",
        "target_task": "gene_expression",
        "dataset_uri": "s3://test/cells.h5ad",
        "dataset_format": "h5ad",
        "validation_split": 0.1,
        "test_split": 0.1,
        "num_epochs": 20,
        "batch_size": 16,
        "learning_rate": 5e-5,
        "gpu_type": "a100",
        "gpu_count": 1,
        "early_stopping_patience": 5,
        "warmup_steps": 300,
        "weight_decay": 0.01,
        "max_sequence_length": 2048,
        "lora_rank": 8,
        "lora_alpha": 16.0,
        "use_lora": True,
        "training_config": {},
    }

    config = orchestrator.prepare_training_config(job_dict)

    assert config["model_family"] == "scbert"
    assert config["tokenizer"] == "custom_gene_vocab"
    assert config["gene_vocab_size"] == 25426
    assert config["loss_function"] == "mse"
    assert config["output_type"] == "regression"


@pytest.mark.asyncio
async def test_epoch_cap() -> None:
    """Verify that epochs are capped at finetuning_max_epochs."""
    settings = _make_settings(finetuning_max_epochs=30)
    orchestrator = TrainingPipelineOrchestrator(settings)

    job_dict = {
        "id": str(uuid.uuid4()),
        "base_model": "esm2-8m",
        "target_task": "sequence_classification",
        "dataset_uri": "s3://test/data.csv",
        "dataset_format": "csv",
        "num_epochs": 100,  # Exceeds max
        "batch_size": 64,
        "learning_rate": 1e-4,
        "gpu_type": "a100",
        "gpu_count": 1,
        "use_lora": True,
        "training_config": {},
    }

    config = orchestrator.prepare_training_config(job_dict)

    assert config["num_epochs"] == 30  # Capped


@pytest.mark.asyncio
async def test_gradient_accumulation_computation() -> None:
    """Verify gradient accumulation is computed correctly."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    # Small batch, single GPU -> needs accumulation
    steps = orchestrator._compute_gradient_accumulation(
        batch_size=4, gpu_count=1, effective_batch_target=64
    )
    assert steps == 16

    # Large batch, multi-GPU -> no accumulation needed
    steps = orchestrator._compute_gradient_accumulation(
        batch_size=32, gpu_count=4, effective_batch_target=64
    )
    assert steps == 1


# ── Test: Dataset Validation ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_validate_csv_dataset() -> None:
    """Verify CSV dataset validation computes correct statistics."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    csv_content = (
        "sequence,label\n"
        "MKTVRQERLKSIVRILERSKEPVSGAQLA,stable\n"
        "AGKPHLDKSELFAFAQRVAPLLQRPA,unstable\n"
        "MKTVRQERLKSIVRILERSKEPVSGAQLA,stable\n"
        "KALTARQQEVFDLIRDHISQTGMPPTRA,stable\n"
        "AGKPHLDKSELFAFAQRVAPLLQRPA,unstable\n"
    )
    csv_bytes = csv_content.encode("utf-8")

    with patch.object(orchestrator.s3, "file_exists", new_callable=AsyncMock, return_value=True):
        with patch.object(orchestrator.s3, "download_file", new_callable=AsyncMock, return_value=csv_bytes):
            result = await orchestrator.validate_dataset(
                dataset_uri="s3://test-bucket/datasets/proteins.csv",
                dataset_format=DatasetFormat.CSV,
                base_model="esm2-650m",
            )

    assert isinstance(result, DatasetValidation)
    assert result.valid is True
    assert result.num_samples == 5
    assert result.num_features == 2
    assert result.class_distribution == {"stable": 3, "unstable": 2}
    assert result.avg_sequence_length > 0
    assert result.max_sequence_length > 0


@pytest.mark.asyncio
async def test_validate_fasta_dataset() -> None:
    """Verify FASTA dataset validation."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    fasta_content = (
        ">sp|P12345|PROT1\n"
        "MKTVRQERLKSIVRILERSKEPVSGAQLA\n"
        ">sp|P67890|PROT2\n"
        "AGKPHLDKSELFAFAQRVAPLLQRPA\n"
        ">sp|P11111|PROT3\n"
        "KALTARQQEVFDLIRDHISQTGMPPTRA\n"
    )
    fasta_bytes = fasta_content.encode("utf-8")

    with patch.object(orchestrator.s3, "file_exists", new_callable=AsyncMock, return_value=True):
        with patch.object(orchestrator.s3, "download_file", new_callable=AsyncMock, return_value=fasta_bytes):
            result = await orchestrator.validate_dataset(
                dataset_uri="s3://test-bucket/proteins.fasta",
                dataset_format=DatasetFormat.FASTA,
                base_model="esm2-650m",
            )

    assert result.valid is True
    assert result.num_samples == 3
    assert result.avg_sequence_length > 0


@pytest.mark.asyncio
async def test_validate_dataset_not_found() -> None:
    """Verify validation failure when dataset does not exist."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    with patch.object(orchestrator.s3, "file_exists", new_callable=AsyncMock, return_value=False):
        result = await orchestrator.validate_dataset(
            dataset_uri="s3://test-bucket/nonexistent.csv",
            dataset_format=DatasetFormat.CSV,
            base_model="esm2-650m",
        )

    assert result.valid is False
    assert any("not found" in issue for issue in result.issues)


@pytest.mark.asyncio
async def test_validate_unsupported_model() -> None:
    """Verify validation failure for unsupported base model."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    result = await orchestrator.validate_dataset(
        dataset_uri="s3://test-bucket/data.csv",
        dataset_format=DatasetFormat.CSV,
        base_model="nonexistent-model",
    )

    assert result.valid is False
    assert any("Unsupported" in issue for issue in result.issues)


# ── Test: S3 URI Parsing ─────────────────────────────────────────────


def test_s3_uri_parsing() -> None:
    """Verify S3 URI parsing handles various formats."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    bucket, key = orchestrator._parse_s3_uri("s3://my-bucket/path/to/file.csv")
    assert bucket == "my-bucket"
    assert key == "path/to/file.csv"

    bucket, key = orchestrator._parse_s3_uri("s3://bucket/key")
    assert bucket == "bucket"
    assert key == "key"

    bucket, key = orchestrator._parse_s3_uri("not-an-s3-uri")
    assert bucket == ""
    assert key == ""

    bucket, key = orchestrator._parse_s3_uri("s3://bucket-only")
    assert bucket == "bucket-only"
    assert key == ""


# ── Test: Memory Estimation ──────────────────────────────────────────


def test_memory_estimation() -> None:
    """Verify GPU memory estimation produces reasonable values."""
    settings = _make_settings()
    orchestrator = TrainingPipelineOrchestrator(settings)

    # Small model with LoRA should need less memory
    small_config = {
        "base_model": "esm2-8m",
        "use_lora": True,
        "batch_size": 32,
        "max_sequence_length": 512,
    }
    small_mem = orchestrator._estimate_memory_requirement(small_config)

    # Large model without LoRA should need more memory
    large_config = {
        "base_model": "esm2-650m",
        "use_lora": False,
        "batch_size": 8,
        "max_sequence_length": 1024,
    }
    large_mem = orchestrator._estimate_memory_requirement(large_config)

    assert small_mem >= 16  # Minimum 16 GB
    assert large_mem > small_mem
    assert large_mem <= 512  # Reasonable upper bound


# ── Test: LoRA Target Modules ────────────────────────────────────────


def test_lora_target_modules() -> None:
    """Verify correct LoRA target modules for each model family."""
    esm2_modules = TrainingPipelineOrchestrator._get_lora_target_modules("esm2-650m")
    assert "query" in esm2_modules
    assert "key" in esm2_modules
    assert "value" in esm2_modules

    protgpt2_modules = TrainingPipelineOrchestrator._get_lora_target_modules("protgpt2")
    assert "c_attn" in protgpt2_modules
    assert "c_proj" in protgpt2_modules

    evo2_modules = TrainingPipelineOrchestrator._get_lora_target_modules("evo2-small")
    assert "q_proj" in evo2_modules
    assert "gate_proj" in evo2_modules
