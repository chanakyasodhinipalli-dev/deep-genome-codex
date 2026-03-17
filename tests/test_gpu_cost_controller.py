"""Tests for GPU cost controller — budget enforcement, provider selection, spot interruption."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.core.gpu_cost_controller import (
    BudgetExceededError,
    GPUCostController,
    GPUInstanceSpec,
    GPUProvider,
    OrgGPUBudget,
)


@pytest.fixture
def mock_redis() -> AsyncMock:
    redis = AsyncMock()
    redis.hgetall = AsyncMock(return_value={})
    redis.hset = AsyncMock()
    redis.rpush = AsyncMock()
    return redis


@pytest.fixture
def controller(mock_redis: AsyncMock) -> GPUCostController:
    return GPUCostController(redis=mock_redis)


# ── OrgGPUBudget ────────────────────────────────────────────────────────


class TestOrgGPUBudget:
    def test_remaining_usd(self) -> None:
        budget = OrgGPUBudget(org_id="org1", monthly_budget_usd=500.0, current_spend_usd=150.0)
        assert budget.remaining_usd == 350.0

    def test_remaining_usd_clamped_to_zero(self) -> None:
        budget = OrgGPUBudget(org_id="org1", monthly_budget_usd=100.0, current_spend_usd=200.0)
        assert budget.remaining_usd == 0.0

    def test_utilization_pct(self) -> None:
        budget = OrgGPUBudget(org_id="org1", monthly_budget_usd=500.0, current_spend_usd=400.0)
        assert budget.utilization_pct == 80.0

    def test_alert_triggered(self) -> None:
        budget = OrgGPUBudget(
            org_id="org1", monthly_budget_usd=500.0, current_spend_usd=401.0,
            alert_threshold_pct=80.0,
        )
        assert budget.is_alert_triggered is True

    def test_alert_not_triggered(self) -> None:
        budget = OrgGPUBudget(
            org_id="org1", monthly_budget_usd=500.0, current_spend_usd=100.0,
            alert_threshold_pct=80.0,
        )
        assert budget.is_alert_triggered is False

    def test_hard_cap_reached(self) -> None:
        budget = OrgGPUBudget(
            org_id="org1", monthly_budget_usd=100.0, current_spend_usd=96.0,
            hard_cap_threshold_pct=95.0,
        )
        assert budget.is_hard_cap_reached is True


# ── GPUCostController ───────────────────────────────────────────────────


class TestGPUCostController:
    @pytest.mark.asyncio
    async def test_get_budget_default(self, controller: GPUCostController) -> None:
        budget = await controller.get_budget("org1")
        assert budget.org_id == "org1"
        assert budget.monthly_budget_usd == 500.0

    @pytest.mark.asyncio
    async def test_get_budget_from_redis(self, controller: GPUCostController, mock_redis: AsyncMock) -> None:
        mock_redis.hgetall.return_value = {
            b"monthly_budget_usd": b"1000.0",
            b"current_spend_usd": b"250.0",
            b"alert_threshold_pct": b"80.0",
            b"hard_cap_threshold_pct": b"95.0",
            b"billing_period_start": b"1700000000",
        }
        budget = await controller.get_budget("org1")
        assert budget.monthly_budget_usd == 1000.0
        assert budget.current_spend_usd == 250.0

    @pytest.mark.asyncio
    async def test_record_cost(self, controller: GPUCostController, mock_redis: AsyncMock) -> None:
        budget = await controller.record_cost(
            org_id="org1",
            cost_usd=10.0,
            provider=GPUProvider.AWS_SPOT,
            instance_type="p4d.24xlarge",
            model_name="boltz-2",
            duration_seconds=120.0,
        )
        assert budget.current_spend_usd == 10.0
        mock_redis.hset.assert_called()

    @pytest.mark.asyncio
    async def test_check_budget_passes(self, controller: GPUCostController) -> None:
        budget = await controller.check_budget_before_job("org1", 10.0)
        assert budget.org_id == "org1"

    @pytest.mark.asyncio
    async def test_check_budget_exceeds(self, controller: GPUCostController, mock_redis: AsyncMock) -> None:
        mock_redis.hgetall.return_value = {
            b"monthly_budget_usd": b"100.0",
            b"current_spend_usd": b"96.0",
            b"alert_threshold_pct": b"80.0",
            b"hard_cap_threshold_pct": b"95.0",
            b"billing_period_start": b"0",
        }
        with pytest.raises(BudgetExceededError) as exc_info:
            await controller.check_budget_before_job("org1", 10.0)
        assert exc_info.value.org_id == "org1"

    def test_select_provider_spot_preferred(self, controller: GPUCostController) -> None:
        spec = controller.select_provider(required_gpu_model="A100", prefer_spot=True)
        assert spec.spot_discount_pct > 0

    def test_select_provider_on_demand_fallback(self, controller: GPUCostController) -> None:
        # Mark all spot providers unhealthy
        controller.mark_provider_unhealthy(GPUProvider.AWS_SPOT)
        controller.mark_provider_unhealthy(GPUProvider.LAMBDA_CLOUD)
        controller.mark_provider_unhealthy(GPUProvider.COREWEAVE)
        controller.mark_provider_unhealthy(GPUProvider.RUNPOD)
        spec = controller.select_provider(required_gpu_model="A100", prefer_spot=True)
        assert spec.provider == GPUProvider.AWS_ON_DEMAND

    def test_estimate_job_cost(self, controller: GPUCostController) -> None:
        spec = GPUInstanceSpec(
            provider=GPUProvider.AWS_SPOT,
            instance_type="g5.xlarge",
            gpu_model="A10G",
            gpu_count=1,
            gpu_memory_gb=24,
            cost_per_hour_usd=1.0,
            spot_discount_pct=50,
            max_job_duration_seconds=21600,
            supports_scale_to_zero=True,
            priority=1,
        )
        cost = controller.estimate_job_cost(spec, estimated_duration_seconds=3600)
        assert cost == 0.5  # 1.0 * 50% discount * 1 hour

    @pytest.mark.asyncio
    async def test_spot_interruption_handling(self, controller: GPUCostController) -> None:
        result = await controller.handle_spot_interruption(
            provider=GPUProvider.AWS_SPOT,
            instance_type="p4d.24xlarge",
            job_id="job-123",
            job_metadata={"gpu_model": "A100", "gpu_memory_gb": 80},
        )
        assert "fallback_provider" in result
        assert result["job_id"] == "job-123"
        assert result["original_provider"] == "aws_spot"

    def test_provider_health_tracking(self, controller: GPUCostController) -> None:
        controller.mark_provider_unhealthy(GPUProvider.LAMBDA_CLOUD)
        health = controller.get_provider_health()
        assert health["lambda_cloud"] is False
        controller.mark_provider_healthy(GPUProvider.LAMBDA_CLOUD)
        health = controller.get_provider_health()
        assert health["lambda_cloud"] is True

    @pytest.mark.asyncio
    async def test_cost_summary(self, controller: GPUCostController) -> None:
        summary = await controller.get_cost_summary("org1")
        assert summary["org_id"] == "org1"
        assert "monthly_budget_usd" in summary
        assert "provider_health" in summary
