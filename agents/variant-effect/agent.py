"""LangGraph graph definition for the Variant Effect Agent.

Annotates genetic variants with ClinVar clinical significance, computes
pathogenicity predictions (AlphaMissense, EVE, CADD, REVEL), runs ESM-1v
zero-shot variant effect scoring, retrieves population allele frequencies
from gnomAD, computes integrated functional impact, prioritizes variants
by clinical relevance, and generates a clinical-grade summary.
"""

from __future__ import annotations

import json
import re
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from variant_effect.prompts import (
    FUNCTIONAL_IMPACT_PROMPT,
    PRIORITIZATION_PROMPT,
    SUMMARY_PROMPT,
    VARIANT_VALIDATION_PROMPT,
)
from variant_effect.state import VariantEffectState
from variant_effect.tools import (
    annotate_variants,
    compute_functional_impact,
    get_population_frequency,
    predict_esm1v_effects,
    predict_pathogenicity,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"

# Valid chromosome names
_VALID_CHROMS = {f"chr{i}" for i in range(1, 23)} | {"chrX", "chrY", "chrM"}


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


def validate_variants(state: VariantEffectState) -> dict[str, Any]:
    """Validate and normalize variant representations."""
    variants = state.get("variants", [])
    genome = state.get("genome", "GRCh38")

    logger.info(
        "variant_effect.validate_variants",
        variant_count=len(variants),
        genome=genome,
    )

    if not variants:
        return {
            "status": "error",
            "error": "No variants provided for analysis",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Validation failed: no variants"}],
        }

    # Basic validation
    valid_nucs = set("ACGTN")
    validated: list[dict[str, Any]] = []
    errors: list[str] = []

    for i, v in enumerate(variants):
        chrom = str(v.get("chrom", ""))
        if not chrom.startswith("chr"):
            chrom = f"chr{chrom}"
        chrom = chrom.replace("chr23", "chrX").replace("chr24", "chrY")

        pos = v.get("pos", 0)
        ref = str(v.get("ref", "")).upper()
        alt = str(v.get("alt", "")).upper()

        if chrom not in _VALID_CHROMS:
            errors.append(f"Variant {i}: invalid chromosome '{chrom}'")
            continue
        if not isinstance(pos, int) or pos <= 0:
            errors.append(f"Variant {i}: invalid position '{pos}'")
            continue
        if not ref or not set(ref).issubset(valid_nucs):
            errors.append(f"Variant {i}: invalid ref allele '{ref}'")
            continue
        if not alt or not set(alt).issubset(valid_nucs):
            errors.append(f"Variant {i}: invalid alt allele '{alt}'")
            continue

        validated.append({
            "chrom": chrom,
            "pos": pos,
            "ref": ref,
            "alt": alt,
            "gene": v.get("gene", ""),
            "rsid": v.get("rsid", ""),
            "hgvs": v.get("hgvs", ""),
            "hgvs_p": v.get("hgvs_p", ""),
        })

    if not validated:
        return {
            "variants": [],
            "status": "error",
            "error": f"All variants failed validation: {'; '.join(errors)}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"All {len(variants)} variants invalid"}],
        }

    msg = f"Validated {len(validated)}/{len(variants)} variants"
    if errors:
        msg += f"; {len(errors)} invalid: {'; '.join(errors[:3])}"

    return {
        "variants": validated,
        "genome": genome,
        "status": "annotating",
        "messages": state.get("messages", [])
        + [{"role": "system", "content": msg}],
    }


async def annotate_clinvar(state: VariantEffectState) -> dict[str, Any]:
    """Annotate variants with ClinVar clinical significance."""
    variants = state.get("variants", [])
    genome = state.get("genome", "GRCh38")

    logger.info("variant_effect.annotate_clinvar", variant_count=len(variants))

    try:
        result = await annotate_variants(
            variants=variants, genome=genome, sources=["clinvar"]
        )
        return {
            "clinvar_annotations": result,
            "status": "predicting",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"ClinVar annotation complete: "
                        f"{len(result.get('annotations', []))} variants annotated"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("variant_effect.annotate_clinvar.error", error=str(exc))
        return {
            "clinvar_annotations": {"error": str(exc), "annotations": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"ClinVar annotation failed: {exc}"}],
        }


async def predict_pathogenicity_node(
    state: VariantEffectState,
) -> dict[str, Any]:
    """Compute pathogenicity predictions for variants."""
    variants = state.get("variants", [])
    genome = state.get("genome", "GRCh38")

    logger.info(
        "variant_effect.predict_pathogenicity",
        variant_count=len(variants),
    )

    try:
        result = await predict_pathogenicity(
            variants=variants,
            genome=genome,
            predictors=["alphamissense", "eve", "cadd", "revel"],
        )
        return {
            "pathogenicity_scores": result,
            "status": "esm1v_predicting",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Pathogenicity prediction complete: "
                        f"{len(result.get('predictions', []))} predictions"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error(
            "variant_effect.predict_pathogenicity.error", error=str(exc)
        )
        return {
            "pathogenicity_scores": {"error": str(exc), "predictions": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Pathogenicity prediction failed: {exc}"}],
        }


async def predict_esm1v_node(state: VariantEffectState) -> dict[str, Any]:
    """Run ESM-1v zero-shot variant effect prediction.

    ESM-1v evaluates the likelihood of amino acid substitutions using protein
    language model log-likelihood ratios, providing an unsupervised measure
    of variant deleteriousness without any labeled training data.
    """
    variants = state.get("variants", [])

    # Filter to missense variants that have protein-level information
    missense_variants = [
        v for v in variants
        if v.get("hgvs_p") or (v.get("gene") and len(v.get("ref", "")) == 1 and len(v.get("alt", "")) == 1)
    ]

    if not missense_variants:
        logger.info("variant_effect.esm1v.skip", reason="no_missense_variants")
        return {
            "esm1v_scores": {"predictions": [], "note": "No missense variants for ESM-1v scoring"},
            "status": "querying",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "ESM-1v skipped: no missense variants"}],
        }

    logger.info(
        "variant_effect.predict_esm1v",
        variant_count=len(missense_variants),
    )

    try:
        result = await predict_esm1v_effects(
            variants=missense_variants,
            protein_sequence="",  # Let the server fetch from UniProt
        )
        return {
            "esm1v_scores": result,
            "status": "querying",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"ESM-1v prediction complete: "
                        f"{len(result.get('predictions', []))} scores"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("variant_effect.predict_esm1v.error", error=str(exc))
        return {
            "esm1v_scores": {"error": str(exc), "predictions": []},
            "status": "querying",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"ESM-1v prediction failed: {exc}"}],
        }


async def get_population_freq(state: VariantEffectState) -> dict[str, Any]:
    """Retrieve population allele frequencies from gnomAD."""
    variants = state.get("variants", [])
    genome = state.get("genome", "GRCh38")

    logger.info(
        "variant_effect.get_population_freq",
        variant_count=len(variants),
    )

    try:
        result = await get_population_frequency(
            variants=variants, genome=genome
        )
        return {
            "population_data": result,
            "status": "impact_assessment",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Population frequency retrieval complete: "
                        f"{len(result.get('frequencies', []))} variants"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error(
            "variant_effect.get_population_freq.error", error=str(exc)
        )
        return {
            "population_data": {"error": str(exc), "frequencies": []},
            "status": "impact_assessment",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Population frequency retrieval failed: {exc}"}],
        }


async def assess_functional_impact(state: VariantEffectState) -> dict[str, Any]:
    """Compute integrated functional impact scores combining all evidence sources."""
    variants = state.get("variants", [])
    clinvar = state.get("clinvar_annotations")
    pathogenicity = state.get("pathogenicity_scores")
    esm1v = state.get("esm1v_scores")
    population = state.get("population_data")

    logger.info(
        "variant_effect.functional_impact",
        variant_count=len(variants),
        has_clinvar=clinvar is not None and "error" not in (clinvar or {}),
        has_pathogenicity=pathogenicity is not None and "error" not in (pathogenicity or {}),
        has_esm1v=esm1v is not None and "error" not in (esm1v or {}),
        has_population=population is not None and "error" not in (population or {}),
    )

    try:
        result = await compute_functional_impact(
            variants=variants,
            clinvar=clinvar,
            pathogenicity=pathogenicity,
            esm1v=esm1v,
            population=population,
        )

        # Count by classification
        classifications: dict[str, int] = {}
        for impact in result.get("impacts", []):
            cls = impact.get("classification", "unknown")
            classifications[cls] = classifications.get(cls, 0) + 1

        return {
            "functional_impact": result,
            "status": "prioritizing",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Functional impact assessment complete: "
                        f"{json.dumps(classifications)}"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("variant_effect.functional_impact.error", error=str(exc))
        return {
            "functional_impact": {"error": str(exc), "impacts": []},
            "status": "prioritizing",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Functional impact assessment failed: {exc}"}],
        }


def prioritize(state: VariantEffectState) -> dict[str, Any]:
    """Prioritize variants using ACMG/AMP criteria via the LLM."""
    variants = state.get("variants", [])
    clinvar = state.get("clinvar_annotations", {})
    pathogenicity = state.get("pathogenicity_scores", {})
    esm1v = state.get("esm1v_scores", {})
    population = state.get("population_data", {})
    functional = state.get("functional_impact", {})

    logger.info("variant_effect.prioritize", variant_count=len(variants))

    combined_data = {
        "variants": variants,
        "clinvar": clinvar,
        "pathogenicity": pathogenicity,
        "esm1v": esm1v,
        "population": population,
        "functional_impact": functional,
    }

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=PRIORITIZATION_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Variant data for prioritization:\n"
                        f"{json.dumps(combined_data, indent=2, default=str)}"
                    ),
                }
            ],
        )
        raw = response.content[0].text

        # Extract JSON from the response (handle markdown code blocks)
        json_match = re.search(r"\[.*\]", raw, re.DOTALL)
        if json_match:
            prioritization = json.loads(json_match.group())
        else:
            prioritization = json.loads(raw)

        # Merge prioritization back into variants
        if isinstance(prioritization, list):
            for i, p in enumerate(prioritization):
                if i < len(variants):
                    variants[i]["priority"] = p.get("priority", "moderate")
                    variants[i]["confidence"] = p.get("confidence", "medium")
                    variants[i]["acmg_criteria"] = p.get("acmg_criteria", [])
                    variants[i]["clinical_actionability"] = p.get("clinical_actionability", "none")

        return {
            "variants": variants,
            "status": "summarizing",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Variant prioritization complete"}],
        }

    except Exception as exc:
        logger.warning("variant_effect.prioritize.fallback", error=str(exc))
        return {
            "status": "summarizing",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Prioritization fallback: {exc}"}],
        }


def summarize(state: VariantEffectState) -> dict[str, Any]:
    """Generate a clinical-grade summary of variant effects."""
    logger.info("variant_effect.summarize")

    summary_data = {
        "variants": state.get("variants", []),
        "clinvar": state.get("clinvar_annotations", {}),
        "pathogenicity": state.get("pathogenicity_scores", {}),
        "esm1v": state.get("esm1v_scores", {}),
        "population": state.get("population_data", {}),
        "functional_impact": state.get("functional_impact", {}),
    }

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=6144,
            system=SUMMARY_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Variant effect analysis results:\n"
                        f"{json.dumps(summary_data, indent=2, default=str)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Variant effect summary complete"}],
        }

    except Exception as exc:
        logger.error("variant_effect.summarize.error", error=str(exc))
        variant_count = len(state.get("variants", []))
        clinvar_count = len(
            (state.get("clinvar_annotations") or {}).get("annotations", [])
        )
        esm1v_count = len(
            (state.get("esm1v_scores") or {}).get("predictions", [])
        )
        fallback = (
            f"Analyzed {variant_count} variants. "
            f"ClinVar annotations available for {clinvar_count} variants. "
            f"ESM-1v predictions available for {esm1v_count} variants. "
            f"Summary generation failed: {exc}"
        )
        return {
            "summary": fallback,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Summary fallback: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_validation(state: VariantEffectState) -> str:
    if state.get("status") == "error":
        return END
    return "annotate_clinvar"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_variant_effect_graph() -> StateGraph:
    """Build and compile the Variant Effect LangGraph.

    Graph flow:
        validate_variants
        → annotate_clinvar
        → predict_pathogenicity
        → predict_esm1v
        → get_population_freq
        → assess_functional_impact
        → prioritize
        → summarize
        → END

    Returns:
        A compiled StateGraph ready to be invoked with a
        VariantEffectState dict.
    """
    graph = StateGraph(VariantEffectState)

    graph.add_node("validate_variants", validate_variants)
    graph.add_node("annotate_clinvar", annotate_clinvar)
    graph.add_node("predict_pathogenicity", predict_pathogenicity_node)
    graph.add_node("predict_esm1v", predict_esm1v_node)
    graph.add_node("get_population_freq", get_population_freq)
    graph.add_node("assess_functional_impact", assess_functional_impact)
    graph.add_node("prioritize", prioritize)
    graph.add_node("summarize", summarize)

    graph.set_entry_point("validate_variants")

    graph.add_conditional_edges("validate_variants", _after_validation, {
        "annotate_clinvar": "annotate_clinvar",
        END: END,
    })

    graph.add_edge("annotate_clinvar", "predict_pathogenicity")
    graph.add_edge("predict_pathogenicity", "predict_esm1v")
    graph.add_edge("predict_esm1v", "get_population_freq")
    graph.add_edge("get_population_freq", "assess_functional_impact")
    graph.add_edge("assess_functional_impact", "prioritize")
    graph.add_edge("prioritize", "summarize")
    graph.add_edge("summarize", END)

    return graph.compile()
