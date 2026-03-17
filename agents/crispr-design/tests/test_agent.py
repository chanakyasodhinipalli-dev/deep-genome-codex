"""Tests for the CRISPR Design Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from crispr_design.agent import (
    annotate,
    design_cloning_oligos,
    design_library,
    design_primers,
    design_repair,
    extract_targets_and_pams,
    fetch_gene_information,
    generate_guide_candidates,
    off_target_prediction,
    score_efficiency,
    select_top_guides,
    specificity_scoring,
    summarize,
    validate_input,
)
from crispr_design.state import CRISPRDesignState


def _base_state(**overrides: Any) -> CRISPRDesignState:
    defaults: CRISPRDesignState = {
        "target_gene": "BRCA1",
        "target_region": "knockout",
        "species": "human",
        "crispr_system": "SpCas9",
        "application": "knockout",
        "parameters": {},
        "messages": [],
        "status": "validating",
        "error": None,
        "job_start_time": None,
        "checkpoint_id": None,
        "is_resuming": False,
        "gene_info": None,
        "target_sequences": None,
        "guide_candidates": None,
        "off_target_analysis": None,
        "efficiency_predictions": None,
        "selected_guides": None,
        "repair_templates": None,
        "screening_library": None,
        "validation_primers": None,
        "summary": "",
        "annotations": None,
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestValidateInput:
    @pytest.mark.asyncio
    async def test_valid_input(self) -> None:
        state = _base_state()
        result = await validate_input(state)
        assert result["status"] == "designing"
        assert result["job_start_time"] is not None

    @pytest.mark.asyncio
    async def test_missing_gene(self) -> None:
        state = _base_state(target_gene="")
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "No target gene" in result["error"]

    @pytest.mark.asyncio
    async def test_missing_species(self) -> None:
        state = _base_state(species="")
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "No species" in result["error"]

    @pytest.mark.asyncio
    async def test_unsupported_crispr_system(self) -> None:
        state = _base_state(crispr_system="ZFN")
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "Unsupported CRISPR system" in result["error"]

    @pytest.mark.asyncio
    async def test_unsupported_application(self) -> None:
        state = _base_state(application="therapy")
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "Unsupported application" in result["error"]

    @pytest.mark.asyncio
    async def test_cas12a_normalization(self) -> None:
        state = _base_state(crispr_system="Cpf1")
        result = await validate_input(state)
        assert result["status"] == "designing"
        assert result["crispr_system"] == "Cas12a"

    @pytest.mark.asyncio
    async def test_cas12a_slash_notation(self) -> None:
        state = _base_state(crispr_system="Cas12a/Cpf1")
        result = await validate_input(state)
        assert result["crispr_system"] == "Cas12a"


class TestFetchGeneInformation:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.fetch_gene_info", new_callable=AsyncMock)
    async def test_fetches_gene_info(self, mock_fetch: AsyncMock) -> None:
        mock_fetch.return_value = {
            "gene_id": "ENSG00000012048",
            "symbol": "BRCA1",
            "chromosome": "17",
            "start": 43044295,
            "end": 43170245,
            "strand": "-",
            "transcript_ids": ["ENST00000357654"],
            "exon_coordinates": [
                {"exon_number": 1, "start": 43044295, "end": 43044573, "length": 278},
                {"exon_number": 2, "start": 43045677, "end": 43045802, "length": 125},
            ],
        }
        state = _base_state()
        result = await fetch_gene_information(state)
        assert result["gene_info"]["symbol"] == "BRCA1"
        assert len(result["gene_info"]["exon_coordinates"]) == 2

    @pytest.mark.asyncio
    @patch("crispr_design.agent.fetch_gene_info", new_callable=AsyncMock)
    async def test_handles_fetch_error(self, mock_fetch: AsyncMock) -> None:
        mock_fetch.side_effect = RuntimeError("Gene not found")
        state = _base_state()
        result = await fetch_gene_information(state)
        assert result["gene_info"]["error"] == "Gene not found"
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_skips_on_resume(self) -> None:
        state = _base_state(
            is_resuming=True,
            gene_info={"gene_id": "ENSG00000012048", "symbol": "BRCA1"},
        )
        result = await fetch_gene_information(state)
        assert "gene_info" not in result
        assert "restored from checkpoint" in result["messages"][-1]["content"]


class TestExtractTargetsAndPams:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.find_pam_sites", new_callable=AsyncMock)
    @patch("crispr_design.agent.extract_target_sequences", new_callable=AsyncMock)
    async def test_extracts_targets(
        self,
        mock_extract: AsyncMock,
        mock_pam: AsyncMock,
    ) -> None:
        mock_extract.return_value = {
            "genomic_sequence": "ATCGATCG" * 100,
            "exon_sequences": {"1": "ATCGATCG" * 20},
        }
        mock_pam.return_value = {
            "pam_sites": [
                {"position": "chr17:43044300", "strand": "+", "pam_sequence": "AGG",
                 "guide_sequence": "ACGTACGTACGTACGTACGT", "gc_content": 50.0},
            ],
        }
        state = _base_state(
            gene_info={"gene_id": "ENSG00000012048", "symbol": "BRCA1"},
        )
        result = await extract_targets_and_pams(state)
        assert len(result["target_sequences"]["pam_sites"]) == 1

    @pytest.mark.asyncio
    async def test_skips_without_gene_info(self) -> None:
        state = _base_state(gene_info=None)
        result = await extract_targets_and_pams(state)
        assert result["status"] == "error"


class TestGenerateGuideCandidates:
    @patch("crispr_design.agent._client")
    def test_generates_candidates(self, mock_client: MagicMock) -> None:
        plan = {
            "n_guides_to_generate": 5,
            "gc_range": [30, 70],
            "avoid_polyT": True,
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            target_sequences={
                "pam_sites": [
                    {"position": f"chr17:{43044300 + i}", "strand": "+",
                     "pam_sequence": "AGG",
                     "guide_sequence": f"ACGTACGTACGTACG{'ACGT'[i % 4]}ACGT",
                     "gc_content": 50.0}
                    for i in range(10)
                ],
            },
        )
        result = generate_guide_candidates(state)
        assert len(result["guide_candidates"]["guides"]) <= 5
        assert result["guide_candidates"]["n_candidates"] > 0

    def test_no_pam_sites(self) -> None:
        state = _base_state(target_sequences={"pam_sites": []})
        result = generate_guide_candidates(state)
        assert result["guide_candidates"]["error"] is not None

    def test_filters_polyt(self) -> None:
        state = _base_state(
            target_sequences={
                "pam_sites": [
                    {"position": "chr17:43044300", "strand": "+",
                     "pam_sequence": "AGG",
                     "guide_sequence": "ACGTTTTTACGTACGTACGT",
                     "gc_content": 45.0},
                    {"position": "chr17:43044350", "strand": "+",
                     "pam_sequence": "AGG",
                     "guide_sequence": "ACGTACGTACGTACGTACGT",
                     "gc_content": 50.0},
                ],
            },
        )
        # Use fallback planner (no mock for _client)
        with patch("crispr_design.agent._client") as mock_client:
            mock_client.messages.create.side_effect = RuntimeError("test")
            result = generate_guide_candidates(state)

        guides = result["guide_candidates"]["guides"]
        for g in guides:
            assert "TTTT" not in g["sequence"].upper()


class TestScoreEfficiency:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.score_on_target_efficiency", new_callable=AsyncMock)
    async def test_scores_guides(self, mock_score: AsyncMock) -> None:
        mock_score.return_value = {
            "scores": [
                {"predicted_efficiency": 0.85, "model_used": "rule_set_2", "confidence": 0.9},
            ],
        }
        state = _base_state(
            guide_candidates={
                "guides": [{"sequence": "ACGTACGTACGTACGTACGT", "pam": "AGG"}],
                "n_candidates": 1,
            },
        )
        result = await score_efficiency(state)
        assert result["guide_candidates"]["guides"][0]["on_target_score"] == 0.85

    @pytest.mark.asyncio
    async def test_skips_no_candidates(self) -> None:
        state = _base_state(guide_candidates={"guides": []})
        result = await score_efficiency(state)
        assert result["efficiency_predictions"]["error"] is not None


class TestOffTargetPrediction:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.predict_off_targets", new_callable=AsyncMock)
    async def test_predicts_off_targets(self, mock_predict: AsyncMock) -> None:
        mock_predict.return_value = {
            "per_guide": [
                {
                    "guide_sequence": "ACGTACGTACGTACGTACGT",
                    "off_target_sites": [
                        {"chromosome": "chr5", "position": 1000, "mismatch_count": 3,
                         "gene_context": "intergenic"},
                    ],
                },
            ],
        }
        state = _base_state(
            guide_candidates={
                "guides": [{"sequence": "ACGTACGTACGTACGTACGT", "pam": "AGG"}],
                "n_candidates": 1,
            },
        )
        result = await off_target_prediction(state)
        assert len(result["off_target_analysis"]["per_guide"]) == 1


class TestSpecificityScoring:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.score_specificity", new_callable=AsyncMock)
    async def test_scores_specificity(self, mock_spec: AsyncMock) -> None:
        mock_spec.return_value = {
            "per_guide": [
                {"guide_sequence": "ACGTACGTACGTACGTACGT",
                 "cfd_score": 0.95, "mit_specificity": 0.88,
                 "aggregate_specificity": 0.91},
            ],
        }
        state = _base_state(
            guide_candidates={
                "guides": [{"sequence": "ACGTACGTACGTACGTACGT", "pam": "AGG"}],
                "n_candidates": 1,
            },
            off_target_analysis={"per_guide": [{"guide_sequence": "ACGTACGTACGTACGTACGT"}]},
        )
        result = await specificity_scoring(state)
        assert result["guide_candidates"]["guides"][0]["specificity_score"] == 0.91


class TestSelectTopGuides:
    @patch("crispr_design.agent._client")
    def test_selects_guides_with_llm(self, mock_client: MagicMock) -> None:
        selection = {
            "selected_guides": [
                {
                    "rank": 1,
                    "sequence": "ACGTACGTACGTACGTACGT",
                    "pam": "AGG",
                    "position": "chr17:43094000",
                    "strand": "+",
                    "on_target_score": 0.85,
                    "specificity_score": 0.92,
                    "gc_content": 50.0,
                    "rationale": "Best combined score.",
                },
            ],
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(selection))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            guide_candidates={
                "guides": [
                    {"sequence": "ACGTACGTACGTACGTACGT", "pam": "AGG",
                     "on_target_score": 0.85, "specificity_score": 0.92,
                     "gc_content": 50.0, "position": "chr17:43094000", "strand": "+"},
                ],
                "n_candidates": 1,
            },
            off_target_analysis={"per_guide": []},
        )
        result = select_top_guides(state)
        assert len(result["selected_guides"]["top_guides"]) == 1
        assert result["selected_guides"]["top_guides"][0]["rank"] == 1

    @patch("crispr_design.agent._client")
    def test_fallback_on_llm_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")
        state = _base_state(
            guide_candidates={
                "guides": [
                    {"sequence": "GUIDE1", "pam": "AGG",
                     "on_target_score": 0.85, "specificity_score": 0.90,
                     "gc_content": 50.0, "position": "pos1", "strand": "+"},
                    {"sequence": "GUIDE2", "pam": "AGG",
                     "on_target_score": 0.70, "specificity_score": 0.95,
                     "gc_content": 55.0, "position": "pos2", "strand": "-"},
                ],
                "n_candidates": 2,
            },
        )
        result = select_top_guides(state)
        assert len(result["selected_guides"]["top_guides"]) == 2


class TestDesignRepair:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.design_repair_template", new_callable=AsyncMock)
    async def test_designs_for_knockin(self, mock_repair: AsyncMock) -> None:
        mock_repair.return_value = {
            "HDR_template": "ATCG" * 500,
            "ssODN_design": None,
            "homology_arms": {"left_arm": "ATCG" * 200, "right_arm": "GCTA" * 200},
            "edit_sequence": "GFP_SEQUENCE",
            "total_length": 2000,
        }
        state = _base_state(
            application="knockin",
            gene_info={"gene_id": "ENSG00000012048", "symbol": "BRCA1"},
            parameters={"edit_type": "insertion", "desired_edit": "C-terminal GFP tag"},
        )
        result = await design_repair(state)
        assert result["repair_templates"]["total_length"] == 2000

    @pytest.mark.asyncio
    async def test_skips_for_knockout(self) -> None:
        state = _base_state(application="knockout")
        result = await design_repair(state)
        assert "repair_templates" not in result


class TestDesignLibrary:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.design_screening_library", new_callable=AsyncMock)
    async def test_designs_library(self, mock_lib: AsyncMock) -> None:
        mock_lib.return_value = {
            "library_design": [{"gene": "BRCA1", "guides": ["G1", "G2"]}],
            "coverage": {"total_guides": 60, "genes_covered": 10, "genes_failed": 0},
            "guide_distribution": {"mean_score": 0.75},
        }
        state = _base_state(
            application="screening",
            parameters={"gene_list": ["BRCA1", "TP53", "EGFR"]},
        )
        result = await design_library(state)
        assert result["screening_library"]["coverage"]["total_guides"] == 60

    @pytest.mark.asyncio
    async def test_skips_for_knockout(self) -> None:
        state = _base_state(application="knockout")
        result = await design_library(state)
        assert "screening_library" not in result


class TestDesignPrimers:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.design_genotyping_primers", new_callable=AsyncMock)
    async def test_designs_primers(self, mock_primers: AsyncMock) -> None:
        mock_primers.return_value = {
            "genotyping_primers": {"forward": "ATCGATCG", "reverse": "GCTAGCTA"},
            "sequencing_primers": {"forward": "ATCGATCG"},
            "qpcr_primers": {"forward": "ATCG", "reverse": "GCTA"},
        }
        state = _base_state(
            selected_guides={
                "top_guides": [
                    {"sequence": "ACGTACGTACGTACGTACGT", "position": "chr17:43094000"},
                ],
            },
            gene_info={"chromosome": "17"},
        )
        result = await design_primers(state)
        assert result["validation_primers"]["genotyping_primers"] is not None

    @pytest.mark.asyncio
    async def test_skips_without_guides(self) -> None:
        state = _base_state(selected_guides={"top_guides": []})
        result = await design_primers(state)
        assert result["validation_primers"]["error"] is not None


class TestDesignCloningOligos:
    @pytest.mark.asyncio
    @patch("crispr_design.agent.design_oligos", new_callable=AsyncMock)
    async def test_designs_oligos(self, mock_oligos: AsyncMock) -> None:
        mock_oligos.return_value = {
            "oligos": [
                {"guide_sequence": "ACGTACGTACGTACGTACGT",
                 "top_strand": "CACCGACGTACGTACGTACGTACGT",
                 "bottom_strand": "AAACACGTACGTACGTACGTACGTC",
                 "vector_backbone": "pLentiCRISPRv2",
                 "scaffold_sequence": "GTTTTAGAGCTA..."},
            ],
        }
        state = _base_state(
            selected_guides={
                "top_guides": [
                    {"sequence": "ACGTACGTACGTACGTACGT", "pam": "AGG"},
                ],
            },
        )
        result = await design_cloning_oligos(state)
        guides = result["selected_guides"]["top_guides"]
        assert guides[0]["top_strand_oligo"] == "CACCGACGTACGTACGTACGTACGT"


class TestAnnotate:
    def test_annotate_compiles_all_results(self) -> None:
        state = _base_state(
            gene_info={
                "symbol": "BRCA1",
                "gene_id": "ENSG00000012048",
                "chromosome": "17",
                "exon_coordinates": [{"exon_number": 1}],
            },
            selected_guides={
                "top_guides": [
                    {"on_target_score": 0.85, "specificity_score": 0.92},
                    {"on_target_score": 0.78, "specificity_score": 0.88},
                ],
            },
            off_target_analysis={
                "per_guide": [
                    {"off_target_sites": [{"mismatch_count": 3}]},
                    {"off_target_sites": []},
                ],
            },
            validation_primers={
                "genotyping_primers": {"forward": "ATCG"},
                "sequencing_primers": {"forward": "ATCG"},
                "qpcr_primers": None,
            },
        )
        result = annotate(state)
        annotations = result["annotations"]
        assert annotations["gene"]["symbol"] == "BRCA1"
        assert annotations["guides"]["n_selected"] == 2
        assert annotations["guides"]["best_efficiency"] == 0.85
        assert annotations["off_target_summary"]["total_off_target_sites"] == 1
        assert annotations["validation"]["has_genotyping_primers"] is True

    def test_annotate_handles_no_results(self) -> None:
        state = _base_state()
        result = annotate(state)
        assert result["annotations"] == {}


class TestSummarize:
    @patch("crispr_design.agent._client")
    def test_summarize_generates_text(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Design Overview\nCRISPR knockout of BRCA1 using SpCas9.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            selected_guides={
                "top_guides": [{"sequence": "ACGTACGTACGTACGTACGT"}],
            },
            annotations={"gene": {"symbol": "BRCA1"}},
        )
        result = summarize(state)
        assert result["status"] == "complete"
        assert "BRCA1" in result["summary"]

    @patch("crispr_design.agent._client")
    def test_summarize_handles_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(selected_guides={"top_guides": []})
        result = summarize(state)
        assert result["status"] == "error"


class TestGraphConstruction:
    def test_graph_compiles(self) -> None:
        from crispr_design.agent import build_crispr_design_graph

        graph = build_crispr_design_graph()
        assert graph is not None
