"""GPU cost monitoring, budget enforcement, and spot interruption handling.

Tracks GPU usage costs in real time, enforces per-org budget caps, handles
spot/preemptible instance interruption signals, and provides automatic
fallback routing to alternative GPU providers (Lambda, CoreWeave, RunPod)
when primary capacity is unavailable or too expensive.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from prometheus_client import Counter, Gauge, Histogram
from redis.asyncio import Redis

from services.core.metrics import registry

logger = logging.getLogger(__name__)

# ── Prometheus Metrics ──────────────────────────────────────────────────

gpu_cost_dollars = Counter(
    "gpu_cost_dollars_total",
    "Cumulative GPU compute cost in USD",
    ["org_id", "provider", "instance_type", "model_name"],
    registry=registry,
)

gpu_budget_remaining_dollars = Gauge(
    "gpu_budget_remaining_dollars",
    "Remaining GPU budget in USD for the billing period",
    ["org_id"],
    registry=registry,
)

gpu_budget_utilization_ratio = Gauge(
    "gpu_budget_utilization_ratio",
    "Fraction of GPU budget consumed (0.0-1.0)",
    ["org_id"],
    registry=registry,
)

spot_interruption_total = Counter(
    "gpu_spot_interruption_total",
    "Total spot/preemptible instance interruptions handled",
    ["provider", "instance_type", "action_taken"],
    registry=registry,
)

gpu_job_duration_seconds = Histogram(
    "gpu_job_duration_seconds",
    "Duration of GPU inference/training jobs in seconds",
    ["model_name", "provider"],
    buckets=(1.0, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 600.0, 1800.0, 3600.0),
    registry=registry,
)

provider_fallback_total = Counter(
    "gpu_provider_fallback_total",
    "Total GPU provider fallback events",
    ["from_provider", "to_provider", "reason"],
    registry=registry,
)


# ── GPU Provider Definitions ────────────────────────────────────────────


class GPUProvider(str, Enum):
    AWS_SPOT = "aws_spot"
    AWS_ON_DEMAND = "aws_on_demand"
    LAMBDA_CLOUD = "lambda_cloud"
    COREWEAVE = "coreweave"
    RUNPOD = "runpod"


@dataclass(frozen=True)
class GPUInstanceSpec:
    """Specification for a GPU instance type on a specific provider."""

    provider: GPUProvider
    instance_type: str
    gpu_model: str
    gpu_count: int
    gpu_memory_gb: int
    cost_per_hour_usd: float
    spot_discount_pct: float
    max_job_duration_seconds: int
    supports_scale_to_zero: bool
    priority: int  # lower = preferred

    @property
    def effective_cost_per_hour(self) -> float:
        """Cost after spot discount."""
        return self.cost_per_hour_usd * (1.0 - self.spot_discount_pct / 100.0)


# Default provider catalog — production values loaded from config/DB
_DEFAULT_GPU_CATALOG: list[GPUInstanceSpec] = [
    GPUInstanceSpec(
        provider=GPUProvider.AWS_SPOT,
        instance_type="p4d.24xlarge",
        gpu_model="A100",
        gpu_count=8,
        gpu_memory_gb=320,
        cost_per_hour_usd=32.77,
        spot_discount_pct=70,
        max_job_duration_seconds=21600,
        supports_scale_to_zero=True,
        priority=1,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.LAMBDA_CLOUD,
        instance_type="gpu_1x_a100_sxm4",
        gpu_model="A100",
        gpu_count=1,
        gpu_memory_gb=80,
        cost_per_hour_usd=1.10,
        spot_discount_pct=0,
        max_job_duration_seconds=86400,
        supports_scale_to_zero=True,
        priority=2,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.COREWEAVE,
        instance_type="a100-80gb",
        gpu_model="A100",
        gpu_count=1,
        gpu_memory_gb=80,
        cost_per_hour_usd=2.06,
        spot_discount_pct=50,
        max_job_duration_seconds=86400,
        supports_scale_to_zero=True,
        priority=3,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.RUNPOD,
        instance_type="gpu-a100-80gb",
        gpu_model="A100",
        gpu_count=1,
        gpu_memory_gb=80,
        cost_per_hour_usd=1.64,
        spot_discount_pct=30,
        max_job_duration_seconds=86400,
        supports_scale_to_zero=True,
        priority=4,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.AWS_ON_DEMAND,
        instance_type="p4d.24xlarge",
        gpu_model="A100",
        gpu_count=8,
        gpu_memory_gb=320,
        cost_per_hour_usd=32.77,
        spot_discount_pct=0,
        max_job_duration_seconds=86400,
        supports_scale_to_zero=False,
        priority=10,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.AWS_SPOT,
        instance_type="g5.xlarge",
        gpu_model="A10G",
        gpu_count=1,
        gpu_memory_gb=24,
        cost_per_hour_usd=1.006,
        spot_discount_pct=60,
        max_job_duration_seconds=21600,
        supports_scale_to_zero=True,
        priority=1,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.RUNPOD,
        instance_type="gpu-a10g",
        gpu_model="A10G",
        gpu_count=1,
        gpu_memory_gb=24,
        cost_per_hour_usd=0.44,
        spot_discount_pct=20,
        max_job_duration_seconds=86400,
        supports_scale_to_zero=True,
        priority=3,
    ),
    GPUInstanceSpec(
        provider=GPUProvider.AWS_ON_DEMAND,
        instance_type="g5.xlarge",
        gpu_model="A10G",
        gpu_count=1,
        gpu_memory_gb=24,
        cost_per_hour_usd=1.006,
        spot_discount_pct=0,
        max_job_duration_seconds=86400,
        supports_scale_to_zero=False,
        priority=10,
    ),
]


@dataclass
class OrgGPUBudget:
    """GPU budget configuration for an organization."""

    org_id: str
    monthly_budget_usd: float
    alert_threshold_pct: float = 80.0
    hard_cap_threshold_pct: float = 95.0
    current_spend_usd: float = 0.0
    billing_period_start: float = field(default_factory=time.time)

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.monthly_budget_usd - self.current_spend_usd)

    @property
    def utilization_pct(self) -> float:
        if self.monthly_budget_usd <= 0:
            return 100.0
        return (self.current_spend_usd / self.monthly_budget_usd) * 100.0

    @property
    def is_alert_triggered(self) -> bool:
        return self.utilization_pct >= self.alert_threshold_pct

    @property
    def is_hard_cap_reached(self) -> bool:
        return self.utilization_pct >= self.hard_cap_threshold_pct


class BudgetExceededError(Exception):
    """Raised when a GPU job would exceed the organization's budget."""

    def __init__(self, org_id: str, remaining_usd: float, estimated_cost_usd: float) -> None:
        self.org_id = org_id
        self.remaining_usd = remaining_usd
        self.estimated_cost_usd = estimated_cost_usd
        super().__init__(
            f"GPU budget exceeded for org {org_id}: "
            f"remaining=${remaining_usd:.2f}, estimated=${estimated_cost_usd:.2f}"
        )


class GPUCostController:
    """Centralized GPU cost tracking, budget enforcement, and provider routing.

    Tracks per-org GPU spending in Redis, enforces budget caps, selects
    the most cost-effective GPU provider, and handles spot instance
    interruptions with automatic failover.
    """

    def __init__(
        self,
        redis: Redis,
        catalog: list[GPUInstanceSpec] | None = None,
        key_prefix: str = "gpu_cost",
    ) -> None:
        self._redis = redis
        self._prefix = key_prefix
        self._catalog = catalog or _DEFAULT_GPU_CATALOG
        self._provider_health: dict[GPUProvider, bool] = {p: True for p in GPUProvider}

    # ── Budget Management ───────────────────────────────────────────────

    async def get_budget(self, org_id: str) -> OrgGPUBudget:
        """Load an organization's GPU budget from Redis."""
        key = f"{self._prefix}:budget:{org_id}"
        data = await self._redis.hgetall(key)
        if not data:
            return OrgGPUBudget(org_id=org_id, monthly_budget_usd=500.0)
        return OrgGPUBudget(
            org_id=org_id,
            monthly_budget_usd=float(data.get(b"monthly_budget_usd", b"500.0")),
            alert_threshold_pct=float(data.get(b"alert_threshold_pct", b"80.0")),
            hard_cap_threshold_pct=float(data.get(b"hard_cap_threshold_pct", b"95.0")),
            current_spend_usd=float(data.get(b"current_spend_usd", b"0.0")),
            billing_period_start=float(data.get(b"billing_period_start", b"0")),
        )

    async def set_budget(self, budget: OrgGPUBudget) -> None:
        """Persist an organization's GPU budget to Redis."""
        key = f"{self._prefix}:budget:{budget.org_id}"
        await self._redis.hset(
            key,
            mapping={
                "monthly_budget_usd": str(budget.monthly_budget_usd),
                "alert_threshold_pct": str(budget.alert_threshold_pct),
                "hard_cap_threshold_pct": str(budget.hard_cap_threshold_pct),
                "current_spend_usd": str(budget.current_spend_usd),
                "billing_period_start": str(budget.billing_period_start),
            },
        )
        gpu_budget_remaining_dollars.labels(org_id=budget.org_id).set(budget.remaining_usd)
        gpu_budget_utilization_ratio.labels(org_id=budget.org_id).set(
            budget.utilization_pct / 100.0
        )

    async def record_cost(
        self,
        org_id: str,
        cost_usd: float,
        provider: GPUProvider,
        instance_type: str,
        model_name: str,
        duration_seconds: float,
    ) -> OrgGPUBudget:
        """Record GPU cost and return updated budget. Emits Prometheus metrics."""
        budget = await self.get_budget(org_id)
        budget.current_spend_usd += cost_usd
        await self.set_budget(budget)

        gpu_cost_dollars.labels(
            org_id=org_id,
            provider=provider.value,
            instance_type=instance_type,
            model_name=model_name,
        ).inc(cost_usd)

        gpu_job_duration_seconds.labels(
            model_name=model_name,
            provider=provider.value,
        ).observe(duration_seconds)

        if budget.is_alert_triggered:
            logger.warning(
                "GPU budget alert: org=%s utilization=%.1f%% spend=$%.2f budget=$%.2f",
                org_id,
                budget.utilization_pct,
                budget.current_spend_usd,
                budget.monthly_budget_usd,
            )

        return budget

    async def check_budget_before_job(
        self,
        org_id: str,
        estimated_cost_usd: float,
    ) -> OrgGPUBudget:
        """Pre-flight check: ensure the org can afford the estimated GPU job cost.

        Raises BudgetExceededError if the hard cap would be breached.
        """
        budget = await self.get_budget(org_id)
        projected = budget.current_spend_usd + estimated_cost_usd
        projected_pct = (projected / max(budget.monthly_budget_usd, 0.01)) * 100.0

        if projected_pct >= budget.hard_cap_threshold_pct:
            raise BudgetExceededError(
                org_id=org_id,
                remaining_usd=budget.remaining_usd,
                estimated_cost_usd=estimated_cost_usd,
            )

        if projected_pct >= budget.alert_threshold_pct:
            logger.warning(
                "GPU budget approaching limit: org=%s projected=%.1f%%",
                org_id,
                projected_pct,
            )

        return budget

    # ── Provider Selection ──────────────────────────────────────────────

    def select_provider(
        self,
        required_gpu_model: str = "A100",
        min_gpu_memory_gb: int = 24,
        prefer_spot: bool = True,
    ) -> GPUInstanceSpec:
        """Select the most cost-effective healthy GPU provider.

        Filters the catalog by GPU model, memory, and provider health,
        then sorts by effective cost per hour. Falls back to on-demand
        if all spot providers are unhealthy.
        """
        candidates = [
            spec
            for spec in self._catalog
            if (
                spec.gpu_model == required_gpu_model
                and spec.gpu_memory_gb >= min_gpu_memory_gb
                and self._provider_health.get(spec.provider, False)
            )
        ]

        if prefer_spot:
            spot_candidates = [
                c for c in candidates if c.spot_discount_pct > 0
            ]
            if spot_candidates:
                candidates = spot_candidates

        if not candidates:
            # Last resort: return any on-demand instance regardless of health
            on_demand = [
                spec
                for spec in self._catalog
                if (
                    spec.gpu_model == required_gpu_model
                    and spec.gpu_memory_gb >= min_gpu_memory_gb
                    and spec.provider == GPUProvider.AWS_ON_DEMAND
                )
            ]
            if on_demand:
                return on_demand[0]
            raise ValueError(
                f"No GPU provider available for {required_gpu_model} "
                f"with >= {min_gpu_memory_gb}GB memory"
            )

        candidates.sort(key=lambda s: (s.effective_cost_per_hour, s.priority))
        return candidates[0]

    def estimate_job_cost(
        self,
        spec: GPUInstanceSpec,
        estimated_duration_seconds: float,
    ) -> float:
        """Estimate the cost of a GPU job in USD."""
        hours = estimated_duration_seconds / 3600.0
        return spec.effective_cost_per_hour * hours

    # ── Spot Interruption Handling ──────────────────────────────────────

    async def handle_spot_interruption(
        self,
        provider: GPUProvider,
        instance_type: str,
        job_id: str,
        job_metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """Handle a spot/preemptible instance interruption.

        Steps:
        1. Mark the provider as temporarily unhealthy
        2. Select an alternative provider
        3. Enqueue the job for re-execution on the fallback provider
        4. Record the event for monitoring

        Returns a dict with fallback_provider, fallback_instance_type,
        and re-queued job metadata.
        """
        logger.warning(
            "Spot interruption: provider=%s instance=%s job=%s",
            provider.value,
            instance_type,
            job_id,
        )

        self._provider_health[provider] = False

        try:
            fallback_spec = self.select_provider(
                required_gpu_model=job_metadata.get("gpu_model", "A100"),
                min_gpu_memory_gb=job_metadata.get("gpu_memory_gb", 24),
                prefer_spot=True,
            )
        except ValueError:
            # No fallback available — try on-demand as emergency
            self._provider_health[GPUProvider.AWS_ON_DEMAND] = True
            fallback_spec = self.select_provider(
                required_gpu_model=job_metadata.get("gpu_model", "A100"),
                min_gpu_memory_gb=job_metadata.get("gpu_memory_gb", 24),
                prefer_spot=False,
            )

        spot_interruption_total.labels(
            provider=provider.value,
            instance_type=instance_type,
            action_taken="fallback",
        ).inc()

        provider_fallback_total.labels(
            from_provider=provider.value,
            to_provider=fallback_spec.provider.value,
            reason="spot_interruption",
        ).inc()

        requeue_payload = {
            "job_id": job_id,
            "original_provider": provider.value,
            "fallback_provider": fallback_spec.provider.value,
            "fallback_instance_type": fallback_spec.instance_type,
            "fallback_cost_per_hour": fallback_spec.effective_cost_per_hour,
            "job_metadata": job_metadata,
        }

        queue_key = f"{self._prefix}:requeue:{fallback_spec.provider.value}"
        await self._redis.rpush(queue_key, str(requeue_payload))

        # Schedule provider health recovery after cooldown
        asyncio.get_event_loop().call_later(
            300,
            lambda: self._restore_provider_health(provider),
        )

        return requeue_payload

    def _restore_provider_health(self, provider: GPUProvider) -> None:
        """Re-enable a provider after the cooldown period."""
        self._provider_health[provider] = True
        logger.info("GPU provider %s health restored after cooldown", provider.value)

    def mark_provider_healthy(self, provider: GPUProvider) -> None:
        """Manually mark a provider as healthy."""
        self._provider_health[provider] = True

    def mark_provider_unhealthy(self, provider: GPUProvider) -> None:
        """Manually mark a provider as unhealthy."""
        self._provider_health[provider] = False

    def get_provider_health(self) -> dict[str, bool]:
        """Return health status of all GPU providers."""
        return {p.value: healthy for p, healthy in self._provider_health.items()}

    # ── Cost Reporting ──────────────────────────────────────────────────

    async def get_cost_summary(self, org_id: str) -> dict[str, Any]:
        """Return a cost summary for the organization."""
        budget = await self.get_budget(org_id)
        return {
            "org_id": org_id,
            "monthly_budget_usd": budget.monthly_budget_usd,
            "current_spend_usd": round(budget.current_spend_usd, 2),
            "remaining_usd": round(budget.remaining_usd, 2),
            "utilization_pct": round(budget.utilization_pct, 1),
            "alert_triggered": budget.is_alert_triggered,
            "hard_cap_reached": budget.is_hard_cap_reached,
            "provider_health": self.get_provider_health(),
        }
