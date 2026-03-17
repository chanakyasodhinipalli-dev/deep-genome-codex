"""Tool bindings for the Comparative Genomics Agent.

Communicates with the genomics MCP server for genome alignment, phylogenetic
tree construction, synteny analysis, conservation scoring, and evolutionary
rate computation.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

MCP_GENOMICS_URL = os.getenv(
    "MCP_GENOMICS_URL", "http://localhost:8206"
)

_TIMEOUT = httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0)


async def align_genomes(
    reference: str,
    queries: list[str],
    *,
    method: str = "minimap2",
    min_identity: float = 0.7,
    min_block_size: int = 1000,
    e_value: float = 1e-10,
) -> dict[str, Any]:
    """Perform genome alignment between reference and query genomes.

    Calls the genomics MCP server to run whole-genome or pairwise alignment
    using the specified method.

    Args:
        reference: Reference genome identifier or accession.
        queries: List of query genome identifiers or accessions.
        method: Alignment method — minimap2, mummer, last, or
            progressive_cactus.
        min_identity: Minimum alignment identity threshold (0.0-1.0).
        min_block_size: Minimum aligned block size in base pairs.
        e_value: E-value threshold for homology filtering.

    Returns:
        Dict containing ``aligned_blocks`` (list of aligned segment dicts),
        ``statistics`` (coverage, identity, gaps), and ``method`` used.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "align-genomes",
        "params": {
            "name": "align_genomes",
            "arguments": {
                "reference": reference,
                "queries": queries,
                "method": method,
                "min_identity": min_identity,
                "min_block_size": min_block_size,
                "e_value": e_value,
            },
        },
    }

    logger.info(
        "comparative_genomics.align_genomes",
        reference=reference,
        query_count=len(queries),
        method=method,
    )

    async with httpx.AsyncClient(
        base_url=MCP_GENOMICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/align_genomes", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "comparative_genomics.align_genomes.done",
        block_count=len(result.get("aligned_blocks", [])),
    )
    return result


async def build_phylogenetic_tree(
    alignment_data: dict[str, Any],
    *,
    method: str = "iqtree",
    model: str = "GTR+G",
    bootstrap_replicates: int = 100,
    outgroup: str = "",
) -> dict[str, Any]:
    """Build a phylogenetic tree from alignment data.

    Calls the genomics MCP server to construct a maximum-likelihood or
    distance-based phylogenetic tree.

    Args:
        alignment_data: Alignment results from ``align_genomes``, containing
            aligned sequences or blocks.
        method: Tree construction method — iqtree, raxml, or fasttree.
        model: Substitution model (e.g., GTR+G for nucleotides, LG+G for
            proteins).
        bootstrap_replicates: Number of bootstrap replicates for support
            values.
        outgroup: Optional outgroup taxon for tree rooting.

    Returns:
        Dict containing ``newick`` (tree in Newick format),
        ``bootstrap_support`` (dict of node support values), ``model_used``,
        and ``log_likelihood``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "build-tree",
        "params": {
            "name": "build_phylogenetic_tree",
            "arguments": {
                "alignment_data": alignment_data,
                "method": method,
                "model": model,
                "bootstrap_replicates": bootstrap_replicates,
                "outgroup": outgroup,
            },
        },
    }

    logger.info(
        "comparative_genomics.build_tree",
        method=method,
        model=model,
        bootstrap=bootstrap_replicates,
    )

    async with httpx.AsyncClient(
        base_url=MCP_GENOMICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/build_phylogenetic_tree", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "comparative_genomics.build_tree.done",
        has_newick=bool(result.get("newick")),
    )
    return result


async def find_synteny_blocks(
    genome_a: str,
    genome_b: str,
    *,
    min_block_size: int = 5000,
    min_genes: int = 3,
    alignment_data: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Identify syntenic blocks between two genomes.

    Calls the genomics MCP server to detect conserved gene order (synteny)
    blocks, including micro- and macro-synteny.

    Args:
        genome_a: First genome identifier.
        genome_b: Second genome identifier.
        min_block_size: Minimum syntenic block size in base pairs.
        min_genes: Minimum number of collinear genes to define a block.
        alignment_data: Optional pre-computed alignment to accelerate
            synteny detection.

    Returns:
        List of syntenic block dicts, each containing ``genome_a_region``
        (chr, start, end), ``genome_b_region``, ``orientation`` (same/inverted),
        ``gene_count``, ``identity``, and ``conservation_score``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "find-synteny",
        "params": {
            "name": "find_synteny_blocks",
            "arguments": {
                "genome_a": genome_a,
                "genome_b": genome_b,
                "min_block_size": min_block_size,
                "min_genes": min_genes,
                "alignment_data": alignment_data or {},
            },
        },
    }

    logger.info(
        "comparative_genomics.find_synteny",
        genome_a=genome_a,
        genome_b=genome_b,
    )

    async with httpx.AsyncClient(
        base_url=MCP_GENOMICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/find_synteny_blocks", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    blocks = result if isinstance(result, list) else result.get("blocks", [])

    logger.info(
        "comparative_genomics.find_synteny.done",
        block_count=len(blocks),
    )
    return blocks


async def identify_conserved_regions(
    alignment: dict[str, Any],
    *,
    window_size: int = 500,
    conservation_threshold: float = 0.9,
) -> dict[str, Any]:
    """Identify conserved and divergent genomic regions from alignment data.

    Computes conservation scores in sliding windows across the alignment and
    classifies regions as highly conserved, moderately conserved, or divergent.

    Args:
        alignment: Alignment results from ``align_genomes``.
        window_size: Sliding window size in base pairs for conservation
            scoring.
        conservation_threshold: Identity threshold above which a window is
            classified as conserved (0.0-1.0).

    Returns:
        Dict containing ``conserved`` (list of conserved region dicts with
        coordinates, score, and annotation), ``divergent`` (list of divergent
        region dicts), and ``statistics`` (summary metrics).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "identify-conserved",
        "params": {
            "name": "identify_conserved_regions",
            "arguments": {
                "alignment": alignment,
                "window_size": window_size,
                "conservation_threshold": conservation_threshold,
            },
        },
    }

    logger.info(
        "comparative_genomics.identify_conserved",
        window_size=window_size,
        threshold=conservation_threshold,
    )

    async with httpx.AsyncClient(
        base_url=MCP_GENOMICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/identify_conserved_regions", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "comparative_genomics.identify_conserved.done",
        conserved_count=len(result.get("conserved", [])),
        divergent_count=len(result.get("divergent", [])),
    )
    return result


async def compute_evolutionary_rates(
    alignment: dict[str, Any],
    tree: dict[str, Any] | None = None,
    *,
    method: str = "codeml",
) -> dict[str, Any]:
    """Compute evolutionary rates from alignment and phylogenetic data.

    Estimates substitution rates, dN/dS ratios, and divergence times
    using the specified method.

    Args:
        alignment: Alignment results from ``align_genomes``.
        tree: Optional phylogenetic tree data from
            ``build_phylogenetic_tree``.
        method: Rate estimation method — codeml (PAML), hyphy, or
            simple (pairwise distance).

    Returns:
        Dict containing ``dn_ds`` (dN/dS ratios per gene/branch),
        ``substitution_rates`` (per-site rates), ``divergence_times``
        (estimated times if calibration available), ``genes_under_selection``
        (genes with dN/dS significantly different from 1), and
        ``branch_rates`` (per-branch rate estimates).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "compute-rates",
        "params": {
            "name": "compute_evolutionary_rates",
            "arguments": {
                "alignment": alignment,
                "tree": tree or {},
                "method": method,
            },
        },
    }

    logger.info(
        "comparative_genomics.compute_rates",
        method=method,
        has_tree=tree is not None,
    )

    async with httpx.AsyncClient(
        base_url=MCP_GENOMICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/compute_evolutionary_rates", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "comparative_genomics.compute_rates.done",
        has_dn_ds=bool(result.get("dn_ds")),
        genes_under_selection=len(result.get("genes_under_selection", [])),
    )
    return result
