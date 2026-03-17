"""State definition for the Single-cell RNA-seq Analysis Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class ScRNASeqState(TypedDict):
    """Typed state container for the scRNA-seq analysis graph.

    Attributes:
        dataset_uri: URI pointing to the input dataset (S3, GCS, or local path).
        dataset_format: File format of the dataset -- h5ad, loom, or 10x_mtx.
        species: Species of origin (e.g., human, mouse, rat).
        analysis_type: Requested analysis scope -- full, clustering, trajectory,
            differential_expression, or cell_type_annotation.
        parameters: User-supplied or agent-determined analysis parameters such
            as resolution, min_genes, or max_mito_pct.
        messages: Conversation-style message log for debugging and tracing.
        status: Current workflow status -- one of validating, analyzing,
            summarizing, complete, error, checkpointed.
        error: Human-readable error message when status is "error".
        job_start_time: ISO-8601 timestamp when the analysis job began,
            used to determine whether checkpointing is needed.
        checkpoint_id: Unique identifier for a checkpointed job, used to
            resume long-running analyses after restart.
        is_resuming: Whether this invocation is resuming from a checkpoint.
        qc_results: Quality-control metrics including cell counts, gene
            counts, mitochondrial percentages, and doublet detection.
        normalization_results: Normalization method used and highly variable
            gene selection results.
        dimensionality_reduction: PCA variance explained, and URIs to
            stored UMAP and t-SNE coordinate matrices.
        clustering_results: Clustering method, resolution, number of clusters,
            cluster sizes, and quality metrics.
        cell_type_annotations: Per-cluster cell-type labels, confidence
            scores, and marker genes used for annotation.
        differential_expression: Pairwise comparisons and top differentially
            expressed genes per cluster.
        trajectory_results: Pseudotime analysis including method, branch
            points, and lineage tree structure.
        gene_regulatory_network: SCENIC-like regulon analysis with
            transcription-factor activity scores.
        summary: LLM-generated natural-language summary of all findings.
        annotations: Structured annotations derived from analysis results.
    """

    dataset_uri: str
    dataset_format: str
    species: str
    analysis_type: str
    parameters: dict[str, Any]
    messages: list[dict]
    status: str
    error: str | None
    job_start_time: str | None
    checkpoint_id: str | None
    is_resuming: bool
    qc_results: dict | None
    normalization_results: dict | None
    dimensionality_reduction: dict | None
    clustering_results: dict | None
    cell_type_annotations: dict | None
    differential_expression: dict | None
    trajectory_results: dict | None
    gene_regulatory_network: dict | None
    summary: str
    annotations: dict | None
