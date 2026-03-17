"""Tests for the Protein Design Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from protein_design.agent import (
    _QUALITY_THRESHOLD,
    _after_evaluate,
    _after_generate,
    evaluate_candidates,
    generate_candidates,
    plan_design,
    predict_structures,
    retry_generation,
    select_best,
    summarize,
)
from protein_design.state import ProteinDesignState


def _base_state(**overrides: Any) -> ProteinDesignState:
    defaults: dict[str, Any] = {
        "template_sequence": "",
        "design_type": "de_novo",
        "target_properties": {"stability": {"tm_target": 65}},
        "constraints": {"min_length": 80, "max_length": 300},
        "model": "esm3",
        "num_candidates": 5,
        "generated_sequences": [],
        "structure_predictions": [],
        "validation_results": {},
        "selected_candidates": [],
        "summary": "",
        "status": "planning",
        "error": None,
        "messages": [],
        "project_id": "proj_001",
        "org_id": "org_001",
    }
    defaults.update(overrides)
    return defaults  # type: ignore[return-value]


# =====================================================================
# Plan Design
# =====================================================================


class TestPlanDesign:
    @pytest.mark.asyncio
    @patch("protein_design.agent._client")
    async def test_plan_design_creates_strategy(self, mock_client: MagicMock) -> None:
        plan_data = {
            "strategy": "de_novo",
            "rationale": "No template provided, designing from scratch",
            "generation_parameters": {
                "temperature": 0.9,
                "top_k": 50,
                "repetition_penalty": 1.2,
                "max_length": 300,
                "num_candidates": 10,
            },
            "evaluation_criteria": [
                {"property": "stability", "weight": 0.5, "threshold": 60},
            ],
            "conserved_positions": [],
            "notes": "De novo design for stable globular protein",
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state()
        result = await plan_design(state)

        assert result["status"] == "generating"
        assert "_generation_parameters" in result["constraints"]
        assert result["constraints"]["_generation_parameters"]["temperature"] == 0.9

    @pytest.mark.asyncio
    @patch("protein_design.agent._client")
    async def test_plan_design_extracts_num_candidates(self, mock_client: MagicMock) -> None:
        plan_data = {
            "strategy": "optimization",
            "rationale": "Optimizing template",
            "generation_parameters": {"temperature": 0.5, "num_candidates": 20},
            "evaluation_criteria": [],
            "conserved_positions": [10, 11, 12],
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(design_type="optimization", template_sequence="MKWVTF")
        result = await plan_design(state)

        assert result["num_candidates"] == 20

    @pytest.mark.asyncio
    @patch("protein_design.agent._client")
    async def test_plan_design_fallback_on_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(design_type="de_novo")
        result = await plan_design(state)

        assert result["status"] == "generating"
        assert "_generation_parameters" in result["constraints"]
        assert result["constraints"]["_generation_parameters"]["temperature"] == 0.9

    @pytest.mark.asyncio
    @patch("protein_design.agent._client")
    async def test_plan_design_optimization_fallback_temp(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(design_type="optimization")
        result = await plan_design(state)

        assert result["constraints"]["_generation_parameters"]["temperature"] == 0.5


# =====================================================================
# Generate Candidates
# =====================================================================


class TestGenerateCandidates:
    @pytest.mark.asyncio
    @patch("protein_design.agent.generate_sequences", new_callable=AsyncMock)
    async def test_generate_returns_candidates(self, mock_gen: AsyncMock) -> None:
        mock_gen.return_value = [
            {"sequence": "MKWVTFISLLFLFSSAYS", "score": 0.85, "properties": {"mw": 2000}},
            {"sequence": "MKWVTFISLLFLFSSAYT", "score": 0.82, "properties": {"mw": 2010}},
        ]

        state = _base_state(
            status="generating",
            constraints={"min_length": 10, "_generation_parameters": {"temperature": 0.8}},
        )
        result = await generate_candidates(state)

        assert result["status"] == "predicting"
        assert len(result["generated_sequences"]) == 2

    @pytest.mark.asyncio
    @patch("protein_design.agent.generate_sequences", new_callable=AsyncMock)
    async def test_generate_error_sets_status(self, mock_gen: AsyncMock) -> None:
        mock_gen.side_effect = RuntimeError("MCP server unavailable")

        state = _base_state(status="generating")
        result = await generate_candidates(state)

        assert result["status"] == "error"
        assert "MCP server unavailable" in result["error"]


# =====================================================================
# Predict Structures
# =====================================================================


class TestPredictStructures:
    @pytest.mark.asyncio
    @patch("protein_design.agent.predict_candidate_structures", new_callable=AsyncMock)
    async def test_predict_structures_success(self, mock_pred: AsyncMock) -> None:
        mock_pred.return_value = [
            {"sequence": "MKWVTF", "pdb_string": "ATOM ...", "plddt": 85.0, "ptm": 0.82, "model": "esmfold"},
        ]

        state = _base_state(
            generated_sequences=[{"sequence": "MKWVTF", "score": 0.9, "properties": {}}],
        )
        result = await predict_structures(state)

        assert result["status"] == "evaluating"
        assert len(result["structure_predictions"]) == 1
        assert result["structure_predictions"][0]["plddt"] == 85.0

    @pytest.mark.asyncio
    async def test_predict_structures_no_candidates(self) -> None:
        state = _base_state(generated_sequences=[])
        result = await predict_structures(state)

        assert result["status"] == "error"
        assert "No candidate" in result["error"]

    @pytest.mark.asyncio
    @patch("protein_design.agent.predict_candidate_structures", new_callable=AsyncMock)
    async def test_predict_structures_error_continues(self, mock_pred: AsyncMock) -> None:
        mock_pred.side_effect = RuntimeError("GPU OOM")

        state = _base_state(
            generated_sequences=[{"sequence": "MKWVTF", "score": 0.9, "properties": {}}],
        )
        result = await predict_structures(state)

        assert result["status"] == "evaluating"
        assert len(result["structure_predictions"]) == 1
        assert "error" in result["structure_predictions"][0]


# =====================================================================
# Evaluate Candidates
# =====================================================================


class TestEvaluateCandidates:
    @pytest.mark.asyncio
    @patch("protein_design.agent.score_candidates", new_callable=AsyncMock)
    @patch("protein_design.agent.validate_sequences", new_callable=AsyncMock)
    async def test_evaluate_returns_scored_candidates(
        self, mock_validate: AsyncMock, mock_score: AsyncMock
    ) -> None:
        mock_validate.return_value = {"0": {"properties": {}, "meets_targets": True, "flags": []}}
        mock_score.return_value = [
            {
                "candidate_index": 0,
                "composite_score": 82.5,
                "recommendation": "strong_candidate",
                "rationale": "High stability and pLDDT",
            }
        ]

        state = _base_state(
            generated_sequences=[{"sequence": "MKWVTF", "score": 0.9, "properties": {}}],
            structure_predictions=[{"sequence": "MKWVTF", "plddt": 85.0, "ptm": 0.82}],
        )
        result = await evaluate_candidates(state)

        assert result["status"] == "selecting"
        assert len(result["selected_candidates"]) == 1
        assert result["selected_candidates"][0]["composite_score"] == 82.5

    @pytest.mark.asyncio
    @patch("protein_design.agent.score_candidates", new_callable=AsyncMock)
    @patch("protein_design.agent.validate_sequences", new_callable=AsyncMock)
    async def test_evaluate_handles_validation_error(
        self, mock_validate: AsyncMock, mock_score: AsyncMock
    ) -> None:
        mock_validate.side_effect = RuntimeError("Validation service down")
        mock_score.return_value = [
            {"candidate_index": 0, "composite_score": 70.0, "recommendation": "acceptable"}
        ]

        state = _base_state(
            generated_sequences=[{"sequence": "MKWVTF", "score": 0.9, "properties": {}}],
            structure_predictions=[{"sequence": "MKWVTF", "plddt": 75.0, "ptm": 0.7}],
        )
        result = await evaluate_candidates(state)

        assert result["status"] == "selecting"
        assert "_error" in result["validation_results"]


# =====================================================================
# Select Best
# =====================================================================


class TestSelectBest:
    def test_selects_top_candidates(self) -> None:
        scored = [
            {"candidate_index": 0, "composite_score": 90.0, "recommendation": "strong_candidate"},
            {"candidate_index": 1, "composite_score": 75.0, "recommendation": "acceptable"},
            {"candidate_index": 2, "composite_score": 30.0, "recommendation": "reject"},
        ]
        candidates = [
            {"sequence": "AAAA", "score": 0.9, "properties": {}},
            {"sequence": "BBBB", "score": 0.8, "properties": {}},
            {"sequence": "CCCC", "score": 0.3, "properties": {}},
        ]

        state = _base_state(
            selected_candidates=scored,
            generated_sequences=candidates,
        )
        result = select_best(state)

        assert result["status"] == "summarizing"
        # Should select the 2 passing candidates, not the reject
        assert len(result["selected_candidates"]) == 2
        assert result["selected_candidates"][0]["composite_score"] == 90.0

    def test_selects_top_3_when_none_pass(self) -> None:
        scored = [
            {"candidate_index": 0, "composite_score": 40.0, "recommendation": "marginal"},
            {"candidate_index": 1, "composite_score": 35.0, "recommendation": "reject"},
            {"candidate_index": 2, "composite_score": 20.0, "recommendation": "reject"},
        ]
        candidates = [
            {"sequence": "AAAA"},
            {"sequence": "BBBB"},
            {"sequence": "CCCC"},
        ]

        state = _base_state(
            selected_candidates=scored,
            generated_sequences=candidates,
        )
        result = select_best(state)

        assert len(result["selected_candidates"]) == 3

    def test_handles_empty_scored(self) -> None:
        state = _base_state(selected_candidates=[], generated_sequences=[])
        result = select_best(state)

        assert result["status"] == "summarizing"
        assert len(result["selected_candidates"]) == 0


# =====================================================================
# Summarize
# =====================================================================


class TestSummarize:
    @patch("protein_design.agent._client")
    def test_summary_generated(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Protein Design Summary\n\nDesigned 5 candidates with ESM-3.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            design_type="de_novo",
            model="esm3",
            generated_sequences=[{"sequence": "MKWVTF", "score": 0.9}],
            structure_predictions=[{"plddt": 85.0, "ptm": 0.82}],
            selected_candidates=[
                {"candidate_index": 0, "composite_score": 85.0, "recommendation": "strong_candidate"}
            ],
        )
        result = summarize(state)

        assert result["status"] == "complete"
        assert "ESM-3" in result["summary"]

    @patch("protein_design.agent._client")
    def test_summary_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")

        state = _base_state(
            design_type="optimization",
            model="esm3",
            generated_sequences=[{"sequence": "MKWVTF"}],
            selected_candidates=[{"composite_score": 80.0, "recommendation": "strong_candidate"}],
        )
        result = summarize(state)

        assert result["status"] == "complete"
        assert "optimization" in result["summary"]
        assert "esm3" in result["summary"]


# =====================================================================
# Conditional Edges
# =====================================================================


class TestAfterGenerate:
    def test_proceeds_on_success(self) -> None:
        state = _base_state(
            status="predicting",
            generated_sequences=[{"sequence": "MKWVTF"}],
        )
        assert _after_generate(state) == "predict_structures"

    def test_ends_on_error(self) -> None:
        state = _base_state(status="error", generated_sequences=[])
        assert _after_generate(state) == "__end__"

    def test_ends_on_empty_candidates(self) -> None:
        state = _base_state(status="predicting", generated_sequences=[])
        assert _after_generate(state) == "__end__"


class TestAfterEvaluate:
    def test_selects_best_when_quality_met(self) -> None:
        state = _base_state(
            selected_candidates=[
                {"composite_score": _QUALITY_THRESHOLD + 10, "recommendation": "strong_candidate"}
            ],
        )
        assert _after_evaluate(state) == "select_best"

    def test_retries_when_quality_low_first_time(self) -> None:
        state = _base_state(
            selected_candidates=[
                {"composite_score": _QUALITY_THRESHOLD - 10, "recommendation": "reject"}
            ],
            messages=[],
        )
        assert _after_evaluate(state) == "retry"

    def test_selects_best_after_max_retries(self) -> None:
        state = _base_state(
            selected_candidates=[
                {"composite_score": _QUALITY_THRESHOLD - 10, "recommendation": "reject"}
            ],
            messages=[
                {"role": "system", "content": "Retrying generation with increased diversity"},
            ],
        )
        assert _after_evaluate(state) == "select_best"


# =====================================================================
# Retry Generation
# =====================================================================


class TestRetryGeneration:
    def test_increases_temperature(self) -> None:
        state = _base_state(
            constraints={
                "min_length": 80,
                "_generation_parameters": {"temperature": 0.8, "top_k": 50},
            },
        )
        result = retry_generation(state)

        assert result["constraints"]["_generation_parameters"]["temperature"] == 1.0
        assert result["constraints"]["_generation_parameters"]["top_k"] == 75
        assert result["status"] == "generating"
        assert result["generated_sequences"] == []

    def test_caps_temperature_at_1_5(self) -> None:
        state = _base_state(
            constraints={
                "_generation_parameters": {"temperature": 1.4, "top_k": 90},
            },
        )
        result = retry_generation(state)

        assert result["constraints"]["_generation_parameters"]["temperature"] == 1.5
        assert result["constraints"]["_generation_parameters"]["top_k"] == 100
