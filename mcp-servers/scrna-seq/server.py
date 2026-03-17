"""FastAPI MCP server for single-cell RNA-seq analysis tools."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    CellTypeAnnotationInput,
    ClusteringInput,
    DifferentialExpressionInput,
    NeighborGraphInput,
    NormalizeHVGInput,
    PCAInput,
    QualityControlInput,
    SCENICInput,
    TrajectoryInput,
    UMAPInput,
    ValidateDatasetInput,
)
from .tools import (
    annotate_cell_types,
    compute_neighbor_graph,
    normalize_and_find_hvg,
    run_clustering,
    run_differential_expression,
    run_pca,
    run_quality_control,
    run_scenic,
    run_trajectory_analysis,
    run_umap,
    validate_scrna_dataset,
)

app = FastAPI(
    title="DGR MCP scRNA-seq",
    version="0.1.0",
    description=(
        "MCP server for single-cell RNA-seq analysis: QC, normalization, "
        "dimensionality reduction, clustering, cell type annotation, "
        "differential expression, trajectory inference, and gene regulatory "
        "network analysis (SCENIC)"
    ),
)

TOOLS: dict[str, dict[str, Any]] = {
    "validate_scrna_dataset": {
        "name": "validate_scrna_dataset",
        "description": (
            "Validate a single-cell RNA-seq dataset format and structure. "
            "Supports h5ad (AnnData), loom, and 10x Genomics MTX formats. "
            "Reports cell and gene counts, format validity, and any issues found."
        ),
        "input_schema": ValidateDatasetInput.model_json_schema(),
        "handler": validate_scrna_dataset,
        "input_model": ValidateDatasetInput,
    },
    "run_quality_control": {
        "name": "run_quality_control",
        "description": (
            "Run comprehensive quality control on scRNA-seq data. Filters cells "
            "by minimum gene count and maximum mitochondrial percentage, filters "
            "genes by minimum cell count, and optionally detects doublets using "
            "scrublet-like simulation scoring."
        ),
        "input_schema": QualityControlInput.model_json_schema(),
        "handler": run_quality_control,
        "input_model": QualityControlInput,
    },
    "normalize_and_find_hvg": {
        "name": "normalize_and_find_hvg",
        "description": (
            "Normalize scRNA-seq counts and identify highly variable genes. "
            "Supports log-normalization (scanpy default) and scran pooling-based "
            "normalization. HVG selection uses Seurat v3 variance-stabilizing method."
        ),
        "input_schema": NormalizeHVGInput.model_json_schema(),
        "handler": normalize_and_find_hvg,
        "input_model": NormalizeHVGInput,
    },
    "run_pca": {
        "name": "run_pca",
        "description": (
            "Compute principal component analysis on normalized scRNA-seq data. "
            "Returns variance explained per component and estimates the optimal "
            "number of PCs (elbow point) for downstream analysis."
        ),
        "input_schema": PCAInput.model_json_schema(),
        "handler": run_pca,
        "input_model": PCAInput,
    },
    "compute_neighbor_graph": {
        "name": "compute_neighbor_graph",
        "description": (
            "Build a k-nearest neighbor graph from PCA-reduced scRNA-seq data. "
            "The graph is used for clustering (Leiden/Louvain) and UMAP embedding. "
            "Supports euclidean, cosine, and manhattan distance metrics."
        ),
        "input_schema": NeighborGraphInput.model_json_schema(),
        "handler": compute_neighbor_graph,
        "input_model": NeighborGraphInput,
    },
    "run_umap": {
        "name": "run_umap",
        "description": (
            "Compute UMAP (Uniform Manifold Approximation and Projection) "
            "embedding for visualization. Requires a precomputed neighbor graph. "
            "Supports 2D and 3D embeddings."
        ),
        "input_schema": UMAPInput.model_json_schema(),
        "handler": run_umap,
        "input_model": UMAPInput,
    },
    "run_clustering": {
        "name": "run_clustering",
        "description": (
            "Run graph-based clustering on the neighbor graph using Leiden or "
            "Louvain community detection. Resolution parameter controls cluster "
            "granularity. Returns cluster assignments, sizes, modularity, and "
            "silhouette score."
        ),
        "input_schema": ClusteringInput.model_json_schema(),
        "handler": run_clustering,
        "input_model": ClusteringInput,
    },
    "annotate_cell_types": {
        "name": "annotate_cell_types",
        "description": (
            "Automatically annotate cell clusters with cell type identities using "
            "marker gene databases (CellMarker, PanglaoDB, or custom). Scores "
            "clusters by marker gene enrichment and reports confidence and "
            "alternative annotations."
        ),
        "input_schema": CellTypeAnnotationInput.model_json_schema(),
        "handler": annotate_cell_types,
        "input_model": CellTypeAnnotationInput,
    },
    "run_differential_expression": {
        "name": "run_differential_expression",
        "description": (
            "Run differential expression analysis between cell groups using "
            "Wilcoxon rank-sum test, Welch's t-test, or logistic regression. "
            "Returns top DE genes per group with log fold-change, p-values, and "
            "expression percentages."
        ),
        "input_schema": DifferentialExpressionInput.model_json_schema(),
        "handler": run_differential_expression,
        "input_model": DifferentialExpressionInput,
    },
    "run_trajectory_analysis": {
        "name": "run_trajectory_analysis",
        "description": (
            "Infer cellular differentiation trajectories and pseudotime ordering. "
            "Supports Diffusion Pseudotime (DPT) for linear trajectories and "
            "PAGA for complex branching topologies. Identifies branch points "
            "and constructs lineage trees."
        ),
        "input_schema": TrajectoryInput.model_json_schema(),
        "handler": run_trajectory_analysis,
        "input_model": TrajectoryInput,
    },
    "run_scenic": {
        "name": "run_scenic",
        "description": (
            "Infer gene regulatory networks using a SCENIC-like pipeline. "
            "Identifies transcription factor regulons (TF + target genes) via "
            "co-expression analysis (GRNBoost2), refines by motif enrichment "
            "(cisTarget), and scores per-cell regulon activity (AUCell)."
        ),
        "input_schema": SCENICInput.model_json_schema(),
        "handler": run_scenic,
        "input_model": SCENICInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "scrna-seq"}


@app.get("/tools")
async def list_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": t["input_schema"],
        }
        for t in TOOLS.values()
    ]


@app.post("/tools/{tool_name}")
async def invoke_tool(tool_name: str, body: dict[str, Any]) -> dict[str, Any]:
    tool = TOOLS.get(tool_name)
    if tool is None:
        raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found.")

    try:
        validated = tool["input_model"].model_validate(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    try:
        result = await tool["handler"](validated)
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream API error: {exc.response.status_code} — {exc.response.text[:500]}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"tool": tool_name, "result": result.model_dump()}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8110)
