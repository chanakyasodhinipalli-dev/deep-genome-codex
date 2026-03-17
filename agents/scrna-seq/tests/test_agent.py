"""Tests for the Single-cell RNA-seq Analysis Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scrna_seq.agent import (
    annotate,
    cell_type_annotation,
    clustering,
    determine_analyses,
    differential_expression,
    gene_regulatory_network,
    normalization,
    quality_control,
    summarize,
    trajectory_analysis,
    validate_input,
)
from scrna_seq.state import ScRNASeqState


def _base_state(**overrides: Any) -> ScRNASeqState:
    defaults: ScRNASeqState = {
        "dataset_uri": "s3://bucket/test_dataset.h5ad",
        "dataset_format": "h5ad",
        "species": "human",
        "analysis_type": "full",
        "parameters": {},
        "messages": [],
        "status": "validating",
        "error": None,
        "job_start_time": None,
        "checkpoint_id": None,
        "is_resuming": False,
        "qc_results": None,
        "normalization_results": None,
        "dimensionality_reduction": None,
        "clustering_results": None,
        "cell_type_annotations": None,
        "differential_expression": None,
        "trajectory_results": None,
        "gene_regulatory_network": None,
        "summary": "",
        "annotations": None,
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestValidateInput:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent.validate_scrna_dataset", new_callable=AsyncMock)
    async def test_valid_dataset(self, mock_validate: AsyncMock) -> None:
        mock_validate.return_value = {
            "valid": True,
            "n_cells": 5000,
            "n_genes": 20000,
            "format": "h5ad",
        }
        state = _base_state()
        result = await validate_input(state)
        assert result["status"] == "analyzing"
        assert result["job_start_time"] is not None

    @pytest.mark.asyncio
    async def test_empty_uri(self) -> None:
        state = _base_state(dataset_uri="")
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "No dataset URI" in result["error"]

    @pytest.mark.asyncio
    async def test_unsupported_format(self) -> None:
        state = _base_state(dataset_format="csv")
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "Unsupported dataset format" in result["error"]

    @pytest.mark.asyncio
    @patch("scrna_seq.agent.validate_scrna_dataset", new_callable=AsyncMock)
    async def test_invalid_dataset(self, mock_validate: AsyncMock) -> None:
        mock_validate.return_value = {
            "valid": False,
            "error": "File not found",
        }
        state = _base_state()
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "File not found" in result["error"]

    @pytest.mark.asyncio
    @patch("scrna_seq.agent.validate_scrna_dataset", new_callable=AsyncMock)
    async def test_validation_exception(self, mock_validate: AsyncMock) -> None:
        mock_validate.side_effect = RuntimeError("Connection refused")
        state = _base_state()
        result = await validate_input(state)
        assert result["status"] == "error"
        assert "Connection refused" in result["error"]


class TestDetermineAnalyses:
    def test_clustering_pipeline(self) -> None:
        state = _base_state(analysis_type="clustering")
        result = determine_analyses(state)
        selected = result["parameters"]["selected_analyses"]
        assert "qc" in selected
        assert "clustering" in selected
        assert "cell_type_annotation" in selected

    def test_trajectory_pipeline(self) -> None:
        state = _base_state(analysis_type="trajectory")
        result = determine_analyses(state)
        selected = result["parameters"]["selected_analyses"]
        assert "trajectory" in selected

    def test_de_pipeline(self) -> None:
        state = _base_state(analysis_type="differential_expression")
        result = determine_analyses(state)
        selected = result["parameters"]["selected_analyses"]
        assert "differential_expression" in selected

    @patch("scrna_seq.agent._client")
    def test_full_analysis_with_llm(self, mock_client: MagicMock) -> None:
        plan = {
            "analyses": ["qc", "normalization", "pca", "neighbors", "umap", "clustering"],
            "parameters": {
                "min_genes": 300,
                "resolution": 0.8,
            },
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(analysis_type="full")
        result = determine_analyses(state)
        assert "qc" in result["parameters"]["selected_analyses"]

    @patch("scrna_seq.agent._client")
    def test_fallback_on_llm_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")
        state = _base_state(analysis_type="full")
        result = determine_analyses(state)
        assert "qc" in result["parameters"]["selected_analyses"]
        assert "clustering" in result["parameters"]["selected_analyses"]


class TestQualityControl:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent.run_quality_control", new_callable=AsyncMock)
    async def test_qc_runs_when_selected(self, mock_qc: AsyncMock) -> None:
        mock_qc.return_value = {
            "n_cells": 4500,
            "n_genes": 18000,
            "median_genes_per_cell": 2500,
            "median_umi_per_cell": 8000,
            "mito_pct_distribution": {"mean": 5.2, "median": 4.8},
            "doublet_scores": {"mean": 0.05},
            "filtered_cells": 500,
        }
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await quality_control(state)
        assert result["qc_results"]["n_cells"] == 4500
        assert result["qc_results"]["filtered_cells"] == 500

    @pytest.mark.asyncio
    async def test_qc_skipped_when_not_selected(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["clustering"]})
        result = await quality_control(state)
        assert "qc_results" not in result

    @pytest.mark.asyncio
    @patch("scrna_seq.agent.run_quality_control", new_callable=AsyncMock)
    async def test_qc_handles_error(self, mock_qc: AsyncMock) -> None:
        mock_qc.side_effect = RuntimeError("Timeout")
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await quality_control(state)
        assert result["qc_results"]["error"] == "Timeout"

    @pytest.mark.asyncio
    async def test_qc_skipped_on_resume(self) -> None:
        state = _base_state(
            parameters={"selected_analyses": ["qc"]},
            is_resuming=True,
            qc_results={"n_cells": 4500, "filtered_cells": 500},
        )
        result = await quality_control(state)
        assert "qc_results" not in result
        assert "restored from checkpoint" in result["messages"][-1]["content"]


class TestNormalization:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent.normalize_and_find_hvg", new_callable=AsyncMock)
    async def test_normalization_runs(self, mock_norm: AsyncMock) -> None:
        mock_norm.return_value = {
            "method": "scran",
            "highly_variable_genes": ["GENE1", "GENE2"],
            "n_hvg": 2000,
        }
        state = _base_state(parameters={"selected_analyses": ["normalization"]})
        result = await normalization(state)
        assert result["normalization_results"]["n_hvg"] == 2000

    @pytest.mark.asyncio
    async def test_normalization_skipped(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await normalization(state)
        assert "normalization_results" not in result


class TestClustering:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent.run_clustering_tool", new_callable=AsyncMock)
    async def test_clustering_runs(self, mock_cluster: AsyncMock) -> None:
        mock_cluster.return_value = {
            "method": "leiden",
            "resolution": 1.0,
            "n_clusters": 12,
            "cluster_sizes": {"0": 500, "1": 450, "2": 400},
            "silhouette_score": 0.35,
            "modularity": 0.72,
        }
        state = _base_state(parameters={"selected_analyses": ["clustering"]})
        result = await clustering(state)
        assert result["clustering_results"]["n_clusters"] == 12
        assert result["clustering_results"]["modularity"] == 0.72

    @pytest.mark.asyncio
    async def test_clustering_skipped(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await clustering(state)
        assert "clustering_results" not in result


class TestCellTypeAnnotation:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent._client")
    @patch("scrna_seq.agent.annotate_cell_types_tool", new_callable=AsyncMock)
    async def test_annotation_with_llm(
        self, mock_annotate: AsyncMock, mock_client: MagicMock
    ) -> None:
        mock_annotate.return_value = {
            "method": "celltypist",
            "annotations": {"0": "T cell", "1": "B cell"},
            "confidence_scores": {"0": 0.92, "1": 0.87},
            "marker_genes_used": {
                "0": ["CD3D", "CD3E", "CD4"],
                "1": ["CD19", "MS4A1", "CD79A"],
            },
        }
        llm_annotations = [
            {
                "cluster_id": "0",
                "cell_type": "CD4+ T helper cell",
                "confidence": "high",
                "key_markers": ["CD3D", "CD3E", "CD4"],
            },
            {
                "cluster_id": "1",
                "cell_type": "Naive B cell",
                "confidence": "high",
                "key_markers": ["CD19", "MS4A1", "CD79A"],
            },
        ]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(llm_annotations))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            parameters={"selected_analyses": ["cell_type_annotation"]},
            clustering_results={"n_clusters": 2},
        )
        result = await cell_type_annotation(state)
        assert "CD4+ T helper cell" in result["cell_type_annotations"]["annotations"]["0"]

    @pytest.mark.asyncio
    async def test_annotation_skipped(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await cell_type_annotation(state)
        assert "cell_type_annotations" not in result


class TestDifferentialExpression:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent.run_de_tool", new_callable=AsyncMock)
    async def test_de_runs(self, mock_de: AsyncMock) -> None:
        mock_de.return_value = {
            "comparisons": [
                {"group": "0", "reference": "rest", "n_genes": 500, "top_genes": ["CD3D"]},
            ],
            "top_genes_per_cluster": {"0": ["CD3D", "CD3E"]},
        }
        state = _base_state(parameters={"selected_analyses": ["differential_expression"]})
        result = await differential_expression(state)
        assert len(result["differential_expression"]["comparisons"]) == 1

    @pytest.mark.asyncio
    async def test_de_skipped(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await differential_expression(state)
        assert "differential_expression" not in result


class TestTrajectoryAnalysis:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent._client")
    @patch("scrna_seq.agent.run_trajectory_tool", new_callable=AsyncMock)
    async def test_trajectory_runs(
        self, mock_traj: AsyncMock, mock_client: MagicMock
    ) -> None:
        mock_traj.return_value = {
            "method": "dpt",
            "pseudotime": {"cell_1": 0.0, "cell_2": 0.5, "cell_3": 1.0},
            "branch_points": [{"x": 0.1, "y": 0.2}],
            "lineage_tree": {"root": "HSC", "branches": ["Myeloid", "Lymphoid"]},
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Trajectory interpretation")]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            parameters={"selected_analyses": ["trajectory"]},
            cell_type_annotations={"annotations": {"0": "HSC"}},
        )
        result = await trajectory_analysis(state)
        assert result["trajectory_results"]["method"] == "dpt"
        assert len(result["trajectory_results"]["branch_points"]) == 1

    @pytest.mark.asyncio
    async def test_trajectory_skipped(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await trajectory_analysis(state)
        assert "trajectory_results" not in result


class TestGeneRegulatoryNetwork:
    @pytest.mark.asyncio
    @patch("scrna_seq.agent.run_grn_tool", new_callable=AsyncMock)
    async def test_grn_runs(self, mock_grn: AsyncMock) -> None:
        mock_grn.return_value = {
            "regulons": [
                {"tf": "PAX5", "n_targets": 120, "score": 0.95},
                {"tf": "EBF1", "n_targets": 80, "score": 0.88},
            ],
            "target_genes": {"PAX5": ["CD19", "MS4A1"]},
            "tf_activity_scores": {"PAX5": {"0": 0.1, "1": 0.9}},
        }
        state = _base_state(parameters={"selected_analyses": ["grn"]})
        result = await gene_regulatory_network(state)
        assert len(result["gene_regulatory_network"]["regulons"]) == 2

    @pytest.mark.asyncio
    async def test_grn_skipped(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["qc"]})
        result = await gene_regulatory_network(state)
        assert "gene_regulatory_network" not in result


class TestAnnotate:
    def test_annotate_compiles_all_results(self) -> None:
        state = _base_state(
            qc_results={
                "n_cells": 4500,
                "n_genes": 18000,
                "median_genes_per_cell": 2500,
                "median_umi_per_cell": 8000,
                "filtered_cells": 500,
            },
            clustering_results={
                "method": "leiden",
                "resolution": 1.0,
                "n_clusters": 12,
                "silhouette_score": 0.35,
                "modularity": 0.72,
            },
            cell_type_annotations={
                "method": "celltypist",
                "annotations": {"0": "T cell"},
                "confidence_scores": {"0": 0.92},
            },
            differential_expression={
                "top_genes_per_cluster": {"0": ["CD3D", "CD3E"]},
            },
            trajectory_results={
                "method": "dpt",
                "branch_points": [{"x": 0.1}],
                "interpretation": "Hematopoietic lineage",
            },
            gene_regulatory_network={
                "regulons": [
                    {"tf": "PAX5", "n_targets": 120, "score": 0.95},
                ],
            },
        )
        result = annotate(state)
        annotations = result["annotations"]
        assert "dataset_quality" in annotations
        assert "clustering" in annotations
        assert "cell_types" in annotations
        assert "top_markers" in annotations
        assert "trajectory" in annotations
        assert "top_regulons" in annotations

    def test_annotate_handles_no_results(self) -> None:
        state = _base_state()
        result = annotate(state)
        assert result["annotations"] == {}


class TestSummarize:
    @patch("scrna_seq.agent._client")
    def test_summarize_generates_text(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Dataset Overview\n5000 cells from human PBMC sample.")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            qc_results={"n_cells": 5000},
            clustering_results={"n_clusters": 12},
            annotations={"dataset_quality": {"n_cells": 5000}},
        )
        result = summarize(state)
        assert result["status"] == "complete"
        assert "PBMC" in result["summary"]

    @patch("scrna_seq.agent._client")
    def test_summarize_handles_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(qc_results={"n_cells": 5000})
        result = summarize(state)
        assert result["status"] == "error"


class TestGraphConstruction:
    def test_graph_compiles(self) -> None:
        from scrna_seq.agent import build_scrna_seq_graph

        graph = build_scrna_seq_graph()
        assert graph is not None
