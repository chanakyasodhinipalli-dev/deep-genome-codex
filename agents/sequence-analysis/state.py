"""State definition for the Sequence Analysis Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class SequenceAnalysisState(TypedDict):
    """Typed state container for the sequence analysis graph.

    Attributes:
        sequence: Raw input sequence (protein, DNA, or RNA).
        sequence_type: Detected or user-specified type — protein, dna, or rna.
        analysis_type: Requested analysis scope — blast, hmmer, similarity,
            foldseek, interpro, or full (run all applicable analyses).
        parameters: User-supplied or agent-determined parameters (e.g.,
            evalue threshold, database name, matrix).
        blast_results: BLAST search results (hits, alignments, statistics).
        hmmer_results: HMMER domain search results (domains, scores).
        similarity_results: Pairwise or multiple-sequence similarity results.
        foldseek_results: Foldseek 3D structure-based homology search results.
        interpro_results: InterPro domain annotation results.
        annotations: Functional annotations derived from search results.
        summary: LLM-generated natural-language summary of findings.
        status: Current workflow status — one of validating, analyzing,
            summarizing, complete, error, checkpointed.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
        checkpoint_id: Unique identifier for a checkpointed job, used to
            resume long-running analyses after restart.
        job_start_time: ISO-8601 timestamp when the analysis job began,
            used to determine whether checkpointing is needed.
        is_resuming: Whether this invocation is resuming from a checkpoint.
    """

    sequence: str
    sequence_type: str
    analysis_type: str
    parameters: dict[str, Any]
    blast_results: dict | None
    hmmer_results: dict | None
    similarity_results: dict | None
    foldseek_results: dict | None
    interpro_results: dict | None
    annotations: dict | None
    summary: str
    status: str
    error: str | None
    messages: list[dict]
    checkpoint_id: str | None
    job_start_time: str | None
    is_resuming: bool
