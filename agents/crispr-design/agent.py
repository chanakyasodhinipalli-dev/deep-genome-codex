"""LangGraph graph definition for the CRISPR Design Agent.

Designs guide RNAs for CRISPR experiments including knockout, knockin,
activation, repression, base editing, prime editing, and screening.
Performs on-target scoring, off-target prediction, specificity analysis,
repair template design, and validation primer design.  Supports
checkpointing long-running jobs to Redis for resume-on-restart.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from crispr_design.prompts import (
    GUIDE_DESIGN_PLANNER_PROMPT,
    GUIDE_SELECTION_PROMPT,
    OFF_TARGET_ANALYSIS_PROMPT,
    SUMMARIZER_PROMPT,
)
from crispr_design.state import CRISPRDesignState
from crispr_design.tools import (
    checkpoint_long_job,
    design_genotyping_primers,
    design_oligos,
    design_repair_template,
    design_screening_library,
    extract_target_sequences,
    fetch_gene_info,
    find_pam_sites,
    predict_off_targets,
    resume_from_checkpoint,
    score_on_target_efficiency,
    score_specificity,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"

_CHECKPOINT_THRESHOLD_SECONDS = 300  # 5 minutes

# Supported CRISPR systems
_VALID_CRISPR_SYSTEMS = frozenset({
    "SpCas9", "SaCas9", "Cas12a", "Cpf1", "Cas13",
    "base_editor", "prime_editor",
})

_VALID_APPLICATIONS = frozenset({
    "knockout", "knockin", "activation", "repression",
    "base_editing", "prime_editing", "screening",
})

# Genome assembly mapping
_SPECIES_GENOME = {
    "human": "hg38",
    "mouse": "mm10",
    "rat": "rn6",
    "zebrafish": "danRer11",
    "drosophila": "dm6",
    "c_elegans": "ce11",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _elapsed_seconds(state: CRISPRDesignState) -> float:
    """Return seconds elapsed since ``job_start_time``, or 0 if not set."""
    start_str = state.get("job_start_time")
    if not start_str:
        return 0.0
    try:
        start = datetime.fromisoformat(start_str)
        return (datetime.now(timezone.utc) - start).total_seconds()
    except (ValueError, TypeError):
        return 0.0


def _should_checkpoint(state: CRISPRDesignState) -> bool:
    """Return True if the job has been running longer than the threshold."""
    return _elapsed_seconds(state) > _CHECKPOINT_THRESHOLD_SECONDS


def _get_genome(species: str) -> str:
    """Map species name to genome assembly identifier."""
    return _SPECIES_GENOME.get(species.lower(), "hg38")


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def validate_input(state: CRISPRDesignState) -> dict[str, Any]:
    """Validate input parameters: gene, species, CRISPR system, application."""
    gene = state.get("target_gene", "")
    species = state.get("species", "")
    system = state.get("crispr_system", "")
    application = state.get("application", "")

    logger.info(
        "crispr_design.validate_input",
        gene=gene,
        species=species,
        system=system,
        application=application,
    )

    if not gene:
        return {
            "status": "error",
            "error": "No target gene specified",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Validation failed: no target gene"}],
        }

    if not species:
        return {
            "status": "error",
            "error": "No species specified",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Validation failed: no species"}],
        }

    # Normalize Cas12a/Cpf1
    normalized_system = system
    if system.lower() in ("cpf1", "cas12a/cpf1", "cas12a"):
        normalized_system = "Cas12a"

    if normalized_system not in _VALID_CRISPR_SYSTEMS:
        return {
            "status": "error",
            "error": (
                f"Unsupported CRISPR system: {system}. "
                f"Supported: {', '.join(sorted(_VALID_CRISPR_SYSTEMS))}"
            ),
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Validation failed: unsupported system {system}"}],
        }

    if application and application not in _VALID_APPLICATIONS:
        return {
            "status": "error",
            "error": (
                f"Unsupported application: {application}. "
                f"Supported: {', '.join(sorted(_VALID_APPLICATIONS))}"
            ),
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Validation failed: unsupported application {application}"}],
        }

    return {
        "crispr_system": normalized_system,
        "status": "designing",
        "job_start_time": datetime.now(timezone.utc).isoformat(),
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Input validated: gene={gene}, species={species}, "
                    f"system={normalized_system}, application={application or 'knockout'}"
                ),
            }
        ],
    }


async def fetch_gene_information(state: CRISPRDesignState) -> dict[str, Any]:
    """Fetch gene metadata from Ensembl/NCBI."""
    if state.get("is_resuming") and state.get("gene_info") and not state["gene_info"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Gene info skipped (restored from checkpoint)"}],
        }

    logger.info("crispr_design.fetch_gene_information")

    try:
        result = await fetch_gene_info(
            gene_symbol=state["target_gene"],
            species=state.get("species", "human"),
        )
        return {
            "gene_info": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Gene info fetched: {result.get('symbol')} "
                        f"({result.get('gene_id')}), "
                        f"chr{result.get('chromosome')}:{result.get('start')}-{result.get('end')}, "
                        f"{len(result.get('exon_coordinates', []))} exons"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.fetch_gene_information.error", error=str(exc))
        return {
            "gene_info": {"error": str(exc)},
            "status": "error",
            "error": f"Failed to fetch gene information: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Gene info fetch failed: {exc}"}],
        }


async def extract_targets_and_pams(state: CRISPRDesignState) -> dict[str, Any]:
    """Extract target sequences and find PAM sites."""
    if (
        state.get("is_resuming")
        and state.get("target_sequences")
        and not state["target_sequences"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Target extraction skipped (restored from checkpoint)"}],
        }

    gene_info = state.get("gene_info")
    if not gene_info or gene_info.get("error"):
        return {
            "status": "error",
            "error": "Cannot extract targets: gene info unavailable",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Target extraction skipped: no gene info"}],
        }

    logger.info("crispr_design.extract_targets_and_pams")
    params = state.get("parameters", {})

    try:
        sequences = await extract_target_sequences(
            gene_info=gene_info,
            target_region=state.get("target_region", "knockout"),
            flanking_bp=params.get("flanking_bp", 200),
        )

        pam_result = await find_pam_sites(
            sequences=sequences,
            crispr_system=state.get("crispr_system", "SpCas9"),
        )

        target_data = {
            "genomic_sequence": sequences.get("genomic_sequence"),
            "exon_sequences": sequences.get("exon_sequences"),
            "pam_sites": pam_result.get("pam_sites", []),
        }

        return {
            "target_sequences": target_data,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Target extraction complete: "
                        f"{len(pam_result.get('pam_sites', []))} PAM sites found"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.extract_targets_and_pams.error", error=str(exc))
        return {
            "target_sequences": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Target extraction failed: {exc}"}],
        }


def generate_guide_candidates(state: CRISPRDesignState) -> dict[str, Any]:
    """Generate guide RNA candidates from PAM sites using LLM-assisted planning."""
    if (
        state.get("is_resuming")
        and state.get("guide_candidates")
        and not state["guide_candidates"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Guide generation skipped (restored from checkpoint)"}],
        }

    target_seqs = state.get("target_sequences")
    if not target_seqs or target_seqs.get("error"):
        return {
            "guide_candidates": {"error": "No target sequences available", "guides": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Guide generation skipped: no target sequences"}],
        }

    logger.info("crispr_design.generate_guide_candidates")

    pam_sites = target_seqs.get("pam_sites", [])
    if not pam_sites:
        return {
            "guide_candidates": {"error": "No PAM sites found in target region", "guides": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "No PAM sites found"}],
        }

    # Use LLM to plan guide selection strategy
    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=GUIDE_DESIGN_PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Target gene: {state.get('target_gene')}\n"
                        f"CRISPR system: {state.get('crispr_system')}\n"
                        f"Application: {state.get('application', 'knockout')}\n"
                        f"Target region: {state.get('target_region', 'knockout')}\n"
                        f"Number of PAM sites found: {len(pam_sites)}\n"
                        f"Species: {state.get('species', 'human')}"
                    ),
                }
            ],
        )
        plan = json.loads(response.content[0].text)
    except Exception as exc:
        logger.warning("crispr_design.generate_guide_candidates.planner_fallback", error=str(exc))
        plan = {
            "n_guides_to_generate": min(20, len(pam_sites)),
            "gc_range": [30, 70],
            "avoid_polyT": True,
        }

    # Filter candidates based on planner criteria
    gc_min = plan.get("gc_range", [30, 70])[0]
    gc_max = plan.get("gc_range", [30, 70])[1]
    avoid_polyT = plan.get("avoid_polyT", True)

    candidates = []
    for site in pam_sites:
        gc = site.get("gc_content", 50.0)
        seq = site.get("guide_sequence", "")

        # Apply filters
        if gc < gc_min or gc > gc_max:
            continue
        if avoid_polyT and "TTTT" in seq.upper():
            continue

        candidates.append({
            "sequence": seq,
            "pam": site.get("pam_sequence", ""),
            "position": site.get("position", ""),
            "strand": site.get("strand", "+"),
            "gc_content": gc,
            "on_target_score": None,
            "specificity_score": None,
        })

    # Limit to requested number
    max_guides = plan.get("n_guides_to_generate", 20)
    candidates = candidates[:max_guides]

    return {
        "guide_candidates": {"guides": candidates, "n_candidates": len(candidates)},
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Generated {len(candidates)} guide candidates "
                    f"from {len(pam_sites)} PAM sites"
                ),
            }
        ],
    }


async def score_efficiency(state: CRISPRDesignState) -> dict[str, Any]:
    """Score guide candidates for on-target cutting efficiency."""
    candidates = state.get("guide_candidates", {})
    guides = candidates.get("guides", [])

    if not guides:
        return {
            "efficiency_predictions": {"error": "No guide candidates to score"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Efficiency scoring skipped: no candidates"}],
        }

    if (
        state.get("is_resuming")
        and state.get("efficiency_predictions")
        and not state["efficiency_predictions"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Efficiency scoring skipped (restored from checkpoint)"}],
        }

    logger.info("crispr_design.score_efficiency", n_guides=len(guides))

    try:
        result = await score_on_target_efficiency(
            guides=guides,
            crispr_system=state.get("crispr_system", "SpCas9"),
        )

        # Merge efficiency scores back into guide candidates
        scores = result.get("scores", [])
        updated_guides = list(guides)
        for i, score_data in enumerate(scores):
            if i < len(updated_guides):
                updated_guides[i]["on_target_score"] = score_data.get("predicted_efficiency")

        return {
            "efficiency_predictions": result,
            "guide_candidates": {"guides": updated_guides, "n_candidates": len(updated_guides)},
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Efficiency scoring complete: {len(scores)} guides scored",
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.score_efficiency.error", error=str(exc))
        return {
            "efficiency_predictions": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Efficiency scoring failed: {exc}"}],
        }


async def off_target_prediction(state: CRISPRDesignState) -> dict[str, Any]:
    """Predict off-target sites for each guide candidate."""
    candidates = state.get("guide_candidates", {})
    guides = candidates.get("guides", [])

    if not guides:
        return {
            "off_target_analysis": {"error": "No guide candidates for off-target analysis"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Off-target prediction skipped: no candidates"}],
        }

    if (
        state.get("is_resuming")
        and state.get("off_target_analysis")
        and not state["off_target_analysis"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Off-target prediction skipped (restored from checkpoint)"}],
        }

    logger.info("crispr_design.off_target_prediction", n_guides=len(guides))
    params = state.get("parameters", {})
    genome = _get_genome(state.get("species", "human"))

    try:
        result = await predict_off_targets(
            guides=guides,
            genome=genome,
            max_mismatches=params.get("max_off_target_mismatches", 4),
            crispr_system=state.get("crispr_system", "SpCas9"),
        )
        return {
            "off_target_analysis": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Off-target prediction complete: "
                        f"{len(result.get('per_guide', []))} guides analyzed"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.off_target_prediction.error", error=str(exc))
        return {
            "off_target_analysis": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Off-target prediction failed: {exc}"}],
        }


async def specificity_scoring(state: CRISPRDesignState) -> dict[str, Any]:
    """Score guide specificity using CFD and MIT metrics."""
    candidates = state.get("guide_candidates", {})
    guides = candidates.get("guides", [])
    off_targets = state.get("off_target_analysis")

    if not guides or not off_targets or off_targets.get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Specificity scoring skipped: missing data"}],
        }

    logger.info("crispr_design.specificity_scoring", n_guides=len(guides))

    try:
        result = await score_specificity(
            guides=guides,
            off_targets=off_targets,
        )

        # Merge specificity scores into guide candidates
        per_guide = result.get("per_guide", [])
        updated_guides = list(guides)
        for i, spec_data in enumerate(per_guide):
            if i < len(updated_guides):
                updated_guides[i]["specificity_score"] = spec_data.get("aggregate_specificity")

        return {
            "guide_candidates": {"guides": updated_guides, "n_candidates": len(updated_guides)},
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Specificity scoring complete: {len(per_guide)} guides scored",
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.specificity_scoring.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Specificity scoring failed: {exc}"}],
        }


def select_top_guides(state: CRISPRDesignState) -> dict[str, Any]:
    """Use LLM-assisted selection to pick the top guides."""
    candidates = state.get("guide_candidates", {})
    guides = candidates.get("guides", [])

    if not guides:
        return {
            "selected_guides": {"top_guides": [], "error": "No candidates to select from"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Guide selection skipped: no candidates"}],
        }

    if (
        state.get("is_resuming")
        and state.get("selected_guides")
        and not state["selected_guides"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Guide selection skipped (restored from checkpoint)"}],
        }

    logger.info("crispr_design.select_top_guides", n_candidates=len(guides))

    # First, use LLM to interpret off-target results
    off_target_assessment = ""
    off_targets = state.get("off_target_analysis")
    if off_targets and not off_targets.get("error"):
        try:
            ot_response = _client.messages.create(
                model=_MODEL,
                max_tokens=2048,
                system=OFF_TARGET_ANALYSIS_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"Off-target results:\n"
                            f"{json.dumps(off_targets, indent=2, default=str)}"
                        ),
                    }
                ],
            )
            off_target_assessment = ot_response.content[0].text
        except Exception as exc:
            logger.warning(
                "crispr_design.select_top_guides.ot_assessment_failed",
                error=str(exc),
            )
            off_target_assessment = f"(Off-target assessment unavailable: {exc})"

    # Use LLM for final guide selection
    try:
        selection_input = (
            f"Target gene: {state.get('target_gene')}\n"
            f"CRISPR system: {state.get('crispr_system')}\n"
            f"Application: {state.get('application', 'knockout')}\n"
            f"Number of candidates: {len(guides)}\n\n"
            f"Guide candidates:\n{json.dumps(guides, indent=2, default=str)}\n\n"
        )
        if off_target_assessment:
            selection_input += f"Off-target assessment:\n{off_target_assessment}\n"

        response = _client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=GUIDE_SELECTION_PROMPT,
            messages=[{"role": "user", "content": selection_input}],
        )
        selection = json.loads(response.content[0].text)
        top_guides = selection.get("selected_guides", [])

    except Exception as exc:
        logger.warning("crispr_design.select_top_guides.llm_fallback", error=str(exc))
        # Fallback: sort by combined score and take top 3
        scored_guides = [g for g in guides if g.get("on_target_score") is not None]
        scored_guides.sort(
            key=lambda g: (g.get("specificity_score") or 0) * 0.6
            + (g.get("on_target_score") or 0) * 0.4,
            reverse=True,
        )
        top_guides = []
        for i, g in enumerate(scored_guides[:3]):
            top_guides.append({
                "rank": i + 1,
                "sequence": g["sequence"],
                "pam": g.get("pam", ""),
                "position": g.get("position", ""),
                "strand": g.get("strand", "+"),
                "on_target_score": g.get("on_target_score"),
                "specificity_score": g.get("specificity_score"),
                "gc_content": g.get("gc_content"),
                "rationale": "Selected by combined score (fallback)",
            })

    return {
        "selected_guides": {"top_guides": top_guides},
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": f"Guide selection complete: {len(top_guides)} guides selected",
            }
        ],
    }


async def design_repair(state: CRISPRDesignState) -> dict[str, Any]:
    """Design repair templates for knockin/base_editing/prime_editing applications."""
    application = state.get("application", "knockout")
    needs_repair = application in ("knockin", "base_editing", "prime_editing")

    if not needs_repair:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Repair template skipped (not needed for this application)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("repair_templates")
        and not state["repair_templates"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Repair template skipped (restored from checkpoint)"}],
        }

    gene_info = state.get("gene_info")
    if not gene_info or gene_info.get("error"):
        return {
            "repair_templates": {"error": "Gene info unavailable for repair template design"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Repair template skipped: no gene info"}],
        }

    logger.info("crispr_design.design_repair", application=application)
    params = state.get("parameters", {})

    try:
        result = await design_repair_template(
            gene_info=gene_info,
            edit_type=params.get("edit_type", "insertion"),
            desired_edit=params.get("desired_edit", ""),
            homology_arm_length=params.get("homology_arm_length", 800),
        )
        return {
            "repair_templates": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Repair template designed: "
                        f"total length={result.get('total_length')} bp"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.design_repair.error", error=str(exc))
        return {
            "repair_templates": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Repair template design failed: {exc}"}],
        }


async def design_library(state: CRISPRDesignState) -> dict[str, Any]:
    """Design CRISPR screening library if application is screening."""
    if state.get("application") != "screening":
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Library design skipped (not a screening application)"}],
        }

    if (
        state.get("is_resuming")
        and state.get("screening_library")
        and not state["screening_library"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Library design skipped (restored from checkpoint)"}],
        }

    logger.info("crispr_design.design_library")
    params = state.get("parameters", {})

    gene_list = params.get("gene_list", [state.get("target_gene", "")])
    if not gene_list or not any(gene_list):
        return {
            "screening_library": {"error": "No gene list provided for screening library"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Library design skipped: no gene list"}],
        }

    try:
        result = await design_screening_library(
            gene_list=gene_list,
            crispr_system=state.get("crispr_system", "SpCas9"),
            guides_per_gene=params.get("guides_per_gene", 6),
            library_type=params.get("library_type", "knockout"),
        )
        return {
            "screening_library": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Screening library designed: "
                        f"{result.get('coverage', {}).get('total_guides', 0)} total guides, "
                        f"{result.get('coverage', {}).get('genes_covered', 0)} genes covered"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.design_library.error", error=str(exc))
        return {
            "screening_library": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Library design failed: {exc}"}],
        }


async def design_primers(state: CRISPRDesignState) -> dict[str, Any]:
    """Design genotyping, sequencing, and qPCR primers for validation."""
    selected = state.get("selected_guides", {})
    top_guides = selected.get("top_guides", [])

    if not top_guides:
        return {
            "validation_primers": {"error": "No selected guides for primer design"},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Primer design skipped: no selected guides"}],
        }

    if (
        state.get("is_resuming")
        and state.get("validation_primers")
        and not state["validation_primers"].get("error")
    ):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Primer design skipped (restored from checkpoint)"}],
        }

    logger.info("crispr_design.design_primers", n_guides=len(top_guides))
    params = state.get("parameters", {})

    # Build target region info from the first selected guide
    target_region = {
        "gene_symbol": state.get("target_gene"),
        "position": top_guides[0].get("position", ""),
        "chromosome": state.get("gene_info", {}).get("chromosome", ""),
    }

    try:
        result = await design_genotyping_primers(
            target_region=target_region,
            amplicon_size_range=tuple(params.get("amplicon_size_range", [400, 800])),
        )
        return {
            "validation_primers": result,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Validation primers designed"}],
        }
    except Exception as exc:
        logger.error("crispr_design.design_primers.error", error=str(exc))
        return {
            "validation_primers": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Primer design failed: {exc}"}],
        }


async def design_cloning_oligos(state: CRISPRDesignState) -> dict[str, Any]:
    """Design cloning-ready oligonucleotides for the selected guides."""
    selected = state.get("selected_guides", {})
    top_guides = selected.get("top_guides", [])

    if not top_guides:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Oligo design skipped: no selected guides"}],
        }

    logger.info("crispr_design.design_cloning_oligos", n_guides=len(top_guides))
    params = state.get("parameters", {})

    try:
        result = await design_oligos(
            selected_guides=top_guides,
            vector_backbone=params.get("vector_backbone", "pLentiCRISPRv2"),
            crispr_system=state.get("crispr_system", "SpCas9"),
        )

        # Merge oligo sequences into selected guides
        updated_guides = list(top_guides)
        oligos = result.get("oligos", [])
        for i, oligo_data in enumerate(oligos):
            if i < len(updated_guides):
                updated_guides[i]["top_strand_oligo"] = oligo_data.get("top_strand", "")
                updated_guides[i]["bottom_strand_oligo"] = oligo_data.get("bottom_strand", "")
                updated_guides[i]["vector_backbone"] = oligo_data.get("vector_backbone", "")

        return {
            "selected_guides": {"top_guides": updated_guides},
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Cloning oligos designed for {len(oligos)} guides",
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.design_cloning_oligos.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Oligo design failed: {exc}"}],
        }


async def maybe_checkpoint(state: CRISPRDesignState) -> dict[str, Any]:
    """Check elapsed time and checkpoint the job to Redis if > 5 minutes."""
    if not _should_checkpoint(state):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Checkpoint not needed (under 5 min)"}],
        }

    logger.info(
        "crispr_design.maybe_checkpoint",
        elapsed=_elapsed_seconds(state),
    )

    try:
        checkpoint_id = await checkpoint_long_job(dict(state))
        return {
            "checkpoint_id": checkpoint_id,
            "status": "checkpointed",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Job checkpointed to Redis (id={checkpoint_id}, "
                        f"elapsed={_elapsed_seconds(state):.0f}s)"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("crispr_design.maybe_checkpoint.error", error=str(exc))
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Checkpoint failed (non-fatal): {exc}"}],
        }


def annotate(state: CRISPRDesignState) -> dict[str, Any]:
    """Derive structured annotations from all design results."""
    annotations: dict[str, Any] = {}

    gene = state.get("gene_info")
    if gene and not gene.get("error"):
        annotations["gene"] = {
            "symbol": gene.get("symbol"),
            "gene_id": gene.get("gene_id"),
            "chromosome": gene.get("chromosome"),
            "n_exons": len(gene.get("exon_coordinates", [])),
        }

    selected = state.get("selected_guides", {})
    top_guides = selected.get("top_guides", [])
    if top_guides:
        annotations["guides"] = {
            "n_selected": len(top_guides),
            "best_efficiency": max((g.get("on_target_score") or 0) for g in top_guides),
            "best_specificity": max((g.get("specificity_score") or 0) for g in top_guides),
        }

    off_targets = state.get("off_target_analysis")
    if off_targets and not off_targets.get("error"):
        per_guide = off_targets.get("per_guide", [])
        total_ot = sum(
            len(g.get("off_target_sites", []))
            for g in per_guide
        )
        annotations["off_target_summary"] = {
            "guides_analyzed": len(per_guide),
            "total_off_target_sites": total_ot,
        }

    repair = state.get("repair_templates")
    if repair and not repair.get("error"):
        annotations["repair_template"] = {
            "total_length": repair.get("total_length"),
            "has_ssODN": bool(repair.get("ssODN_design")),
        }

    library = state.get("screening_library")
    if library and not library.get("error"):
        annotations["screening_library"] = library.get("coverage", {})

    primers = state.get("validation_primers")
    if primers and not primers.get("error"):
        annotations["validation"] = {
            "has_genotyping_primers": bool(primers.get("genotyping_primers")),
            "has_sequencing_primers": bool(primers.get("sequencing_primers")),
            "has_qpcr_primers": bool(primers.get("qpcr_primers")),
        }

    return {
        "annotations": annotations,
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Annotations compiled: {list(annotations.keys())}"}],
    }


def summarize(state: CRISPRDesignState) -> dict[str, Any]:
    """Use the LLM to summarize all design results."""
    logger.info("crispr_design.summarize")

    results_for_summary: dict[str, Any] = {}
    for key in (
        "gene_info", "target_sequences", "guide_candidates",
        "off_target_analysis", "efficiency_predictions",
        "selected_guides", "repair_templates", "screening_library",
        "validation_primers", "annotations",
    ):
        value = state.get(key)
        if value:
            results_for_summary[key] = value

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=SUMMARIZER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Target gene: {state.get('target_gene', 'unknown')}\n"
                        f"Species: {state.get('species', 'unknown')}\n"
                        f"CRISPR system: {state.get('crispr_system', 'unknown')}\n"
                        f"Application: {state.get('application', 'knockout')}\n\n"
                        f"Design results:\n{json.dumps(results_for_summary, indent=2, default=str)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Summary generated"}],
        }

    except Exception as exc:
        logger.error("crispr_design.summarize.error", error=str(exc))
        return {
            "summary": f"Summary generation failed: {exc}",
            "status": "error",
            "error": f"Summarization failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Summary failed: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_validation(state: CRISPRDesignState) -> str:
    if state.get("status") == "error":
        return END
    return "fetch_gene_information"


def _after_gene_info(state: CRISPRDesignState) -> str:
    if state.get("status") == "error":
        return END
    return "extract_targets_and_pams"


def _after_select_guides(state: CRISPRDesignState) -> str:
    """Route to repair template, screening library, or primers."""
    application = state.get("application", "knockout")
    if application in ("knockin", "base_editing", "prime_editing"):
        return "design_repair"
    if application == "screening":
        return "design_library"
    return "design_primers"


def _after_repair(state: CRISPRDesignState) -> str:
    return "design_primers"


def _after_library(state: CRISPRDesignState) -> str:
    return "design_primers"


def _after_checkpoint(state: CRISPRDesignState) -> str:
    return "annotate"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_crispr_design_graph() -> StateGraph:
    """Build and compile the CRISPR Design LangGraph.

    The graph validates input, fetches gene info, extracts target sequences
    and PAM sites, generates guide candidates, scores efficiency and predicts
    off-targets, scores specificity, selects top guides (LLM-assisted),
    optionally designs repair templates or screening libraries, designs
    validation primers and cloning oligos, checkpoints, annotates, and
    summarizes.

    Returns:
        A compiled StateGraph ready to be invoked with a CRISPRDesignState dict.
    """
    graph = StateGraph(CRISPRDesignState)

    # Register all nodes
    graph.add_node("validate_input", validate_input)
    graph.add_node("fetch_gene_information", fetch_gene_information)
    graph.add_node("extract_targets_and_pams", extract_targets_and_pams)
    graph.add_node("generate_guide_candidates", generate_guide_candidates)
    graph.add_node("score_efficiency", score_efficiency)
    graph.add_node("off_target_prediction", off_target_prediction)
    graph.add_node("specificity_scoring", specificity_scoring)
    graph.add_node("select_top_guides", select_top_guides)
    graph.add_node("design_repair", design_repair)
    graph.add_node("design_library", design_library)
    graph.add_node("design_primers", design_primers)
    graph.add_node("design_cloning_oligos", design_cloning_oligos)
    graph.add_node("maybe_checkpoint", maybe_checkpoint)
    graph.add_node("annotate", annotate)
    graph.add_node("summarize", summarize)

    # Entry point
    graph.set_entry_point("validate_input")

    # Validation -> fetch gene info (or END on error)
    graph.add_conditional_edges("validate_input", _after_validation, {
        "fetch_gene_information": "fetch_gene_information",
        END: END,
    })

    # Gene info -> extract targets (or END on error)
    graph.add_conditional_edges("fetch_gene_information", _after_gene_info, {
        "extract_targets_and_pams": "extract_targets_and_pams",
        END: END,
    })

    # Extract targets + PAMs -> generate candidates
    graph.add_edge("extract_targets_and_pams", "generate_guide_candidates")

    # Generate candidates -> score efficiency + off-target prediction in parallel
    graph.add_edge("generate_guide_candidates", "score_efficiency")
    graph.add_edge("generate_guide_candidates", "off_target_prediction")

    # Both scoring paths converge into specificity scoring
    graph.add_edge("score_efficiency", "specificity_scoring")
    graph.add_edge("off_target_prediction", "specificity_scoring")

    # Specificity -> select top guides
    graph.add_edge("specificity_scoring", "select_top_guides")

    # Guide selection -> repair template / screening library / primers
    graph.add_conditional_edges("select_top_guides", _after_select_guides, {
        "design_repair": "design_repair",
        "design_library": "design_library",
        "design_primers": "design_primers",
    })

    # Repair -> primers
    graph.add_conditional_edges("design_repair", _after_repair, {
        "design_primers": "design_primers",
    })

    # Library -> primers
    graph.add_conditional_edges("design_library", _after_library, {
        "design_primers": "design_primers",
    })

    # Primers -> oligos -> checkpoint -> annotate -> summarize -> END
    graph.add_edge("design_primers", "design_cloning_oligos")
    graph.add_edge("design_cloning_oligos", "maybe_checkpoint")

    graph.add_conditional_edges("maybe_checkpoint", _after_checkpoint, {
        "annotate": "annotate",
    })

    graph.add_edge("annotate", "summarize")
    graph.add_edge("summarize", END)

    return graph.compile()
