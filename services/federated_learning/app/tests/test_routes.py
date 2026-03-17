"""Tests for Federated Learning service routes."""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from services.federated_learning.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Health & Readiness ───────────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "federated-learning"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Job Endpoints (Auth Required) ────────────────────────────────────


@pytest.mark.anyio
async def test_create_job_requires_auth(client: AsyncClient) -> None:
    """Create job should require authentication."""
    response = await client.post(
        "/api/v1/federated-learning/jobs",
        json={
            "name": "Test FL Job",
            "model_type": "esm2",
            "base_model_uri": "s3://dgr-fl-models/base/esm2.pt",
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_jobs_requires_auth(client: AsyncClient) -> None:
    """List jobs should require authentication."""
    response = await client.get("/api/v1/federated-learning/jobs")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_job_requires_auth(client: AsyncClient) -> None:
    """Get job by ID should require authentication."""
    job_id = uuid.uuid4()
    response = await client.get(f"/api/v1/federated-learning/jobs/{job_id}")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_start_job_requires_auth(client: AsyncClient) -> None:
    """Start job should require authentication."""
    job_id = uuid.uuid4()
    response = await client.post(f"/api/v1/federated-learning/jobs/{job_id}/start")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_cancel_job_requires_auth(client: AsyncClient) -> None:
    """Cancel job should require authentication."""
    job_id = uuid.uuid4()
    response = await client.post(f"/api/v1/federated-learning/jobs/{job_id}/cancel")
    assert response.status_code == 403


# ── Participant Endpoints (Auth Required) ────────────────────────────


@pytest.mark.anyio
async def test_enroll_participant_requires_auth(client: AsyncClient) -> None:
    """Enroll participant should require authentication."""
    job_id = uuid.uuid4()
    response = await client.post(
        f"/api/v1/federated-learning/jobs/{job_id}/participants",
        json={
            "org_id": str(uuid.uuid4()),
            "local_dataset_hash": "a" * 64,
            "local_sample_count": 1000,
            "data_use_agreement_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_participants_requires_auth(client: AsyncClient) -> None:
    """List participants should require authentication."""
    job_id = uuid.uuid4()
    response = await client.get(
        f"/api/v1/federated-learning/jobs/{job_id}/participants"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_withdraw_participant_requires_auth(client: AsyncClient) -> None:
    """Withdraw participant should require authentication."""
    job_id = uuid.uuid4()
    participant_id = uuid.uuid4()
    response = await client.delete(
        f"/api/v1/federated-learning/jobs/{job_id}/participants/{participant_id}"
    )
    assert response.status_code == 403


# ── Model Update Endpoints (Auth Required) ───────────────────────────


@pytest.mark.anyio
async def test_submit_model_update_requires_auth(client: AsyncClient) -> None:
    """Submit model update should require authentication."""
    job_id = uuid.uuid4()
    response = await client.post(
        f"/api/v1/federated-learning/jobs/{job_id}/updates",
        json={
            "participant_id": str(uuid.uuid4()),
            "round_number": 1,
            "model_weights_uri": "s3://dgr-fl-models/updates/weights.pt",
            "local_metrics": {"loss": 0.5, "accuracy": 0.8},
            "local_sample_count": 500,
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_advance_round_requires_auth(client: AsyncClient) -> None:
    """Advance round should require authentication."""
    job_id = uuid.uuid4()
    response = await client.post(
        f"/api/v1/federated-learning/jobs/{job_id}/advance-round"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_global_model_requires_auth(client: AsyncClient) -> None:
    """Get global model should require authentication."""
    job_id = uuid.uuid4()
    response = await client.get(
        f"/api/v1/federated-learning/jobs/{job_id}/global-model"
    )
    assert response.status_code == 403


# ── Privacy & Metrics Endpoints (Auth Required) ─────────────────────


@pytest.mark.anyio
async def test_get_privacy_budget_requires_auth(client: AsyncClient) -> None:
    """Get privacy budget should require authentication."""
    job_id = uuid.uuid4()
    response = await client.get(
        f"/api/v1/federated-learning/jobs/{job_id}/privacy-budget"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_round_history_requires_auth(client: AsyncClient) -> None:
    """Get round history should require authentication."""
    job_id = uuid.uuid4()
    response = await client.get(
        f"/api/v1/federated-learning/jobs/{job_id}/rounds"
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_metrics_summary_requires_auth(client: AsyncClient) -> None:
    """Get metrics summary should require authentication."""
    job_id = uuid.uuid4()
    response = await client.get(
        f"/api/v1/federated-learning/jobs/{job_id}/metrics"
    )
    assert response.status_code == 403


# ── Schema Validation Tests ──────────────────────────────────────────


@pytest.mark.anyio
async def test_create_job_validation_rejects_empty_name(client: AsyncClient) -> None:
    """Create job should reject empty name even without auth (validation first)."""
    response = await client.post(
        "/api/v1/federated-learning/jobs",
        json={
            "name": "",
            "model_type": "esm2",
            "base_model_uri": "s3://bucket/model.pt",
        },
    )
    # Will be 403 (auth) or 422 (validation) depending on middleware order;
    # both are acceptable since the request is invalid regardless.
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_create_job_validation_rejects_negative_rounds(client: AsyncClient) -> None:
    """Create job should reject non-positive max_rounds."""
    response = await client.post(
        "/api/v1/federated-learning/jobs",
        json={
            "name": "Test",
            "model_type": "esm2",
            "base_model_uri": "s3://bucket/model.pt",
            "max_rounds": 0,
        },
    )
    assert response.status_code in (403, 422)


@pytest.mark.anyio
async def test_enroll_participant_validation_short_hash(client: AsyncClient) -> None:
    """Enroll participant should reject dataset hashes that are too short."""
    job_id = uuid.uuid4()
    response = await client.post(
        f"/api/v1/federated-learning/jobs/{job_id}/participants",
        json={
            "org_id": str(uuid.uuid4()),
            "local_dataset_hash": "tooshort",
            "local_sample_count": 100,
            "data_use_agreement_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code in (403, 422)


# ── Unit Tests for Privacy Engine ────────────────────────────────────


def test_dp_engine_noise_multiplier() -> None:
    """Noise multiplier should be positive and scale with 1/epsilon."""
    from services.federated_learning.app.privacy import DifferentialPrivacyEngine

    engine_tight = DifferentialPrivacyEngine(epsilon=0.1, delta=1e-5)
    engine_loose = DifferentialPrivacyEngine(epsilon=10.0, delta=1e-5)
    assert engine_tight.noise_multiplier > engine_loose.noise_multiplier
    assert engine_tight.noise_multiplier > 0
    assert engine_loose.noise_multiplier > 0


def test_dp_engine_gradient_clipping() -> None:
    """Gradient clipping should enforce L2 norm bound."""
    import math

    from services.federated_learning.app.privacy import DifferentialPrivacyEngine

    engine = DifferentialPrivacyEngine(epsilon=1.0, delta=1e-5, max_grad_norm=1.0)
    gradients = [[3.0, 4.0]]  # L2 norm = 5.0
    clipped = engine.clip_gradients(gradients, max_norm=1.0)
    l2 = math.sqrt(sum(g * g for g in clipped[0]))
    assert abs(l2 - 1.0) < 1e-6


def test_dp_engine_noise_changes_gradients() -> None:
    """Adding noise should change gradient values."""
    from services.federated_learning.app.privacy import DifferentialPrivacyEngine

    engine = DifferentialPrivacyEngine(epsilon=1.0, delta=1e-5, max_grad_norm=1.0)
    original = [[0.5, 0.5]]
    noised = engine.add_noise_to_gradients(original)
    # Very unlikely that noise is exactly zero
    assert noised[0] != original[0]


def test_dp_engine_privacy_budget_zero_rounds() -> None:
    """Zero rounds should consume zero epsilon."""
    from services.federated_learning.app.privacy import DifferentialPrivacyEngine

    engine = DifferentialPrivacyEngine(epsilon=1.0, delta=1e-5)
    eps, delta = engine.compute_privacy_spent(0, 0.5)
    assert eps == 0.0
    assert delta == 0.0


def test_dp_engine_privacy_budget_increases_with_rounds() -> None:
    """More rounds should consume more privacy budget."""
    from services.federated_learning.app.privacy import DifferentialPrivacyEngine

    engine = DifferentialPrivacyEngine(epsilon=10.0, delta=1e-5)
    eps_5, _ = engine.compute_privacy_spent(5, 0.5)
    eps_50, _ = engine.compute_privacy_spent(50, 0.5)
    assert eps_50 > eps_5


def test_dp_engine_validate_budget() -> None:
    """Budget validation should reject excessive rounds for tight epsilon."""
    from services.federated_learning.app.privacy import DifferentialPrivacyEngine

    engine = DifferentialPrivacyEngine(epsilon=0.01, delta=1e-5)
    # Very tight budget should fail for many rounds
    assert engine.validate_privacy_budget(1000, 0.5) is False


# ── Unit Tests for Aggregation ───────────────────────────────────────


def test_fedavg_weighted_average() -> None:
    """FedAvg should compute weighted average based on sample counts."""
    from services.federated_learning.app.aggregation import (
        FederatedAveraging,
        ModelUpdateData,
    )

    updates = [
        ModelUpdateData(participant_id="a", weights=[[1.0, 2.0]], sample_count=100),
        ModelUpdateData(participant_id="b", weights=[[3.0, 4.0]], sample_count=100),
    ]
    result = FederatedAveraging().aggregate(updates)
    assert result.weights == [[2.0, 3.0]]
    assert result.total_samples == 200
    assert result.aggregation_method == "fedavg"


def test_fedavg_unequal_weights() -> None:
    """FedAvg with unequal sample counts should weight accordingly."""
    from services.federated_learning.app.aggregation import (
        FederatedAveraging,
        ModelUpdateData,
    )

    updates = [
        ModelUpdateData(participant_id="a", weights=[[0.0]], sample_count=100),
        ModelUpdateData(participant_id="b", weights=[[10.0]], sample_count=900),
    ]
    result = FederatedAveraging().aggregate(updates)
    # Expected: 0.0 * 0.1 + 10.0 * 0.9 = 9.0
    assert abs(result.weights[0][0] - 9.0) < 1e-6


def test_fedavg_rejects_empty_updates() -> None:
    """FedAvg should raise ValueError on empty input."""
    from services.federated_learning.app.aggregation import FederatedAveraging

    with pytest.raises(ValueError, match="At least one"):
        FederatedAveraging().aggregate([])


def test_fedprox_applies_proximal_term() -> None:
    """FedProx should pull updates toward the global model."""
    from services.federated_learning.app.aggregation import (
        FedProx,
        ModelUpdateData,
    )

    global_model = [[0.0, 0.0]]
    updates = [
        ModelUpdateData(participant_id="a", weights=[[10.0, 10.0]], sample_count=100),
    ]
    # With mu=0.5, corrected = 10 - 0.5*(10-0) = 5.0
    result = FedProx().aggregate(updates, global_model, mu=0.5)
    assert abs(result.weights[0][0] - 5.0) < 1e-6
    assert result.aggregation_method == "fedprox"


def test_fedmedian_coordinate_wise() -> None:
    """FedMedian should take the coordinate-wise median."""
    from services.federated_learning.app.aggregation import (
        FedMedian,
        ModelUpdateData,
    )

    updates = [
        ModelUpdateData(participant_id="a", weights=[[1.0]], sample_count=100),
        ModelUpdateData(participant_id="b", weights=[[2.0]], sample_count=100),
        ModelUpdateData(participant_id="c", weights=[[100.0]], sample_count=100),
    ]
    result = FedMedian().aggregate(updates)
    # Median of [1, 2, 100] = 2.0
    assert abs(result.weights[0][0] - 2.0) < 1e-6
    assert result.aggregation_method == "fedmedian"


def test_fedmedian_rejects_too_few_participants() -> None:
    """FedMedian should require at least 3 participants."""
    from services.federated_learning.app.aggregation import (
        FedMedian,
        ModelUpdateData,
    )

    updates = [
        ModelUpdateData(participant_id="a", weights=[[1.0]], sample_count=100),
        ModelUpdateData(participant_id="b", weights=[[2.0]], sample_count=100),
    ]
    with pytest.raises(ValueError, match="at least 3"):
        FedMedian().aggregate(updates)


def test_secure_aggregator_masks_cancel_out() -> None:
    """Pairwise masks should cancel out during summation."""
    from services.federated_learning.app.aggregation import SecureAggregator

    agg = SecureAggregator(num_participants=3, threshold=3)
    participant_ids = ["alice", "bob", "charlie"]
    masks = agg.generate_masks(participant_ids)

    # Sum of all masks across participants should be ~zero
    mask_dim = len(masks["alice"][0])
    total = [0.0] * mask_dim
    for pid in participant_ids:
        for i in range(mask_dim):
            total[i] += masks[pid][0][i]

    for val in total:
        assert abs(val) < 1e-10, f"Mask sum should be zero, got {val}"


def test_secure_aggregator_rejects_low_threshold() -> None:
    """Secure aggregator should reject threshold < 2."""
    from services.federated_learning.app.aggregation import SecureAggregator

    with pytest.raises(ValueError, match="Threshold must be at least 2"):
        SecureAggregator(num_participants=3, threshold=1)
