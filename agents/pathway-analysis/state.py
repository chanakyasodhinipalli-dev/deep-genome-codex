"""State definition for the Pathway Analysis Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class PathwayAnalysisState(TypedDict):
    """Typed state container for the pathway analysis graph.

    Attributes:
        gene_list: List of gene symbols or identifiers to analyze.
        organism: NCBI taxonomy name or ID (e.g., "Homo sapiens", "9606").
        expression_data: Optional expression values per gene for network coloring.
        enrichment_results: Pathway enrichment results from KEGG/Reactome/WikiPathways.
        interaction_network: Protein-protein interaction data from STRING.
        network_modules: Community/module detection results from the PPI network.
        drug_targets: Drug-target associations from DrugBank/ChEMBL/Open Targets.
        hub_genes: Identified hub genes with centrality metrics.
        summary: LLM-generated natural-language summary of pathway findings.
        status: Current workflow status — one of validating, enriching,
                networking, module_detection, targeting, synthesizing,
                complete, error.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
    """

    gene_list: list[str]
    organism: str
    expression_data: dict[str, float] | None
    enrichment_results: dict[str, Any] | None
    interaction_network: dict[str, Any] | None
    network_modules: dict[str, Any] | None
    drug_targets: dict[str, Any] | None
    hub_genes: list[dict[str, Any]] | None
    summary: str
    status: str
    error: str | None
    messages: list[dict]
