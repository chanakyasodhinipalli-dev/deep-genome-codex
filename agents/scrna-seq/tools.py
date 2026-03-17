"""Tool bindings for the Single-cell RNA-seq Analysis Agent.

Each tool communicates with the scRNA-seq MCP server via HTTP.  In production
the MCP server runs inside Kubernetes; in development it is available at
``http://localhost:8210``.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
import redis.asyncio as aioredis
import structlog

logger = structlog.get_logger(__name__)

MCP_SCRNA_URL = os.getenv("MCP_SCRNA_URL", "http://localhost:8210")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

_TIMEOUT = httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0)

# Redis key prefix and TTL for checkpointed job state
_CHECKPOINT_PREFIX = "scrna_seq:checkpoint:"
_CHECKPOINT_TTL_SECONDS = 86400  # 24 hours


# ---------------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------------


async def validate_scrna_dataset(
    uri: str,
    fmt: str,
) -> dict[str, Any]:
    """Validate that the dataset exists and can be read.

    Args:
        uri: URI pointing to the dataset (S3, GCS, or local path).
        fmt: Expected file format -- h5ad, loom, or 10x_mtx.

    Returns:
        Dict with ``valid`` (bool), ``n_cells``, ``n_genes``, ``format``,
        and optional ``error`` message.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "validate-scrna-dataset",
        "params": {
            "name": "validate_scrna_dataset",
            "arguments": {
                "uri": uri,
                "format": fmt,
            },
        },
    }

    logger.info("scrna_seq.validate_dataset", uri=uri, format=fmt)

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/validate_scrna_dataset", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.validate_dataset.done",
        valid=result.get("valid"),
        n_cells=result.get("n_cells"),
        n_genes=result.get("n_genes"),
    )
    return result


# ---------------------------------------------------------------------------
# Quality control
# ---------------------------------------------------------------------------


async def run_quality_control(
    uri: str,
    species: str,
    *,
    min_genes: int = 200,
    min_cells: int = 3,
    max_mito_pct: float = 20.0,
    detect_doublets: bool = True,
) -> dict[str, Any]:
    """Run quality control on the scRNA-seq dataset.

    Filters cells by minimum gene count, minimum cell count per gene,
    maximum mitochondrial fraction, and optionally detects doublets
    using Scrublet.

    Args:
        uri: Dataset URI.
        species: Species of origin (for mitochondrial gene prefix selection).
        min_genes: Minimum number of genes expressed per cell.
        min_cells: Minimum number of cells expressing a gene.
        max_mito_pct: Maximum percentage of mitochondrial reads per cell.
        detect_doublets: Whether to run Scrublet doublet detection.

    Returns:
        Dict with ``n_cells``, ``n_genes``, ``median_genes_per_cell``,
        ``median_umi_per_cell``, ``mito_pct_distribution``,
        ``doublet_scores``, and ``filtered_cells``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-qc",
        "params": {
            "name": "run_quality_control",
            "arguments": {
                "uri": uri,
                "species": species,
                "min_genes": min_genes,
                "min_cells": min_cells,
                "max_mito_pct": max_mito_pct,
                "detect_doublets": detect_doublets,
            },
        },
    }

    logger.info(
        "scrna_seq.run_quality_control",
        uri=uri,
        species=species,
        min_genes=min_genes,
        max_mito_pct=max_mito_pct,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/run_quality_control", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.run_quality_control.done",
        n_cells=result.get("n_cells"),
        filtered_cells=result.get("filtered_cells"),
    )
    return result


# ---------------------------------------------------------------------------
# Normalization and HVG selection
# ---------------------------------------------------------------------------


async def normalize_and_find_hvg(
    uri: str,
    *,
    method: str = "scran",
    n_top_genes: int = 2000,
    min_mean: float = 0.0125,
    max_mean: float = 3.0,
    min_disp: float = 0.5,
) -> dict[str, Any]:
    """Normalize counts and select highly variable genes.

    Args:
        uri: Dataset URI (post-QC).
        method: Normalization method -- scran or log_normalize.
        n_top_genes: Number of top HVGs to select.
        min_mean: Minimum mean expression for HVG selection.
        max_mean: Maximum mean expression for HVG selection.
        min_disp: Minimum dispersion for HVG selection.

    Returns:
        Dict with ``method``, ``highly_variable_genes`` (list of gene names),
        and ``n_hvg``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "normalize-hvg",
        "params": {
            "name": "normalize_and_find_hvg",
            "arguments": {
                "uri": uri,
                "method": method,
                "n_top_genes": n_top_genes,
                "min_mean": min_mean,
                "max_mean": max_mean,
                "min_disp": min_disp,
            },
        },
    }

    logger.info(
        "scrna_seq.normalize_and_find_hvg",
        method=method,
        n_top_genes=n_top_genes,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/normalize_and_find_hvg", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.normalize_and_find_hvg.done",
        n_hvg=result.get("n_hvg"),
    )
    return result


# ---------------------------------------------------------------------------
# Dimensionality reduction
# ---------------------------------------------------------------------------


async def run_pca(
    uri: str,
    *,
    n_components: int = 50,
    use_hvg: bool = True,
) -> dict[str, Any]:
    """Run PCA on the normalized expression matrix.

    Args:
        uri: Dataset URI (post-normalization).
        n_components: Number of principal components to compute.
        use_hvg: Whether to restrict PCA to highly variable genes.

    Returns:
        Dict with ``n_components``, ``variance_explained`` (list of floats),
        and ``total_variance_explained``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-pca",
        "params": {
            "name": "run_pca",
            "arguments": {
                "uri": uri,
                "n_components": n_components,
                "use_hvg": use_hvg,
            },
        },
    }

    logger.info("scrna_seq.run_pca", n_components=n_components, use_hvg=use_hvg)

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/run_pca", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.run_pca.done",
        total_variance=result.get("total_variance_explained"),
    )
    return result


async def compute_neighbors(
    uri: str,
    *,
    n_neighbors: int = 15,
    n_pcs: int = 50,
    metric: str = "euclidean",
) -> dict[str, Any]:
    """Compute the k-nearest-neighbor graph on PCA space.

    Args:
        uri: Dataset URI (post-PCA).
        n_neighbors: Number of neighbors for the kNN graph.
        n_pcs: Number of PCs to use for neighbor computation.
        metric: Distance metric -- euclidean, cosine, or manhattan.

    Returns:
        Dict with ``n_neighbors``, ``n_pcs``, ``metric``, and
        ``connectivities_shape``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "compute-neighbors",
        "params": {
            "name": "compute_neighbors",
            "arguments": {
                "uri": uri,
                "n_neighbors": n_neighbors,
                "n_pcs": n_pcs,
                "metric": metric,
            },
        },
    }

    logger.info(
        "scrna_seq.compute_neighbors",
        n_neighbors=n_neighbors,
        n_pcs=n_pcs,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/compute_neighbors", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("scrna_seq.compute_neighbors.done")
    return result


async def run_umap(
    uri: str,
    *,
    min_dist: float = 0.5,
    spread: float = 1.0,
    n_components: int = 2,
) -> dict[str, Any]:
    """Compute UMAP embedding.

    Args:
        uri: Dataset URI (post-neighbor-graph).
        min_dist: Minimum distance parameter for UMAP.
        spread: Effective scale of embedded points.
        n_components: Number of UMAP dimensions (2 or 3).

    Returns:
        Dict with ``coordinates_uri`` (stored UMAP coordinates),
        ``n_components``, and ``parameters``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-umap",
        "params": {
            "name": "run_umap",
            "arguments": {
                "uri": uri,
                "min_dist": min_dist,
                "spread": spread,
                "n_components": n_components,
            },
        },
    }

    logger.info("scrna_seq.run_umap", min_dist=min_dist, spread=spread)

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/run_umap", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("scrna_seq.run_umap.done", uri=result.get("coordinates_uri"))
    return result


async def run_tsne(
    uri: str,
    *,
    perplexity: float = 30.0,
    n_iter: int = 1000,
) -> dict[str, Any]:
    """Compute t-SNE embedding.

    Args:
        uri: Dataset URI (post-neighbor-graph).
        perplexity: Perplexity parameter for t-SNE.
        n_iter: Number of optimization iterations.

    Returns:
        Dict with ``coordinates_uri`` (stored t-SNE coordinates),
        ``perplexity``, and ``n_iter``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-tsne",
        "params": {
            "name": "run_tsne",
            "arguments": {
                "uri": uri,
                "perplexity": perplexity,
                "n_iter": n_iter,
            },
        },
    }

    logger.info("scrna_seq.run_tsne", perplexity=perplexity, n_iter=n_iter)

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/run_tsne", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("scrna_seq.run_tsne.done", uri=result.get("coordinates_uri"))
    return result


# ---------------------------------------------------------------------------
# Clustering
# ---------------------------------------------------------------------------


async def run_clustering(
    uri: str,
    *,
    method: str = "leiden",
    resolution: float = 1.0,
    n_clusters: int | None = None,
) -> dict[str, Any]:
    """Run graph-based clustering.

    Args:
        uri: Dataset URI (post-neighbor-graph).
        method: Clustering algorithm -- leiden or louvain.
        resolution: Resolution parameter controlling cluster granularity.
        n_clusters: Target number of clusters (optional; overrides resolution
            by binary search if provided).

    Returns:
        Dict with ``method``, ``resolution``, ``n_clusters``,
        ``cluster_sizes`` (dict mapping cluster ID to cell count),
        ``silhouette_score``, and ``modularity``.
    """
    arguments: dict[str, Any] = {
        "uri": uri,
        "method": method,
        "resolution": resolution,
    }
    if n_clusters is not None:
        arguments["n_clusters"] = n_clusters

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-clustering",
        "params": {
            "name": "run_clustering",
            "arguments": arguments,
        },
    }

    logger.info(
        "scrna_seq.run_clustering",
        method=method,
        resolution=resolution,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/run_clustering", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.run_clustering.done",
        n_clusters=result.get("n_clusters"),
        modularity=result.get("modularity"),
    )
    return result


# ---------------------------------------------------------------------------
# Cell-type annotation
# ---------------------------------------------------------------------------


async def annotate_cell_types(
    uri: str,
    species: str,
    *,
    marker_database: str = "celltypist",
    clustering_key: str = "leiden",
) -> dict[str, Any]:
    """Annotate clusters with cell-type labels using marker gene databases.

    Args:
        uri: Dataset URI (post-clustering).
        species: Species of origin for marker gene lookup.
        marker_database: Reference database -- celltypist, panglaodb,
            or custom.
        clustering_key: Obs column name containing cluster assignments.

    Returns:
        Dict with ``method``, ``annotations`` (dict mapping cluster ID to
        cell-type label), ``confidence_scores`` (dict mapping cluster ID
        to float), and ``marker_genes_used`` (dict mapping cluster ID to
        list of marker genes).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "annotate-cell-types",
        "params": {
            "name": "annotate_cell_types",
            "arguments": {
                "uri": uri,
                "species": species,
                "marker_database": marker_database,
                "clustering_key": clustering_key,
            },
        },
    }

    logger.info(
        "scrna_seq.annotate_cell_types",
        species=species,
        marker_database=marker_database,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/annotate_cell_types", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.annotate_cell_types.done",
        n_types=len(result.get("annotations", {})),
    )
    return result


# ---------------------------------------------------------------------------
# Differential expression
# ---------------------------------------------------------------------------


async def run_differential_expression(
    uri: str,
    *,
    groupby: str = "leiden",
    method: str = "wilcoxon",
    groups: list[str] | None = None,
    reference: str = "rest",
) -> dict[str, Any]:
    """Run differential gene expression analysis between groups.

    Args:
        uri: Dataset URI (post-clustering).
        groupby: Obs column to group cells by (cluster ID or condition).
        method: Statistical test -- wilcoxon, t-test, or deseq2.
        groups: Specific groups to test (default: all clusters).
        reference: Reference group for comparison -- "rest" (one-vs-rest)
            or a specific group name.

    Returns:
        Dict with ``comparisons`` (list of dicts per group with
        ``group``, ``reference``, ``n_genes``, ``top_genes``), and
        ``top_genes_per_cluster`` (dict mapping cluster ID to top DE genes).
    """
    arguments: dict[str, Any] = {
        "uri": uri,
        "groupby": groupby,
        "method": method,
        "reference": reference,
    }
    if groups is not None:
        arguments["groups"] = groups

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-de",
        "params": {
            "name": "run_differential_expression",
            "arguments": arguments,
        },
    }

    logger.info(
        "scrna_seq.run_differential_expression",
        groupby=groupby,
        method=method,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/run_differential_expression", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.run_differential_expression.done",
        n_comparisons=len(result.get("comparisons", [])),
    )
    return result


# ---------------------------------------------------------------------------
# Trajectory analysis
# ---------------------------------------------------------------------------


async def run_trajectory_analysis(
    uri: str,
    *,
    method: str = "dpt",
    root_cell_type: str | None = None,
    n_branchings: int = 0,
) -> dict[str, Any]:
    """Run pseudotime trajectory inference.

    Args:
        uri: Dataset URI (post-clustering).
        method: Trajectory method -- dpt (diffusion pseudotime),
            paga (partition-based graph abstraction), or monocle.
        root_cell_type: Cell type to use as the root of the trajectory.
            If None, the method selects automatically.
        n_branchings: Number of expected branchings for DPT.

    Returns:
        Dict with ``method``, ``pseudotime`` (dict mapping cell barcode
        to pseudotime value), ``branch_points`` (list of branch point
        coordinates), and ``lineage_tree`` (dict describing the tree
        topology).
    """
    arguments: dict[str, Any] = {
        "uri": uri,
        "method": method,
        "n_branchings": n_branchings,
    }
    if root_cell_type is not None:
        arguments["root_cell_type"] = root_cell_type

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-trajectory",
        "params": {
            "name": "run_trajectory_analysis",
            "arguments": arguments,
        },
    }

    logger.info(
        "scrna_seq.run_trajectory_analysis",
        method=method,
        root_cell_type=root_cell_type,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/run_trajectory_analysis", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.run_trajectory_analysis.done",
        n_branch_points=len(result.get("branch_points", [])),
    )
    return result


# ---------------------------------------------------------------------------
# Gene regulatory network
# ---------------------------------------------------------------------------


async def run_gene_regulatory_network(
    uri: str,
    *,
    method: str = "scenic",
    tf_database: str = "dorothea",
) -> dict[str, Any]:
    """Run gene regulatory network inference (SCENIC-like).

    Args:
        uri: Dataset URI (post-clustering).
        method: GRN method -- scenic or grnboost2.
        tf_database: Transcription factor database -- dorothea, jaspar,
            or encode.

    Returns:
        Dict with ``regulons`` (list of regulon dicts with ``tf``,
        ``n_targets``, ``score``), ``target_genes`` (dict mapping TF to
        target gene list), and ``tf_activity_scores`` (dict mapping TF
        to per-cluster activity scores).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "run-grn",
        "params": {
            "name": "run_gene_regulatory_network",
            "arguments": {
                "uri": uri,
                "method": method,
                "tf_database": tf_database,
            },
        },
    }

    logger.info(
        "scrna_seq.run_gene_regulatory_network",
        method=method,
        tf_database=tf_database,
    )

    async with httpx.AsyncClient(
        base_url=MCP_SCRNA_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/run_gene_regulatory_network", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "scrna_seq.run_gene_regulatory_network.done",
        n_regulons=len(result.get("regulons", [])),
    )
    return result


# ---------------------------------------------------------------------------
# Checkpoint / resume helpers
# ---------------------------------------------------------------------------


async def _get_redis() -> aioredis.Redis:
    """Return an async Redis client connected to the configured URL."""
    return aioredis.from_url(
        REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
    )


async def checkpoint_long_job(state: dict[str, Any]) -> str:
    """Persist the current job state to Redis for later resumption.

    Args:
        state: The current ``ScRNASeqState`` dict to persist.

    Returns:
        The checkpoint ID (a UUID string) that can be used to resume.
    """
    checkpoint_id = state.get("checkpoint_id") or str(uuid.uuid4())

    snapshot: dict[str, Any] = {}
    for key, value in state.items():
        try:
            json.dumps(value, default=str)
            snapshot[key] = value
        except (TypeError, ValueError):
            snapshot[key] = str(value)

    snapshot["checkpoint_id"] = checkpoint_id
    snapshot["checkpointed_at"] = datetime.now(timezone.utc).isoformat()

    redis_key = f"{_CHECKPOINT_PREFIX}{checkpoint_id}"

    logger.info(
        "scrna_seq.checkpoint_long_job",
        checkpoint_id=checkpoint_id,
        redis_key=redis_key,
    )

    client = await _get_redis()
    try:
        await client.set(
            redis_key,
            json.dumps(snapshot, default=str),
            ex=_CHECKPOINT_TTL_SECONDS,
        )
    finally:
        await client.aclose()

    return checkpoint_id


async def resume_from_checkpoint(checkpoint_id: str) -> dict[str, Any] | None:
    """Load a previously checkpointed job state from Redis.

    Args:
        checkpoint_id: The UUID string returned by ``checkpoint_long_job``.

    Returns:
        The restored state dict, or ``None`` if the checkpoint has expired
        or does not exist.
    """
    redis_key = f"{_CHECKPOINT_PREFIX}{checkpoint_id}"

    logger.info(
        "scrna_seq.resume_from_checkpoint",
        checkpoint_id=checkpoint_id,
    )

    client = await _get_redis()
    try:
        raw = await client.get(redis_key)
    finally:
        await client.aclose()

    if raw is None:
        logger.warning(
            "scrna_seq.resume_from_checkpoint.not_found",
            checkpoint_id=checkpoint_id,
        )
        return None

    try:
        state = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error(
            "scrna_seq.resume_from_checkpoint.decode_error",
            checkpoint_id=checkpoint_id,
            error=str(exc),
        )
        return None

    state["is_resuming"] = True
    logger.info(
        "scrna_seq.resume_from_checkpoint.restored",
        checkpoint_id=checkpoint_id,
        status=state.get("status"),
    )
    return state
