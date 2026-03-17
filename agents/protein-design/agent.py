"""LangGraph graph definition for the Protein Design Agent.

Manages the end-to-end computational protein design workflow: planning the
design strategy, generating candidate sequences via ESM-3, predicting
structures for candidates, evaluating and scoring them against target
properties, selecting the best candidates, and producing a scientific summary.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from protein_design.prompts import (
    DESIGN_PLANNER_PROMPT,
    SUMMARY_PROMPT,
)
from protein_design.state import ProteinDesignState
from protein_design.tools import (
    generate_sequences,
    predict_candidate_structures,
    score_candidates,
    validate_sequences,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"

# Minimum composite score to accept a candidate without retry
_QUALITY_THRESHOLD = 50.0
_MAX_RETRIES = 1


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def plan_design(state: ProteinDesignState) -> dict[str, Any]:
    """Analyze design goals and select the optimal generation strategy."""
    template = state.get("template_sequence", "")
    design_type = state.get("design_type", "de_novo")
    target_properties = state.get("target_properties", {})
    constraints = state.get("constraints", {})
    num_candidates = state.get("num_candidates", 10)

    logger.info(
        "protein_design.plan_design",
        design_type=design_type,
        has_template=bool(template),
        num_candidates=num_candidates,
    )

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=DESIGN_PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Design type: {design_type}\n"
                        f"Template sequence: {template[:200] + '...' if len(template) > 200 else template if template else 'None (de novo)'}\n"
                        f"Template length: {len(template) if template else 'N/A'}\n"
                        f"Target properties: {json.dumps(target_properties, indent=2)}\n"
                        f"Constraints: {json.dumps(constraints, indent=2)}\n"
                        f"Number of candidates requested: {num_candidates}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        plan = json.loads(raw)

        # Extract generation parameters and evaluation criteria from the plan
        generation_params = plan.get("generation_parameters", {})
        evaluation_criteria = plan.get("evaluation_criteria", [])

        # Store plan details in constraints for downstream nodes
        updated_constraints = dict(constraints)
        updated_constraints["_generation_parameters"] = generation_params
        updated_constraints["_evaluation_criteria"] = evaluation_criteria
        updated_constraints["_conserved_positions"] = plan.get("conserved_positions", [])

        return {
            "constraints": updated_constraints,
            "num_candidates": generation_params.get("num_candidates", num_candidates),
            "status": "generating",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Design plan created: strategy={plan.get('strategy', design_type)}, "
                        f"rationale={plan.get('rationale', 'N/A')}"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.warning(
            "protein_design.plan_design.llm_fallback",
            error=str(exc),
        )
        # Fallback: use sensible defaults based on design type
        default_temp = {"de_novo": 0.9, "optimization": 0.5, "scaffold_based": 0.7}
        updated_constraints = dict(constraints)
        updated_constraints["_generation_parameters"] = {
            "temperature": default_temp.get(design_type, 0.8),
            "top_k": 50,
            "repetition_penalty": 1.2,
        }
        updated_constraints["_evaluation_criteria"] = [
            {"property": "stability", "weight": 0.4, "threshold": 60},
            {"property": "solubility", "weight": 0.3, "threshold": 0.5},
            {"property": "structural_quality", "weight": 0.3, "threshold": 70},
        ]

        return {
            "constraints": updated_constraints,
            "status": "generating",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Design plan created with defaults (LLM fallback): {exc}",
                }
            ],
        }


async def generate_candidates(state: ProteinDesignState) -> dict[str, Any]:
    """Generate candidate protein sequences via ESM-3 through the MCP server."""
    template = state.get("template_sequence", "")
    constraints = state.get("constraints", {})
    num_candidates = state.get("num_candidates", 10)
    model = state.get("model", "esm3")
    generation_params = constraints.get("_generation_parameters", {})

    logger.info(
        "protein_design.generate_candidates",
        model=model,
        num_candidates=num_candidates,
    )

    try:
        # Remove internal keys from constraints before sending to MCP
        clean_constraints = {
            k: v for k, v in constraints.items() if not k.startswith("_")
        }

        candidates = await generate_sequences(
            template=template,
            constraints=clean_constraints,
            num_candidates=num_candidates,
            model=model,
            generation_parameters=generation_params,
        )

        return {
            "generated_sequences": candidates,
            "status": "predicting",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Generated {len(candidates)} candidate sequences using {model}",
                }
            ],
        }

    except Exception as exc:
        logger.error(
            "protein_design.generate_candidates.error",
            error=str(exc),
        )
        return {
            "generated_sequences": [],
            "status": "error",
            "error": f"Sequence generation failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Generation failed: {exc}"}],
        }


async def predict_structures(state: ProteinDesignState) -> dict[str, Any]:
    """Predict 3D structures for all generated candidate sequences."""
    candidates = state.get("generated_sequences", [])

    if not candidates:
        return {
            "structure_predictions": [],
            "status": "error",
            "error": "No candidate sequences to predict structures for",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Structure prediction skipped: no candidates"}],
        }

    sequences = [c.get("sequence", "") for c in candidates if c.get("sequence")]

    logger.info(
        "protein_design.predict_structures",
        candidate_count=len(sequences),
    )

    try:
        predictions = await predict_candidate_structures(
            sequences=sequences,
            model="esmfold",  # Fast model for screening
        )

        return {
            "structure_predictions": predictions,
            "status": "evaluating",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Predicted structures for {len(predictions)} candidates. "
                        f"Mean pLDDT: {sum(p.get('plddt', 0) for p in predictions) / max(len(predictions), 1):.1f}"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.error(
            "protein_design.predict_structures.error",
            error=str(exc),
        )
        # Continue with empty predictions rather than failing entirely
        return {
            "structure_predictions": [
                {"sequence": s, "pdb_string": "", "plddt": 0.0, "ptm": 0.0, "model": "esmfold", "error": str(exc)}
                for s in sequences
            ],
            "status": "evaluating",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Structure prediction failed, continuing with evaluation: {exc}"}],
        }


async def evaluate_candidates(state: ProteinDesignState) -> dict[str, Any]:
    """Score and rank all candidates against target properties."""
    candidates = state.get("generated_sequences", [])
    structures = state.get("structure_predictions", [])
    target_properties = state.get("target_properties", {})
    constraints = state.get("constraints", {})
    evaluation_criteria = constraints.get("_evaluation_criteria", [])

    logger.info(
        "protein_design.evaluate_candidates",
        candidate_count=len(candidates),
        structure_count=len(structures),
    )

    # First validate sequences against target properties via MCP
    validation: dict[str, Any] = {}
    try:
        sequences = [c.get("sequence", "") for c in candidates if c.get("sequence")]
        if sequences:
            validation = await validate_sequences(sequences, target_properties)
    except Exception as exc:
        logger.warning(
            "protein_design.evaluate_candidates.validation_error",
            error=str(exc),
        )
        validation = {"_error": str(exc)}

    # Score candidates using Claude for scientific reasoning
    try:
        scored = await score_candidates(
            sequences=candidates,
            structures=structures,
            target_properties=target_properties,
            evaluation_criteria=evaluation_criteria,
        )
    except Exception as exc:
        logger.error(
            "protein_design.evaluate_candidates.scoring_error",
            error=str(exc),
        )
        scored = []

    return {
        "validation_results": validation,
        "selected_candidates": scored,
        "status": "selecting",
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Evaluated {len(candidates)} candidates. "
                    f"Scored: {len(scored)}. "
                    f"Strong candidates: {sum(1 for s in scored if s.get('recommendation') == 'strong_candidate')}"
                ),
            }
        ],
    }


def select_best(state: ProteinDesignState) -> dict[str, Any]:
    """Select the top candidates based on composite scores."""
    scored = state.get("selected_candidates", [])
    candidates = state.get("generated_sequences", [])

    logger.info(
        "protein_design.select_best",
        scored_count=len(scored),
    )

    # Sort by composite score descending
    ranked = sorted(
        scored,
        key=lambda x: x.get("composite_score", 0.0),
        reverse=True,
    )

    # Select candidates that meet quality threshold, up to top 5
    top_candidates: list[dict[str, Any]] = []
    for entry in ranked:
        if entry.get("recommendation") in ("strong_candidate", "acceptable"):
            idx = entry.get("candidate_index", 0)
            candidate_data = candidates[idx] if idx < len(candidates) else {}
            top_candidates.append({
                **entry,
                "sequence": candidate_data.get("sequence", ""),
                "properties": candidate_data.get("properties", {}),
            })
            if len(top_candidates) >= 5:
                break

    # If no candidates meet threshold, take the top 3 regardless
    if not top_candidates and ranked:
        for entry in ranked[:3]:
            idx = entry.get("candidate_index", 0)
            candidate_data = candidates[idx] if idx < len(candidates) else {}
            top_candidates.append({
                **entry,
                "sequence": candidate_data.get("sequence", ""),
                "properties": candidate_data.get("properties", {}),
            })

    return {
        "selected_candidates": top_candidates,
        "status": "summarizing",
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Selected {len(top_candidates)} top candidates. "
                    f"Best score: {top_candidates[0].get('composite_score', 0.0) if top_candidates else 'N/A'}"
                ),
            }
        ],
    }


def summarize(state: ProteinDesignState) -> dict[str, Any]:
    """Generate a scientific summary of the protein design campaign."""
    selected = state.get("selected_candidates", [])
    candidates = state.get("generated_sequences", [])
    structures = state.get("structure_predictions", [])
    design_type = state.get("design_type", "unknown")
    template = state.get("template_sequence", "")
    target_properties = state.get("target_properties", {})
    model = state.get("model", "esm3")

    logger.info("protein_design.summarize")

    try:
        # Build context for the summary
        top_details: list[dict[str, Any]] = []
        for entry in selected[:5]:
            idx = entry.get("candidate_index", 0)
            struct = structures[idx] if idx < len(structures) else {}
            top_details.append({
                "rank": len(top_details) + 1,
                "composite_score": entry.get("composite_score", 0),
                "recommendation": entry.get("recommendation", "unknown"),
                "sequence_length": len(entry.get("sequence", "")),
                "plddt": struct.get("plddt", 0.0),
                "ptm": struct.get("ptm", 0.0),
                "rationale": entry.get("rationale", ""),
            })

        plddt_values = [s.get("plddt", 0) for s in structures if "error" not in s]
        mean_plddt = sum(plddt_values) / max(len(plddt_values), 1)

        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=SUMMARY_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Design type: {design_type}\n"
                        f"Model: {model}\n"
                        f"Template provided: {'Yes (' + str(len(template)) + ' residues)' if template else 'No (de novo)'}\n"
                        f"Target properties: {json.dumps(target_properties, indent=2)}\n\n"
                        f"Total candidates generated: {len(candidates)}\n"
                        f"Mean pLDDT across all candidates: {mean_plddt:.1f}\n"
                        f"Candidates meeting quality threshold: {sum(1 for s in selected if s.get('recommendation') in ('strong_candidate', 'acceptable'))}\n\n"
                        f"Top candidates:\n{json.dumps(top_details, indent=2)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Design campaign summary generated, workflow complete"}],
        }

    except Exception as exc:
        logger.error("protein_design.summarize.error", error=str(exc))
        # Produce a minimal fallback summary
        best = selected[0] if selected else {}
        fallback = (
            f"Protein design campaign ({design_type}) using {model}. "
            f"Generated {len(candidates)} candidates. "
            f"Top candidate score: {best.get('composite_score', 'N/A')} "
            f"({best.get('recommendation', 'N/A')})."
        )
        return {
            "summary": fallback,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Summary fallback due to: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_generate(state: ProteinDesignState) -> str:
    """Decide whether generation succeeded or hit an error."""
    if state.get("status") == "error":
        return END
    candidates = state.get("generated_sequences", [])
    if not candidates:
        return END
    return "predict_structures"


def _after_evaluate(state: ProteinDesignState) -> str:
    """Decide whether to retry generation or proceed to selection.

    Retries if no candidates scored above the quality threshold and we
    have not exceeded the retry limit.
    """
    scored = state.get("selected_candidates", [])
    messages = state.get("messages", [])

    # Count retry attempts from messages
    retry_count = sum(
        1 for m in messages if "Retrying generation" in m.get("content", "")
    )

    # Check if any candidate meets quality threshold
    has_good_candidates = any(
        s.get("composite_score", 0) >= _QUALITY_THRESHOLD
        for s in scored
    )

    if not has_good_candidates and retry_count < _MAX_RETRIES:
        return "retry"

    return "select_best"


def retry_generation(state: ProteinDesignState) -> dict[str, Any]:
    """Adjust generation parameters and retry candidate generation."""
    constraints = dict(state.get("constraints", {}))
    gen_params = dict(constraints.get("_generation_parameters", {}))

    # Increase diversity on retry
    gen_params["temperature"] = min(gen_params.get("temperature", 0.8) + 0.2, 1.5)
    gen_params["top_k"] = min(gen_params.get("top_k", 50) + 25, 100)
    constraints["_generation_parameters"] = gen_params

    logger.info(
        "protein_design.retry_generation",
        new_temperature=gen_params["temperature"],
        new_top_k=gen_params["top_k"],
    )

    return {
        "constraints": constraints,
        "generated_sequences": [],
        "structure_predictions": [],
        "selected_candidates": [],
        "status": "generating",
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Retrying generation with increased diversity: "
                    f"temperature={gen_params['temperature']}, top_k={gen_params['top_k']}"
                ),
            }
        ],
    }


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_protein_design_graph() -> StateGraph:
    """Build and compile the Protein Design LangGraph.

    The graph flow is:

        plan_design -> generate_candidates -> predict_structures
                    -> evaluate_candidates -> [retry | select_best]
                    -> summarize -> END

    Returns:
        A compiled StateGraph ready to be invoked with a
        ProteinDesignState dict.
    """
    graph = StateGraph(ProteinDesignState)

    graph.add_node("plan_design", plan_design)
    graph.add_node("generate_candidates", generate_candidates)
    graph.add_node("predict_structures", predict_structures)
    graph.add_node("evaluate_candidates", evaluate_candidates)
    graph.add_node("retry", retry_generation)
    graph.add_node("select_best", select_best)
    graph.add_node("summarize", summarize)

    graph.set_entry_point("plan_design")

    graph.add_edge("plan_design", "generate_candidates")

    graph.add_conditional_edges("generate_candidates", _after_generate, {
        "predict_structures": "predict_structures",
        END: END,
    })

    graph.add_edge("predict_structures", "evaluate_candidates")

    graph.add_conditional_edges("evaluate_candidates", _after_evaluate, {
        "retry": "retry",
        "select_best": "select_best",
    })

    graph.add_edge("retry", "generate_candidates")
    graph.add_edge("select_best", "summarize")
    graph.add_edge("summarize", END)

    return graph.compile()
