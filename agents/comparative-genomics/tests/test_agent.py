"""Tests for the Comparative Genomics Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from comparative_genomics.agent import (
    _after_alignment,
    _after_branch_analysis,
    _determine_analyses,
    _route_branch,
    align_genomes_node,
    branch_analyses,
    conservation_analysis,
    interpret_results,
    phylogenetic_analysis,
    plan_analysis,
    summarize_results,
    synteny_analysis,
)
from comparative_genomics.state import ComparativeGenomicsState


def _base_state(**overrides: Any) -> ComparativeGenomicsState:
    defaults: dict[str, Any] = {
        "reference_genome": "GCF_000001405.40",
        "query_genomes": ["GCF_000001635.27"],
        "analysis_type": "whole_genome",
        "parameters": {},
        "alignment_results": {},
        "phylogenetic_tree": "",
        "synteny_blocks": [],
        "conserved_regions": [],
        "divergent_regions": [],
        "gene_families": [],
        "evolutionary_rates": {},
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
# Plan Analysis
# =====================================================================


class TestPlanAnalysis:
    @pytest.mark.asyncio
    @patch("comparative_genomics.agent._client")
    async def test_plan_creates_strategy(self, mock_client: MagicMock) -> None:
        plan_data = {
            "analysis_plan": {
                "alignment_method": "minimap2",
                "alignment_parameters": {"min_identity": 0.8},
                "phylogenetic_method": "iqtree",
                "phylogenetic_parameters": {"model": "GTR+G", "bootstrap_replicates": 200},
                "analyses_to_run": ["alignment", "phylogenetic", "conservation"],
                "conservation_window": 1000,
            },
            "rationale": "Closely related genomes, minimap2 is optimal",
            "expected_runtime": "moderate",
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state()
        result = await plan_analysis(state)

        assert result["status"] == "aligning"
        assert result["parameters"]["_alignment_method"] == "minimap2"
        assert "phylogenetic" in result["parameters"]["_analyses"]

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent._client")
    async def test_plan_fallback_on_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(analysis_type="synteny")
        result = await plan_analysis(state)

        assert result["status"] == "aligning"
        assert "synteny" in result["parameters"]["_analyses"]

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent._client")
    async def test_plan_whole_genome_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(analysis_type="whole_genome")
        result = await plan_analysis(state)

        analyses = result["parameters"]["_analyses"]
        assert "alignment" in analyses
        assert "conservation" in analyses
        assert "synteny" in analyses


# =====================================================================
# Align Genomes
# =====================================================================


class TestAlignGenomes:
    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.align_genomes", new_callable=AsyncMock)
    async def test_align_success(self, mock_align: AsyncMock) -> None:
        mock_align.return_value = {
            "aligned_blocks": [{"chr": "1", "start": 0, "end": 1000}],
            "statistics": {"coverage": 0.85, "mean_identity": 0.92},
            "method": "minimap2",
        }

        state = _base_state(
            parameters={"_alignment_method": "minimap2", "_alignment_params": {"min_identity": 0.7}},
        )
        result = await align_genomes_node(state)

        assert result["status"] == "analyzing"
        assert len(result["alignment_results"]["aligned_blocks"]) == 1

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.align_genomes", new_callable=AsyncMock)
    async def test_align_error(self, mock_align: AsyncMock) -> None:
        mock_align.side_effect = RuntimeError("MCP server unavailable")

        state = _base_state(parameters={"_alignment_method": "minimap2", "_alignment_params": {}})
        result = await align_genomes_node(state)

        assert result["status"] == "error"
        assert "MCP server unavailable" in result["error"]


# =====================================================================
# Phylogenetic Analysis
# =====================================================================


class TestPhylogeneticAnalysis:
    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.compute_evolutionary_rates", new_callable=AsyncMock)
    @patch("comparative_genomics.agent.build_phylogenetic_tree", new_callable=AsyncMock)
    async def test_phylogenetic_success(
        self, mock_tree: AsyncMock, mock_rates: AsyncMock
    ) -> None:
        mock_tree.return_value = {
            "newick": "((human:0.1,chimp:0.1):0.2,mouse:0.3);",
            "log_likelihood": -12345.6,
            "bootstrap_support": {"node1": 95, "node2": 88},
        }
        mock_rates.return_value = {
            "dn_ds": {"gene1": 0.5, "gene2": 1.8},
            "genes_under_selection": [{"gene": "gene2", "dn_ds": 1.8}],
        }

        state = _base_state(
            alignment_results={"aligned_blocks": [], "statistics": {}},
            parameters={"_phylo_method": "iqtree", "_phylo_params": {"model": "GTR+G"}},
        )
        result = await phylogenetic_analysis(state)

        assert result["phylogenetic_tree"] == "((human:0.1,chimp:0.1):0.2,mouse:0.3);"
        assert len(result["evolutionary_rates"]["genes_under_selection"]) == 1

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.build_phylogenetic_tree", new_callable=AsyncMock)
    async def test_phylogenetic_tree_error(self, mock_tree: AsyncMock) -> None:
        mock_tree.side_effect = RuntimeError("Tree construction failed")

        state = _base_state(
            alignment_results={},
            parameters={"_phylo_method": "iqtree", "_phylo_params": {}},
        )
        result = await phylogenetic_analysis(state)

        assert result["phylogenetic_tree"] == ""
        assert "error" in result["evolutionary_rates"]

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.compute_evolutionary_rates", new_callable=AsyncMock)
    @patch("comparative_genomics.agent.build_phylogenetic_tree", new_callable=AsyncMock)
    async def test_phylogenetic_rates_error_continues(
        self, mock_tree: AsyncMock, mock_rates: AsyncMock
    ) -> None:
        mock_tree.return_value = {"newick": "(A:0.1,B:0.2);", "log_likelihood": -100.0}
        mock_rates.side_effect = RuntimeError("PAML failed")

        state = _base_state(
            alignment_results={},
            parameters={"_phylo_method": "iqtree", "_phylo_params": {}},
        )
        result = await phylogenetic_analysis(state)

        assert result["phylogenetic_tree"] == "(A:0.1,B:0.2);"
        assert "error" in result["evolutionary_rates"]


# =====================================================================
# Synteny Analysis
# =====================================================================


class TestSyntenyAnalysis:
    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.find_synteny_blocks", new_callable=AsyncMock)
    async def test_synteny_success(self, mock_synteny: AsyncMock) -> None:
        mock_synteny.return_value = [
            {
                "genome_a_region": {"chr": "1", "start": 0, "end": 100000},
                "genome_b_region": {"chr": "2", "start": 5000, "end": 105000},
                "orientation": "same",
                "gene_count": 15,
                "conservation_score": 0.91,
            }
        ]

        state = _base_state(
            alignment_results={},
            parameters={"_alignment_params": {"min_block_size": 5000}},
        )
        result = await synteny_analysis(state)

        assert len(result["synteny_blocks"]) == 1
        assert result["synteny_blocks"][0]["query_genome"] == "GCF_000001635.27"

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.find_synteny_blocks", new_callable=AsyncMock)
    async def test_synteny_multiple_queries(self, mock_synteny: AsyncMock) -> None:
        mock_synteny.return_value = [
            {"orientation": "same", "gene_count": 10, "conservation_score": 0.85}
        ]

        state = _base_state(
            query_genomes=["genome_A", "genome_B"],
            alignment_results={},
            parameters={"_alignment_params": {}},
        )
        result = await synteny_analysis(state)

        assert len(result["synteny_blocks"]) == 2
        assert mock_synteny.call_count == 2

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.find_synteny_blocks", new_callable=AsyncMock)
    async def test_synteny_partial_failure(self, mock_synteny: AsyncMock) -> None:
        call_count = 0

        async def _side_effect(genome_a: str, genome_b: str, **kwargs: Any) -> list[dict]:
            nonlocal call_count
            call_count += 1
            if genome_b == "genome_B":
                raise RuntimeError("Synteny failed for genome_B")
            return [{"orientation": "same", "gene_count": 5}]

        mock_synteny.side_effect = _side_effect

        state = _base_state(
            query_genomes=["genome_A", "genome_B"],
            alignment_results={},
            parameters={"_alignment_params": {}},
        )
        result = await synteny_analysis(state)

        assert len(result["synteny_blocks"]) == 2
        assert "error" in result["synteny_blocks"][1]


# =====================================================================
# Conservation Analysis
# =====================================================================


class TestConservationAnalysis:
    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.identify_conserved_regions", new_callable=AsyncMock)
    async def test_conservation_success(self, mock_conserved: AsyncMock) -> None:
        mock_conserved.return_value = {
            "conserved": [
                {"chr": "1", "start": 1000, "end": 2000, "score": 0.95, "annotation": "exon"},
            ],
            "divergent": [
                {"chr": "3", "start": 50000, "end": 51000, "score": 0.3, "annotation": "intergenic"},
            ],
        }

        state = _base_state(
            alignment_results={"aligned_blocks": []},
            parameters={"_conservation_window": 500, "_alignment_params": {}},
        )
        result = await conservation_analysis(state)

        assert len(result["conserved_regions"]) == 1
        assert len(result["divergent_regions"]) == 1

    @pytest.mark.asyncio
    @patch("comparative_genomics.agent.identify_conserved_regions", new_callable=AsyncMock)
    async def test_conservation_error(self, mock_conserved: AsyncMock) -> None:
        mock_conserved.side_effect = RuntimeError("Service down")

        state = _base_state(
            alignment_results={},
            parameters={"_conservation_window": 500, "_alignment_params": {}},
        )
        result = await conservation_analysis(state)

        assert result["conserved_regions"] == []
        assert result["divergent_regions"] == []


# =====================================================================
# Interpret Results
# =====================================================================


class TestInterpretResults:
    @patch("comparative_genomics.agent._client")
    def test_interpret_produces_interpretation(self, mock_client: MagicMock) -> None:
        interpretation = {
            "interpretation": {
                "phylogenetic_relationships": "Close relationship between human and chimp",
                "genome_architecture": "High synteny conservation",
                "conservation_patterns": "Ultra-conserved elements in regulatory regions",
                "adaptive_evolution": "Immune genes show positive selection",
                "gene_family_dynamics": "Olfactory receptor expansion in mouse",
                "divergence_hotspots": "Telomeric regions rapidly evolving",
                "functional_implications": "Changes in immune and olfactory systems",
            },
            "key_findings": ["High synteny conservation", "Immune gene selection"],
            "confidence_notes": ["Limited to coding regions"],
            "suggested_followup": ["Include more primate genomes"],
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(interpretation))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            alignment_results={"statistics": {"coverage": 0.85}},
            conserved_regions=[{"chr": "1", "score": 0.95}],
            divergent_regions=[{"chr": "3", "score": 0.3}],
        )
        result = interpret_results(state)

        assert result["status"] == "summarizing"
        assert "_interpretation" in result["parameters"]
        assert len(result["parameters"]["_interpretation"]["key_findings"]) == 2

    @patch("comparative_genomics.agent._client")
    def test_interpret_fallback_on_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state()
        result = interpret_results(state)

        assert result["status"] == "summarizing"
        assert "error" in result["parameters"]["_interpretation"]


# =====================================================================
# Summarize
# =====================================================================


class TestSummarize:
    @patch("comparative_genomics.agent._client")
    def test_summary_generated(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Comparative Genomics Summary\n\nHigh synteny conservation observed.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            alignment_results={"statistics": {"coverage": 0.85}},
            synteny_blocks=[{"gene_count": 15}],
            conserved_regions=[{"score": 0.95}],
            parameters={"_interpretation": {"key_findings": ["Finding 1"]}},
        )
        result = summarize_results(state)

        assert result["status"] == "complete"
        assert "synteny" in result["summary"].lower()

    @patch("comparative_genomics.agent._client")
    def test_summary_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")

        state = _base_state(
            alignment_results={"statistics": {"coverage": 0.85}},
            synteny_blocks=[{"gene_count": 15}],
            conserved_regions=[{"score": 0.95}],
            divergent_regions=[{"score": 0.3}],
        )
        result = summarize_results(state)

        assert result["status"] == "complete"
        assert "whole_genome" in result["summary"]


# =====================================================================
# Conditional Edges
# =====================================================================


class TestAfterAlignment:
    def test_continues_on_success(self) -> None:
        state = _base_state(status="analyzing")
        assert _after_alignment(state) == "branch_analyses"

    def test_ends_on_error(self) -> None:
        state = _base_state(status="error")
        assert _after_alignment(state) == "__end__"


class TestDetermineAnalyses:
    def test_whole_genome_analyses(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["alignment", "conservation", "synteny"]},
        )
        branches = _determine_analyses(state)
        assert "synteny_analysis" in branches
        assert "conservation_analysis" in branches

    def test_phylogenetic_analysis_included(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["alignment", "phylogenetic"]},
        )
        branches = _determine_analyses(state)
        assert "phylogenetic_analysis" in branches

    def test_default_conservation(self) -> None:
        state = _base_state(parameters={"_analyses": []})
        branches = _determine_analyses(state)
        assert "conservation_analysis" in branches


class TestRouteBranch:
    def test_routes_to_phylogenetic_first(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["phylogenetic", "synteny", "conservation"]},
            messages=[],
        )
        assert _route_branch(state) == "phylogenetic_analysis"

    def test_routes_to_synteny_after_phylogenetic(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["phylogenetic", "synteny", "conservation"]},
            messages=[
                {"role": "system", "content": "Phylogenetic tree constructed: method=iqtree"},
            ],
        )
        assert _route_branch(state) == "synteny_analysis"

    def test_routes_to_conservation_after_synteny(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["phylogenetic", "synteny", "conservation"]},
            messages=[
                {"role": "system", "content": "Phylogenetic tree constructed: method=iqtree"},
                {"role": "system", "content": "Synteny analysis complete: 10 blocks"},
            ],
        )
        assert _route_branch(state) == "conservation_analysis"

    def test_routes_to_interpret_when_all_done(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["phylogenetic", "conservation"]},
            messages=[
                {"role": "system", "content": "Phylogenetic tree constructed: method=iqtree"},
                {"role": "system", "content": "Conservation analysis complete: 5 conserved"},
            ],
        )
        assert _route_branch(state) == "interpret_results"

    def test_skips_unplanned_analyses(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["conservation"]},
            messages=[],
        )
        # Should skip phylogenetic and synteny, go directly to conservation
        assert _route_branch(state) == "conservation_analysis"


class TestBranchAnalyses:
    def test_branch_creates_message(self) -> None:
        state = _base_state(
            parameters={"_analyses": ["phylogenetic", "conservation"]},
        )
        result = branch_analyses(state)
        assert any("Branching" in m["content"] for m in result["messages"])
