"""State definition for the Structure Prediction Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class StructurePredictionState(TypedDict):
    """Typed state container for the structure prediction graph.

    Attributes:
        sequences: List of protein sequences to predict structures for.
        ligands: Optional list of ligand SMILES strings for complex prediction.
        model: Structure prediction model — chai-1, boltz-2, or esmfold.
        pdb_result: Predicted structure in PDB/mmCIF format with metadata.
        quality_metrics: Quality assessment scores (pLDDT, pTM, PAE, etc.).
        retry_count: Number of prediction retries attempted so far.
        max_retries: Maximum number of retry attempts before accepting result.
        quality_threshold: Minimum acceptable mean pLDDT score (0-100).
        summary: LLM-generated natural-language summary of prediction quality.
        status: Current workflow status — one of selecting, predicting,
                assessing, retrying, complete, error.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
    """

    sequences: list[str]
    ligands: list[str]
    model: str
    pdb_result: dict[str, Any] | None
    quality_metrics: dict[str, Any] | None
    retry_count: int
    max_retries: int
    quality_threshold: float
    summary: str
    status: str
    error: str | None
    messages: list[dict]
