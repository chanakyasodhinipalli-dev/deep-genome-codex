"""LangGraph graph definition for the Structure Prediction Agent.

Manages structure prediction model selection, prediction execution, quality
assessment, and optional re-prediction with tuned parameters if quality is
below threshold.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from structure_prediction.prompts import (
    MODEL_SELECTOR_PROMPT,
    QUALITY_ASSESSMENT_PROMPT,
    SUMMARY_PROMPT,
)
from structure_prediction.state import StructurePredictionState
from structure_prediction.tools import (
    assess_quality,
    predict_structure,
    select_optimal_model,
)

from services.core.model_registry import ModelCategory, ModelRegistry

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"
_model_registry = ModelRegistry()


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def select_model(state: StructurePredictionState) -> dict[str, Any]:
    """Select the best prediction model based on input characteristics."""
    sequences = state.get("sequences", [])
    ligands = state.get("ligands", [])
    user_model = state.get("model", "")

    logger.info(
        "structure_prediction.select_model",
        chain_count=len(sequences),
        user_model=user_model,
    )

    # If user explicitly chose a model, resolve through registry for health/license check
    if user_model and user_model in ("chai-1", "boltz-2", "esmfold"):
        try:
            resolved = _model_registry.resolve_model(
                user_model, require_commercial_use=True
            )
            if resolved.model_id != user_model:
                logger.warning(
                    "structure_prediction.model_fallback",
                    requested=user_model,
                    resolved=resolved.model_id,
                    reason="primary_unavailable",
                )
            return {
                "model": resolved.model_id,
                "status": "predicting",
                "messages": state.get("messages", [])
                + [{"role": "system", "content": f"Model resolved: {resolved.model_id} (requested: {user_model})"}],
            }
        except ValueError:
            logger.error(
                "structure_prediction.no_viable_model",
                requested=user_model,
            )
            return {
                "model": user_model,
                "status": "predicting",
                "messages": state.get("messages", [])
                + [{"role": "system", "content": f"Using user-selected model: {user_model} (registry unavailable)"}],
            }

    # Try MCP server recommendation first
    try:
        recommendation = await select_optimal_model(
            sequences=sequences, ligands=ligands
        )
        chosen = recommendation.get("recommended_model", "boltz-2")
        return {
            "model": chosen,
            "status": "predicting",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Model selected: {chosen} "
                        f"(reason: {recommendation.get('reasoning', 'server recommendation')})"
                    ),
                }
            ],
        }
    except Exception as server_exc:
        logger.warning(
            "structure_prediction.select_model.server_fallback",
            error=str(server_exc),
        )

    # Fallback: use LLM to select
    try:
        seq_info = ", ".join(
            f"chain {i + 1}: {len(s)} residues" for i, s in enumerate(sequences)
        )
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=256,
            system=MODEL_SELECTOR_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Sequences: {seq_info}\n"
                        f"Ligands: {ligands if ligands else 'none'}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        decision = json.loads(raw)
        chosen = decision.get("model", "boltz-2")
    except Exception as exc:
        logger.warning("structure_prediction.select_model.llm_fallback", error=str(exc))
        # Hard fallback
        if ligands:
            chosen = "chai-1"
        elif len(sequences) > 1:
            chosen = "boltz-2"
        else:
            chosen = "esmfold"

    return {
        "model": chosen,
        "status": "predicting",
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Model selected: {chosen}"}],
    }


async def predict(state: StructurePredictionState) -> dict[str, Any]:
    """Submit structure prediction to the MCP server."""
    sequences = state.get("sequences", [])
    model = state.get("model", "boltz-2")
    ligands = state.get("ligands", [])

    logger.info(
        "structure_prediction.predict",
        model=model,
        chain_count=len(sequences),
    )

    try:
        use_msa = model != "esmfold"
        num_seeds = 5 if state.get("retry_count", 0) == 0 else 10

        result = await predict_structure(
            sequences=sequences,
            model=model,
            ligands=ligands if model != "esmfold" else None,
            num_seeds=num_seeds,
            use_msa=use_msa,
        )

        return {
            "pdb_result": result,
            "status": "assessing",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Prediction complete (model={model}, job={result.get('job_id', 'N/A')})",
                }
            ],
        }

    except Exception as exc:
        logger.error("structure_prediction.predict.error", error=str(exc))
        return {
            "pdb_result": None,
            "status": "error",
            "error": f"Structure prediction failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Prediction failed: {exc}"}],
        }


async def assess_quality_node(state: StructurePredictionState) -> dict[str, Any]:
    """Assess the quality of the predicted structure."""
    pdb_result = state.get("pdb_result")

    if not pdb_result:
        return {
            "status": "error",
            "error": "No prediction result to assess",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Quality assessment skipped: no prediction"}],
        }

    logger.info("structure_prediction.assess_quality")

    try:
        metrics = await assess_quality(pdb_result)

        return {
            "quality_metrics": metrics,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Quality: mean_pLDDT={metrics.get('mean_plddt', 'N/A')}, "
                        f"verdict={metrics.get('verdict', 'N/A')}"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.error(
            "structure_prediction.assess_quality.error", error=str(exc)
        )
        # If assessment fails, still continue with what we have
        return {
            "quality_metrics": {"error": str(exc), "verdict": "unknown"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Quality assessment failed: {exc}"}],
        }


def summarize_prediction(state: StructurePredictionState) -> dict[str, Any]:
    """Generate a natural-language summary of the prediction and its quality."""
    pdb_result = state.get("pdb_result", {})
    quality = state.get("quality_metrics", {})

    logger.info("structure_prediction.summarize")

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=SUMMARY_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Model used: {state.get('model', 'unknown')}\n"
                        f"Number of chains: {len(state.get('sequences', []))}\n"
                        f"Ligands: {state.get('ligands', [])}\n\n"
                        f"Quality metrics:\n{json.dumps(quality, indent=2, default=str)}\n\n"
                        f"Prediction metadata:\n{json.dumps({k: v for k, v in (pdb_result or {}).items() if k != 'pdb_string'}, indent=2, default=str)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Summary generated, workflow complete"}],
        }

    except Exception as exc:
        logger.error("structure_prediction.summarize.error", error=str(exc))
        # Produce a minimal summary from available data
        mean_plddt = quality.get("mean_plddt", "N/A")
        verdict = quality.get("verdict", "unknown")
        fallback = (
            f"Structure predicted using {state.get('model', 'unknown')}. "
            f"Mean pLDDT: {mean_plddt}. Quality verdict: {verdict}."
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


def _after_quality(state: StructurePredictionState) -> str:
    """Decide whether to retry prediction or finalize."""
    quality = state.get("quality_metrics", {})
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 2)
    threshold = state.get("quality_threshold", 70.0)

    mean_plddt = quality.get("mean_plddt", 0)

    if isinstance(mean_plddt, (int, float)) and mean_plddt < threshold:
        if retry_count < max_retries:
            return "retry"
        logger.warning(
            "structure_prediction.quality_below_threshold_no_retries",
            mean_plddt=mean_plddt,
            threshold=threshold,
        )
    return "summarize"


def _after_predict(state: StructurePredictionState) -> str:
    if state.get("status") == "error":
        return END
    return "assess_quality"


def retry_prediction(state: StructurePredictionState) -> dict[str, Any]:
    """Increment retry counter and adjust parameters for re-prediction."""
    retry_count = state.get("retry_count", 0) + 1
    current_model = state.get("model", "boltz-2")

    # Strategy: on first retry, increase seeds; on second, try a different model
    new_model = current_model
    if retry_count >= 2 and current_model == "esmfold":
        new_model = "boltz-2"
    elif retry_count >= 2 and current_model == "boltz-2":
        new_model = "chai-1"

    logger.info(
        "structure_prediction.retry",
        retry_count=retry_count,
        new_model=new_model,
    )

    return {
        "retry_count": retry_count,
        "model": new_model,
        "status": "predicting",
        "pdb_result": None,
        "quality_metrics": None,
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Retrying prediction (attempt {retry_count + 1}) "
                    f"with model={new_model}"
                ),
            }
        ],
    }


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_structure_prediction_graph() -> StateGraph:
    """Build and compile the Structure Prediction LangGraph.

    Returns:
        A compiled StateGraph ready to be invoked with a
        StructurePredictionState dict.
    """
    graph = StateGraph(StructurePredictionState)

    graph.add_node("select_model", select_model)
    graph.add_node("predict", predict)
    graph.add_node("assess_quality", assess_quality_node)
    graph.add_node("retry", retry_prediction)
    graph.add_node("summarize", summarize_prediction)

    graph.set_entry_point("select_model")

    graph.add_edge("select_model", "predict")

    graph.add_conditional_edges("predict", _after_predict, {
        "assess_quality": "assess_quality",
        END: END,
    })

    graph.add_conditional_edges("assess_quality", _after_quality, {
        "retry": "retry",
        "summarize": "summarize",
    })

    graph.add_edge("retry", "predict")
    graph.add_edge("summarize", END)

    return graph.compile()
