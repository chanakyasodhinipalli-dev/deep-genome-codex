"""Tool bindings for the Protein Design Agent.

Communicates with the protein-design MCP server for sequence generation,
validation, and scoring, and with the structure-prediction MCP server for
candidate structure prediction.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
import structlog
from anthropic import Anthropic

logger = structlog.get_logger(__name__)

MCP_PROTEIN_DESIGN_URL = os.getenv(
    "MCP_PROTEIN_DESIGN_URL", "http://localhost:8205"
)
MCP_STRUCTURE_URL = os.getenv(
    "MCP_STRUCTURE_PREDICTION_URL", "http://localhost:8201"
)

_TIMEOUT = httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"


async def generate_sequences(
    *,
    template: str,
    constraints: dict[str, Any],
    num_candidates: int,
    model: str = "esm3",
    generation_parameters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate candidate protein sequences via the protein-design MCP server.

    Args:
        template: Template sequence to design from.  Empty string for de novo.
        constraints: Design constraints (length bounds, conserved regions,
            disallowed residues, etc.).
        num_candidates: Number of candidate sequences to generate.
        model: Generative model identifier (default ``esm3``).
        generation_parameters: Model-specific generation parameters such as
            temperature, top_k, and repetition_penalty.

    Returns:
        List of dicts, each containing ``sequence`` (amino acid string),
        ``score`` (model confidence), and ``properties`` (computed
        biophysical properties like molecular weight, pI, instability
        index, GRAVY hydrophobicity).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "generate-sequences",
        "params": {
            "name": "generate_sequences",
            "arguments": {
                "template": template,
                "constraints": constraints,
                "num_candidates": num_candidates,
                "model": model,
                "generation_parameters": generation_parameters or {
                    "temperature": 0.8,
                    "top_k": 50,
                    "repetition_penalty": 1.2,
                },
            },
        },
    }

    logger.info(
        "protein_design.generate_sequences",
        model=model,
        num_candidates=num_candidates,
        has_template=bool(template),
    )

    async with httpx.AsyncClient(
        base_url=MCP_PROTEIN_DESIGN_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/generate_sequences", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    candidates = result.get("candidates", result) if isinstance(result, dict) else result

    if isinstance(candidates, list):
        logger.info(
            "protein_design.generate_sequences.done",
            count=len(candidates),
        )
        return candidates

    logger.info("protein_design.generate_sequences.done", count=1)
    return [candidates] if candidates else []


async def predict_candidate_structures(
    sequences: list[str],
    *,
    model: str = "esmfold",
) -> list[dict[str, Any]]:
    """Predict 3D structures for a batch of candidate sequences.

    Uses the structure-prediction MCP server with a fast model (ESMFold by
    default) suitable for screening many candidates.

    Args:
        sequences: List of amino acid sequences to predict structures for.
        model: Structure prediction model.  Defaults to ``esmfold`` for
            speed during screening; ``boltz-2`` or ``chai-1`` can be used
            for higher accuracy on top candidates.

    Returns:
        List of dicts, each containing ``sequence`` (input sequence),
        ``pdb_string`` (predicted coordinates), ``plddt`` (mean per-residue
        confidence), ``ptm`` (predicted template modeling score), and
        ``model`` (model used).
    """
    predictions: list[dict[str, Any]] = []

    logger.info(
        "protein_design.predict_structures",
        count=len(sequences),
        model=model,
    )

    for i, seq in enumerate(sequences):
        payload = {
            "jsonrpc": "2.0",
            "method": "tool/call",
            "id": f"predict-structure-{i}",
            "params": {
                "name": "predict_structure",
                "arguments": {
                    "sequences": [seq],
                    "model": model,
                    "ligands": [],
                    "num_seeds": 1,
                    "use_msa": model != "esmfold",
                },
            },
        }

        try:
            async with httpx.AsyncClient(
                base_url=MCP_STRUCTURE_URL, timeout=_TIMEOUT
            ) as client:
                response = await client.post(
                    "/tools/predict_structure", json=payload
                )
                response.raise_for_status()
                data = response.json()

            result = data.get("result", data)
            scores = result.get("scores", {})
            plddt_values = scores.get("plddt", [])
            mean_plddt = (
                sum(plddt_values) / len(plddt_values)
                if plddt_values
                else scores.get("mean_plddt", 0.0)
            )

            predictions.append({
                "sequence": seq,
                "pdb_string": result.get("pdb_string", ""),
                "plddt": mean_plddt,
                "ptm": scores.get("ptm", 0.0),
                "model": model,
            })

        except Exception as exc:
            logger.warning(
                "protein_design.predict_structure.error",
                sequence_index=i,
                error=str(exc),
            )
            predictions.append({
                "sequence": seq,
                "pdb_string": "",
                "plddt": 0.0,
                "ptm": 0.0,
                "model": model,
                "error": str(exc),
            })

    logger.info(
        "protein_design.predict_structures.done",
        total=len(predictions),
        successful=sum(1 for p in predictions if "error" not in p),
    )
    return predictions


async def validate_sequences(
    sequences: list[str],
    target_properties: dict[str, Any],
) -> dict[str, Any]:
    """Validate generated sequences against target property specifications.

    Calls the protein-design MCP server to compute biophysical properties
    and check them against the design targets.

    Args:
        sequences: List of amino acid sequences to validate.
        target_properties: Design target property specifications (e.g.,
            ``{"stability": {"tm_target": 65}, "solubility": "high"}``).

    Returns:
        Dict keyed by sequence index (as string), each value containing
        ``properties`` (computed values), ``meets_targets`` (bool per
        property), and ``flags`` (list of warning strings).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "validate-sequences",
        "params": {
            "name": "validate_sequences",
            "arguments": {
                "sequences": sequences,
                "target_properties": target_properties,
            },
        },
    }

    logger.info(
        "protein_design.validate_sequences",
        count=len(sequences),
        targets=list(target_properties.keys()),
    )

    async with httpx.AsyncClient(
        base_url=MCP_PROTEIN_DESIGN_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/validate_sequences", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)

    logger.info(
        "protein_design.validate_sequences.done",
        validated=len(result) if isinstance(result, dict) else 0,
    )
    return result


async def score_candidates(
    sequences: list[dict[str, Any]],
    structures: list[dict[str, Any]],
    target_properties: dict[str, Any],
    evaluation_criteria: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Score and rank candidate sequences using Claude for scientific reasoning.

    Combines sequence properties, structural predictions, and target
    specifications to produce a scientifically grounded ranking of
    candidates.

    Args:
        sequences: Generated candidate dicts with ``sequence``, ``score``,
            and ``properties`` keys.
        structures: Structure prediction results with ``plddt`` and ``ptm``.
        target_properties: Original design target specifications.
        evaluation_criteria: Optional list of weighted evaluation criteria
            from the design plan.

    Returns:
        List of scored candidate dicts, each with ``candidate_index``,
        ``composite_score``, ``property_scores``, ``structural_quality``,
        ``recommendation``, and ``rationale``.
    """
    logger.info(
        "protein_design.score_candidates",
        candidate_count=len(sequences),
    )

    # Build a detailed evaluation context for the LLM
    candidates_context: list[dict[str, Any]] = []
    for i, seq_data in enumerate(sequences):
        struct_data = structures[i] if i < len(structures) else {}
        candidates_context.append({
            "index": i,
            "sequence_length": len(seq_data.get("sequence", "")),
            "generation_score": seq_data.get("score", 0.0),
            "properties": seq_data.get("properties", {}),
            "plddt": struct_data.get("plddt", 0.0),
            "ptm": struct_data.get("ptm", 0.0),
            "structure_error": struct_data.get("error"),
        })

    from protein_design.prompts import CANDIDATE_EVALUATOR_PROMPT

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=CANDIDATE_EVALUATOR_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Target properties:\n{json.dumps(target_properties, indent=2)}\n\n"
                        f"Evaluation criteria:\n{json.dumps(evaluation_criteria or [], indent=2)}\n\n"
                        f"Candidates:\n{json.dumps(candidates_context, indent=2)}"
                    ),
                }
            ],
        )
        raw = response.content[0].text

        # Extract JSON from the response (handle markdown code blocks)
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            json_lines = []
            in_block = False
            for line in lines:
                if line.strip().startswith("```") and not in_block:
                    in_block = True
                    continue
                if line.strip().startswith("```") and in_block:
                    break
                if in_block:
                    json_lines.append(line)
            text = "\n".join(json_lines)

        scored = json.loads(text)

        if isinstance(scored, list):
            logger.info(
                "protein_design.score_candidates.done",
                count=len(scored),
            )
            return scored

        return [scored]

    except Exception as exc:
        logger.error(
            "protein_design.score_candidates.error",
            error=str(exc),
        )
        # Fallback: produce basic scores from structural quality
        fallback: list[dict[str, Any]] = []
        for i, seq_data in enumerate(sequences):
            struct_data = structures[i] if i < len(structures) else {}
            plddt = struct_data.get("plddt", 0.0)
            score = plddt * 0.7 + seq_data.get("score", 0.0) * 30.0

            if plddt >= 80:
                recommendation = "strong_candidate"
            elif plddt >= 60:
                recommendation = "acceptable"
            elif plddt >= 40:
                recommendation = "marginal"
            else:
                recommendation = "reject"

            fallback.append({
                "candidate_index": i,
                "composite_score": round(min(score, 100.0), 2),
                "property_scores": {},
                "structural_quality": {
                    "score": round(plddt, 2),
                    "fold_confidence": "high" if plddt >= 80 else "medium" if plddt >= 60 else "low",
                    "concerns": ["Scoring based on fallback heuristic — LLM evaluation unavailable"],
                },
                "sequence_quality": {
                    "has_internal_repeats": False,
                    "has_low_complexity": False,
                    "unusual_composition": False,
                },
                "recommendation": recommendation,
                "rationale": f"Fallback score based on pLDDT ({plddt:.1f}) and generation confidence.",
            })

        return fallback
