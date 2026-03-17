"""Tests for the Variant Effect Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from variant_effect.agent import (
    annotate_clinvar,
    assess_functional_impact,
    get_population_freq,
    predict_esm1v_node,
    predict_pathogenicity_node,
    prioritize,
    summarize,
    validate_variants,
)
from variant_effect.state import VariantEffectState
from variant_effect.tools import compute_functional_impact


def _base_state(**overrides: Any) -> VariantEffectState:
    defaults: VariantEffectState = {
        "variants": [
            {"chrom": "17", "pos": 43094464, "ref": "G", "alt": "A", "gene": "BRCA1", "hgvs_p": "p.R175H"},
            {"chrom": "7", "pos": 140753336, "ref": "A", "alt": "T", "gene": "BRAF", "hgvs_p": "p.V600E"},
        ],
        "genome": "GRCh38",
        "clinvar_annotations": None,
        "pathogenicity_scores": None,
        "esm1v_scores": None,
        "population_data": None,
        "functional_impact": None,
        "summary": "",
        "status": "validating",
        "error": None,
        "messages": [],
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestValidateVariants:
    def test_valid_variants(self) -> None:
        state = _base_state()
        result = validate_variants(state)
        assert result["status"] == "annotating"
        assert len(result["variants"]) == 2
        assert result["variants"][0]["chrom"] == "chr17"

    def test_empty_variant_list(self) -> None:
        state = _base_state(variants=[])
        result = validate_variants(state)
        assert result["status"] == "error"

    def test_invalid_chromosome(self) -> None:
        state = _base_state(
            variants=[{"chrom": "chr99", "pos": 100, "ref": "A", "alt": "T"}]
        )
        result = validate_variants(state)
        assert result["status"] == "error"

    def test_invalid_alleles(self) -> None:
        state = _base_state(
            variants=[{"chrom": "chr1", "pos": 100, "ref": "Z", "alt": "T"}]
        )
        result = validate_variants(state)
        assert result["status"] == "error"

    def test_chromosome_normalization(self) -> None:
        state = _base_state(
            variants=[{"chrom": "X", "pos": 100, "ref": "A", "alt": "T"}]
        )
        result = validate_variants(state)
        assert result["variants"][0]["chrom"] == "chrX"

    def test_mixed_valid_invalid(self) -> None:
        state = _base_state(
            variants=[
                {"chrom": "1", "pos": 100, "ref": "A", "alt": "T"},
                {"chrom": "99", "pos": 100, "ref": "A", "alt": "T"},
            ]
        )
        result = validate_variants(state)
        assert result["status"] == "annotating"
        assert len(result["variants"]) == 1

    def test_preserves_hgvs_p(self) -> None:
        state = _base_state(
            variants=[{"chrom": "17", "pos": 100, "ref": "A", "alt": "T", "hgvs_p": "p.R175H"}]
        )
        result = validate_variants(state)
        assert result["variants"][0]["hgvs_p"] == "p.R175H"


class TestAnnotateClinvar:
    @pytest.mark.asyncio
    @patch("variant_effect.agent.annotate_variants", new_callable=AsyncMock)
    async def test_successful_annotation(
        self, mock_annotate: AsyncMock
    ) -> None:
        mock_annotate.return_value = {
            "annotations": [
                {
                    "variant": "chr17:43094464:G>A",
                    "clinical_significance": "Pathogenic",
                    "review_status": "criteria_provided,_multiple_submitters",
                    "conditions": ["Hereditary breast and ovarian cancer"],
                },
            ]
        }

        state = _base_state()
        result = await annotate_clinvar(state)

        assert result["status"] == "predicting"
        assert len(result["clinvar_annotations"]["annotations"]) == 1

    @pytest.mark.asyncio
    @patch("variant_effect.agent.annotate_variants", new_callable=AsyncMock)
    async def test_annotation_failure(
        self, mock_annotate: AsyncMock
    ) -> None:
        mock_annotate.side_effect = RuntimeError("ClinVar timeout")
        state = _base_state()
        result = await annotate_clinvar(state)
        assert result["clinvar_annotations"]["error"] == "ClinVar timeout"


class TestPredictPathogenicity:
    @pytest.mark.asyncio
    @patch(
        "variant_effect.agent.predict_pathogenicity", new_callable=AsyncMock
    )
    async def test_successful_prediction(
        self, mock_predict: AsyncMock
    ) -> None:
        mock_predict.return_value = {
            "predictions": [
                {
                    "variant": "chr17:43094464:G>A",
                    "alphamissense": 0.95,
                    "eve": 0.88,
                    "cadd": 32.5,
                    "revel": 0.92,
                    "consensus": "pathogenic",
                },
            ]
        }

        state = _base_state()
        result = await predict_pathogenicity_node(state)

        assert result["status"] == "esm1v_predicting"
        assert result["pathogenicity_scores"]["predictions"][0]["cadd"] == 32.5


class TestPredictESM1v:
    @pytest.mark.asyncio
    @patch("variant_effect.agent.predict_esm1v_effects", new_callable=AsyncMock)
    async def test_successful_esm1v(self, mock_esm1v: AsyncMock) -> None:
        mock_esm1v.return_value = {
            "predictions": [
                {
                    "esm1v_score": -8.5,
                    "esm1v_rank": 0.92,
                    "interpretation": "deleterious",
                },
            ]
        }

        state = _base_state()
        result = await predict_esm1v_node(state)

        assert result["status"] == "querying"
        assert result["esm1v_scores"]["predictions"][0]["esm1v_score"] == -8.5

    @pytest.mark.asyncio
    async def test_esm1v_skips_non_missense(self) -> None:
        state = _base_state(
            variants=[
                {"chrom": "chr1", "pos": 100, "ref": "AT", "alt": "A"},
            ]
        )
        result = await predict_esm1v_node(state)
        assert result["status"] == "querying"
        assert result["esm1v_scores"]["predictions"] == []

    @pytest.mark.asyncio
    @patch("variant_effect.agent.predict_esm1v_effects", new_callable=AsyncMock)
    async def test_esm1v_failure(self, mock_esm1v: AsyncMock) -> None:
        mock_esm1v.side_effect = RuntimeError("GPU unavailable")
        state = _base_state()
        result = await predict_esm1v_node(state)
        assert result["status"] == "querying"
        assert "error" in result["esm1v_scores"]


class TestGetPopulationFreq:
    @pytest.mark.asyncio
    @patch(
        "variant_effect.agent.get_population_frequency",
        new_callable=AsyncMock,
    )
    async def test_successful_frequency(
        self, mock_freq: AsyncMock
    ) -> None:
        mock_freq.return_value = {
            "frequencies": [
                {
                    "variant": "chr17:43094464:G>A",
                    "global_af": 0.00001,
                    "nfe_af": 0.00002,
                },
            ]
        }

        state = _base_state()
        result = await get_population_freq(state)

        assert result["status"] == "impact_assessment"
        assert result["population_data"]["frequencies"][0]["global_af"] == 0.00001


class TestFunctionalImpact:
    @pytest.mark.asyncio
    async def test_pathogenic_variant(self) -> None:
        variants = [{"chrom": "chr17", "pos": 100, "ref": "G", "alt": "A"}]
        clinvar = {"annotations": [{"clinical_significance": "Pathogenic"}]}
        pathogenicity = {
            "predictions": [
                {"alphamissense": {"score": 0.95}, "cadd": {"phred_score": 30}, "revel": {"score": 0.85}},
            ],
        }

        result = await compute_functional_impact(
            variants=variants,
            clinvar=clinvar,
            pathogenicity=pathogenicity,
        )
        impacts = result["impacts"]
        assert len(impacts) == 1
        assert impacts[0]["integrated_score"] > 0.7
        assert impacts[0]["classification"] in ("pathogenic", "likely_pathogenic")
        assert "PP5" in impacts[0]["acmg_criteria"]

    @pytest.mark.asyncio
    async def test_benign_variant(self) -> None:
        variants = [{"chrom": "chr1", "pos": 100, "ref": "A", "alt": "T"}]
        clinvar = {"annotations": [{"clinical_significance": "Benign"}]}
        population = {"frequencies": [{"global": {"allele_frequency": 0.15}}]}

        result = await compute_functional_impact(
            variants=variants,
            clinvar=clinvar,
            population=population,
        )
        impacts = result["impacts"]
        assert len(impacts) == 1
        assert impacts[0]["integrated_score"] < 0.3
        assert "BA1" in impacts[0]["acmg_criteria"]

    @pytest.mark.asyncio
    async def test_esm1v_evidence(self) -> None:
        variants = [{"chrom": "chr1", "pos": 100, "ref": "A", "alt": "T"}]
        esm1v = {"predictions": [{"esm1v_score": -10.0}]}

        result = await compute_functional_impact(
            variants=variants,
            esm1v=esm1v,
        )
        impacts = result["impacts"]
        assert len(impacts) == 1
        assert "esm1v" in impacts[0]["evidence_sources"]
        assert impacts[0]["integrated_score"] > 0.5


class TestPrioritize:
    @patch("variant_effect.agent._client")
    def test_successful_prioritization(self, mock_client: MagicMock) -> None:
        prioritization = [
            {
                "priority": "critical",
                "confidence": "high",
                "acmg_criteria": ["PVS1", "PM2", "PP3"],
                "clinical_actionability": "actionable",
            },
            {
                "priority": "high",
                "confidence": "medium",
                "acmg_criteria": ["PM1", "PP3"],
                "clinical_actionability": "monitoring",
            },
        ]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(prioritization))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            variants=[
                {"chrom": "chr17", "pos": 43094464, "ref": "G", "alt": "A"},
                {"chrom": "chr7", "pos": 140753336, "ref": "A", "alt": "T"},
            ],
            clinvar_annotations={"annotations": []},
            pathogenicity_scores={"predictions": []},
            esm1v_scores={"predictions": []},
            population_data={"frequencies": []},
            functional_impact={"impacts": []},
        )
        result = prioritize(state)

        assert result["status"] == "summarizing"
        assert result["variants"][0]["priority"] == "critical"
        assert "PVS1" in result["variants"][0]["acmg_criteria"]
        assert result["variants"][0]["clinical_actionability"] == "actionable"

    @patch("variant_effect.agent._client")
    def test_prioritization_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state()
        result = prioritize(state)
        assert result["status"] == "summarizing"


class TestSummarize:
    @patch("variant_effect.agent._client")
    def test_successful_summary(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(
                text="## Critical Variants\nBRCA1 p.R175H is pathogenic with ESM-1v score -8.5."
            )
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            clinvar_annotations={"annotations": [{"clinical_significance": "Pathogenic"}]},
            pathogenicity_scores={"predictions": []},
            esm1v_scores={"predictions": [{"esm1v_score": -8.5}]},
            population_data={"frequencies": []},
            functional_impact={"impacts": []},
        )
        result = summarize(state)

        assert result["status"] == "complete"
        assert "BRCA1" in result["summary"]
        assert "ESM-1v" in result["summary"]

    @patch("variant_effect.agent._client")
    def test_summary_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(
            clinvar_annotations={"annotations": [{"x": 1}, {"x": 2}]},
            esm1v_scores={"predictions": [{"a": 1}]},
        )
        result = summarize(state)
        assert result["status"] == "complete"
        assert "2 variants" in result["summary"]
        assert "ESM-1v" in result["summary"]


class TestBuildGraph:
    def test_graph_compiles(self) -> None:
        from variant_effect.agent import build_variant_effect_graph

        graph = build_variant_effect_graph()
        assert graph is not None
