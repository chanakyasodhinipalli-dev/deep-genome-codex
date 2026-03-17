"""State definition for the Comparative Genomics Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class ComparativeGenomicsState(TypedDict):
    """Typed state container for the comparative genomics graph.

    Attributes:
        reference_genome: Identifier or accession for the reference genome
            (e.g., ``GCF_000001405.40`` for human GRCh38).
        query_genomes: List of identifiers or accessions for genomes to
            compare against the reference.
        analysis_type: Type of comparative analysis — one of
            ``whole_genome``, ``gene_family``, ``synteny``, or
            ``phylogenetic``.
        parameters: Analysis-specific parameters such as alignment method,
            e-value threshold, bootstrap replicates, or gene family IDs.
        alignment_results: Genome alignment output including aligned blocks,
            identity statistics, and gap metrics.
        phylogenetic_tree: Reconstructed phylogenetic tree in Newick format.
        synteny_blocks: List of syntenic blocks with genomic coordinates,
            orientation, and conservation scores.
        conserved_regions: List of highly conserved genomic regions with
            coordinates, conservation scores, and annotations.
        divergent_regions: List of rapidly evolving or divergent regions
            with coordinates, divergence metrics, and annotations.
        gene_families: List of gene family clusters with member genes,
            copy numbers, and expansion/contraction events.
        evolutionary_rates: Dict of evolutionary rate estimates including
            dN/dS ratios, substitution rates, and divergence times.
        summary: LLM-generated natural-language summary of comparative
            analysis results with evolutionary interpretation.
        status: Current workflow status — one of planning, aligning,
            analyzing, interpreting, summarizing, complete, error.
        error: Human-readable error message when status is ``error``.
        messages: Conversation-style message log for debugging/tracing.
        project_id: Identifier for the project context.
        org_id: Identifier for the tenant/organization (data isolation).
    """

    reference_genome: str
    query_genomes: list[str]
    analysis_type: str
    parameters: dict[str, Any]
    alignment_results: dict[str, Any]
    phylogenetic_tree: str
    synteny_blocks: list[dict[str, Any]]
    conserved_regions: list[dict[str, Any]]
    divergent_regions: list[dict[str, Any]]
    gene_families: list[dict[str, Any]]
    evolutionary_rates: dict[str, Any]
    summary: str
    status: str
    error: str | None
    messages: list[dict]
    project_id: str
    org_id: str
