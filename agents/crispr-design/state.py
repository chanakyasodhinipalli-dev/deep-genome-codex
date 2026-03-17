"""State definition for the CRISPR Design Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class CRISPRDesignState(TypedDict):
    """Typed state container for the CRISPR design graph.

    Attributes:
        target_gene: Gene symbol or identifier to target (e.g., BRCA1, TP53).
        target_region: Specific region to target -- exon number, genomic
            coordinates, or "knockout" for whole-gene disruption.
        species: Species for genome reference (e.g., human, mouse).
        crispr_system: CRISPR nuclease system -- SpCas9, SaCas9, Cas12a/Cpf1,
            Cas13, base_editor, or prime_editor.
        application: Intended application -- knockout, knockin, activation,
            repression, base_editing, prime_editing, or screening.
        parameters: User-supplied or agent-determined design parameters such
            as max_mismatches, homology_arm_length, or guides_per_gene.
        messages: Conversation-style message log for debugging and tracing.
        status: Current workflow status -- one of validating, designing,
            summarizing, complete, error, checkpointed.
        error: Human-readable error message when status is "error".
        job_start_time: ISO-8601 timestamp when the design job began.
        checkpoint_id: Unique identifier for a checkpointed job.
        is_resuming: Whether this invocation is resuming from a checkpoint.
        gene_info: Gene metadata from Ensembl/NCBI including gene ID,
            chromosome, coordinates, strand, transcripts, and exons.
        target_sequences: Extracted genomic and exon sequences with
            identified PAM sites for the selected CRISPR system.
        guide_candidates: Candidate guide RNAs with sequence, PAM,
            position, strand, GC content, and preliminary scores.
        off_target_analysis: Per-guide off-target site predictions with
            mismatch counts, genomic locations, and gene context.
        efficiency_predictions: Per-guide predicted on-target cutting
            efficiency from scoring models.
        selected_guides: Top-ranked guides with all scores aggregated,
            along with primer and oligo sequences for ordering.
        repair_templates: HDR templates, ssODN designs, and homology
            arm sequences for knockin applications.
        screening_library: Library design for CRISPR screening including
            coverage statistics and guide distribution.
        validation_primers: Genotyping, sequencing, and qPCR primers
            for validating edits.
        summary: LLM-generated natural-language summary of the design.
        annotations: Structured annotations derived from design results.
    """

    target_gene: str
    target_region: str
    species: str
    crispr_system: str
    application: str
    parameters: dict[str, Any]
    messages: list[dict]
    status: str
    error: str | None
    job_start_time: str | None
    checkpoint_id: str | None
    is_resuming: bool
    gene_info: dict | None
    target_sequences: dict | None
    guide_candidates: dict | None
    off_target_analysis: dict | None
    efficiency_predictions: dict | None
    selected_guides: dict | None
    repair_templates: dict | None
    screening_library: dict | None
    validation_primers: dict | None
    summary: str
    annotations: dict | None
