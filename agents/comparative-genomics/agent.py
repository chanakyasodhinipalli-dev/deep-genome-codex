"""LangGraph graph definition for the Comparative Genomics Agent.

Manages multi-genome comparison workflows including genome alignment,
phylogenetic tree construction, synteny analysis, conservation scoring,
evolutionary rate estimation, and scientific interpretation.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from comparative_genomics.prompts import (
    ANALYSIS_PLANNER_PROMPT,
    EVOLUTIONARY_INTERPRETER_PROMPT,
    SUMMARY_PROMPT,
)
from comparative_genomics.state import ComparativeGenomicsState
from comparative_genomics.tools import (
    align_genomes,
    build_phylogenetic_tree,
    compute_evolutionary_rates,
    find_synteny_blocks,
    identify_conserved_regions,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def plan_analysis(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Determine the comparative analysis strategy based on inputs."""
    reference = state.get("reference_genome", "")
    queries = state.get("query_genomes", [])
    analysis_type = state.get("analysis_type", "whole_genome")
    parameters = state.get("parameters", {})

    logger.info(
        "comparative_genomics.plan_analysis",
        analysis_type=analysis_type,
        reference=reference,
        query_count=len(queries),
    )

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=ANALYSIS_PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Reference genome: {reference}\n"
                        f"Query genomes: {', '.join(queries)}\n"
                        f"Analysis type: {analysis_type}\n"
                        f"User parameters: {json.dumps(parameters, indent=2)}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        plan = json.loads(raw)

        # Merge planned parameters into state parameters
        updated_params = dict(parameters)
        analysis_plan = plan.get("analysis_plan", {})
        updated_params["_alignment_method"] = analysis_plan.get("alignment_method", "minimap2")
        updated_params["_alignment_params"] = analysis_plan.get("alignment_parameters", {})
        updated_params["_phylo_method"] = analysis_plan.get("phylogenetic_method", "iqtree")
        updated_params["_phylo_params"] = analysis_plan.get("phylogenetic_parameters", {})
        updated_params["_analyses"] = analysis_plan.get("analyses_to_run", ["alignment"])
        updated_params["_conservation_window"] = analysis_plan.get("conservation_window", 500)

        return {
            "parameters": updated_params,
            "status": "aligning",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Analysis plan created: {plan.get('rationale', 'N/A')}. "
                        f"Analyses: {updated_params['_analyses']}. "
                        f"Expected runtime: {plan.get('expected_runtime', 'unknown')}"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.warning(
            "comparative_genomics.plan_analysis.fallback",
            error=str(exc),
        )
        # Fallback defaults based on analysis type
        analyses_map = {
            "whole_genome": ["alignment", "conservation", "synteny"],
            "gene_family": ["alignment", "phylogenetic", "conservation"],
            "synteny": ["alignment", "synteny"],
            "phylogenetic": ["alignment", "phylogenetic"],
        }
        updated_params = dict(parameters)
        updated_params["_alignment_method"] = "minimap2"
        updated_params["_alignment_params"] = {"min_identity": 0.7, "min_block_size": 1000}
        updated_params["_phylo_method"] = "iqtree"
        updated_params["_phylo_params"] = {"model": "GTR+G", "bootstrap_replicates": 100}
        updated_params["_analyses"] = analyses_map.get(analysis_type, ["alignment"])
        updated_params["_conservation_window"] = 500

        return {
            "parameters": updated_params,
            "status": "aligning",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Analysis plan (fallback): {exc}"}],
        }


async def align_genomes_node(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Perform genome alignment between reference and query genomes."""
    reference = state.get("reference_genome", "")
    queries = state.get("query_genomes", [])
    parameters = state.get("parameters", {})
    method = parameters.get("_alignment_method", "minimap2")
    align_params = parameters.get("_alignment_params", {})

    logger.info(
        "comparative_genomics.align_genomes",
        reference=reference,
        query_count=len(queries),
        method=method,
    )

    try:
        result = await align_genomes(
            reference=reference,
            queries=queries,
            method=method,
            min_identity=align_params.get("min_identity", 0.7),
            min_block_size=align_params.get("min_block_size", 1000),
            e_value=align_params.get("e_value", 1e-10),
        )

        stats = result.get("statistics", {})
        return {
            "alignment_results": result,
            "status": "analyzing",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Genome alignment complete: method={method}, "
                        f"blocks={len(result.get('aligned_blocks', []))}, "
                        f"coverage={stats.get('coverage', 'N/A')}, "
                        f"identity={stats.get('mean_identity', 'N/A')}"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.error(
            "comparative_genomics.align_genomes.error",
            error=str(exc),
        )
        return {
            "alignment_results": {},
            "status": "error",
            "error": f"Genome alignment failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Alignment failed: {exc}"}],
        }


async def phylogenetic_analysis(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Build and analyze a phylogenetic tree from alignment data."""
    alignment = state.get("alignment_results", {})
    parameters = state.get("parameters", {})
    phylo_method = parameters.get("_phylo_method", "iqtree")
    phylo_params = parameters.get("_phylo_params", {})

    logger.info(
        "comparative_genomics.phylogenetic_analysis",
        method=phylo_method,
    )

    try:
        tree_result = await build_phylogenetic_tree(
            alignment_data=alignment,
            method=phylo_method,
            model=phylo_params.get("model", "GTR+G"),
            bootstrap_replicates=phylo_params.get("bootstrap_replicates", 100),
            outgroup=phylo_params.get("outgroup", ""),
        )

        newick = tree_result.get("newick", "")

        # Also compute evolutionary rates using the tree
        rates: dict[str, Any] = {}
        try:
            rates = await compute_evolutionary_rates(
                alignment=alignment,
                tree=tree_result,
                method="codeml",
            )
        except Exception as rate_exc:
            logger.warning(
                "comparative_genomics.evolutionary_rates.error",
                error=str(rate_exc),
            )
            rates = {"error": str(rate_exc)}

        return {
            "phylogenetic_tree": newick,
            "evolutionary_rates": rates,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Phylogenetic tree constructed: method={phylo_method}, "
                        f"log_likelihood={tree_result.get('log_likelihood', 'N/A')}, "
                        f"genes_under_selection={len(rates.get('genes_under_selection', []))}"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.error(
            "comparative_genomics.phylogenetic_analysis.error",
            error=str(exc),
        )
        return {
            "phylogenetic_tree": "",
            "evolutionary_rates": {"error": str(exc)},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Phylogenetic analysis failed: {exc}"}],
        }


async def synteny_analysis(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Identify syntenic blocks between the reference and each query genome."""
    reference = state.get("reference_genome", "")
    queries = state.get("query_genomes", [])
    alignment = state.get("alignment_results", {})
    parameters = state.get("parameters", {})
    align_params = parameters.get("_alignment_params", {})

    logger.info(
        "comparative_genomics.synteny_analysis",
        reference=reference,
        query_count=len(queries),
    )

    all_blocks: list[dict[str, Any]] = []

    for query in queries:
        try:
            blocks = await find_synteny_blocks(
                genome_a=reference,
                genome_b=query,
                min_block_size=align_params.get("min_block_size", 5000),
                alignment_data=alignment,
            )
            for block in blocks:
                block["query_genome"] = query
            all_blocks.extend(blocks)

        except Exception as exc:
            logger.warning(
                "comparative_genomics.synteny_analysis.pair_error",
                reference=reference,
                query=query,
                error=str(exc),
            )
            all_blocks.append({
                "query_genome": query,
                "error": str(exc),
            })

    return {
        "synteny_blocks": all_blocks,
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Synteny analysis complete: {len(all_blocks)} blocks identified "
                    f"across {len(queries)} query genomes"
                ),
            }
        ],
    }


async def conservation_analysis(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Find conserved and divergent regions from the alignment."""
    alignment = state.get("alignment_results", {})
    parameters = state.get("parameters", {})
    window_size = parameters.get("_conservation_window", 500)

    logger.info(
        "comparative_genomics.conservation_analysis",
        window_size=window_size,
    )

    try:
        result = await identify_conserved_regions(
            alignment=alignment,
            window_size=window_size,
            conservation_threshold=parameters.get("_alignment_params", {}).get(
                "conservation_threshold", 0.9
            ),
        )

        conserved = result.get("conserved", [])
        divergent = result.get("divergent", [])

        return {
            "conserved_regions": conserved,
            "divergent_regions": divergent,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Conservation analysis complete: {len(conserved)} conserved regions, "
                        f"{len(divergent)} divergent regions"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.error(
            "comparative_genomics.conservation_analysis.error",
            error=str(exc),
        )
        return {
            "conserved_regions": [],
            "divergent_regions": [],
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Conservation analysis failed: {exc}"}],
        }


def interpret_results(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Generate evolutionary interpretation of all results using Claude."""
    alignment = state.get("alignment_results", {})
    tree = state.get("phylogenetic_tree", "")
    synteny = state.get("synteny_blocks", [])
    conserved = state.get("conserved_regions", [])
    divergent = state.get("divergent_regions", [])
    gene_families = state.get("gene_families", [])
    rates = state.get("evolutionary_rates", {})

    logger.info("comparative_genomics.interpret_results")

    try:
        # Build a compact context for interpretation
        context = {
            "alignment_statistics": alignment.get("statistics", {}),
            "block_count": len(alignment.get("aligned_blocks", [])),
            "phylogenetic_tree_newick": tree[:2000] if tree else "Not computed",
            "synteny_block_count": len([b for b in synteny if "error" not in b]),
            "synteny_inversions": sum(
                1 for b in synteny if b.get("orientation") == "inverted"
            ),
            "conserved_region_count": len(conserved),
            "divergent_region_count": len(divergent),
            "top_conserved": conserved[:10] if conserved else [],
            "top_divergent": divergent[:10] if divergent else [],
            "gene_family_count": len(gene_families),
            "gene_families_summary": [
                {
                    "family": gf.get("family_id", ""),
                    "member_count": gf.get("member_count", 0),
                    "event": gf.get("event", ""),
                }
                for gf in gene_families[:20]
            ],
            "evolutionary_rates": {
                k: v for k, v in rates.items()
                if k != "error" and not isinstance(v, list) or (isinstance(v, list) and len(v) <= 20)
            },
            "genes_under_selection": rates.get("genes_under_selection", [])[:20],
        }

        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=EVOLUTIONARY_INTERPRETER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": json.dumps(context, indent=2, default=str),
                }
            ],
        )
        raw = response.content[0].text

        try:
            interpretation = json.loads(raw)
        except json.JSONDecodeError:
            # If the LLM did not return valid JSON, wrap the text
            interpretation = {
                "interpretation": {"raw_text": raw},
                "key_findings": [],
                "confidence_notes": ["Interpretation returned as free text"],
                "suggested_followup": [],
            }

        # Store key findings in gene_families if gene family data was generated
        # by the interpretation
        gene_family_updates = interpretation.get("gene_family_dynamics_data", gene_families)

        return {
            "gene_families": gene_family_updates if isinstance(gene_family_updates, list) else gene_families,
            "status": "summarizing",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Evolutionary interpretation complete: "
                        f"{len(interpretation.get('key_findings', []))} key findings"
                    ),
                }
            ],
            # Store interpretation in parameters for the summary node
            "parameters": {
                **state.get("parameters", {}),
                "_interpretation": interpretation,
            },
        }

    except Exception as exc:
        logger.error(
            "comparative_genomics.interpret_results.error",
            error=str(exc),
        )
        return {
            "status": "summarizing",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Interpretation failed (continuing to summary): {exc}"}],
            "parameters": {
                **state.get("parameters", {}),
                "_interpretation": {"error": str(exc)},
            },
        }


def summarize_results(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Generate a scientific summary of the comparative genomics analysis."""
    reference = state.get("reference_genome", "")
    queries = state.get("query_genomes", [])
    analysis_type = state.get("analysis_type", "unknown")
    alignment = state.get("alignment_results", {})
    tree = state.get("phylogenetic_tree", "")
    synteny = state.get("synteny_blocks", [])
    conserved = state.get("conserved_regions", [])
    divergent = state.get("divergent_regions", [])
    gene_families = state.get("gene_families", [])
    rates = state.get("evolutionary_rates", {})
    parameters = state.get("parameters", {})
    interpretation = parameters.get("_interpretation", {})

    logger.info("comparative_genomics.summarize")

    try:
        stats = alignment.get("statistics", {})

        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=SUMMARY_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Analysis type: {analysis_type}\n"
                        f"Reference: {reference}\n"
                        f"Query genomes: {', '.join(queries)}\n\n"
                        f"Alignment statistics:\n{json.dumps(stats, indent=2, default=str)}\n\n"
                        f"Phylogenetic tree: {'Computed' if tree else 'Not computed'}\n"
                        f"Syntenic blocks: {len([b for b in synteny if 'error' not in b])}\n"
                        f"Conserved regions: {len(conserved)}\n"
                        f"Divergent regions: {len(divergent)}\n"
                        f"Gene families analyzed: {len(gene_families)}\n"
                        f"Genes under selection: {len(rates.get('genes_under_selection', []))}\n\n"
                        f"Evolutionary interpretation:\n{json.dumps(interpretation, indent=2, default=str)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Comparative genomics summary generated, workflow complete"}],
        }

    except Exception as exc:
        logger.error("comparative_genomics.summarize.error", error=str(exc))
        stats = alignment.get("statistics", {})
        fallback = (
            f"Comparative genomics analysis ({analysis_type}) of {reference} "
            f"vs {len(queries)} query genomes. "
            f"Alignment coverage: {stats.get('coverage', 'N/A')}. "
            f"Syntenic blocks: {len(synteny)}. "
            f"Conserved regions: {len(conserved)}. "
            f"Divergent regions: {len(divergent)}."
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


def _after_alignment(state: ComparativeGenomicsState) -> str:
    """Decide next step after alignment based on status."""
    if state.get("status") == "error":
        return END
    return "branch_analyses"


def _determine_analyses(state: ComparativeGenomicsState) -> list[str]:
    """Determine which analysis branches to execute."""
    parameters = state.get("parameters", {})
    analyses = parameters.get("_analyses", ["conservation"])

    branches: list[str] = []
    if "phylogenetic" in analyses:
        branches.append("phylogenetic_analysis")
    if "synteny" in analyses:
        branches.append("synteny_analysis")
    if "conservation" in analyses or not branches:
        branches.append("conservation_analysis")

    return branches


def branch_analyses(state: ComparativeGenomicsState) -> dict[str, Any]:
    """Fan-out node that determines which analysis branches run.

    This node itself is a pass-through; the actual branching is controlled
    by conditional edges from this node.
    """
    branches = _determine_analyses(state)

    return {
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": f"Branching into analyses: {', '.join(branches)}",
            }
        ],
    }


def _route_branch(state: ComparativeGenomicsState) -> str:
    """Route to the first analysis branch that needs to run.

    Since LangGraph does not natively support fan-out to multiple nodes
    without Send(), we chain the analyses sequentially: phylogenetic ->
    synteny -> conservation, skipping those not in the plan.
    """
    parameters = state.get("parameters", {})
    analyses = parameters.get("_analyses", ["conservation"])
    messages = state.get("messages", [])

    # Determine what has already completed by checking messages
    completed = set()
    for msg in messages:
        content = msg.get("content", "")
        if "Phylogenetic tree constructed" in content or "Phylogenetic analysis failed" in content:
            completed.add("phylogenetic")
        if "Synteny analysis complete" in content:
            completed.add("synteny")
        if "Conservation analysis complete" in content or "Conservation analysis failed" in content:
            completed.add("conservation")

    # Route to next uncompleted analysis
    if "phylogenetic" in analyses and "phylogenetic" not in completed:
        return "phylogenetic_analysis"
    if "synteny" in analyses and "synteny" not in completed:
        return "synteny_analysis"
    if "conservation" in analyses and "conservation" not in completed:
        return "conservation_analysis"

    # All done
    return "interpret_results"


def _after_branch_analysis(state: ComparativeGenomicsState) -> str:
    """After each branch analysis, route to next or interpret."""
    return _route_branch(state)


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_comparative_genomics_graph() -> StateGraph:
    """Build and compile the Comparative Genomics LangGraph.

    The graph flow is:

        plan_analysis -> align_genomes_node -> branch_analyses
                      -> [phylogenetic_analysis -> synteny_analysis -> conservation_analysis]
                      -> interpret_results -> summarize -> END

    Analysis branches are executed sequentially based on the analysis plan.
    Branches not in the plan are skipped.

    Returns:
        A compiled StateGraph ready to be invoked with a
        ComparativeGenomicsState dict.
    """
    graph = StateGraph(ComparativeGenomicsState)

    graph.add_node("plan_analysis", plan_analysis)
    graph.add_node("align_genomes", align_genomes_node)
    graph.add_node("branch_analyses", branch_analyses)
    graph.add_node("phylogenetic_analysis", phylogenetic_analysis)
    graph.add_node("synteny_analysis", synteny_analysis)
    graph.add_node("conservation_analysis", conservation_analysis)
    graph.add_node("interpret_results", interpret_results)
    graph.add_node("summarize", summarize_results)

    graph.set_entry_point("plan_analysis")

    graph.add_edge("plan_analysis", "align_genomes")

    graph.add_conditional_edges("align_genomes", _after_alignment, {
        "branch_analyses": "branch_analyses",
        END: END,
    })

    graph.add_conditional_edges("branch_analyses", _route_branch, {
        "phylogenetic_analysis": "phylogenetic_analysis",
        "synteny_analysis": "synteny_analysis",
        "conservation_analysis": "conservation_analysis",
        "interpret_results": "interpret_results",
    })

    graph.add_conditional_edges("phylogenetic_analysis", _after_branch_analysis, {
        "phylogenetic_analysis": "phylogenetic_analysis",
        "synteny_analysis": "synteny_analysis",
        "conservation_analysis": "conservation_analysis",
        "interpret_results": "interpret_results",
    })

    graph.add_conditional_edges("synteny_analysis", _after_branch_analysis, {
        "phylogenetic_analysis": "phylogenetic_analysis",
        "synteny_analysis": "synteny_analysis",
        "conservation_analysis": "conservation_analysis",
        "interpret_results": "interpret_results",
    })

    graph.add_conditional_edges("conservation_analysis", _after_branch_analysis, {
        "phylogenetic_analysis": "phylogenetic_analysis",
        "synteny_analysis": "synteny_analysis",
        "conservation_analysis": "conservation_analysis",
        "interpret_results": "interpret_results",
    })

    graph.add_edge("interpret_results", "summarize")
    graph.add_edge("summarize", END)

    return graph.compile()
