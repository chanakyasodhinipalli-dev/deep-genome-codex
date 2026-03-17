"""Input/output Pydantic models for scRNA-seq analysis tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Validate dataset ────────────────────────────────────────────────────────

class ValidateDatasetInput(BaseModel):
    dataset_uri: str = Field(
        ..., min_length=1,
        description="URI or file path to the scRNA-seq dataset (h5ad, loom, or 10x MTX directory)",
    )
    expected_format: str = Field(
        "h5ad",
        description="Expected format: h5ad, loom, or 10x_mtx",
    )


class ValidateDatasetResult(BaseModel):
    n_cells: int = Field(..., ge=0, description="Number of cells detected")
    n_genes: int = Field(..., ge=0, description="Number of genes detected")
    format_valid: bool = Field(..., description="Whether the dataset matches expected format")
    detected_format: str = Field("", description="Detected file format")
    issues: list[str] = Field(default_factory=list, description="List of validation issues found")


# ── Quality control ─────────────────────────────────────────────────────────

class QualityControlInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to scRNA-seq dataset")
    min_genes: int = Field(200, ge=1, description="Minimum genes per cell")
    min_cells: int = Field(3, ge=1, description="Minimum cells per gene")
    max_mito_pct: float = Field(20.0, ge=0, le=100, description="Maximum mitochondrial gene percentage")
    detect_doublets: bool = Field(True, description="Run doublet detection scoring")


class MitoDistribution(BaseModel):
    mean: float = Field(..., description="Mean mitochondrial percentage")
    median: float = Field(..., description="Median mitochondrial percentage")
    std: float = Field(..., description="Standard deviation")
    q25: float = Field(..., description="25th percentile")
    q75: float = Field(..., description="75th percentile")


class QualityControlResult(BaseModel):
    n_cells_before: int = Field(..., ge=0)
    n_cells_after: int = Field(..., ge=0)
    n_genes_before: int = Field(..., ge=0)
    n_genes_after: int = Field(..., ge=0)
    median_genes_per_cell: float = Field(..., ge=0)
    median_umi_per_cell: float = Field(..., ge=0)
    mito_distribution: MitoDistribution
    doublet_scores: list[float] = Field(
        default_factory=list,
        description="Per-cell doublet scores (0-1, higher = more likely doublet)",
    )
    cells_removed_low_genes: int = Field(0, ge=0)
    cells_removed_high_mito: int = Field(0, ge=0)
    cells_removed_doublets: int = Field(0, ge=0)
    genes_removed_low_cells: int = Field(0, ge=0)


# ── Normalize and HVG ──────────────────────────────────────────────────────

class NormalizeHVGInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to QC-filtered scRNA-seq dataset")
    method: str = Field(
        "log_normalize",
        description="Normalization method: scran or log_normalize",
    )
    n_top_genes: int = Field(2000, ge=100, le=10000, description="Number of highly variable genes to select")
    min_mean: float = Field(0.0125, ge=0, description="Minimum mean expression for HVG selection")
    max_mean: float = Field(3.0, gt=0, description="Maximum mean expression for HVG selection")
    min_disp: float = Field(0.5, ge=0, description="Minimum dispersion for HVG selection")


class NormalizeHVGResult(BaseModel):
    normalization_method: str = Field(..., description="Method used for normalization")
    n_highly_variable_genes: int = Field(..., ge=0)
    hvg_list: list[str] = Field(default_factory=list, description="List of highly variable gene names")
    mean_counts_after_norm: float = Field(0.0, description="Mean counts per cell after normalization")


# ── PCA ─────────────────────────────────────────────────────────────────────

class PCAInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to normalized scRNA-seq dataset")
    n_components: int = Field(50, ge=2, le=200, description="Number of principal components")
    use_hvg: bool = Field(True, description="Use only highly variable genes")


class PCAResult(BaseModel):
    n_components: int = Field(..., ge=2)
    variance_explained: list[float] = Field(
        default_factory=list,
        description="Variance explained per component (fraction, 0-1)",
    )
    cumulative_variance: list[float] = Field(
        default_factory=list,
        description="Cumulative variance explained per component",
    )
    elbow_point: int = Field(..., ge=1, description="Estimated elbow point in scree plot")


# ── Neighbor graph ──────────────────────────────────────────────────────────

class NeighborGraphInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to PCA-reduced scRNA-seq dataset")
    n_neighbors: int = Field(15, ge=2, le=200, description="Number of nearest neighbors")
    n_pcs: int = Field(30, ge=2, le=200, description="Number of PCs to use for neighbor computation")
    metric: str = Field("euclidean", description="Distance metric: euclidean, cosine, or manhattan")


class NeighborGraphResult(BaseModel):
    n_neighbors: int = Field(..., ge=2)
    n_pcs_used: int = Field(..., ge=2)
    metric: str
    n_cells: int = Field(..., ge=0)
    connectedness: float = Field(
        0.0, ge=0, le=1,
        description="Graph connectedness score (fraction of cells in largest component)",
    )


# ── UMAP ────────────────────────────────────────────────────────────────────

class UMAPInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to dataset with neighbor graph")
    min_dist: float = Field(0.5, ge=0, le=1, description="UMAP minimum distance parameter")
    spread: float = Field(1.0, gt=0, description="UMAP spread parameter")
    n_components: int = Field(2, ge=2, le=3, description="UMAP embedding dimensions (2 or 3)")


class UMAPResult(BaseModel):
    coordinates_uri: str = Field(..., description="URI to saved UMAP embedding coordinates")
    n_cells: int = Field(..., ge=0)
    n_components: int = Field(..., ge=2)
    min_dist: float = Field(...)
    spread: float = Field(...)


# ── Clustering ──────────────────────────────────────────────────────────────

class ClusteringInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to dataset with neighbor graph")
    method: str = Field("leiden", description="Clustering method: leiden or louvain")
    resolution: float = Field(1.0, gt=0, le=10.0, description="Clustering resolution parameter")


class ClusteringResult(BaseModel):
    method: str
    resolution: float
    n_clusters: int = Field(..., ge=1)
    cluster_sizes: dict[str, int] = Field(
        default_factory=dict,
        description="Mapping of cluster label to cell count",
    )
    modularity: float = Field(..., description="Graph modularity score")
    silhouette_score: float = Field(
        ..., ge=-1, le=1,
        description="Silhouette score measuring cluster separation",
    )


# ── Cell type annotation ───────────────────────────────────────────────────

class CellTypeAnnotationInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to clustered scRNA-seq dataset")
    species: str = Field("human", description="Species: human or mouse")
    marker_database: str = Field(
        "cellmarker",
        description="Marker database: cellmarker, panglaodb, or custom",
    )
    clustering_key: str = Field("leiden", description="Key in obs for cluster labels")


class ClusterAnnotation(BaseModel):
    cluster_id: str = Field(...)
    cell_type: str = Field(..., description="Predicted cell type name")
    confidence: float = Field(..., ge=0, le=1, description="Annotation confidence score")
    marker_genes: list[str] = Field(default_factory=list, description="Marker genes supporting annotation")
    alternative_types: list[str] = Field(
        default_factory=list,
        description="Alternative cell type predictions",
    )


class CellTypeAnnotationResult(BaseModel):
    annotations: list[ClusterAnnotation] = Field(default_factory=list)
    species: str
    marker_database: str
    n_clusters_annotated: int = Field(0, ge=0)


# ── Differential expression ────────────────────────────────────────────────

class DifferentialExpressionInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to annotated scRNA-seq dataset")
    groupby: str = Field(..., description="Column in obs to group cells by (e.g., cluster label)")
    method: str = Field("wilcoxon", description="DE method: wilcoxon, t-test, or logreg")
    groups: list[str] | None = Field(
        None,
        description="Specific groups to test (None = all groups)",
    )
    reference: str = Field("rest", description="Reference group for comparison")


class DEGene(BaseModel):
    gene: str = Field(...)
    logfoldchange: float = Field(...)
    pval: float = Field(..., ge=0)
    pval_adj: float = Field(..., ge=0)
    pct_group: float = Field(0.0, ge=0, le=1, description="Fraction of cells in group expressing gene")
    pct_reference: float = Field(0.0, ge=0, le=1, description="Fraction of cells in reference expressing gene")


class GroupDEResult(BaseModel):
    group: str
    n_cells: int = Field(..., ge=0)
    top_genes: list[DEGene] = Field(default_factory=list)


class DifferentialExpressionResult(BaseModel):
    method: str
    groupby: str
    results: list[GroupDEResult] = Field(default_factory=list)


# ── Trajectory analysis ────────────────────────────────────────────────────

class TrajectoryInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to clustered scRNA-seq dataset")
    method: str = Field("dpt", description="Trajectory method: dpt or paga")
    root_cell_type: str = Field(
        ..., min_length=1,
        description="Cell type to use as root for pseudotime ordering",
    )


class BranchPoint(BaseModel):
    position: float = Field(..., description="Pseudotime position of branch point")
    cell_types_before: list[str] = Field(default_factory=list)
    cell_types_after: list[str] = Field(default_factory=list)


class TrajectoryResult(BaseModel):
    method: str
    root_cell_type: str
    pseudotime_values: list[float] = Field(
        default_factory=list,
        description="Per-cell pseudotime values (0-1)",
    )
    branch_points: list[BranchPoint] = Field(default_factory=list)
    lineage_tree: dict = Field(
        default_factory=dict,
        description="Adjacency representation of lineage tree",
    )
    n_branches: int = Field(0, ge=0)


# ── SCENIC ──────────────────────────────────────────────────────────────────

class SCENICInput(BaseModel):
    dataset_uri: str = Field(..., min_length=1, description="URI to scRNA-seq expression matrix")
    tf_database: str = Field(
        "default",
        description="Transcription factor database to use",
    )
    species: str = Field("human", description="Species: human or mouse")


class Regulon(BaseModel):
    transcription_factor: str = Field(..., description="Transcription factor gene name")
    n_target_genes: int = Field(..., ge=0)
    target_genes: list[str] = Field(default_factory=list)
    activity_scores: list[float] = Field(
        default_factory=list,
        description="Per-cell AUC activity scores for this regulon",
    )
    motif_enrichment_score: float = Field(0.0, ge=0, description="NES for motif enrichment")
    context_specificity: float = Field(
        0.0, ge=0, le=1,
        description="How specific this regulon is to a cell type (0=ubiquitous, 1=highly specific)",
    )


class SCENICResult(BaseModel):
    regulons: list[Regulon] = Field(default_factory=list)
    n_regulons: int = Field(0, ge=0)
    species: str
    tf_database: str
