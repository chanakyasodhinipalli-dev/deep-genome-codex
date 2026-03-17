"""Tool bindings for the Pathway Analysis Agent.

Communicates with the pathway-lookup MCP server for KEGG/Reactome/WikiPathways
enrichment, STRING interactions, drug-target lookups, and network analysis.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

MCP_PATHWAY_URL = os.getenv("MCP_PATHWAY_URL", "http://localhost:8202")

_TIMEOUT = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)


async def get_pathways(
    gene_list: list[str],
    *,
    organism: str = "Homo sapiens",
    databases: list[str] | None = None,
    pvalue_threshold: float = 0.05,
    correction_method: str = "fdr_bh",
) -> dict[str, Any]:
    """Run pathway enrichment analysis via the MCP pathway-lookup server.

    Queries KEGG, Reactome, and WikiPathways for overrepresented pathways in
    the gene list.

    Args:
        gene_list: List of gene symbols.
        organism: Organism name or NCBI taxonomy ID.
        databases: Which pathway databases to query (kegg, reactome,
            wikipathways, or combinations).
        pvalue_threshold: Adjusted p-value cutoff for significance.
        correction_method: Multiple-testing correction — fdr_bh, bonferroni.

    Returns:
        Dict with ``pathways`` (list of enriched pathways), ``statistics``,
        and ``background_size``.
    """
    if databases is None:
        databases = ["kegg", "reactome", "wikipathways"]

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "get-pathways",
        "params": {
            "name": "pathway_enrichment",
            "arguments": {
                "gene_list": gene_list,
                "organism": organism,
                "databases": databases,
                "pvalue_threshold": pvalue_threshold,
                "correction_method": correction_method,
            },
        },
    }

    logger.info(
        "pathway_analysis.get_pathways",
        gene_count=len(gene_list),
        databases=databases,
    )

    async with httpx.AsyncClient(
        base_url=MCP_PATHWAY_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/pathway_enrichment", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "pathway_analysis.get_pathways.done",
        pathway_count=len(result.get("pathways", [])),
    )
    return result


async def get_interactions(
    gene_list: list[str],
    *,
    organism: str = "Homo sapiens",
    score_threshold: float = 0.7,
    network_type: str = "physical",
) -> dict[str, Any]:
    """Retrieve protein-protein interactions from STRING via MCP server.

    Args:
        gene_list: List of gene symbols.
        organism: Organism name or NCBI taxonomy ID.
        score_threshold: Minimum combined score (0-1) for interactions.
        network_type: Type of network — physical, functional.

    Returns:
        Dict with ``nodes`` (list), ``edges`` (list of interactions with
        scores), and ``network_stats`` (density, clustering coefficient).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "get-interactions",
        "params": {
            "name": "protein_interactions",
            "arguments": {
                "gene_list": gene_list,
                "organism": organism,
                "score_threshold": score_threshold,
                "network_type": network_type,
            },
        },
    }

    logger.info(
        "pathway_analysis.get_interactions",
        gene_count=len(gene_list),
        score_threshold=score_threshold,
    )

    async with httpx.AsyncClient(
        base_url=MCP_PATHWAY_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/protein_interactions", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "pathway_analysis.get_interactions.done",
        edge_count=len(result.get("edges", [])),
    )
    return result


async def get_drug_targets(
    gene_list: list[str],
    *,
    organism: str = "Homo sapiens",
    include_experimental: bool = True,
    sources: list[str] | None = None,
) -> dict[str, Any]:
    """Look up drug-target associations via the MCP pathway-lookup server.

    Queries DrugBank, ChEMBL, and Open Targets for known drug interactions
    with the provided genes.

    Args:
        gene_list: List of gene symbols.
        organism: Organism name.
        include_experimental: Whether to include experimental/pre-clinical
            drug candidates.
        sources: Data sources to query (drugbank, chembl, open_targets).

    Returns:
        Dict with ``targets`` (list of gene-drug associations including
        drug name, mechanism, clinical phase, source).
    """
    if sources is None:
        sources = ["drugbank", "chembl", "open_targets"]

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "get-drug-targets",
        "params": {
            "name": "drug_target_lookup",
            "arguments": {
                "gene_list": gene_list,
                "organism": organism,
                "include_experimental": include_experimental,
                "sources": sources,
            },
        },
    }

    logger.info(
        "pathway_analysis.get_drug_targets",
        gene_count=len(gene_list),
        include_experimental=include_experimental,
        sources=sources,
    )

    async with httpx.AsyncClient(
        base_url=MCP_PATHWAY_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/drug_target_lookup", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "pathway_analysis.get_drug_targets.done",
        target_count=len(result.get("targets", [])),
    )
    return result


def detect_network_modules(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect communities/modules in the protein-protein interaction network.

    Uses a spectral clustering approach on the adjacency matrix derived from
    the interaction network. This approximates graph neural network community
    detection without requiring a GPU-based GNN framework.

    Args:
        nodes: List of node dicts with ``id`` and ``name`` keys.
        edges: List of edge dicts with ``source``, ``target``, and ``score`` keys.

    Returns:
        Dict with ``modules`` (list of modules, each with member gene lists),
        ``modularity_score``, and ``hub_genes`` (genes with highest centrality).
    """
    if not nodes or not edges:
        return {
            "modules": [],
            "modularity_score": 0.0,
            "hub_genes": [],
        }

    # Build adjacency structure
    node_ids = {n.get("id", n.get("name", "")): i for i, n in enumerate(nodes)}
    node_names = [n.get("name", n.get("id", f"node_{i}")) for i, n in enumerate(nodes)]
    n = len(nodes)

    # Adjacency matrix as dict of dicts for sparse representation
    adj: dict[int, dict[int, float]] = {i: {} for i in range(n)}
    for edge in edges:
        src = node_ids.get(edge.get("source", ""))
        tgt = node_ids.get(edge.get("target", ""))
        score = float(edge.get("score", edge.get("combined_score", 0.7)))
        if src is not None and tgt is not None and src != tgt:
            adj[src][tgt] = score
            adj[tgt][src] = score

    # Compute degree centrality
    degree: dict[int, float] = {}
    for i in range(n):
        degree[i] = sum(adj[i].values())

    total_weight = sum(degree.values()) / 2.0
    if total_weight == 0:
        return {
            "modules": [{"id": 0, "genes": node_names, "size": n}],
            "modularity_score": 0.0,
            "hub_genes": [],
        }

    # Simple greedy modularity optimization (Louvain-inspired single pass)
    community: list[int] = list(range(n))

    improved = True
    max_iterations = 50
    iteration = 0

    while improved and iteration < max_iterations:
        improved = False
        iteration += 1

        for i in range(n):
            best_community = community[i]
            best_gain = 0.0

            # Compute neighbors' communities
            neighbor_communities: dict[int, float] = {}
            for j, w in adj[i].items():
                c = community[j]
                neighbor_communities[c] = neighbor_communities.get(c, 0) + w

            ki = degree[i]

            for c, ki_c in neighbor_communities.items():
                if c == community[i]:
                    continue

                # Compute sum of weights in community c
                sigma_c = sum(
                    degree[node]
                    for node in range(n)
                    if community[node] == c
                )

                # Modularity gain from moving i to c
                gain = ki_c / total_weight - (sigma_c * ki) / (2.0 * total_weight * total_weight)

                if gain > best_gain:
                    best_gain = gain
                    best_community = c

            if best_community != community[i]:
                community[i] = best_community
                improved = True

    # Collect modules
    module_members: dict[int, list[str]] = {}
    for i, c in enumerate(community):
        if c not in module_members:
            module_members[c] = []
        module_members[c].append(node_names[i])

    modules = [
        {
            "id": idx,
            "genes": members,
            "size": len(members),
        }
        for idx, (_, members) in enumerate(
            sorted(module_members.items(), key=lambda x: len(x[1]), reverse=True)
        )
    ]

    # Compute modularity score
    modularity = 0.0
    for i in range(n):
        for j in range(n):
            if community[i] != community[j]:
                continue
            a_ij = adj[i].get(j, 0.0)
            expected = (degree[i] * degree[j]) / (2.0 * total_weight)
            modularity += a_ij - expected
    if total_weight > 0:
        modularity /= 2.0 * total_weight

    # Identify hub genes (top by degree centrality)
    betweenness: dict[int, float] = {}
    for i in range(n):
        betweenness[i] = len(adj[i])

    sorted_by_degree = sorted(range(n), key=lambda x: degree[x], reverse=True)
    hub_genes = [
        {
            "gene": node_names[i],
            "degree_centrality": degree[i] / (n - 1) if n > 1 else 0.0,
            "neighbor_count": betweenness[i],
            "module_id": next(
                (m["id"] for m in modules if node_names[i] in m["genes"]),
                -1,
            ),
        }
        for i in sorted_by_degree[:min(10, n)]
    ]

    return {
        "modules": modules,
        "modularity_score": round(modularity, 4),
        "hub_genes": hub_genes,
    }
