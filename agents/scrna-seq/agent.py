"""LangGraph graph definition for the Single-cell RNA-seq Analysis Agent.

Performs quality control, normalization, dimensionality reduction, clustering,
cell-type annotation, differential expression, trajectory analysis, and gene
regulatory network inference on scRNA-seq datasets.  Supports checkpointing
long-running jobs to Redis for resume-on-restart.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from scrna_seq.prompts import (
    ANALYSIS_PLANNER_PROMPT,
    CELL_TYPE_ANNOTATION_PROMPT,
    SUMMARIZER_PROMPT,
    TRAJECTORY_INTERPRETATION_PROMPT,
)
from scrna_seq.state import ScRNASeqState
from scrna_seq.tools import (
    annotate_cell_types as annotate_cell_types_tool,
    checkpoint_long_job,
    compute_neighbors,
    normalize_and_find_hvg,
    resume_from_checkpoint,
    run_clustering as run_clustering_tool,
    run_differential_expression as run_de_tool,
    run_gene_regulatory_network as run_grn_tool,
    run_pca as run_pca_tool,
    run_quality_control,
    run_trajectory_analysis as run_trajectory_tool,
    run_tsne as run_tsne_tool,
    run_umap as run_umap_tool,
    validate_scrna_dataset,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"

# Threshold in seconds after which we checkpoint the job state to Redis
_CHECKPOINT_THRESHOLD_SECONDS = 300  # 5 minutes


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _elapsed_seconds(state: ScRNASeqState) -> float:
    """Return seconds elapsed since ``job_start_time``, or 0 if not set."""
    start_str = state.get("job_start_time")
    if not start_str:
        return 0.0
    try:
        start = datetime.fromisoformat(start_str)
        return (datetime.now(timezone.utc) - start).total_seconds()
    except (ValueError, TypeError):
        return 0.0


def _should_checkpoint(state: ScRNASeqState) -> bool:
    """Return True if the job has been running longer than the threshold."""
    return _elapsed_seconds(state) > _CHECKPOINT_THRESHOLD_SECONDS


def _selected_analyses(state: ScRNASeqState) -> list[str]:
    """Return the list of selected analyses from parameters."""
    return state.get("parameters", {}).get("selected_analyses", [])


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def validate_input(state: ScRNASeqState) -> dict[str, Any]:
    """Validate the input dataset exists and can be read."""
    uri = state.get("dataset_uri", "")
    fmt = state.get("dataset_format", "h5ad")

    logger.info("scrna_seq.validate_input", uri=uri, format=fmt)

    if not uri:
        return {
            "status": "error",
            "error": "No dataset URI provided",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Validation failed: no dataset URI"}],
        }

    if fmt not in ("h5ad", "loom", "10x_mtx"):
        return {
            "status": "error",
            "error": f"Unsupported dataset format: {fmt}. Supported: h5ad, loom, 10x_mtx",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Validation failed: unsupported format {fmt}"}],
        }

    try:
        validation = await validate_scrna_dataset(uri, fmt)
    except Exception as exc:
        logger.error("scrna_seq.validate_input.error", error=str(exc))
        return {
            "status": "error",
            "error": f"Dataset validation failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Dataset validation error: {exc}"}],
        }

    if not validation.get("valid"):
        return {
            "status": "error",
            "error": validation.get("error", "Invalid dataset"),
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Validation failed: {validation.get('error')}"}],
        }

    return {
        "status": "analyzing",
        "job_start_time": datetime.now(timezone.utc).isoformat(),
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Dataset validated: {validation.get('n_cells', 'unknown')} cells, "
                    f"{validation.get('n_genes', 'unknown')} genes, format={fmt}"
                ),
            }
        ],
    }


def determine_analyses(state: ScRNASeqState) -> dict[str, Any]:
    """Use the LLM to decide which analyses to run based on input."""
    analysis_type = state.get("analysis_type", "full")
    species = state.get("species", "human")
    uri = state.get("dataset_uri", "")

    logger.info(
        "scrna_seq.determine_analyses",
        analysis_type=analysis_type,
        species=species,
    )

    # Pre-defined analysis pipelines for specific modes
    analysis_pipelines = {
        "clustering": [
            "qc", "normalization", "pca", "neighbors", "umap",
            "clustering", "cell_type_annotation",
        ],
        "trajectory": [
            "qc", "normalization", "pca", "neighbors", "umap",
            "clustering", "trajectory",
        ],
        "differential_expression": [
            "qc", "normalization", "pca", "neighbors",
            "clustering", "differential_expression",
        ],
        "cell_type_annotation": [
            "qc", "normalization", "pca", "neighbors",
            "clustering", "cell_type_annotation",
        ],
    }

    if analysis_type in analysis_pipelines:
        params = dict(state.get("parameters", {}))
        params["selected_analyses"] = analysis_pipelines[analysis_type]
        return {
            "parameters": params,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Running {analysis_type} pipeline: {analysis_pipelines[analysis_type]}",
                }
            ],
        }

    # For "full" analysis, use LLM planner
    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=ANALYSIS_PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Dataset URI: {uri}\n"
                        f"Species: {species}\n"
                        f"Analysis type: {analysis_type}\n"
                        f"User parameters: {json.dumps(state.get('parameters', {}))}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        plan = json.loads(raw)

        params = dict(state.get("parameters", {}))
        params["selected_analyses"] = plan.get("analyses", [
            "qc", "normalization", "pca", "neighbors", "umap", "tsne",
            "clustering", "cell_type_annotation", "differential_expression",
            "trajectory", "grn",
        ])

        # Merge planner-suggested parameters
        planner_params = plan.get("parameters", {})
        for key in (
            "min_genes", "min_cells", "max_mito_pct", "detect_doublets",
            "normalization_method", "n_top_genes", "n_pcs", "n_neighbors",
            "clustering_method", "resolution", "de_method", "trajectory_method",
        ):
            if key in planner_params and key not in params:
                params[key] = planner_params[key]

        return {
            "parameters": params,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Analyses planned: {params['selected_analyses']}"}],
        }

    except Exception as exc:
        logger.warning("scrna_seq.determine_analyses.fallback", error=str(exc))
        params = dict(state.get("parameters", {}))
        params["selected_analyses"] = [
            "qc", "normalization", "pca", "neighbors", "umap", "tsne",
            "clustering", "cell_type_annotation", "differential_expression",
            "trajectory", "grn",
        ]
        return {
            "parameters": params,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Planner fallback due to: {exc}"}],
        }


async def quality_control(state: ScRNASeqState) -> dict[str, Any]:
    """Execute quality control on the dataset."""
    selected = _selected_analyses(state)
    if "qc" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "QC skipped (not selected)"}],
        }

    if state.get("is_resuming") and state.get("qc_results") and not state["qc_results"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "QC skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.quality_control")
    params = state.get("parameters", {})

    try:
        result = await run_quality_control(
            uri=state["dataset_uri"],
            species=state.get("species", "human"),
            min_genes=params.get("min_genes", 200),
            min_cells=params.get("min_cells", 3),
            max_mito_pct=params.get("max_mito_pct", 20.0),
            detect_doublets=params.get("detect_doublets", True),
        )
        return {
            "qc_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"QC complete: {result.get('n_cells')} cells retained, "
                        f"{result.get('filtered_cells')} cells filtered, "
                        f"median {result.get('median_genes_per_cell')} genes/cell"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.quality_control.error", error=str(exc))
        return {
            "qc_results": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"QC failed: {exc}"}],
        }


async def normalization(state: ScRNASeqState) -> dict[str, Any]:
    """Normalize counts and select highly variable genes."""
    selected = _selected_analyses(state)
    if "normalization" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Normalization skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("normalization_results")
        and not state["normalization_results"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Normalization skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.normalization")
    params = state.get("parameters", {})

    try:
        result = await normalize_and_find_hvg(
            uri=state["dataset_uri"],
            method=params.get("normalization_method", "scran"),
            n_top_genes=params.get("n_top_genes", 2000),
            min_mean=params.get("min_mean", 0.0125),
            max_mean=params.get("max_mean", 3.0),
            min_disp=params.get("min_disp", 0.5),
        )
        return {
            "normalization_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Normalization complete: method={result.get('method')}, "
                        f"{result.get('n_hvg')} HVGs selected"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.normalization.error", error=str(exc))
        return {
            "normalization_results": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Normalization failed: {exc}"}],
        }


async def dimensionality_reduction(state: ScRNASeqState) -> dict[str, Any]:
    """Run PCA on the normalized expression matrix."""
    selected = _selected_analyses(state)
    if "pca" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "PCA skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("dimensionality_reduction")
        and state["dimensionality_reduction"].get("pca_variance_explained")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "PCA skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.dimensionality_reduction")
    params = state.get("parameters", {})

    try:
        result = await run_pca_tool(
            uri=state["dataset_uri"],
            n_components=params.get("n_pcs", 50),
            use_hvg=True,
        )
        return {
            "dimensionality_reduction": {
                "pca_variance_explained": result.get("variance_explained", []),
                "umap_coordinates_uri": None,
                "tsne_coordinates_uri": None,
            },
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"PCA complete: {result.get('n_components')} components, "
                        f"total variance explained: "
                        f"{result.get('total_variance_explained', 0):.1%}"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.dimensionality_reduction.error", error=str(exc))
        return {
            "dimensionality_reduction": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"PCA failed: {exc}"}],
        }


async def neighbor_graph(state: ScRNASeqState) -> dict[str, Any]:
    """Compute the k-nearest-neighbor graph on PCA space."""
    selected = _selected_analyses(state)
    if "neighbors" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Neighbor graph skipped (not selected)"}],
        }

    logger.info("scrna_seq.neighbor_graph")
    params = state.get("parameters", {})

    try:
        result = await compute_neighbors(
            uri=state["dataset_uri"],
            n_neighbors=params.get("n_neighbors", 15),
            n_pcs=params.get("n_pcs", 50),
            metric=params.get("neighbor_metric", "euclidean"),
        )
        return {
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Neighbor graph computed: n_neighbors={result.get('n_neighbors')}, "
                        f"n_pcs={result.get('n_pcs')}"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.neighbor_graph.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Neighbor graph failed: {exc}"}],
        }


async def embed_umap(state: ScRNASeqState) -> dict[str, Any]:
    """Compute UMAP embedding for visualization."""
    selected = _selected_analyses(state)
    if "umap" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "UMAP skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("dimensionality_reduction")
        and state["dimensionality_reduction"].get("umap_coordinates_uri")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "UMAP skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.embed_umap")
    params = state.get("parameters", {})

    try:
        result = await run_umap_tool(
            uri=state["dataset_uri"],
            min_dist=params.get("umap_min_dist", 0.5),
            spread=params.get("umap_spread", 1.0),
            n_components=2,
        )
        dim_red = dict(state.get("dimensionality_reduction") or {})
        dim_red["umap_coordinates_uri"] = result.get("coordinates_uri")
        return {
            "dimensionality_reduction": dim_red,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "UMAP embedding complete"}],
        }
    except Exception as exc:
        logger.error("scrna_seq.embed_umap.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"UMAP failed: {exc}"}],
        }


async def embed_tsne(state: ScRNASeqState) -> dict[str, Any]:
    """Compute t-SNE embedding for visualization."""
    selected = _selected_analyses(state)
    if "tsne" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "t-SNE skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("dimensionality_reduction")
        and state["dimensionality_reduction"].get("tsne_coordinates_uri")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "t-SNE skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.embed_tsne")
    params = state.get("parameters", {})

    try:
        result = await run_tsne_tool(
            uri=state["dataset_uri"],
            perplexity=params.get("tsne_perplexity", 30.0),
            n_iter=params.get("tsne_n_iter", 1000),
        )
        dim_red = dict(state.get("dimensionality_reduction") or {})
        dim_red["tsne_coordinates_uri"] = result.get("coordinates_uri")
        return {
            "dimensionality_reduction": dim_red,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "t-SNE embedding complete"}],
        }
    except Exception as exc:
        logger.error("scrna_seq.embed_tsne.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"t-SNE failed: {exc}"}],
        }


async def clustering(state: ScRNASeqState) -> dict[str, Any]:
    """Run graph-based clustering on the neighbor graph."""
    selected = _selected_analyses(state)
    if "clustering" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Clustering skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("clustering_results")
        and not state["clustering_results"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Clustering skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.clustering")
    params = state.get("parameters", {})

    try:
        result = await run_clustering_tool(
            uri=state["dataset_uri"],
            method=params.get("clustering_method", "leiden"),
            resolution=params.get("resolution", 1.0),
            n_clusters=params.get("n_clusters"),
        )
        return {
            "clustering_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Clustering complete: {result.get('n_clusters')} clusters "
                        f"(method={result.get('method')}, "
                        f"resolution={result.get('resolution')}, "
                        f"modularity={result.get('modularity', 0):.3f})"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.clustering.error", error=str(exc))
        return {
            "clustering_results": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Clustering failed: {exc}"}],
        }


async def cell_type_annotation(state: ScRNASeqState) -> dict[str, Any]:
    """Annotate clusters with cell-type labels using marker genes and LLM."""
    selected = _selected_analyses(state)
    if "cell_type_annotation" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Cell-type annotation skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("cell_type_annotations")
        and not state["cell_type_annotations"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Cell-type annotation skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.cell_type_annotation")
    params = state.get("parameters", {})

    try:
        # First, get automated annotations from the MCP tool
        tool_result = await annotate_cell_types_tool(
            uri=state["dataset_uri"],
            species=state.get("species", "human"),
            marker_database=params.get("marker_database", "celltypist"),
            clustering_key=params.get("clustering_method", "leiden"),
        )

        # Then refine annotations using the LLM with biological knowledge
        marker_genes = tool_result.get("marker_genes_used", {})
        if marker_genes:
            try:
                llm_response = _client.messages.create(
                    model=_MODEL,
                    max_tokens=2048,
                    system=CELL_TYPE_ANNOTATION_PROMPT,
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Species: {state.get('species', 'human')}\n"
                                f"Number of clusters: {state.get('clustering_results', {}).get('n_clusters', 'unknown')}\n"
                                f"Automated annotations: {json.dumps(tool_result.get('annotations', {}))}\n"
                                f"Marker genes per cluster: {json.dumps(marker_genes)}\n"
                                f"Confidence scores: {json.dumps(tool_result.get('confidence_scores', {}))}"
                            ),
                        }
                    ],
                )
                raw = llm_response.content[0].text
                llm_annotations = json.loads(raw)

                # Merge LLM refinements with tool annotations
                refined_annotations = {}
                refined_confidence = {}
                refined_markers = {}
                for ann in llm_annotations:
                    cid = str(ann.get("cluster_id", ""))
                    refined_annotations[cid] = ann.get("cell_type", tool_result.get("annotations", {}).get(cid, "unknown"))
                    refined_confidence[cid] = ann.get("confidence", "medium")
                    refined_markers[cid] = ann.get("key_markers", [])

                tool_result["annotations"] = refined_annotations
                tool_result["confidence_scores"] = refined_confidence
                tool_result["marker_genes_used"] = refined_markers
            except Exception as llm_exc:
                logger.warning(
                    "scrna_seq.cell_type_annotation.llm_refinement_failed",
                    error=str(llm_exc),
                )
                # Fall back to tool-only annotations

        return {
            "cell_type_annotations": tool_result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Cell-type annotation complete: "
                        f"{len(tool_result.get('annotations', {}))} clusters annotated"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.cell_type_annotation.error", error=str(exc))
        return {
            "cell_type_annotations": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Cell-type annotation failed: {exc}"}],
        }


async def differential_expression(state: ScRNASeqState) -> dict[str, Any]:
    """Run differential gene expression analysis between clusters."""
    selected = _selected_analyses(state)
    if "differential_expression" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "DE analysis skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("differential_expression")
        and not state["differential_expression"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "DE analysis skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.differential_expression")
    params = state.get("parameters", {})

    try:
        result = await run_de_tool(
            uri=state["dataset_uri"],
            groupby=params.get("clustering_method", "leiden"),
            method=params.get("de_method", "wilcoxon"),
            groups=params.get("de_groups"),
            reference=params.get("de_reference", "rest"),
        )
        return {
            "differential_expression": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"DE analysis complete: "
                        f"{len(result.get('comparisons', []))} comparisons"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.differential_expression.error", error=str(exc))
        return {
            "differential_expression": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"DE analysis failed: {exc}"}],
        }


async def trajectory_analysis(state: ScRNASeqState) -> dict[str, Any]:
    """Run pseudotime trajectory inference."""
    selected = _selected_analyses(state)
    if "trajectory" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Trajectory analysis skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("trajectory_results")
        and not state["trajectory_results"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Trajectory skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.trajectory_analysis")
    params = state.get("parameters", {})

    try:
        tool_result = await run_trajectory_tool(
            uri=state["dataset_uri"],
            method=params.get("trajectory_method", "dpt"),
            root_cell_type=params.get("root_cell_type"),
            n_branchings=params.get("n_branchings", 0),
        )

        # Use LLM to interpret trajectory results
        if tool_result.get("pseudotime") and not tool_result.get("error"):
            try:
                cell_types = state.get("cell_type_annotations", {}).get("annotations", {})
                interp_response = _client.messages.create(
                    model=_MODEL,
                    max_tokens=2048,
                    system=TRAJECTORY_INTERPRETATION_PROMPT,
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Trajectory method: {tool_result.get('method')}\n"
                                f"Branch points: {json.dumps(tool_result.get('branch_points', []))}\n"
                                f"Lineage tree: {json.dumps(tool_result.get('lineage_tree', {}))}\n"
                                f"Cell-type annotations: {json.dumps(cell_types)}"
                            ),
                        }
                    ],
                )
                tool_result["interpretation"] = interp_response.content[0].text
            except Exception as llm_exc:
                logger.warning(
                    "scrna_seq.trajectory_analysis.interpretation_failed",
                    error=str(llm_exc),
                )
                tool_result["interpretation"] = f"(Interpretation unavailable: {llm_exc})"

        return {
            "trajectory_results": tool_result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Trajectory analysis complete: "
                        f"method={tool_result.get('method')}, "
                        f"{len(tool_result.get('branch_points', []))} branch points"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.trajectory_analysis.error", error=str(exc))
        return {
            "trajectory_results": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Trajectory analysis failed: {exc}"}],
        }


async def gene_regulatory_network(state: ScRNASeqState) -> dict[str, Any]:
    """Run gene regulatory network inference (SCENIC-like)."""
    selected = _selected_analyses(state)
    if "grn" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "GRN analysis skipped (not selected)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("gene_regulatory_network")
        and not state["gene_regulatory_network"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "GRN skipped (restored from checkpoint)"}],
        }

    logger.info("scrna_seq.gene_regulatory_network")
    params = state.get("parameters", {})

    try:
        result = await run_grn_tool(
            uri=state["dataset_uri"],
            method=params.get("grn_method", "scenic"),
            tf_database=params.get("tf_database", "dorothea"),
        )
        return {
            "gene_regulatory_network": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"GRN analysis complete: "
                        f"{len(result.get('regulons', []))} regulons identified"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.gene_regulatory_network.error", error=str(exc))
        return {
            "gene_regulatory_network": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"GRN analysis failed: {exc}"}],
        }


async def maybe_checkpoint(state: ScRNASeqState) -> dict[str, Any]:
    """Check elapsed time and checkpoint the job to Redis if > 5 minutes."""
    if not _should_checkpoint(state):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Checkpoint not needed (under 5 min)"}],
        }

    logger.info(
        "scrna_seq.maybe_checkpoint",
        elapsed=_elapsed_seconds(state),
    )

    try:
        checkpoint_id = await checkpoint_long_job(dict(state))
        return {
            "checkpoint_id": checkpoint_id,
            "status": "checkpointed",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Job checkpointed to Redis (id={checkpoint_id}, "
                        f"elapsed={_elapsed_seconds(state):.0f}s)"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("scrna_seq.maybe_checkpoint.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Checkpoint failed (non-fatal): {exc}"}],
        }


def annotate(state: ScRNASeqState) -> dict[str, Any]:
    """Derive structured annotations from all analysis results."""
    annotations: dict[str, Any] = {}

    qc = state.get("qc_results")
    if qc and not qc.get("error"):
        annotations["dataset_quality"] = {
            "n_cells": qc.get("n_cells"),
            "n_genes": qc.get("n_genes"),
            "median_genes_per_cell": qc.get("median_genes_per_cell"),
            "median_umi_per_cell": qc.get("median_umi_per_cell"),
            "filtered_cells": qc.get("filtered_cells"),
        }

    clustering = state.get("clustering_results")
    if clustering and not clustering.get("error"):
        annotations["clustering"] = {
            "method": clustering.get("method"),
            "resolution": clustering.get("resolution"),
            "n_clusters": clustering.get("n_clusters"),
            "silhouette_score": clustering.get("silhouette_score"),
            "modularity": clustering.get("modularity"),
        }

    cell_types = state.get("cell_type_annotations")
    if cell_types and not cell_types.get("error"):
        annotations["cell_types"] = {
            "method": cell_types.get("method"),
            "annotations": cell_types.get("annotations", {}),
            "confidence_scores": cell_types.get("confidence_scores", {}),
        }

    de = state.get("differential_expression")
    if de and not de.get("error"):
        annotations["top_markers"] = de.get("top_genes_per_cluster", {})

    trajectory = state.get("trajectory_results")
    if trajectory and not trajectory.get("error"):
        annotations["trajectory"] = {
            "method": trajectory.get("method"),
            "n_branch_points": len(trajectory.get("branch_points", [])),
            "has_interpretation": bool(trajectory.get("interpretation")),
        }

    grn = state.get("gene_regulatory_network")
    if grn and not grn.get("error"):
        top_regulons = sorted(
            grn.get("regulons", []),
            key=lambda r: r.get("score", 0),
            reverse=True,
        )[:10]
        annotations["top_regulons"] = [
            {"tf": r.get("tf"), "n_targets": r.get("n_targets"), "score": r.get("score")}
            for r in top_regulons
        ]

    return {
        "annotations": annotations,
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Annotations compiled: {list(annotations.keys())}"}],
    }


def summarize(state: ScRNASeqState) -> dict[str, Any]:
    """Use the LLM to summarize all analysis results."""
    logger.info("scrna_seq.summarize")

    results_for_summary: dict[str, Any] = {}
    for key in (
        "qc_results", "normalization_results", "dimensionality_reduction",
        "clustering_results", "cell_type_annotations",
        "differential_expression", "trajectory_results",
        "gene_regulatory_network", "annotations",
    ):
        value = state.get(key)
        if value:
            results_for_summary[key] = value

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=SUMMARIZER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Species: {state.get('species', 'unknown')}\n"
                        f"Dataset URI: {state.get('dataset_uri', 'unknown')}\n"
                        f"Dataset format: {state.get('dataset_format', 'unknown')}\n\n"
                        f"Analysis results:\n{json.dumps(results_for_summary, indent=2, default=str)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Summary generated"}],
        }

    except Exception as exc:
        logger.error("scrna_seq.summarize.error", error=str(exc))
        return {
            "summary": f"Summary generation failed: {exc}",
            "status": "error",
            "error": f"Summarization failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Summary failed: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_validation(state: ScRNASeqState) -> str:
    if state.get("status") == "error":
        return END
    return "determine_analyses"


def _after_checkpoint(state: ScRNASeqState) -> str:
    """After checkpointing, always continue to annotation and summary."""
    return "annotate"


def _should_run_trajectory(state: ScRNASeqState) -> str:
    """Decide whether to run trajectory analysis after DE."""
    selected = _selected_analyses(state)
    if "trajectory" in selected:
        return "trajectory_analysis"
    return "maybe_checkpoint"


def _should_run_grn(state: ScRNASeqState) -> str:
    """Decide whether to run GRN after trajectory (or after DE if no trajectory)."""
    selected = _selected_analyses(state)
    if "grn" in selected:
        return "gene_regulatory_network"
    return "maybe_checkpoint"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_scrna_seq_graph() -> StateGraph:
    """Build and compile the scRNA-seq Analysis LangGraph.

    The graph runs quality control, normalization, PCA, neighbor graph
    computation, then UMAP and t-SNE in parallel, followed by clustering,
    cell-type annotation, differential expression in parallel with
    trajectory analysis, optional GRN, checkpoint, annotation, and
    summarization.

    Returns:
        A compiled StateGraph ready to be invoked with a ScRNASeqState dict.
    """
    graph = StateGraph(ScRNASeqState)

    # Register all nodes
    graph.add_node("validate_input", validate_input)
    graph.add_node("determine_analyses", determine_analyses)
    graph.add_node("quality_control", quality_control)
    graph.add_node("normalization", normalization)
    graph.add_node("dimensionality_reduction", dimensionality_reduction)
    graph.add_node("neighbor_graph", neighbor_graph)
    graph.add_node("embed_umap", embed_umap)
    graph.add_node("embed_tsne", embed_tsne)
    graph.add_node("clustering", clustering)
    graph.add_node("cell_type_annotation", cell_type_annotation)
    graph.add_node("differential_expression", differential_expression)
    graph.add_node("trajectory_analysis", trajectory_analysis)
    graph.add_node("gene_regulatory_network", gene_regulatory_network)
    graph.add_node("maybe_checkpoint", maybe_checkpoint)
    graph.add_node("annotate", annotate)
    graph.add_node("summarize", summarize)

    # Entry point
    graph.set_entry_point("validate_input")

    # Validation -> determine analyses (or END on error)
    graph.add_conditional_edges("validate_input", _after_validation, {
        "determine_analyses": "determine_analyses",
        END: END,
    })

    # Sequential: determine -> QC -> normalization -> PCA -> neighbors
    graph.add_edge("determine_analyses", "quality_control")
    graph.add_edge("quality_control", "normalization")
    graph.add_edge("normalization", "dimensionality_reduction")
    graph.add_edge("dimensionality_reduction", "neighbor_graph")

    # Fan out: neighbors -> UMAP + t-SNE in parallel
    graph.add_edge("neighbor_graph", "embed_umap")
    graph.add_edge("neighbor_graph", "embed_tsne")

    # UMAP and t-SNE converge into clustering
    graph.add_edge("embed_umap", "clustering")
    graph.add_edge("embed_tsne", "clustering")

    # Clustering -> cell-type annotation
    graph.add_edge("clustering", "cell_type_annotation")

    # Cell-type annotation -> DE (parallel with trajectory if selected)
    graph.add_edge("cell_type_annotation", "differential_expression")

    # DE -> trajectory or checkpoint
    graph.add_conditional_edges("differential_expression", _should_run_trajectory, {
        "trajectory_analysis": "trajectory_analysis",
        "maybe_checkpoint": "maybe_checkpoint",
    })

    # Trajectory -> GRN or checkpoint
    graph.add_conditional_edges("trajectory_analysis", _should_run_grn, {
        "gene_regulatory_network": "gene_regulatory_network",
        "maybe_checkpoint": "maybe_checkpoint",
    })

    # GRN -> checkpoint
    graph.add_edge("gene_regulatory_network", "maybe_checkpoint")

    # Checkpoint -> annotate -> summarize -> END
    graph.add_conditional_edges("maybe_checkpoint", _after_checkpoint, {
        "annotate": "annotate",
    })
    graph.add_edge("annotate", "summarize")
    graph.add_edge("summarize", END)

    return graph.compile()
