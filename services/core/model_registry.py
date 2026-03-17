"""Model registry with fallback chains, licensing metadata, and health checks.

Maintains a catalog of AI/ML models used across the platform with their
licensing information, endpoint health status, and ordered fallback chains.
When a primary model becomes unavailable or its license changes, the registry
automatically routes to the next viable OSS alternative.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import httpx
from prometheus_client import Counter, Gauge, Histogram

from services.core.metrics import registry

logger = logging.getLogger(__name__)

# ── Prometheus Metrics ──────────────────────────────────────────────────

model_health_check_total = Counter(
    "model_health_check_total",
    "Total model health checks performed",
    ["model_id", "status"],
    registry=registry,
)

model_health_status = Gauge(
    "model_health_status",
    "Current health status of a model (1=healthy, 0=unhealthy)",
    ["model_id", "provider"],
    registry=registry,
)

model_fallback_total = Counter(
    "model_fallback_total",
    "Total model fallback events",
    ["primary_model", "fallback_model", "reason"],
    registry=registry,
)

model_inference_duration_seconds = Histogram(
    "model_inference_duration_seconds",
    "Duration of model inference calls in seconds",
    ["model_id"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 600.0),
    registry=registry,
)

model_license_violation_total = Counter(
    "model_license_violation_total",
    "Detected license compliance violations",
    ["model_id", "violation_type"],
    registry=registry,
)


# ── License Types ───────────────────────────────────────────────────────


class LicenseType(str, Enum):
    APACHE_2_0 = "Apache-2.0"
    MIT = "MIT"
    BSD_3_CLAUSE = "BSD-3-Clause"
    CC_BY_NC_4_0 = "CC-BY-NC-4.0"
    CC_BY_4_0 = "CC-BY-4.0"
    PROPRIETARY = "Proprietary"
    ACADEMIC_ONLY = "Academic-Only"
    CUSTOM_OSS = "Custom-OSS"


class ModelCategory(str, Enum):
    STRUCTURE_PREDICTION = "structure_prediction"
    PROTEIN_EMBEDDING = "protein_embedding"
    DNA_EMBEDDING = "dna_embedding"
    GENOMICS = "genomics"
    VARIANT_EFFECT = "variant_effect"
    LLM_REASONING = "llm_reasoning"
    PROTEIN_DESIGN = "protein_design"
    CRISPR_DESIGN = "crispr_design"


@dataclass
class ModelSpec:
    """Full specification of a model in the registry."""

    model_id: str
    display_name: str
    category: ModelCategory
    license_type: LicenseType
    license_url: str
    version: str
    provider: str
    endpoint_url: str
    health_check_url: str
    commercial_use_allowed: bool
    requires_gpu: bool
    min_gpu_memory_gb: int
    estimated_latency_seconds: float
    max_sequence_length: int
    fallback_chain: list[str]
    is_oss: bool
    citation: str
    notes: str = ""


# ── Default Model Catalog ───────────────────────────────────────────────

_DEFAULT_CATALOG: dict[str, ModelSpec] = {
    # ── Structure Prediction ────────────────────────────────────────────
    "chai-1": ModelSpec(
        model_id="chai-1",
        display_name="Chai-1",
        category=ModelCategory.STRUCTURE_PREDICTION,
        license_type=LicenseType.APACHE_2_0,
        license_url="https://github.com/chaidiscovery/chai-lab/blob/main/LICENSE",
        version="1.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/chai1/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=40,
        estimated_latency_seconds=120.0,
        max_sequence_length=4096,
        fallback_chain=["boltz-2", "esmfold"],
        is_oss=True,
        citation="Chai Discovery, 2024. Chai-1: Decoding the molecular interactions of life.",
    ),
    "boltz-2": ModelSpec(
        model_id="boltz-2",
        display_name="Boltz-2",
        category=ModelCategory.STRUCTURE_PREDICTION,
        license_type=LicenseType.MIT,
        license_url="https://github.com/jwohlwend/boltz/blob/main/LICENSE",
        version="2.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/boltz2/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=24,
        estimated_latency_seconds=90.0,
        max_sequence_length=2048,
        fallback_chain=["chai-1", "esmfold"],
        is_oss=True,
        citation="Wohlwend et al., 2024. Boltz-2: Biomolecular interaction prediction.",
    ),
    "esmfold": ModelSpec(
        model_id="esmfold",
        display_name="ESMFold",
        category=ModelCategory.STRUCTURE_PREDICTION,
        license_type=LicenseType.MIT,
        license_url="https://github.com/facebookresearch/esm/blob/main/LICENSE",
        version="2.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/esmfold/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=16,
        estimated_latency_seconds=30.0,
        max_sequence_length=1024,
        fallback_chain=["boltz-2", "chai-1"],
        is_oss=True,
        citation="Lin et al., 2023. Evolutionary-scale prediction of atomic-level protein structure with a language model.",
    ),
    # ── Protein Embeddings ──────────────────────────────────────────────
    "esm2-650m": ModelSpec(
        model_id="esm2-650m",
        display_name="ESM-2 (650M)",
        category=ModelCategory.PROTEIN_EMBEDDING,
        license_type=LicenseType.MIT,
        license_url="https://github.com/facebookresearch/esm/blob/main/LICENSE",
        version="2.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/esm2_650m/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=8,
        estimated_latency_seconds=2.0,
        max_sequence_length=1024,
        fallback_chain=["esm2-150m", "prottrans-t5"],
        is_oss=True,
        citation="Lin et al., 2023. Evolutionary-scale protein language models.",
    ),
    "esm2-150m": ModelSpec(
        model_id="esm2-150m",
        display_name="ESM-2 (150M)",
        category=ModelCategory.PROTEIN_EMBEDDING,
        license_type=LicenseType.MIT,
        license_url="https://github.com/facebookresearch/esm/blob/main/LICENSE",
        version="2.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/esm2_150m/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=4,
        estimated_latency_seconds=0.5,
        max_sequence_length=1024,
        fallback_chain=["prottrans-t5"],
        is_oss=True,
        citation="Lin et al., 2023. Evolutionary-scale protein language models.",
    ),
    "prottrans-t5": ModelSpec(
        model_id="prottrans-t5",
        display_name="ProtTrans T5-XL",
        category=ModelCategory.PROTEIN_EMBEDDING,
        license_type=LicenseType.MIT,
        license_url="https://github.com/agemagician/ProtTrans/blob/master/LICENSE",
        version="1.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/prottrans_t5/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=8,
        estimated_latency_seconds=3.0,
        max_sequence_length=1024,
        fallback_chain=["esm2-150m"],
        is_oss=True,
        citation="Elnaggar et al., 2022. ProtTrans: Toward Understanding the Language of Life Through Self-Supervised Learning.",
    ),
    # ── DNA Embeddings ──────────────────────────────────────────────────
    "dnabert-2": ModelSpec(
        model_id="dnabert-2",
        display_name="DNABERT-2",
        category=ModelCategory.DNA_EMBEDDING,
        license_type=LicenseType.APACHE_2_0,
        license_url="https://github.com/MAGICS-LAB/DNABERT_2/blob/main/LICENSE",
        version="2.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/dnabert2/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=4,
        estimated_latency_seconds=1.0,
        max_sequence_length=512,
        fallback_chain=["nucleotide-transformer"],
        is_oss=True,
        citation="Zhou et al., 2024. DNABERT-2: Efficient Foundation Model and Benchmark For Multi-Species Genome.",
    ),
    "nucleotide-transformer": ModelSpec(
        model_id="nucleotide-transformer",
        display_name="Nucleotide Transformer v2",
        category=ModelCategory.DNA_EMBEDDING,
        license_type=LicenseType.APACHE_2_0,
        license_url="https://github.com/instadeepai/nucleotide-transformer/blob/main/LICENSE",
        version="2.5b",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/nt_v2/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=8,
        estimated_latency_seconds=2.0,
        max_sequence_length=6144,
        fallback_chain=["dnabert-2"],
        is_oss=True,
        citation="Dalla-Torre et al., 2024. The Nucleotide Transformer.",
    ),
    # ── Genomics ────────────────────────────────────────────────────────
    "evo-2": ModelSpec(
        model_id="evo-2",
        display_name="Evo 2 (7B)",
        category=ModelCategory.GENOMICS,
        license_type=LicenseType.APACHE_2_0,
        license_url="https://github.com/ARC-Institute/evo2/blob/main/LICENSE",
        version="7b",
        provider="nvidia-nim",
        endpoint_url="http://evo2-nim:8000/v1/completions",
        health_check_url="http://evo2-nim:8000/v1/health",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=80,
        estimated_latency_seconds=10.0,
        max_sequence_length=131072,
        fallback_chain=["dnabert-2"],
        is_oss=True,
        citation="ARC Institute, 2025. Evo 2: Genome modeling at the single nucleotide level.",
    ),
    # ── Variant Effect Prediction ───────────────────────────────────────
    "alphamissense": ModelSpec(
        model_id="alphamissense",
        display_name="AlphaMissense",
        category=ModelCategory.VARIANT_EFFECT,
        license_type=LicenseType.CC_BY_4_0,
        license_url="https://github.com/google-deepmind/alphamissense/blob/main/LICENSE",
        version="1.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/alphamissense/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=8,
        estimated_latency_seconds=5.0,
        max_sequence_length=2048,
        fallback_chain=["eve"],
        is_oss=True,
        citation="Cheng et al., 2023. Accurate proteome-wide missense variant effect prediction with AlphaMissense.",
    ),
    "eve": ModelSpec(
        model_id="eve",
        display_name="EVE (Evolutionary model of Variant Effect)",
        category=ModelCategory.VARIANT_EFFECT,
        license_type=LicenseType.MIT,
        license_url="https://github.com/OATML-Markslab/EVE/blob/master/LICENSE",
        version="1.0",
        provider="self-hosted",
        endpoint_url="http://triton-inference-server:8000/v2/models/eve/infer",
        health_check_url="http://triton-inference-server:8000/v2/health/ready",
        commercial_use_allowed=True,
        requires_gpu=True,
        min_gpu_memory_gb=4,
        estimated_latency_seconds=8.0,
        max_sequence_length=1024,
        fallback_chain=["alphamissense"],
        is_oss=True,
        citation="Frazer et al., 2021. Disease variant prediction with deep generative models of evolutionary data.",
    ),
    # ── LLM Reasoning ───────────────────────────────────────────────────
    "claude-sonnet": ModelSpec(
        model_id="claude-sonnet",
        display_name="Claude Sonnet 4.6",
        category=ModelCategory.LLM_REASONING,
        license_type=LicenseType.PROPRIETARY,
        license_url="https://www.anthropic.com/legal/aup",
        version="claude-sonnet-4-6-20250514",
        provider="anthropic-api",
        endpoint_url="https://api.anthropic.com/v1/messages",
        health_check_url="https://api.anthropic.com/v1/messages",
        commercial_use_allowed=True,
        requires_gpu=False,
        min_gpu_memory_gb=0,
        estimated_latency_seconds=3.0,
        max_sequence_length=200000,
        fallback_chain=["claude-haiku"],
        is_oss=False,
        citation="Anthropic, 2025. Claude model family.",
    ),
    "claude-haiku": ModelSpec(
        model_id="claude-haiku",
        display_name="Claude Haiku 4.5",
        category=ModelCategory.LLM_REASONING,
        license_type=LicenseType.PROPRIETARY,
        license_url="https://www.anthropic.com/legal/aup",
        version="claude-haiku-4-5-20251001",
        provider="anthropic-api",
        endpoint_url="https://api.anthropic.com/v1/messages",
        health_check_url="https://api.anthropic.com/v1/messages",
        commercial_use_allowed=True,
        requires_gpu=False,
        min_gpu_memory_gb=0,
        estimated_latency_seconds=1.0,
        max_sequence_length=200000,
        fallback_chain=[],
        is_oss=False,
        citation="Anthropic, 2025. Claude model family.",
    ),
}


@dataclass
class ModelHealthState:
    """Tracks the health state of a model endpoint."""

    model_id: str
    is_healthy: bool = True
    last_check_time: float = 0.0
    consecutive_failures: int = 0
    last_error: str = ""
    last_latency_seconds: float = 0.0


class ModelRegistry:
    """Central registry for all AI/ML models with fallback chains and health monitoring.

    The registry maintains a catalog of models, monitors their endpoint health,
    and automatically routes to fallback models when primaries fail. It also
    tracks licensing compliance and emits Prometheus metrics.
    """

    def __init__(
        self,
        catalog: dict[str, ModelSpec] | None = None,
        health_check_interval_seconds: float = 60.0,
        health_check_timeout_seconds: float = 10.0,
        max_consecutive_failures: int = 3,
    ) -> None:
        self._catalog = dict(catalog or _DEFAULT_CATALOG)
        self._health_states: dict[str, ModelHealthState] = {
            model_id: ModelHealthState(model_id=model_id)
            for model_id in self._catalog
        }
        self._health_check_interval = health_check_interval_seconds
        self._health_check_timeout = health_check_timeout_seconds
        self._max_failures = max_consecutive_failures
        self._disabled_models: set[str] = set()
        self._health_check_task: asyncio.Task[None] | None = None

    # ── Model Lookup ────────────────────────────────────────────────────

    def get_model(self, model_id: str) -> ModelSpec | None:
        """Look up a model by ID."""
        return self._catalog.get(model_id)

    def get_models_by_category(self, category: ModelCategory) -> list[ModelSpec]:
        """Return all models in a given category, sorted by estimated latency."""
        models = [
            spec
            for spec in self._catalog.values()
            if spec.category == category
        ]
        models.sort(key=lambda m: m.estimated_latency_seconds)
        return models

    def list_all_models(self) -> list[dict[str, Any]]:
        """Return summary info for all registered models."""
        return [
            {
                "model_id": spec.model_id,
                "display_name": spec.display_name,
                "category": spec.category.value,
                "license": spec.license_type.value,
                "commercial_use": spec.commercial_use_allowed,
                "is_oss": spec.is_oss,
                "is_healthy": self._health_states[spec.model_id].is_healthy,
                "is_disabled": spec.model_id in self._disabled_models,
                "fallback_chain": spec.fallback_chain,
            }
            for spec in self._catalog.values()
        ]

    # ── Fallback Resolution ─────────────────────────────────────────────

    def resolve_model(
        self,
        model_id: str,
        require_commercial_use: bool = True,
        require_oss: bool = False,
    ) -> ModelSpec:
        """Resolve a model ID to a healthy, licensed model, following fallback chains.

        If the requested model is unhealthy or disabled, walks its fallback
        chain until a viable alternative is found.

        Args:
            model_id: The preferred model ID.
            require_commercial_use: Only return models that allow commercial use.
            require_oss: Only return OSS-licensed models.

        Returns:
            The resolved ModelSpec (may differ from the requested model_id).

        Raises:
            ValueError: If no viable model can be found in the fallback chain.
        """
        visited: set[str] = set()
        candidates = [model_id]

        while candidates:
            current_id = candidates.pop(0)
            if current_id in visited:
                continue
            visited.add(current_id)

            spec = self._catalog.get(current_id)
            if spec is None:
                continue

            health = self._health_states.get(current_id)
            is_healthy = health.is_healthy if health else False
            is_enabled = current_id not in self._disabled_models

            license_ok = True
            if require_commercial_use and not spec.commercial_use_allowed:
                license_ok = False
                model_license_violation_total.labels(
                    model_id=current_id,
                    violation_type="commercial_use_required",
                ).inc()
            if require_oss and not spec.is_oss:
                license_ok = False

            if is_healthy and is_enabled and license_ok:
                if current_id != model_id:
                    model_fallback_total.labels(
                        primary_model=model_id,
                        fallback_model=current_id,
                        reason="primary_unavailable",
                    ).inc()
                    logger.warning(
                        "Model fallback: %s -> %s",
                        model_id,
                        current_id,
                    )
                return spec

            # Add this model's fallbacks to the search queue
            candidates.extend(spec.fallback_chain)

        raise ValueError(
            f"No viable model found in fallback chain starting from '{model_id}'. "
            f"Visited: {visited}"
        )

    # ── Health Checking ─────────────────────────────────────────────────

    async def check_model_health(self, model_id: str) -> bool:
        """Perform a health check on a single model endpoint.

        Returns True if the model is healthy, False otherwise.
        """
        spec = self._catalog.get(model_id)
        if spec is None:
            return False

        health = self._health_states[model_id]
        start = time.monotonic()

        try:
            async with httpx.AsyncClient(timeout=self._health_check_timeout) as client:
                response = await client.get(spec.health_check_url)
                latency = time.monotonic() - start

                if response.status_code < 400:
                    health.is_healthy = True
                    health.consecutive_failures = 0
                    health.last_error = ""
                    health.last_latency_seconds = latency
                    model_health_check_total.labels(model_id=model_id, status="healthy").inc()
                    model_health_status.labels(
                        model_id=model_id, provider=spec.provider
                    ).set(1)
                    return True
                else:
                    raise httpx.HTTPStatusError(
                        f"Health check returned {response.status_code}",
                        request=response.request,
                        response=response,
                    )

        except Exception as exc:
            latency = time.monotonic() - start
            health.consecutive_failures += 1
            health.last_error = str(exc)
            health.last_latency_seconds = latency

            if health.consecutive_failures >= self._max_failures:
                health.is_healthy = False
                model_health_status.labels(
                    model_id=model_id, provider=spec.provider
                ).set(0)
                logger.error(
                    "Model %s marked unhealthy after %d consecutive failures: %s",
                    model_id,
                    health.consecutive_failures,
                    exc,
                )
            else:
                logger.warning(
                    "Model %s health check failed (%d/%d): %s",
                    model_id,
                    health.consecutive_failures,
                    self._max_failures,
                    exc,
                )

            model_health_check_total.labels(model_id=model_id, status="unhealthy").inc()
            return False

        finally:
            health.last_check_time = time.time()

    async def check_all_health(self) -> dict[str, bool]:
        """Run health checks on all registered models concurrently."""
        tasks = {
            model_id: asyncio.create_task(self.check_model_health(model_id))
            for model_id in self._catalog
        }
        results: dict[str, bool] = {}
        for model_id, task in tasks.items():
            results[model_id] = await task
        return results

    async def start_health_monitor(self) -> None:
        """Start a background task that periodically checks all model health."""
        if self._health_check_task is not None:
            return

        async def _monitor_loop() -> None:
            while True:
                try:
                    await self.check_all_health()
                except Exception as exc:
                    logger.error("Health monitor error: %s", exc)
                await asyncio.sleep(self._health_check_interval)

        self._health_check_task = asyncio.create_task(_monitor_loop())
        logger.info(
            "Model health monitor started (interval=%ds)",
            self._health_check_interval,
        )

    async def stop_health_monitor(self) -> None:
        """Stop the background health monitor."""
        if self._health_check_task is not None:
            self._health_check_task.cancel()
            self._health_check_task = None
            logger.info("Model health monitor stopped")

    # ── Model Management ────────────────────────────────────────────────

    def disable_model(self, model_id: str, reason: str = "") -> None:
        """Disable a model (e.g., due to license change or deprecation)."""
        self._disabled_models.add(model_id)
        logger.warning("Model %s disabled: %s", model_id, reason)

    def enable_model(self, model_id: str) -> None:
        """Re-enable a previously disabled model."""
        self._disabled_models.discard(model_id)
        logger.info("Model %s re-enabled", model_id)

    def register_model(self, spec: ModelSpec) -> None:
        """Add a new model to the registry."""
        self._catalog[spec.model_id] = spec
        self._health_states[spec.model_id] = ModelHealthState(model_id=spec.model_id)
        logger.info("Model %s registered: %s (%s)", spec.model_id, spec.display_name, spec.license_type.value)

    def get_health_status(self, model_id: str) -> dict[str, Any]:
        """Return detailed health status for a model."""
        health = self._health_states.get(model_id)
        if health is None:
            return {"error": f"Model {model_id} not found"}
        spec = self._catalog[model_id]
        return {
            "model_id": model_id,
            "display_name": spec.display_name,
            "is_healthy": health.is_healthy,
            "is_disabled": model_id in self._disabled_models,
            "consecutive_failures": health.consecutive_failures,
            "last_check_time": health.last_check_time,
            "last_error": health.last_error,
            "last_latency_seconds": round(health.last_latency_seconds, 3),
            "license": spec.license_type.value,
            "is_oss": spec.is_oss,
            "commercial_use": spec.commercial_use_allowed,
            "fallback_chain": spec.fallback_chain,
        }

    # ── License Compliance ──────────────────────────────────────────────

    def audit_license_compliance(self, require_commercial: bool = True) -> list[dict[str, Any]]:
        """Audit all models for license compliance.

        Returns a list of potential compliance issues.
        """
        issues: list[dict[str, Any]] = []
        for model_id, spec in self._catalog.items():
            if model_id in self._disabled_models:
                continue

            if require_commercial and not spec.commercial_use_allowed:
                issues.append({
                    "model_id": model_id,
                    "issue": "commercial_use_not_allowed",
                    "license": spec.license_type.value,
                    "fallbacks_available": len(spec.fallback_chain),
                    "recommendation": f"Use fallback: {spec.fallback_chain[0]}" if spec.fallback_chain else "No fallback available",
                })

            if spec.license_type == LicenseType.ACADEMIC_ONLY:
                issues.append({
                    "model_id": model_id,
                    "issue": "academic_only_license",
                    "license": spec.license_type.value,
                    "recommendation": "Replace with OSS alternative before commercial deployment",
                })

            # Check fallback chain integrity
            for fallback_id in spec.fallback_chain:
                if fallback_id not in self._catalog:
                    issues.append({
                        "model_id": model_id,
                        "issue": "broken_fallback_chain",
                        "missing_fallback": fallback_id,
                        "recommendation": f"Register model '{fallback_id}' or update fallback chain",
                    })

        return issues
