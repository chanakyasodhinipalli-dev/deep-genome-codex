"""Tests for the Pathway Analysis Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pathway_analysis.agent import (
    detect_modules,
    find_drug_targets,
    get_interactions_node,
    run_enrichment,
    synthesize,
    validate_genes,
)
from pathway_analysis.state import PathwayAnalysisState
from pathway_analysis.tools import detect_network_modules


def _base_state(**overrides: Any) -> PathwayAnalysisState:
    defaults: PathwayAnalysisState = {
        "gene_list": ["BRCA1", "TP53", "EGFR", "PTEN", "AKT1"],
        "organism": "Homo sapiens",
        "expression_data": None,
        "enrichment_results": None,
        "interaction_network": None,
        "network_modules": None,
        "drug_targets": None,
        "hub_genes": None,
        "summary": "",
        "status": "validating",
        "error": None,
        "messages": [],
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestValidateGenes:
    @patch("pathway_analysis.agent._client")
    def test_successful_validation(self, mock_client: MagicMock) -> None:
        validation_result = {
            "validated_genes": ["BRCA1", "TP53", "EGFR", "PTEN", "AKT1"],
            "aliases_resolved": {},
            "unresolved": [],
            "organism": "Homo sapiens",
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(validation_result))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state()
        result = validate_genes(state)

        assert result["status"] == "enriching"
        assert len(result["gene_list"]) == 5

    @patch("pathway_analysis.agent._client")
    def test_alias_resolution(self, mock_client: MagicMock) -> None:
        validation_result = {
            "validated_genes": ["TP53", "EGFR"],
            "aliases_resolved": {"p53": "TP53"},
            "unresolved": [],
            "organism": "Homo sapiens",
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(validation_result))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(gene_list=["p53", "EGFR"])
        result = validate_genes(state)

        assert "TP53" in result["gene_list"]
        assert result["status"] == "enriching"

    def test_empty_gene_list(self) -> None:
        state = _base_state(gene_list=[])
        result = validate_genes(state)
        assert result["status"] == "error"

    @patch("pathway_analysis.agent._client")
    def test_validation_fallback_on_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API error")
        state = _base_state()
        result = validate_genes(state)
        assert result["status"] == "enriching"


class TestRunEnrichment:
    @pytest.mark.asyncio
    @patch("pathway_analysis.agent.get_pathways", new_callable=AsyncMock)
    async def test_successful_enrichment(
        self, mock_pathways: AsyncMock
    ) -> None:
        mock_pathways.return_value = {
            "pathways": [
                {
                    "id": "hsa04110",
                    "name": "Cell cycle",
                    "source": "kegg",
                    "pvalue": 1e-8,
                    "genes": ["TP53", "BRCA1"],
                },
                {
                    "id": "R-HSA-69620",
                    "name": "Cell Cycle Checkpoints",
                    "source": "reactome",
                    "pvalue": 1e-6,
                    "genes": ["TP53", "BRCA1", "PTEN"],
                },
                {
                    "id": "WP3888",
                    "name": "VEGFA-VEGFR2 Signaling",
                    "source": "wikipathways",
                    "pvalue": 0.01,
                    "genes": ["EGFR"],
                },
            ],
            "background_size": 20000,
        }

        state = _base_state()
        result = await run_enrichment(state)

        assert len(result["enrichment_results"]["pathways"]) == 3
        assert result["status"] == "networking"

    @pytest.mark.asyncio
    @patch("pathway_analysis.agent.get_pathways", new_callable=AsyncMock)
    async def test_enrichment_failure(self, mock_pathways: AsyncMock) -> None:
        mock_pathways.side_effect = RuntimeError("timeout")
        state = _base_state()
        result = await run_enrichment(state)
        assert result["enrichment_results"]["error"] == "timeout"


class TestGetInteractions:
    @pytest.mark.asyncio
    @patch("pathway_analysis.agent.get_interactions", new_callable=AsyncMock)
    async def test_successful_interactions(
        self, mock_interactions: AsyncMock
    ) -> None:
        mock_interactions.return_value = {
            "nodes": [
                {"id": "BRCA1", "name": "BRCA1"},
                {"id": "TP53", "name": "TP53"},
                {"id": "EGFR", "name": "EGFR"},
            ],
            "edges": [
                {"source": "BRCA1", "target": "TP53", "score": 0.95},
                {"source": "TP53", "target": "EGFR", "score": 0.72},
            ],
            "network_stats": {"density": 0.67, "clustering_coefficient": 0.5},
        }

        state = _base_state()
        result = await get_interactions_node(state)

        assert len(result["interaction_network"]["edges"]) == 2
        assert result["status"] == "module_detection"


class TestDetectModules:
    def test_module_detection_with_network(self) -> None:
        nodes = [
            {"id": "BRCA1", "name": "BRCA1"},
            {"id": "TP53", "name": "TP53"},
            {"id": "EGFR", "name": "EGFR"},
            {"id": "PTEN", "name": "PTEN"},
            {"id": "AKT1", "name": "AKT1"},
        ]
        edges = [
            {"source": "BRCA1", "target": "TP53", "score": 0.95},
            {"source": "EGFR", "target": "PTEN", "score": 0.85},
            {"source": "PTEN", "target": "AKT1", "score": 0.90},
            {"source": "EGFR", "target": "AKT1", "score": 0.80},
        ]

        result = detect_network_modules(nodes, edges)

        assert "modules" in result
        assert "modularity_score" in result
        assert "hub_genes" in result
        assert len(result["modules"]) >= 1
        assert len(result["hub_genes"]) > 0

    def test_module_detection_empty_network(self) -> None:
        result = detect_network_modules([], [])
        assert result["modules"] == []
        assert result["modularity_score"] == 0.0

    @patch("pathway_analysis.agent._client")
    def test_detect_modules_node(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="Module 0 represents DNA repair genes.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            interaction_network={
                "nodes": [
                    {"id": "BRCA1", "name": "BRCA1"},
                    {"id": "TP53", "name": "TP53"},
                ],
                "edges": [
                    {"source": "BRCA1", "target": "TP53", "score": 0.95},
                ],
            }
        )
        result = detect_modules(state)
        assert result["status"] == "targeting"
        assert result["network_modules"] is not None
        assert len(result["hub_genes"]) > 0

    def test_detect_modules_skips_empty(self) -> None:
        state = _base_state(
            interaction_network={"nodes": [], "edges": []}
        )
        result = detect_modules(state)
        assert result["status"] == "targeting"
        assert result["network_modules"]["modules"] == []


class TestFindDrugTargets:
    @pytest.mark.asyncio
    @patch("pathway_analysis.agent.get_drug_targets", new_callable=AsyncMock)
    async def test_successful_drug_targets(
        self, mock_drugs: AsyncMock
    ) -> None:
        mock_drugs.return_value = {
            "targets": [
                {
                    "gene": "EGFR",
                    "drug": "Erlotinib",
                    "mechanism": "tyrosine kinase inhibitor",
                    "phase": "Approved",
                    "source": "DrugBank",
                },
            ]
        }

        state = _base_state(hub_genes=[{"gene": "EGFR", "degree_centrality": 0.8}])
        result = await find_drug_targets(state)

        assert len(result["drug_targets"]["targets"]) == 1
        assert result["drug_targets"]["targets"][0]["drug"] == "Erlotinib"

    @pytest.mark.asyncio
    @patch("pathway_analysis.agent.get_drug_targets", new_callable=AsyncMock)
    async def test_prioritizes_hub_genes(self, mock_drugs: AsyncMock) -> None:
        mock_drugs.return_value = {"targets": []}
        state = _base_state(hub_genes=[{"gene": "TP53", "degree_centrality": 0.9}])
        await find_drug_targets(state)

        # Verify that hub genes are prioritized in the call
        call_args = mock_drugs.call_args
        gene_list = call_args.kwargs.get("gene_list", call_args.args[0] if call_args.args else [])
        assert gene_list[0] == "TP53"


class TestSynthesize:
    @patch("pathway_analysis.agent._client")
    def test_successful_synthesis(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Pathway Analysis Summary\nCell cycle pathways enriched.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            enrichment_results={"pathways": [{"id": "hsa04110"}]},
            interaction_network={"edges": []},
            network_modules={"modules": [{"id": 0, "genes": ["TP53", "BRCA1"]}]},
            hub_genes=[{"gene": "TP53", "degree_centrality": 0.9}],
            drug_targets={"targets": []},
        )
        result = synthesize(state)

        assert result["status"] == "complete"
        assert "Cell cycle" in result["summary"]

    @patch("pathway_analysis.agent._client")
    def test_synthesis_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")

        state = _base_state(
            enrichment_results={"pathways": [{"id": "hsa04110"}, {"id": "R-HSA-69620"}]},
            network_modules={"modules": [{"id": 0, "genes": ["TP53"]}]},
        )
        result = synthesize(state)

        assert result["status"] == "complete"
        assert "2 enriched pathways" in result["summary"]
        assert "1 network modules" in result["summary"]


class TestBuildGraph:
    def test_graph_compiles(self) -> None:
        from pathway_analysis.agent import build_pathway_analysis_graph

        graph = build_pathway_analysis_graph()
        assert graph is not None
