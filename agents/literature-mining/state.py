"""State definition for the Literature Mining Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class LiteratureMiningState(TypedDict):
    """Typed state container for the literature mining graph.

    Attributes:
        query: The user's original research query or topic.
        databases: List of databases to search (pubmed, biorxiv, proprietary).
        papers: Retrieved papers with title, authors, abstract, DOI, date.
        proprietary_results: Documents retrieved from the tenant's uploaded
            datasets via the data-vault MCP server.
        query_variations: Multiple reformulations of the original query used
            by the Queryome hybrid retrieval pattern for broader recall.
        retrieval_scores: Per-document retrieval scores from each source and
            query variation, used for RRF fusion ranking.
        gene_associations: Extracted gene-disease or gene-phenotype
            associations from paper texts.
        evidence_summary: LLM-generated synthesis of the literature evidence.
        citations: Formatted citation list for references section.
        status: Current workflow status — one of formulating, searching,
                ranking, extracting, synthesizing, complete, error.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
    """

    query: str
    databases: list[str]
    papers: list[dict[str, Any]]
    proprietary_results: list[dict[str, Any]]
    query_variations: list[str]
    retrieval_scores: dict[str, Any]
    gene_associations: list[dict[str, Any]]
    evidence_summary: str
    citations: list[dict[str, Any]]
    status: str
    error: str | None
    messages: list[dict]
