"""Tests for model registry — fallback chains, health checks, license compliance."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from services.core.model_registry import (
    ConfidenceLevel,
    LicenseType,
    ModelCategory,
    ModelRegistry,
    ModelSpec,
)


@pytest.fixture
def registry() -> ModelRegistry:
    return ModelRegistry()


@pytest.fixture
def minimal_registry() -> ModelRegistry:
    catalog = {
        "model-a": ModelSpec(
            model_id="model-a",
            display_name="Model A",
            category=ModelCategory.STRUCTURE_PREDICTION,
            license_type=LicenseType.APACHE_2_0,
            license_url="https://example.com/license",
            version="1.0",
            provider="self-hosted",
            endpoint_url="http://localhost:8000/infer",
            health_check_url="http://localhost:8000/health",
            commercial_use_allowed=True,
            requires_gpu=True,
            min_gpu_memory_gb=24,
            estimated_latency_seconds=10.0,
            max_sequence_length=1024,
            fallback_chain=["model-b"],
            is_oss=True,
            citation="Test citation A.",
        ),
        "model-b": ModelSpec(
            model_id="model-b",
            display_name="Model B",
            category=ModelCategory.STRUCTURE_PREDICTION,
            license_type=LicenseType.MIT,
            license_url="https://example.com/license-b",
            version="2.0",
            provider="self-hosted",
            endpoint_url="http://localhost:8001/infer",
            health_check_url="http://localhost:8001/health",
            commercial_use_allowed=True,
            requires_gpu=True,
            min_gpu_memory_gb=16,
            estimated_latency_seconds=5.0,
            max_sequence_length=512,
            fallback_chain=[],
            is_oss=True,
            citation="Test citation B.",
        ),
        "model-c-nc": ModelSpec(
            model_id="model-c-nc",
            display_name="Model C (Non-Commercial)",
            category=ModelCategory.STRUCTURE_PREDICTION,
            license_type=LicenseType.CC_BY_NC_4_0,
            license_url="https://example.com/license-c",
            version="1.0",
            provider="self-hosted",
            endpoint_url="http://localhost:8002/infer",
            health_check_url="http://localhost:8002/health",
            commercial_use_allowed=False,
            requires_gpu=True,
            min_gpu_memory_gb=8,
            estimated_latency_seconds=3.0,
            max_sequence_length=256,
            fallback_chain=["model-b"],
            is_oss=True,
            citation="Test citation C.",
        ),
    }
    return ModelRegistry(catalog=catalog)


# ── Model Lookup ────────────────────────────────────────────────────────


class TestModelLookup:
    def test_get_model(self, registry: ModelRegistry) -> None:
        model = registry.get_model("chai-1")
        assert model is not None
        assert model.display_name == "Chai-1"
        assert model.license_type == LicenseType.APACHE_2_0

    def test_get_model_missing(self, registry: ModelRegistry) -> None:
        assert registry.get_model("nonexistent") is None

    def test_get_models_by_category(self, registry: ModelRegistry) -> None:
        structure_models = registry.get_models_by_category(ModelCategory.STRUCTURE_PREDICTION)
        assert len(structure_models) >= 3
        model_ids = [m.model_id for m in structure_models]
        assert "chai-1" in model_ids
        assert "boltz-2" in model_ids
        assert "esmfold" in model_ids

    def test_list_all_models(self, registry: ModelRegistry) -> None:
        models = registry.list_all_models()
        assert len(models) > 0
        assert all("model_id" in m for m in models)
        assert all("license" in m for m in models)
        assert all("is_oss" in m for m in models)


# ── Fallback Resolution ─────────────────────────────────────────────────


class TestFallbackResolution:
    def test_resolve_healthy_model(self, minimal_registry: ModelRegistry) -> None:
        model = minimal_registry.resolve_model("model-a")
        assert model.model_id == "model-a"

    def test_resolve_falls_back_when_unhealthy(self, minimal_registry: ModelRegistry) -> None:
        # Mark model-a as unhealthy
        minimal_registry._health_states["model-a"].is_healthy = False
        model = minimal_registry.resolve_model("model-a")
        assert model.model_id == "model-b"

    def test_resolve_skips_non_commercial(self, minimal_registry: ModelRegistry) -> None:
        model = minimal_registry.resolve_model(
            "model-c-nc", require_commercial_use=True
        )
        # model-c-nc is non-commercial, should fall back to model-b
        assert model.model_id == "model-b"

    def test_resolve_allows_non_commercial_when_not_required(self, minimal_registry: ModelRegistry) -> None:
        model = minimal_registry.resolve_model(
            "model-c-nc", require_commercial_use=False
        )
        assert model.model_id == "model-c-nc"

    def test_resolve_raises_when_no_fallback(self, minimal_registry: ModelRegistry) -> None:
        minimal_registry._health_states["model-a"].is_healthy = False
        minimal_registry._health_states["model-b"].is_healthy = False
        with pytest.raises(ValueError, match="No viable model found"):
            minimal_registry.resolve_model("model-a")

    def test_resolve_disabled_model(self, minimal_registry: ModelRegistry) -> None:
        minimal_registry.disable_model("model-a", reason="license change")
        model = minimal_registry.resolve_model("model-a")
        assert model.model_id == "model-b"

    def test_resolve_circular_fallback(self, minimal_registry: ModelRegistry) -> None:
        # Create a circular fallback chain — should not infinite loop
        minimal_registry._catalog["model-b"].fallback_chain.append("model-a")
        minimal_registry._health_states["model-a"].is_healthy = False
        model = minimal_registry.resolve_model("model-a")
        assert model.model_id == "model-b"


# ── Health Checking ─────────────────────────────────────────────────────


class TestHealthChecking:
    @pytest.mark.asyncio
    async def test_check_model_health_success(self, minimal_registry: ModelRegistry) -> None:
        mock_response = AsyncMock()
        mock_response.status_code = 200
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await minimal_registry.check_model_health("model-a")
        assert result is True

    @pytest.mark.asyncio
    async def test_check_model_health_failure(self, minimal_registry: ModelRegistry) -> None:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock()
        mock_client.get = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await minimal_registry.check_model_health("model-a")
        assert result is False
        assert minimal_registry._health_states["model-a"].consecutive_failures == 1

    @pytest.mark.asyncio
    async def test_check_model_health_trips_after_threshold(self, minimal_registry: ModelRegistry) -> None:
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock()
        mock_client.get = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            for _ in range(3):
                await minimal_registry.check_model_health("model-a")

        assert minimal_registry._health_states["model-a"].is_healthy is False

    def test_get_health_status(self, minimal_registry: ModelRegistry) -> None:
        status = minimal_registry.get_health_status("model-a")
        assert status["model_id"] == "model-a"
        assert status["is_healthy"] is True
        assert "license" in status


# ── Model Management ────────────────────────────────────────────────────


class TestModelManagement:
    def test_disable_enable_model(self, minimal_registry: ModelRegistry) -> None:
        minimal_registry.disable_model("model-a", reason="test")
        assert "model-a" in minimal_registry._disabled_models
        minimal_registry.enable_model("model-a")
        assert "model-a" not in minimal_registry._disabled_models

    def test_register_model(self, minimal_registry: ModelRegistry) -> None:
        new_spec = ModelSpec(
            model_id="model-d",
            display_name="Model D",
            category=ModelCategory.PROTEIN_EMBEDDING,
            license_type=LicenseType.MIT,
            license_url="https://example.com",
            version="1.0",
            provider="self-hosted",
            endpoint_url="http://localhost:8003/infer",
            health_check_url="http://localhost:8003/health",
            commercial_use_allowed=True,
            requires_gpu=True,
            min_gpu_memory_gb=4,
            estimated_latency_seconds=1.0,
            max_sequence_length=512,
            fallback_chain=[],
            is_oss=True,
            citation="Test.",
        )
        minimal_registry.register_model(new_spec)
        assert minimal_registry.get_model("model-d") is not None


# ── License Compliance ──────────────────────────────────────────────────


class TestLicenseCompliance:
    def test_audit_finds_non_commercial(self, minimal_registry: ModelRegistry) -> None:
        issues = minimal_registry.audit_license_compliance(require_commercial=True)
        nc_issues = [i for i in issues if i["issue"] == "commercial_use_not_allowed"]
        assert len(nc_issues) == 1
        assert nc_issues[0]["model_id"] == "model-c-nc"

    def test_audit_no_issues_when_not_required(self, minimal_registry: ModelRegistry) -> None:
        issues = minimal_registry.audit_license_compliance(require_commercial=False)
        nc_issues = [i for i in issues if i["issue"] == "commercial_use_not_allowed"]
        assert len(nc_issues) == 0

    def test_default_catalog_all_oss_structure_models(self, registry: ModelRegistry) -> None:
        structure_models = registry.get_models_by_category(ModelCategory.STRUCTURE_PREDICTION)
        for model in structure_models:
            assert model.is_oss is True, f"{model.model_id} should be OSS"
            assert model.commercial_use_allowed is True, f"{model.model_id} should allow commercial use"
