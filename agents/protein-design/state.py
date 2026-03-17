"""State definition for the Protein Design Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class ProteinDesignState(TypedDict):
    """Typed state container for the protein design graph.

    Attributes:
        template_sequence: Optional template protein sequence to design from.
            Empty string for de novo design.
        design_type: Design strategy — one of ``de_novo``, ``optimization``,
            or ``scaffold_based``.
        target_properties: Desired properties such as stability, binding
            affinity, solubility, or catalytic activity.  Keys are property
            names, values are target specifications (e.g.,
            ``{"stability": {"tm_target": 65}, "solubility": "high"}``).
        constraints: Design constraints including maximum/minimum length,
            conserved residues or regions, disallowed amino acids, and
            required structural features (e.g.,
            ``{"min_length": 80, "max_length": 300, "conserved": "10-25"}``).
        model: Generative model to use — currently ``esm3``.
        num_candidates: Number of candidate sequences to generate.
        generated_sequences: List of generated candidate dicts, each with
            ``sequence``, ``score``, and ``properties`` keys.
        structure_predictions: Predicted 3D structures for generated
            candidates, each with ``sequence``, ``pdb_string``, ``plddt``,
            and ``model`` keys.
        validation_results: Aggregated validation data keyed by sequence
            index, containing property checks, structural assessments, and
            any flags.
        selected_candidates: Final ranked list of top candidates with
            composite scores and rationale.
        summary: LLM-generated natural-language summary of the design
            campaign with scientific context.
        status: Current workflow status — one of planning, generating,
            predicting, evaluating, selecting, summarizing, complete, error.
        error: Human-readable error message when status is ``error``.
        messages: Conversation-style message log for debugging/tracing.
        project_id: Identifier for the project context.
        org_id: Identifier for the tenant/organization (data isolation).
    """

    template_sequence: str
    design_type: str
    target_properties: dict[str, Any]
    constraints: dict[str, Any]
    model: str
    num_candidates: int
    generated_sequences: list[dict[str, Any]]
    structure_predictions: list[dict[str, Any]]
    validation_results: dict[str, Any]
    selected_candidates: list[dict[str, Any]]
    summary: str
    status: str
    error: str | None
    messages: list[dict]
    project_id: str
    org_id: str
