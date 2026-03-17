"""Tests for the Structure Prediction Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from structure_prediction.agent import (
    assess_quality_node,
    predict,
    retry_prediction,
    select_model,
    summarize_prediction,
)
from structure_prediction.state import StructurePredictionState


def _base_state(**overrides: Any) -> StructurePredictionState:
    defaults: StructurePredictionState = {
        "sequences": ["MKWVTFISLLFLFSSAYSRGVFRRDAHKSEVAHRFKDLGEENFKALVLIA"],
        "ligands": [],
        "model": "",
        "pdb_result": None,
        "quality_metrics": None,
        "retry_count": 0,
        "max_retries": 2,
        "quality_threshold": 70.0,
        "summary": "",
        "status": "selecting",
        "error": None,
        "messages": [],
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestSelectModel:
    @pytest.mark.asyncio
    async def test_user_specified_model(self) -> None:
        state = _base_state(model="chai-1")
        result = await select_model(state)
        assert result["model"] == "chai-1"
        assert result["status"] == "predicting"

    @pytest.mark.asyncio
    @patch("structure_prediction.agent.select_optimal_model", new_callable=AsyncMock)
    async def test_server_recommendation(self, mock_select: AsyncMock) -> None:
        mock_select.return_value = {
            "recommended_model": "boltz-2",
            "reasoning": "single chain, no ligands",
        }
        state = _base_state(model="")
        result = await select_model(state)
        assert result["model"] == "boltz-2"

    @pytest.mark.asyncio
    @patch("structure_prediction.agent.select_optimal_model", new_callable=AsyncMock)
    @patch("structure_prediction.agent._client")
    async def test_fallback_with_ligands(
        self, mock_client: MagicMock, mock_select: AsyncMock
    ) -> None:
        mock_select.side_effect = RuntimeError("server down")
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(model="", ligands=["CC(=O)OC1=CC=CC=C1C(=O)O"])
        result = await select_model(state)
        assert result["model"] == "chai-1"

    @pytest.mark.asyncio
    @patch("structure_prediction.agent.select_optimal_model", new_callable=AsyncMock)
    @patch("structure_prediction.agent._client")
    async def test_fallback_single_chain_no_ligands(
        self, mock_client: MagicMock, mock_select: AsyncMock
    ) -> None:
        mock_select.side_effect = RuntimeError("server down")
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(model="", ligands=[])
        result = await select_model(state)
        assert result["model"] == "esmfold"


class TestPredict:
    @pytest.mark.asyncio
    @patch("structure_prediction.agent.predict_structure", new_callable=AsyncMock)
    async def test_successful_prediction(self, mock_predict: AsyncMock) -> None:
        mock_predict.return_value = {
            "job_id": "job_123",
            "pdb_string": "ATOM ...",
            "scores": {"plddt": [85.0, 90.0, 88.0]},
            "model": "boltz-2",
        }
        state = _base_state(model="boltz-2")
        result = await predict(state)
        assert result["status"] == "assessing"
        assert result["pdb_result"]["job_id"] == "job_123"

    @pytest.mark.asyncio
    @patch("structure_prediction.agent.predict_structure", new_callable=AsyncMock)
    async def test_prediction_failure(self, mock_predict: AsyncMock) -> None:
        mock_predict.side_effect = RuntimeError("GPU OOM")
        state = _base_state(model="chai-1")
        result = await predict(state)
        assert result["status"] == "error"
        assert "GPU OOM" in result["error"]


class TestAssessQuality:
    @pytest.mark.asyncio
    @patch("structure_prediction.agent.assess_quality", new_callable=AsyncMock)
    async def test_quality_assessment(self, mock_assess: AsyncMock) -> None:
        mock_assess.return_value = {
            "mean_plddt": 88.5,
            "ptm": 0.85,
            "verdict": "high",
            "per_residue_plddt": [90.0, 85.0, 92.0],
        }
        state = _base_state(
            pdb_result={"pdb_string": "ATOM ...", "scores": {}}
        )
        result = await assess_quality_node(state)
        assert result["quality_metrics"]["mean_plddt"] == 88.5
        assert result["quality_metrics"]["verdict"] == "high"

    @pytest.mark.asyncio
    async def test_no_prediction_result(self) -> None:
        state = _base_state(pdb_result=None)
        result = await assess_quality_node(state)
        assert result["status"] == "error"

    @pytest.mark.asyncio
    @patch("structure_prediction.agent.assess_quality", new_callable=AsyncMock)
    async def test_assessment_error_continues(
        self, mock_assess: AsyncMock
    ) -> None:
        mock_assess.side_effect = RuntimeError("assessment failed")
        state = _base_state(
            pdb_result={"pdb_string": "ATOM ...", "scores": {}}
        )
        result = await assess_quality_node(state)
        assert result["quality_metrics"]["verdict"] == "unknown"


class TestRetryPrediction:
    def test_first_retry_increments_counter(self) -> None:
        state = _base_state(retry_count=0, model="esmfold")
        result = retry_prediction(state)
        assert result["retry_count"] == 1
        assert result["model"] == "esmfold"
        assert result["pdb_result"] is None

    def test_second_retry_upgrades_model(self) -> None:
        state = _base_state(retry_count=1, model="esmfold")
        result = retry_prediction(state)
        assert result["retry_count"] == 2
        assert result["model"] == "boltz-2"

    def test_second_retry_boltz_to_chai(self) -> None:
        state = _base_state(retry_count=1, model="boltz-2")
        result = retry_prediction(state)
        assert result["model"] == "chai-1"


class TestSummarize:
    @patch("structure_prediction.agent._client")
    def test_summary_generated(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Structure Summary\nHigh-quality prediction with mean pLDDT of 88.5.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            model="boltz-2",
            pdb_result={"pdb_string": "ATOM ...", "model": "boltz-2"},
            quality_metrics={"mean_plddt": 88.5, "verdict": "high"},
        )
        result = summarize_prediction(state)
        assert result["status"] == "complete"
        assert "88.5" in result["summary"]

    @patch("structure_prediction.agent._client")
    def test_summary_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(
            model="boltz-2",
            quality_metrics={"mean_plddt": 88.5, "verdict": "high"},
        )
        result = summarize_prediction(state)
        assert result["status"] == "complete"
        assert "boltz-2" in result["summary"]
