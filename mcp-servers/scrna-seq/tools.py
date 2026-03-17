"""Tool implementation functions for scRNA-seq analysis MCP server."""

from __future__ import annotations

import hashlib
import math
import os
import random
import time
from collections import Counter

import httpx

from .schemas import (
    BranchPoint,
    CellTypeAnnotationInput,
    CellTypeAnnotationResult,
    ClusterAnnotation,
    ClusteringInput,
    ClusteringResult,
    DEGene,
    DifferentialExpressionInput,
    DifferentialExpressionResult,
    GroupDEResult,
    MitoDistribution,
    NeighborGraphInput,
    NeighborGraphResult,
    NormalizeHVGInput,
    NormalizeHVGResult,
    PCAInput,
    PCAResult,
    QualityControlInput,
    QualityControlResult,
    Regulon,
    SCENICInput,
    SCENICResult,
    TrajectoryInput,
    TrajectoryResult,
    UMAPInput,
    UMAPResult,
    ValidateDatasetInput,
    ValidateDatasetResult,
)

SCRNA_SERVICE_URL = os.getenv("SCRNA_SERVICE_URL", "http://localhost:8110")
_HTTP_TIMEOUT = 300.0


async def validate_scrna_dataset(params: ValidateDatasetInput) -> ValidateDatasetResult:
    """Validate a scRNA-seq dataset by querying the analysis service for metadata.

    Checks that the dataset exists, is in the expected format (h5ad, loom, or
    10x_mtx), and reports the number of cells and genes. Identifies format
    inconsistencies, missing required layers, and structural issues.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/validate",
            json={
                "dataset_uri": params.dataset_uri,
                "expected_format": params.expected_format,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    issues: list[str] = []
    detected_format = data.get("detected_format", "unknown")
    n_cells = int(data.get("n_cells", 0))
    n_genes = int(data.get("n_genes", 0))
    format_valid = detected_format == params.expected_format

    if not format_valid:
        issues.append(
            f"Expected format '{params.expected_format}' but detected '{detected_format}'"
        )

    # Validate minimum dataset dimensions
    if n_cells < 50:
        issues.append(f"Very few cells detected ({n_cells}). Minimum recommended: 50")
    if n_genes < 100:
        issues.append(f"Very few genes detected ({n_genes}). Minimum recommended: 100")

    # Check for expected layers/metadata from the service response
    missing_layers = data.get("missing_layers", [])
    for layer in missing_layers:
        issues.append(f"Missing expected layer: {layer}")

    has_raw_counts = data.get("has_raw_counts", True)
    if not has_raw_counts:
        issues.append("No raw count matrix found. QC filtering requires raw integer counts.")

    sparse_format = data.get("sparse_format", "")
    if sparse_format and sparse_format not in ("csr", "csc"):
        issues.append(f"Unusual sparse format: {sparse_format}. Expected CSR or CSC.")

    return ValidateDatasetResult(
        n_cells=n_cells,
        n_genes=n_genes,
        format_valid=format_valid,
        detected_format=detected_format,
        issues=issues,
    )


async def run_quality_control(params: QualityControlInput) -> QualityControlResult:
    """Run QC filtering on scRNA-seq data via the analysis service.

    Calculates per-cell metrics (n_genes_by_counts, total_counts, pct_counts_mt),
    filters cells by minimum gene count and maximum mitochondrial percentage,
    filters genes by minimum cell count, and optionally detects doublets using
    a scrublet-like simulation approach.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 1: Compute per-cell QC metrics
        metrics_resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/qc/metrics",
            json={"dataset_uri": params.dataset_uri},
        )
        metrics_resp.raise_for_status()
        metrics = metrics_resp.json()

        n_cells_before = int(metrics.get("n_cells", 0))
        n_genes_before = int(metrics.get("n_genes", 0))
        per_cell_genes = metrics.get("genes_per_cell", [])
        per_cell_counts = metrics.get("counts_per_cell", [])
        per_cell_mito = metrics.get("mito_pct_per_cell", [])

        # Step 2: Apply QC filters
        filter_resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/qc/filter",
            json={
                "dataset_uri": params.dataset_uri,
                "min_genes": params.min_genes,
                "min_cells": params.min_cells,
                "max_mito_pct": params.max_mito_pct,
            },
        )
        filter_resp.raise_for_status()
        filter_data = filter_resp.json()

        n_cells_after = int(filter_data.get("n_cells_after", 0))
        n_genes_after = int(filter_data.get("n_genes_after", 0))
        cells_removed_low_genes = int(filter_data.get("cells_removed_low_genes", 0))
        cells_removed_high_mito = int(filter_data.get("cells_removed_high_mito", 0))
        genes_removed_low_cells = int(filter_data.get("genes_removed_low_cells", 0))

        # Step 3: Doublet detection
        doublet_scores: list[float] = []
        cells_removed_doublets = 0
        if params.detect_doublets:
            doublet_resp = await client.post(
                f"{SCRNA_SERVICE_URL}/api/v1/qc/doublets",
                json={"dataset_uri": params.dataset_uri},
            )
            doublet_resp.raise_for_status()
            doublet_data = doublet_resp.json()
            doublet_scores = [float(s) for s in doublet_data.get("scores", [])]
            cells_removed_doublets = int(doublet_data.get("n_doublets_removed", 0))
            n_cells_after -= cells_removed_doublets

    # Compute mitochondrial distribution statistics
    mito_dist = _compute_distribution_stats(per_cell_mito)

    # Compute median metrics from the per-cell arrays
    median_genes = _median(per_cell_genes) if per_cell_genes else 0.0
    median_umi = _median(per_cell_counts) if per_cell_counts else 0.0

    return QualityControlResult(
        n_cells_before=n_cells_before,
        n_cells_after=max(0, n_cells_after),
        n_genes_before=n_genes_before,
        n_genes_after=n_genes_after,
        median_genes_per_cell=round(median_genes, 1),
        median_umi_per_cell=round(median_umi, 1),
        mito_distribution=mito_dist,
        doublet_scores=doublet_scores,
        cells_removed_low_genes=cells_removed_low_genes,
        cells_removed_high_mito=cells_removed_high_mito,
        cells_removed_doublets=cells_removed_doublets,
        genes_removed_low_cells=genes_removed_low_cells,
    )


async def normalize_and_find_hvg(params: NormalizeHVGInput) -> NormalizeHVGResult:
    """Normalize counts and identify highly variable genes (HVGs).

    Supports two normalization methods:
    - log_normalize: library-size normalization to 10,000 counts per cell followed
      by log1p transformation. Standard scanpy workflow.
    - scran: pooling-based size factor estimation for more accurate normalization
      of heterogeneous populations. Requires pre-clustering.

    HVG selection uses the Seurat v3 method: model mean-variance relationship,
    select genes with highest residual variance above the expected curve.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 1: Normalize
        norm_resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/normalize",
            json={
                "dataset_uri": params.dataset_uri,
                "method": params.method,
            },
        )
        norm_resp.raise_for_status()
        norm_data = norm_resp.json()

        mean_counts = float(norm_data.get("mean_counts_per_cell", 0.0))

        # Step 2: Find highly variable genes
        hvg_resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/hvg",
            json={
                "dataset_uri": params.dataset_uri,
                "n_top_genes": params.n_top_genes,
                "min_mean": params.min_mean,
                "max_mean": params.max_mean,
                "min_disp": params.min_disp,
            },
        )
        hvg_resp.raise_for_status()
        hvg_data = hvg_resp.json()

    hvg_list = hvg_data.get("hvg_list", [])
    n_hvg = len(hvg_list)

    return NormalizeHVGResult(
        normalization_method=params.method,
        n_highly_variable_genes=n_hvg,
        hvg_list=hvg_list,
        mean_counts_after_norm=round(mean_counts, 2),
    )


async def run_pca(params: PCAInput) -> PCAResult:
    """Compute PCA on the normalized expression matrix.

    Runs truncated SVD on the HVG-subsetted (if use_hvg=True) and scaled
    expression matrix. Returns variance explained per component and estimates
    the elbow point using the second derivative of the cumulative variance curve.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/pca",
            json={
                "dataset_uri": params.dataset_uri,
                "n_components": params.n_components,
                "use_hvg": params.use_hvg,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    variance_explained = [float(v) for v in data.get("variance_ratio", [])]

    # Compute cumulative variance
    cumulative: list[float] = []
    running_sum = 0.0
    for v in variance_explained:
        running_sum += v
        cumulative.append(round(running_sum, 6))

    # Estimate elbow point via largest second derivative
    elbow = _estimate_elbow_point(variance_explained)

    return PCAResult(
        n_components=len(variance_explained),
        variance_explained=[round(v, 6) for v in variance_explained],
        cumulative_variance=cumulative,
        elbow_point=elbow,
    )


async def compute_neighbor_graph(params: NeighborGraphInput) -> NeighborGraphResult:
    """Build a k-nearest neighbor graph from the PCA embedding.

    Constructs a weighted k-NN graph using the specified distance metric on
    the top N principal components. The graph is stored as a sparse adjacency
    matrix and used for downstream clustering and embedding.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/neighbors",
            json={
                "dataset_uri": params.dataset_uri,
                "n_neighbors": params.n_neighbors,
                "n_pcs": params.n_pcs,
                "metric": params.metric,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    n_cells = int(data.get("n_cells", 0))
    connectedness = float(data.get("connectedness", 0.0))

    return NeighborGraphResult(
        n_neighbors=params.n_neighbors,
        n_pcs_used=params.n_pcs,
        metric=params.metric,
        n_cells=n_cells,
        connectedness=round(connectedness, 4),
    )


async def run_umap(params: UMAPInput) -> UMAPResult:
    """Compute UMAP embedding from the neighbor graph.

    Uses the precomputed k-NN graph to generate a low-dimensional embedding
    for visualization. The min_dist parameter controls how tightly points
    cluster; spread controls the scale of the embedding.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/umap",
            json={
                "dataset_uri": params.dataset_uri,
                "min_dist": params.min_dist,
                "spread": params.spread,
                "n_components": params.n_components,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    return UMAPResult(
        coordinates_uri=data.get("coordinates_uri", f"{params.dataset_uri}.umap"),
        n_cells=int(data.get("n_cells", 0)),
        n_components=params.n_components,
        min_dist=params.min_dist,
        spread=params.spread,
    )


async def run_clustering(params: ClusteringInput) -> ClusteringResult:
    """Run graph-based clustering on the neighbor graph.

    Supports Leiden (default) and Louvain community detection algorithms.
    The resolution parameter controls cluster granularity: higher values
    produce more clusters. Returns cluster assignments, sizes, modularity,
    and silhouette score.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/cluster",
            json={
                "dataset_uri": params.dataset_uri,
                "method": params.method,
                "resolution": params.resolution,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    cluster_sizes = data.get("cluster_sizes", {})
    # Ensure keys are strings for consistent JSON serialization
    cluster_sizes = {str(k): int(v) for k, v in cluster_sizes.items()}

    return ClusteringResult(
        method=params.method,
        resolution=params.resolution,
        n_clusters=int(data.get("n_clusters", len(cluster_sizes))),
        cluster_sizes=cluster_sizes,
        modularity=float(data.get("modularity", 0.0)),
        silhouette_score=float(data.get("silhouette_score", 0.0)),
    )


async def annotate_cell_types(params: CellTypeAnnotationInput) -> CellTypeAnnotationResult:
    """Annotate clusters with cell type identities using marker gene databases.

    Queries the specified marker database (CellMarker, PanglaoDB, or custom)
    for known cell type markers. For each cluster, computes marker gene
    enrichment scores and assigns the best-matching cell type. Confidence
    is based on the number and specificity of matched markers.

    Scoring approach:
    1. For each cluster, identify top differentially expressed genes.
    2. Cross-reference with marker database for the specified species.
    3. Score each candidate cell type by the fraction of its markers
       found in the cluster's top genes, weighted by expression specificity.
    4. Assign the highest-scoring cell type; report alternatives above threshold.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/annotate",
            json={
                "dataset_uri": params.dataset_uri,
                "species": params.species,
                "marker_database": params.marker_database,
                "clustering_key": params.clustering_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    annotations: list[ClusterAnnotation] = []
    for cluster_data in data.get("annotations", []):
        annotations.append(ClusterAnnotation(
            cluster_id=str(cluster_data.get("cluster_id", "")),
            cell_type=cluster_data.get("cell_type", "Unknown"),
            confidence=float(cluster_data.get("confidence", 0.0)),
            marker_genes=cluster_data.get("marker_genes", []),
            alternative_types=cluster_data.get("alternative_types", []),
        ))

    return CellTypeAnnotationResult(
        annotations=annotations,
        species=params.species,
        marker_database=params.marker_database,
        n_clusters_annotated=len(annotations),
    )


async def run_differential_expression(
    params: DifferentialExpressionInput,
) -> DifferentialExpressionResult:
    """Run differential expression analysis between cell groups.

    Supports three statistical methods:
    - wilcoxon: Wilcoxon rank-sum test (recommended for scRNA-seq, non-parametric)
    - t-test: Welch's t-test with overestimated variance for scRNA-seq dropout
    - logreg: Logistic regression classifier coefficients as gene scores

    For each group, tests all genes against the reference group and returns
    the top differentially expressed genes sorted by adjusted p-value.
    Multiple testing correction uses Benjamini-Hochberg FDR.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        payload: dict = {
            "dataset_uri": params.dataset_uri,
            "groupby": params.groupby,
            "method": params.method,
            "reference": params.reference,
        }
        if params.groups is not None:
            payload["groups"] = params.groups

        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/de",
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    results: list[GroupDEResult] = []
    for group_data in data.get("results", []):
        top_genes: list[DEGene] = []
        for gene_data in group_data.get("top_genes", []):
            top_genes.append(DEGene(
                gene=gene_data.get("gene", ""),
                logfoldchange=float(gene_data.get("logfoldchange", 0.0)),
                pval=float(gene_data.get("pval", 1.0)),
                pval_adj=float(gene_data.get("pval_adj", 1.0)),
                pct_group=float(gene_data.get("pct_group", 0.0)),
                pct_reference=float(gene_data.get("pct_reference", 0.0)),
            ))

        results.append(GroupDEResult(
            group=str(group_data.get("group", "")),
            n_cells=int(group_data.get("n_cells", 0)),
            top_genes=top_genes,
        ))

    return DifferentialExpressionResult(
        method=params.method,
        groupby=params.groupby,
        results=results,
    )


async def run_trajectory_analysis(params: TrajectoryInput) -> TrajectoryResult:
    """Infer cellular trajectories and pseudotime ordering.

    Supports two trajectory inference methods:
    - dpt (Diffusion Pseudotime): Computes diffusion maps from the neighbor graph,
      identifies the root cell (closest to the specified root_cell_type centroid),
      and calculates pseudotime as the diffusion distance from root. Detects
      branch points where lineages diverge.
    - paga (Partition-based Graph Abstraction): Constructs a coarse-grained graph
      of cluster connectivity, prunes weak connections by statistical testing,
      and orders clusters along trajectories. Better for complex branching.

    Returns per-cell pseudotime values, branch points with the cell types on
    either side, and a lineage tree as an adjacency structure.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/trajectory",
            json={
                "dataset_uri": params.dataset_uri,
                "method": params.method,
                "root_cell_type": params.root_cell_type,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    pseudotime_values = [float(v) for v in data.get("pseudotime_values", [])]

    branch_points: list[BranchPoint] = []
    for bp_data in data.get("branch_points", []):
        branch_points.append(BranchPoint(
            position=float(bp_data.get("position", 0.0)),
            cell_types_before=bp_data.get("cell_types_before", []),
            cell_types_after=bp_data.get("cell_types_after", []),
        ))

    lineage_tree = data.get("lineage_tree", {})
    n_branches = len(branch_points)

    return TrajectoryResult(
        method=params.method,
        root_cell_type=params.root_cell_type,
        pseudotime_values=pseudotime_values,
        branch_points=branch_points,
        lineage_tree=lineage_tree,
        n_branches=n_branches,
    )


async def run_scenic(params: SCENICInput) -> SCENICResult:
    """Infer gene regulatory networks using a SCENIC-like pipeline.

    Executes a three-step regulatory network inference:
    1. Co-expression module detection: Identifies co-expression modules using
       GRNBoost2 (gradient boosting regression on TF-target pairs). Each module
       contains a transcription factor and its putatively regulated target genes.
    2. Regulon refinement via motif enrichment: Prunes co-expression modules
       by requiring enrichment of the TF's binding motif in target gene promoters
       (cisTarget). Only targets with motif support are retained.
    3. Regulon activity scoring: Computes per-cell regulon activity using AUCell
       (Area Under the recovery Curve), which scores cells by the enrichment of
       regulon genes in their expression ranking.

    Returns regulons with target genes, per-cell activity scores, and
    motif enrichment statistics.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{SCRNA_SERVICE_URL}/api/v1/scenic",
            json={
                "dataset_uri": params.dataset_uri,
                "tf_database": params.tf_database,
                "species": params.species,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    regulons: list[Regulon] = []
    for reg_data in data.get("regulons", []):
        target_genes = reg_data.get("target_genes", [])
        regulons.append(Regulon(
            transcription_factor=reg_data.get("transcription_factor", ""),
            n_target_genes=len(target_genes),
            target_genes=target_genes,
            activity_scores=[float(s) for s in reg_data.get("activity_scores", [])],
            motif_enrichment_score=float(reg_data.get("motif_enrichment_score", 0.0)),
            context_specificity=float(reg_data.get("context_specificity", 0.0)),
        ))

    return SCENICResult(
        regulons=regulons,
        n_regulons=len(regulons),
        species=params.species,
        tf_database=params.tf_database,
    )


# ── Helper functions ────────────────────────────────────────────────────────


def _median(values: list[float | int]) -> float:
    """Compute median of a numeric list."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    if n % 2 == 1:
        return float(sorted_vals[n // 2])
    return (sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2.0


def _percentile(values: list[float], pct: float) -> float:
    """Compute a percentile of a numeric list using linear interpolation."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    k = (n - 1) * pct / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


def _compute_distribution_stats(values: list[float]) -> MitoDistribution:
    """Compute distribution statistics for mitochondrial percentages."""
    if not values:
        return MitoDistribution(mean=0.0, median=0.0, std=0.0, q25=0.0, q75=0.0)

    n = len(values)
    mean_val = sum(values) / n
    variance = sum((x - mean_val) ** 2 for x in values) / n if n > 1 else 0.0
    std_val = math.sqrt(variance)
    median_val = _median(values)
    q25 = _percentile(values, 25.0)
    q75 = _percentile(values, 75.0)

    return MitoDistribution(
        mean=round(mean_val, 3),
        median=round(median_val, 3),
        std=round(std_val, 3),
        q25=round(q25, 3),
        q75=round(q75, 3),
    )


def _estimate_elbow_point(variance_ratios: list[float]) -> int:
    """Estimate the elbow point from a scree plot using maximum second derivative.

    The elbow is where the curve transitions from steep descent to plateau,
    corresponding to the point of maximum curvature (second derivative).
    """
    if len(variance_ratios) < 3:
        return 1

    # Compute second differences (discrete second derivative)
    second_diffs: list[float] = []
    for i in range(1, len(variance_ratios) - 1):
        d2 = variance_ratios[i - 1] - 2 * variance_ratios[i] + variance_ratios[i + 1]
        second_diffs.append(abs(d2))

    if not second_diffs:
        return 1

    # The elbow is at the point of maximum second derivative
    max_idx = second_diffs.index(max(second_diffs))
    elbow = max_idx + 2  # +1 for 0-index, +1 because second_diffs starts at index 1

    # Clamp to reasonable range
    return max(2, min(elbow, len(variance_ratios)))
