"""State definition for the Variant Effect Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class VariantEffectState(TypedDict):
    """Typed state container for the variant effect graph.

    Attributes:
        variants: List of variant dicts, each with keys chrom, pos, ref, alt
            and optionally gene, hgvs, rsid.
        genome: Reference genome assembly — GRCh37 or GRCh38.
        clinvar_annotations: ClinVar clinical significance annotations.
        pathogenicity_scores: Computational pathogenicity predictions from
            AlphaMissense, EVE, CADD, REVEL, etc.
        esm1v_scores: ESM-1v zero-shot variant effect predictions.
        population_data: Population allele frequencies from gnomAD.
        functional_impact: Combined functional impact assessment integrating
            all prediction sources.
        summary: LLM-generated natural-language summary of variant effects.
        status: Current workflow status — one of validating, annotating,
                predicting, querying, prioritizing, summarizing, complete,
                error.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
    """

    variants: list[dict[str, Any]]
    genome: str
    clinvar_annotations: dict[str, Any] | None
    pathogenicity_scores: dict[str, Any] | None
    esm1v_scores: dict[str, Any] | None
    population_data: dict[str, Any] | None
    functional_impact: dict[str, Any] | None
    summary: str
    status: str
    error: str | None
    messages: list[dict]
