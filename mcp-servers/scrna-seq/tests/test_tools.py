"""Tests for scRNA-seq MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import json

import pytest
import respx
from httpx import Response

from ..schemas import (
    CellTypeAnnotationInput,
    ClusteringInput,
    DifferentialExpressionInput,
    NormalizeHVGInput,
    PCAInput,
    QualityControlInput,
    SCENICInput,
    TrajectoryInput,
    ValidateDatasetInput,
)
from ..tools import (
    annotate_cell_types,
    normalize_and_find_hvg,
    run_clustering,
    run_differential_expression,
    run_pca,
    run_quality_control,
    run_scenic,
    run_trajectory_analysis,
    validate_scrna_dataset,
    _median,
    _estimate_elbow_point,
)

BASE_URL = "http://localhost:8110"


@pytest.mark.asyncio
@respx.mock
async def test_validate_scrna_dataset_valid():
    """Test dataset validation for a valid h5ad file."""
    respx.post(f"{BASE_URL}/api/v1/validate").mock(
        return_value=Response(200, json={
            "detected_format": "h5ad",
            "n_cells": 5000,
            "n_genes": 20000,
            "has_raw_counts": True,
            "sparse_format": "csr",
            "missing_layers": [],
        })
    )

    params = ValidateDatasetInput(
        dataset_uri="s3://bucket/dataset.h5ad",
        expected_format="h5ad",
    )
    result = await validate_scrna_dataset(params)

    assert result.format_valid is True
    assert result.n_cells == 5000
    assert result.n_genes == 20000
    assert result.detected_format == "h5ad"
    assert len(result.issues) == 0


@pytest.mark.asyncio
@respx.mock
async def test_validate_scrna_dataset_wrong_format():
    """Test dataset validation detects format mismatch."""
    respx.post(f"{BASE_URL}/api/v1/validate").mock(
        return_value=Response(200, json={
            "detected_format": "loom",
            "n_cells": 3000,
            "n_genes": 18000,
            "has_raw_counts": True,
            "sparse_format": "csr",
            "missing_layers": [],
        })
    )

    params = ValidateDatasetInput(
        dataset_uri="s3://bucket/dataset.loom",
        expected_format="h5ad",
    )
    result = await validate_scrna_dataset(params)

    assert result.format_valid is False
    assert any("Expected format" in issue for issue in result.issues)


@pytest.mark.asyncio
@respx.mock
async def test_validate_scrna_dataset_few_cells():
    """Test validation warns about very few cells."""
    respx.post(f"{BASE_URL}/api/v1/validate").mock(
        return_value=Response(200, json={
            "detected_format": "h5ad",
            "n_cells": 10,
            "n_genes": 15000,
            "has_raw_counts": True,
            "sparse_format": "csr",
            "missing_layers": [],
        })
    )

    params = ValidateDatasetInput(
        dataset_uri="s3://bucket/small.h5ad",
        expected_format="h5ad",
    )
    result = await validate_scrna_dataset(params)

    assert result.n_cells == 10
    assert any("Very few cells" in issue for issue in result.issues)


@pytest.mark.asyncio
@respx.mock
async def test_run_quality_control():
    """Test QC filtering pipeline with mocked endpoints."""
    respx.post(f"{BASE_URL}/api/v1/qc/metrics").mock(
        return_value=Response(200, json={
            "n_cells": 10000,
            "n_genes": 25000,
            "genes_per_cell": [500, 800, 1200, 600, 950, 1100, 700, 850, 1000, 1300],
            "counts_per_cell": [2000, 3500, 5000, 2500, 4000, 4500, 3000, 3800, 4200, 5500],
            "mito_pct_per_cell": [5.2, 8.1, 3.0, 15.5, 6.7, 4.2, 22.0, 7.8, 9.1, 2.5],
        })
    )
    respx.post(f"{BASE_URL}/api/v1/qc/filter").mock(
        return_value=Response(200, json={
            "n_cells_after": 8500,
            "n_genes_after": 22000,
            "cells_removed_low_genes": 500,
            "cells_removed_high_mito": 800,
            "genes_removed_low_cells": 3000,
        })
    )
    respx.post(f"{BASE_URL}/api/v1/qc/doublets").mock(
        return_value=Response(200, json={
            "scores": [0.05, 0.12, 0.03, 0.88, 0.07, 0.15, 0.92, 0.04, 0.10, 0.06],
            "n_doublets_removed": 200,
        })
    )

    params = QualityControlInput(
        dataset_uri="s3://bucket/dataset.h5ad",
        min_genes=200,
        min_cells=3,
        max_mito_pct=20.0,
        detect_doublets=True,
    )
    result = await run_quality_control(params)

    assert result.n_cells_before == 10000
    assert result.n_cells_after == 8300  # 8500 - 200 doublets
    assert result.n_genes_before == 25000
    assert result.n_genes_after == 22000
    assert result.median_genes_per_cell > 0
    assert result.median_umi_per_cell > 0
    assert result.mito_distribution.mean > 0
    assert len(result.doublet_scores) == 10
    assert result.cells_removed_doublets == 200


@pytest.mark.asyncio
@respx.mock
async def test_run_quality_control_no_doublets():
    """Test QC filtering without doublet detection."""
    respx.post(f"{BASE_URL}/api/v1/qc/metrics").mock(
        return_value=Response(200, json={
            "n_cells": 5000,
            "n_genes": 20000,
            "genes_per_cell": [600, 800],
            "counts_per_cell": [2000, 3000],
            "mito_pct_per_cell": [5.0, 8.0],
        })
    )
    respx.post(f"{BASE_URL}/api/v1/qc/filter").mock(
        return_value=Response(200, json={
            "n_cells_after": 4500,
            "n_genes_after": 18000,
            "cells_removed_low_genes": 300,
            "cells_removed_high_mito": 200,
            "genes_removed_low_cells": 2000,
        })
    )

    params = QualityControlInput(
        dataset_uri="s3://bucket/dataset.h5ad",
        detect_doublets=False,
    )
    result = await run_quality_control(params)

    assert result.n_cells_after == 4500
    assert len(result.doublet_scores) == 0
    assert result.cells_removed_doublets == 0


@pytest.mark.asyncio
@respx.mock
async def test_normalize_and_find_hvg():
    """Test normalization and HVG selection."""
    respx.post(f"{BASE_URL}/api/v1/normalize").mock(
        return_value=Response(200, json={
            "mean_counts_per_cell": 10000.0,
        })
    )
    respx.post(f"{BASE_URL}/api/v1/hvg").mock(
        return_value=Response(200, json={
            "hvg_list": ["GENE1", "GENE2", "GENE3", "GENE4", "GENE5"],
        })
    )

    params = NormalizeHVGInput(
        dataset_uri="s3://bucket/qc_filtered.h5ad",
        method="log_normalize",
        n_top_genes=2000,
    )
    result = await normalize_and_find_hvg(params)

    assert result.normalization_method == "log_normalize"
    assert result.n_highly_variable_genes == 5
    assert "GENE1" in result.hvg_list
    assert result.mean_counts_after_norm == 10000.0


@pytest.mark.asyncio
@respx.mock
async def test_run_pca():
    """Test PCA computation."""
    variance_ratios = [0.15, 0.10, 0.06, 0.04, 0.03, 0.025, 0.02, 0.018, 0.015, 0.012]
    respx.post(f"{BASE_URL}/api/v1/pca").mock(
        return_value=Response(200, json={
            "variance_ratio": variance_ratios,
        })
    )

    params = PCAInput(
        dataset_uri="s3://bucket/normalized.h5ad",
        n_components=10,
        use_hvg=True,
    )
    result = await run_pca(params)

    assert result.n_components == 10
    assert len(result.variance_explained) == 10
    assert result.variance_explained[0] == 0.15
    assert len(result.cumulative_variance) == 10
    assert result.cumulative_variance[-1] > result.cumulative_variance[0]
    assert result.elbow_point >= 2


@pytest.mark.asyncio
@respx.mock
async def test_run_clustering():
    """Test Leiden clustering."""
    respx.post(f"{BASE_URL}/api/v1/cluster").mock(
        return_value=Response(200, json={
            "n_clusters": 8,
            "cluster_sizes": {"0": 1200, "1": 900, "2": 800, "3": 750, "4": 600, "5": 500, "6": 450, "7": 300},
            "modularity": 0.72,
            "silhouette_score": 0.35,
        })
    )

    params = ClusteringInput(
        dataset_uri="s3://bucket/neighbors.h5ad",
        method="leiden",
        resolution=1.0,
    )
    result = await run_clustering(params)

    assert result.method == "leiden"
    assert result.n_clusters == 8
    assert sum(result.cluster_sizes.values()) == 5500
    assert result.modularity == 0.72
    assert -1 <= result.silhouette_score <= 1


@pytest.mark.asyncio
@respx.mock
async def test_annotate_cell_types():
    """Test cell type annotation."""
    respx.post(f"{BASE_URL}/api/v1/annotate").mock(
        return_value=Response(200, json={
            "annotations": [
                {
                    "cluster_id": "0",
                    "cell_type": "CD8+ T cells",
                    "confidence": 0.92,
                    "marker_genes": ["CD8A", "CD8B", "GZMB", "PRF1"],
                    "alternative_types": ["NK cells"],
                },
                {
                    "cluster_id": "1",
                    "cell_type": "B cells",
                    "confidence": 0.88,
                    "marker_genes": ["CD19", "MS4A1", "CD79A"],
                    "alternative_types": ["Plasma cells"],
                },
            ],
        })
    )

    params = CellTypeAnnotationInput(
        dataset_uri="s3://bucket/clustered.h5ad",
        species="human",
        marker_database="cellmarker",
        clustering_key="leiden",
    )
    result = await annotate_cell_types(params)

    assert result.n_clusters_annotated == 2
    assert result.annotations[0].cell_type == "CD8+ T cells"
    assert result.annotations[0].confidence == 0.92
    assert "CD8A" in result.annotations[0].marker_genes
    assert result.species == "human"


@pytest.mark.asyncio
@respx.mock
async def test_run_differential_expression():
    """Test differential expression analysis."""
    respx.post(f"{BASE_URL}/api/v1/de").mock(
        return_value=Response(200, json={
            "results": [
                {
                    "group": "0",
                    "n_cells": 1200,
                    "top_genes": [
                        {
                            "gene": "CD8A",
                            "logfoldchange": 3.5,
                            "pval": 1e-50,
                            "pval_adj": 1e-46,
                            "pct_group": 0.95,
                            "pct_reference": 0.15,
                        },
                        {
                            "gene": "GZMB",
                            "logfoldchange": 2.8,
                            "pval": 1e-40,
                            "pval_adj": 1e-36,
                            "pct_group": 0.88,
                            "pct_reference": 0.10,
                        },
                    ],
                },
            ],
        })
    )

    params = DifferentialExpressionInput(
        dataset_uri="s3://bucket/annotated.h5ad",
        groupby="leiden",
        method="wilcoxon",
    )
    result = await run_differential_expression(params)

    assert result.method == "wilcoxon"
    assert len(result.results) == 1
    assert result.results[0].group == "0"
    assert result.results[0].n_cells == 1200
    assert result.results[0].top_genes[0].gene == "CD8A"
    assert result.results[0].top_genes[0].logfoldchange == 3.5


@pytest.mark.asyncio
@respx.mock
async def test_run_trajectory_analysis():
    """Test pseudotime trajectory inference."""
    respx.post(f"{BASE_URL}/api/v1/trajectory").mock(
        return_value=Response(200, json={
            "pseudotime_values": [0.0, 0.15, 0.32, 0.48, 0.65, 0.82, 1.0],
            "branch_points": [
                {
                    "position": 0.45,
                    "cell_types_before": ["HSC"],
                    "cell_types_after": ["Erythroid progenitor", "Myeloid progenitor"],
                },
            ],
            "lineage_tree": {
                "HSC": ["Erythroid progenitor", "Myeloid progenitor"],
                "Erythroid progenitor": ["Erythrocyte"],
                "Myeloid progenitor": ["Monocyte", "Granulocyte"],
            },
        })
    )

    params = TrajectoryInput(
        dataset_uri="s3://bucket/annotated.h5ad",
        method="dpt",
        root_cell_type="HSC",
    )
    result = await run_trajectory_analysis(params)

    assert result.method == "dpt"
    assert result.root_cell_type == "HSC"
    assert len(result.pseudotime_values) == 7
    assert result.pseudotime_values[0] == 0.0
    assert result.pseudotime_values[-1] == 1.0
    assert result.n_branches == 1
    assert result.branch_points[0].position == 0.45
    assert "HSC" in result.lineage_tree


@pytest.mark.asyncio
@respx.mock
async def test_run_scenic():
    """Test SCENIC gene regulatory network inference."""
    respx.post(f"{BASE_URL}/api/v1/scenic").mock(
        return_value=Response(200, json={
            "regulons": [
                {
                    "transcription_factor": "FOXP3",
                    "target_genes": ["IL2RA", "CTLA4", "IKZF2", "TNFRSF18"],
                    "activity_scores": [0.85, 0.12, 0.78, 0.90, 0.05],
                    "motif_enrichment_score": 12.5,
                    "context_specificity": 0.92,
                },
                {
                    "transcription_factor": "TBX21",
                    "target_genes": ["IFNG", "GZMB", "PRF1"],
                    "activity_scores": [0.65, 0.70, 0.15, 0.60, 0.72],
                    "motif_enrichment_score": 8.3,
                    "context_specificity": 0.78,
                },
            ],
        })
    )

    params = SCENICInput(
        dataset_uri="s3://bucket/dataset.h5ad",
        tf_database="default",
        species="human",
    )
    result = await run_scenic(params)

    assert result.n_regulons == 2
    assert result.regulons[0].transcription_factor == "FOXP3"
    assert result.regulons[0].n_target_genes == 4
    assert "IL2RA" in result.regulons[0].target_genes
    assert result.regulons[0].motif_enrichment_score == 12.5
    assert result.species == "human"


def test_median_odd():
    """Test median computation with odd-length list."""
    assert _median([3, 1, 2]) == 2.0


def test_median_even():
    """Test median computation with even-length list."""
    assert _median([4, 1, 3, 2]) == 2.5


def test_median_empty():
    """Test median of empty list returns zero."""
    assert _median([]) == 0.0


def test_estimate_elbow_point():
    """Test elbow detection on a known scree-like curve."""
    # Steep descent followed by plateau
    ratios = [0.20, 0.12, 0.06, 0.03, 0.025, 0.022, 0.020, 0.019, 0.018, 0.017]
    elbow = _estimate_elbow_point(ratios)
    # Elbow should be in the 2-5 range for this curve
    assert 2 <= elbow <= 5


def test_estimate_elbow_point_short():
    """Test elbow estimation with fewer than 3 components."""
    assert _estimate_elbow_point([0.5]) == 1
    assert _estimate_elbow_point([0.5, 0.3]) == 1
