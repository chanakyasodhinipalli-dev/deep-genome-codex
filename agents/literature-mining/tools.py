"""Tool bindings for the Literature Mining Agent.

Communicates with the literature-mining MCP server for PubMed/bioRxiv search,
paper retrieval, and gene-association extraction, and with the data-vault MCP
server for tenant-uploaded proprietary document search.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

MCP_LITERATURE_URL = os.getenv("MCP_LITERATURE_URL", "http://localhost:8203")
MCP_DATA_VAULT_URL = os.getenv("MCP_DATA_VAULT_URL", "http://localhost:8205")

_TIMEOUT = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)


async def search_pubmed(
    query: str,
    *,
    max_results: int = 50,
    sort_by: str = "relevance",
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Search PubMed via the MCP literature-mining server.

    Args:
        query: PubMed search query (supports MeSH terms and Boolean operators).
        max_results: Maximum number of results to retrieve.
        sort_by: Sort order — relevance or date.
        date_from: Start date filter (YYYY-MM-DD).
        date_to: End date filter (YYYY-MM-DD).

    Returns:
        Dict with ``papers`` (list of paper dicts with pmid, title, authors,
        abstract, journal, date, doi, mesh_terms), ``total_count``, and
        ``query_translation`` (PubMed's interpreted query).
    """
    arguments: dict[str, Any] = {
        "query": query,
        "max_results": max_results,
        "sort_by": sort_by,
    }
    if date_from:
        arguments["date_from"] = date_from
    if date_to:
        arguments["date_to"] = date_to

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "search-pubmed",
        "params": {"name": "search_pubmed", "arguments": arguments},
    }

    logger.info("literature_mining.search_pubmed", query=query[:100])

    async with httpx.AsyncClient(
        base_url=MCP_LITERATURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/search_pubmed", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "literature_mining.search_pubmed.done",
        paper_count=len(result.get("papers", [])),
    )
    return result


async def search_biorxiv(
    query: str,
    *,
    max_results: int = 25,
    server: str = "biorxiv",
) -> dict[str, Any]:
    """Search bioRxiv/medRxiv via the MCP literature-mining server.

    Args:
        query: Free-text search query.
        max_results: Maximum number of results.
        server: Preprint server — biorxiv or medrxiv.

    Returns:
        Dict with ``papers`` (list of paper dicts with doi, title, authors,
        abstract, date, category), ``total_count``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "search-biorxiv",
        "params": {
            "name": "search_biorxiv",
            "arguments": {
                "query": query,
                "max_results": max_results,
                "server": server,
            },
        },
    }

    logger.info("literature_mining.search_biorxiv", query=query[:100])

    async with httpx.AsyncClient(
        base_url=MCP_LITERATURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/search_biorxiv", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "literature_mining.search_biorxiv.done",
        paper_count=len(result.get("papers", [])),
    )
    return result


async def get_paper_details(
    paper_id: str,
    *,
    id_type: str = "pmid",
) -> dict[str, Any]:
    """Retrieve detailed metadata for a single paper.

    Args:
        paper_id: Paper identifier (PMID, DOI, or preprint ID).
        id_type: Type of identifier — pmid, doi.

    Returns:
        Dict with full paper metadata including full_text_available,
        references, cited_by_count, and keywords.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "get-paper-details",
        "params": {
            "name": "get_paper_details",
            "arguments": {"paper_id": paper_id, "id_type": id_type},
        },
    }

    logger.info(
        "literature_mining.get_paper_details",
        paper_id=paper_id,
        id_type=id_type,
    )

    async with httpx.AsyncClient(
        base_url=MCP_LITERATURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/get_paper_details", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("literature_mining.get_paper_details.done", paper_id=paper_id)
    return result


async def extract_gene_associations(
    abstracts: list[dict[str, str]],
) -> dict[str, Any]:
    """Extract gene-disease associations from paper abstracts via MCP server.

    Uses NLP and named-entity recognition on the server side to identify
    gene mentions and their associations with diseases, phenotypes, and
    pathways.

    Args:
        abstracts: List of dicts with ``paper_id`` and ``text`` keys.

    Returns:
        Dict with ``associations`` (list of extracted gene-entity relations)
        and ``entity_counts``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "extract-associations",
        "params": {
            "name": "extract_gene_associations",
            "arguments": {"abstracts": abstracts},
        },
    }

    logger.info(
        "literature_mining.extract_gene_associations",
        abstract_count=len(abstracts),
    )

    async with httpx.AsyncClient(
        base_url=MCP_LITERATURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/extract_gene_associations", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "literature_mining.extract_gene_associations.done",
        association_count=len(result.get("associations", [])),
    )
    return result


async def search_proprietary_uploads(
    query: str,
    *,
    tenant_id: str,
    max_results: int = 25,
    file_types: list[str] | None = None,
    collection_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Search a tenant's uploaded documents via the data-vault MCP server.

    The data-vault MCP server enforces row-level security (RLS) so that
    only documents belonging to the requesting tenant are accessible.
    Documents are indexed with both dense (vector) and sparse (BM25)
    embeddings for hybrid retrieval.

    Args:
        query: Natural-language search query.
        tenant_id: Tenant identifier for RLS enforcement.
        max_results: Maximum number of document chunks to return.
        file_types: Optional filter for document types (e.g.,
            ``["pdf", "csv", "fasta", "vcf"]``).  Defaults to all types.
        collection_ids: Optional filter to restrict search to specific
            dataset collections within the tenant's data vault.

    Returns:
        Dict with ``documents`` (list of document chunk dicts, each
        containing ``chunk_id``, ``document_id``, ``document_name``,
        ``content``, ``score``, ``metadata``, ``page_number``,
        ``upload_date``), ``total_count``, and ``query_embedding_model``.
    """
    arguments: dict[str, Any] = {
        "query": query,
        "tenant_id": tenant_id,
        "max_results": max_results,
    }
    if file_types:
        arguments["file_types"] = file_types
    if collection_ids:
        arguments["collection_ids"] = collection_ids

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "search-proprietary",
        "params": {
            "name": "search_proprietary_uploads",
            "arguments": arguments,
        },
    }

    logger.info(
        "literature_mining.search_proprietary_uploads",
        query=query[:100],
        tenant_id=tenant_id,
        max_results=max_results,
    )

    async with httpx.AsyncClient(
        base_url=MCP_DATA_VAULT_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/search_proprietary_uploads", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "literature_mining.search_proprietary_uploads.done",
        document_count=len(result.get("documents", [])),
    )
    return result


async def hybrid_retrieval(
    query_variations: list[str],
    *,
    tenant_id: str,
    max_results_per_query: int = 20,
    final_top_k: int = 50,
    rrf_k: int = 60,
) -> dict[str, Any]:
    """Execute the Queryome hybrid retrieval pattern.

    Formulates multiple query variations (provided by the caller), searches
    each against PubMed, bioRxiv, and the tenant's proprietary data vault,
    then merges all results using Reciprocal Rank Fusion (RRF).

    The RRF formula for each document is:
        score = sum(1 / (k + rank_i)) for each query/source where it appears

    Args:
        query_variations: List of reformulated queries (typically 3-5
            variations of the original query targeting different aspects).
        tenant_id: Tenant identifier for proprietary data access.
        max_results_per_query: Maximum results from each source per query
            variation.
        final_top_k: Number of top-ranked results to return after fusion.
        rrf_k: RRF constant (default 60, per the original RRF paper).

    Returns:
        Dict with ``merged_results`` (list of result dicts, each with
        ``id``, ``title``, ``source``, ``rrf_score``, ``rank``,
        ``content_snippet``, and original metadata), ``total_before_fusion``,
        ``query_variation_count``, and ``sources_searched``.
    """
    logger.info(
        "literature_mining.hybrid_retrieval",
        variation_count=len(query_variations),
        tenant_id=tenant_id,
    )

    # Collect results from all sources and all query variations
    all_results: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}

    for variation_idx, query in enumerate(query_variations):
        # Search PubMed
        try:
            pubmed_result = await search_pubmed(
                query=query, max_results=max_results_per_query
            )
            papers = pubmed_result.get("papers", [])
            for rank, paper in enumerate(papers):
                all_results.append({
                    "id": paper.get("pmid", paper.get("doi", "")),
                    "title": paper.get("title", ""),
                    "source": "pubmed",
                    "rank": rank,
                    "variation_idx": variation_idx,
                    "content_snippet": (paper.get("abstract", "") or "")[:300],
                    "metadata": paper,
                })
            source_counts["pubmed"] = source_counts.get("pubmed", 0) + len(papers)
        except Exception as exc:
            logger.warning(
                "literature_mining.hybrid_retrieval.pubmed_error",
                variation_idx=variation_idx,
                error=str(exc),
            )

        # Search bioRxiv
        try:
            biorxiv_result = await search_biorxiv(
                query=query,
                max_results=min(max_results_per_query, 25),
            )
            papers = biorxiv_result.get("papers", [])
            for rank, paper in enumerate(papers):
                all_results.append({
                    "id": paper.get("doi", ""),
                    "title": paper.get("title", ""),
                    "source": "biorxiv",
                    "rank": rank,
                    "variation_idx": variation_idx,
                    "content_snippet": (paper.get("abstract", "") or "")[:300],
                    "metadata": paper,
                })
            source_counts["biorxiv"] = source_counts.get("biorxiv", 0) + len(papers)
        except Exception as exc:
            logger.warning(
                "literature_mining.hybrid_retrieval.biorxiv_error",
                variation_idx=variation_idx,
                error=str(exc),
            )

        # Search proprietary uploads
        try:
            prop_result = await search_proprietary_uploads(
                query=query,
                tenant_id=tenant_id,
                max_results=max_results_per_query,
            )
            documents = prop_result.get("documents", [])
            for rank, doc in enumerate(documents):
                all_results.append({
                    "id": doc.get("document_id", doc.get("chunk_id", "")),
                    "title": doc.get("document_name", ""),
                    "source": "proprietary",
                    "rank": rank,
                    "variation_idx": variation_idx,
                    "content_snippet": (doc.get("content", "") or "")[:300],
                    "metadata": doc,
                })
            source_counts["proprietary"] = source_counts.get("proprietary", 0) + len(documents)
        except Exception as exc:
            logger.warning(
                "literature_mining.hybrid_retrieval.proprietary_error",
                variation_idx=variation_idx,
                error=str(exc),
            )

    total_before_fusion = len(all_results)

    if not all_results:
        return {
            "merged_results": [],
            "total_before_fusion": 0,
            "query_variation_count": len(query_variations),
            "sources_searched": list(source_counts.keys()),
        }

    # --- Reciprocal Rank Fusion ---
    # Generate a stable deduplication key for each result
    rrf_scores: dict[str, float] = {}
    result_map: dict[str, dict[str, Any]] = {}

    for item in all_results:
        # Use a hash of (source, id) as the dedup key.  For papers, the
        # PMID or DOI is canonical; for proprietary docs, the document_id.
        raw_key = f"{item['source']}:{item['id']}"
        dedup_key = hashlib.sha256(raw_key.encode()).hexdigest()[:16]

        # Accumulate RRF score: 1 / (k + rank)
        rrf_scores[dedup_key] = rrf_scores.get(dedup_key, 0.0) + (
            1.0 / (rrf_k + item["rank"])
        )

        # Keep the first occurrence's metadata
        if dedup_key not in result_map:
            result_map[dedup_key] = {
                "id": item["id"],
                "title": item["title"],
                "source": item["source"],
                "content_snippet": item["content_snippet"],
                "metadata": item["metadata"],
                "seen_in_variations": [],
            }
        result_map[dedup_key]["seen_in_variations"].append(item["variation_idx"])

    # Sort by RRF score descending
    sorted_keys = sorted(rrf_scores, key=lambda k: rrf_scores[k], reverse=True)

    merged_results: list[dict[str, Any]] = []
    for rank, key in enumerate(sorted_keys[:final_top_k]):
        entry = result_map[key]
        entry["rrf_score"] = round(rrf_scores[key], 6)
        entry["rank"] = rank + 1
        entry["seen_in_variations"] = sorted(set(entry["seen_in_variations"]))
        merged_results.append(entry)

    logger.info(
        "literature_mining.hybrid_retrieval.done",
        total_before_fusion=total_before_fusion,
        merged_count=len(merged_results),
    )

    return {
        "merged_results": merged_results,
        "total_before_fusion": total_before_fusion,
        "query_variation_count": len(query_variations),
        "sources_searched": list(source_counts.keys()),
    }
