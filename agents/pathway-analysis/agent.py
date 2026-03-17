"""LangGraph graph definition for the Pathway Analysis Agent.

Performs pathway enrichment (KEGG, Reactome, WikiPathways), protein-protein
interaction network construction (STRING), community/module detection,
hub gene identification, drug-target lookups (DrugBank, ChEMBL, Open Targets),
and synthesizes results into a biological narrative.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from pathway_analysis.prompts import (
    ENRICHMENT_SUMMARY_PROMPT,
    GENE_VALIDATION_PROMPT,
    MODULE_ANALYSIS_PROMPT,
)
from pathway_analysis.state import PathwayAnalysisState
from pathway_analysis.tools import (
    detect_network_modules,
    get_drug_targets,
    get_interactions,
    get_pathways,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


def validate_genes(state: PathwayAnalysisState) -> dict[str, Any]:
    """Validate and normalize gene symbols using the LLM."""
    gene_list = state.get("gene_list", [])
    organism = state.get("organism", "Homo sapiens")

    logger.info(
        "pathway_analysis.validate_genes",
        gene_count=len(gene_list),
        organism=organism,
    )

    if not gene_list:
        return {
            "status": "error",
            "error": "No genes provided for pathway analysis",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Validation failed: empty gene list"}],
        }

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=GENE_VALIDATION_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Gene list: {json.dumps(gene_list)}\n"
                        f"Organism: {organism}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        validation = json.loads(raw)

        validated = validation.get("validated_genes", gene_list)
        unresolved = validation.get("unresolved", [])
        resolved_organism = validation.get("organism", organism)

        msg_parts = [f"Validated {len(validated)} genes"]
        if unresolved:
            msg_parts.append(f"{len(unresolved)} unresolved: {unresolved}")
        if validation.get("aliases_resolved"):
            msg_parts.append(
                f"aliases resolved: {validation['aliases_resolved']}"
            )

        return {
            "gene_list": validated,
            "organism": resolved_organism,
            "status": "enriching",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "; ".join(msg_parts)}],
        }

    except Exception as exc:
        logger.warning("pathway_analysis.validate_genes.fallback", error=str(exc))
        # Proceed with original gene list
        return {
            "status": "enriching",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Gene validation skipped: {exc}"}],
        }


async def run_enrichment(state: PathwayAnalysisState) -> dict[str, Any]:
    """Run pathway enrichment analysis via KEGG, Reactome, and WikiPathways."""
    gene_list = state.get("gene_list", [])
    organism = state.get("organism", "Homo sapiens")

    logger.info("pathway_analysis.run_enrichment", gene_count=len(gene_list))

    try:
        result = await get_pathways(
            gene_list=gene_list,
            organism=organism,
            databases=["kegg", "reactome", "wikipathways"],
            pvalue_threshold=0.05,
        )
        return {
            "enrichment_results": result,
            "status": "networking",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Enrichment complete: "
                        f"{len(result.get('pathways', []))} significant pathways "
                        f"(KEGG + Reactome + WikiPathways)"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("pathway_analysis.run_enrichment.error", error=str(exc))
        return {
            "enrichment_results": {"error": str(exc), "pathways": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Enrichment failed: {exc}"}],
        }


async def get_interactions_node(state: PathwayAnalysisState) -> dict[str, Any]:
    """Retrieve protein-protein interaction network from STRING."""
    gene_list = state.get("gene_list", [])
    organism = state.get("organism", "Homo sapiens")

    logger.info("pathway_analysis.get_interactions", gene_count=len(gene_list))

    try:
        result = await get_interactions(
            gene_list=gene_list,
            organism=organism,
            score_threshold=0.7,
            network_type="physical",
        )
        return {
            "interaction_network": result,
            "status": "module_detection",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Interactions retrieved: "
                        f"{len(result.get('edges', []))} edges among "
                        f"{len(result.get('nodes', []))} nodes"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("pathway_analysis.get_interactions.error", error=str(exc))
        return {
            "interaction_network": {"error": str(exc), "nodes": [], "edges": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Interaction retrieval failed: {exc}"}],
        }


def detect_modules(state: PathwayAnalysisState) -> dict[str, Any]:
    """Detect communities/modules in the PPI network and identify hub genes.

    Uses a greedy modularity optimization algorithm (inspired by Louvain)
    on the STRING interaction network to identify functional modules and
    compute centrality metrics for hub gene identification.
    """
    network = state.get("interaction_network", {})
    nodes = network.get("nodes", [])
    edges = network.get("edges", [])

    logger.info(
        "pathway_analysis.detect_modules",
        node_count=len(nodes),
        edge_count=len(edges),
    )

    if not nodes or not edges:
        return {
            "network_modules": {"modules": [], "modularity_score": 0.0, "hub_genes": []},
            "hub_genes": [],
            "status": "targeting",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Module detection skipped: empty network"}],
        }

    try:
        result = detect_network_modules(nodes, edges)

        hub_genes = result.get("hub_genes", [])

        # Use LLM to interpret module composition
        if result.get("modules"):
            try:
                module_summary_parts = []
                for m in result["modules"][:5]:
                    module_summary_parts.append(
                        f"Module {m['id']} ({m['size']} genes): {', '.join(m['genes'][:10])}"
                    )

                response = _client.messages.create(
                    model=_MODEL,
                    max_tokens=1024,
                    system=MODULE_ANALYSIS_PROMPT,
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Network modules:\n"
                                + "\n".join(module_summary_parts)
                                + f"\n\nModularity score: {result['modularity_score']}"
                                + f"\nHub genes: {json.dumps(hub_genes[:5], default=str)}"
                            ),
                        }
                    ],
                )
                module_interpretation = response.content[0].text
                result["interpretation"] = module_interpretation
            except Exception as llm_exc:
                logger.warning(
                    "pathway_analysis.module_interpretation.error",
                    error=str(llm_exc),
                )

        return {
            "network_modules": result,
            "hub_genes": hub_genes,
            "status": "targeting",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Module detection complete: "
                        f"{len(result.get('modules', []))} modules, "
                        f"modularity={result.get('modularity_score', 0)}, "
                        f"{len(hub_genes)} hub genes identified"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error("pathway_analysis.detect_modules.error", error=str(exc))
        return {
            "network_modules": {"error": str(exc), "modules": []},
            "hub_genes": [],
            "status": "targeting",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Module detection failed: {exc}"}],
        }


async def find_drug_targets(state: PathwayAnalysisState) -> dict[str, Any]:
    """Identify druggable targets in the gene list using DrugBank, ChEMBL,
    and Open Targets databases."""
    gene_list = state.get("gene_list", [])
    organism = state.get("organism", "Homo sapiens")
    hub_genes = state.get("hub_genes", [])

    # Prioritize hub genes for drug target lookup
    hub_gene_names = [h["gene"] for h in hub_genes] if hub_genes else []
    prioritized_genes = hub_gene_names + [g for g in gene_list if g not in hub_gene_names]

    logger.info(
        "pathway_analysis.find_drug_targets",
        gene_count=len(prioritized_genes),
        hub_count=len(hub_gene_names),
    )

    try:
        result = await get_drug_targets(
            gene_list=prioritized_genes,
            organism=organism,
            include_experimental=True,
            sources=["drugbank", "chembl", "open_targets"],
        )
        return {
            "drug_targets": result,
            "status": "synthesizing",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Drug targets found: "
                        f"{len(result.get('targets', []))} associations "
                        f"from DrugBank + ChEMBL + Open Targets"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error(
            "pathway_analysis.find_drug_targets.error", error=str(exc)
        )
        return {
            "drug_targets": {"error": str(exc), "targets": []},
            "status": "synthesizing",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Drug target lookup failed: {exc}"}],
        }


def synthesize(state: PathwayAnalysisState) -> dict[str, Any]:
    """Synthesize all pathway analysis results into a coherent summary."""
    logger.info("pathway_analysis.synthesize")

    results_payload: dict[str, Any] = {
        "gene_list": state.get("gene_list", []),
        "organism": state.get("organism", ""),
    }
    if state.get("enrichment_results"):
        results_payload["enrichment"] = state["enrichment_results"]
    if state.get("interaction_network"):
        results_payload["interactions"] = state["interaction_network"]
    if state.get("network_modules"):
        results_payload["modules"] = state["network_modules"]
    if state.get("hub_genes"):
        results_payload["hub_genes"] = state["hub_genes"]
    if state.get("drug_targets"):
        results_payload["drug_targets"] = state["drug_targets"]
    if state.get("expression_data"):
        results_payload["expression_data"] = state["expression_data"]

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=6144,
            system=ENRICHMENT_SUMMARY_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Pathway analysis results:\n"
                        f"{json.dumps(results_payload, indent=2, default=str)}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Synthesis complete"}],
        }

    except Exception as exc:
        logger.error("pathway_analysis.synthesize.error", error=str(exc))
        enrichment = state.get("enrichment_results", {})
        pathway_count = len(enrichment.get("pathways", []))
        module_count = len((state.get("network_modules") or {}).get("modules", []))
        fallback = (
            f"Pathway analysis for {len(state.get('gene_list', []))} genes in "
            f"{state.get('organism', 'unknown organism')}. "
            f"Found {pathway_count} enriched pathways and {module_count} network modules."
        )
        return {
            "summary": fallback,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Synthesis fallback: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_validation(state: PathwayAnalysisState) -> str:
    if state.get("status") == "error":
        return END
    return "run_enrichment"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_pathway_analysis_graph() -> StateGraph:
    """Build and compile the Pathway Analysis LangGraph.

    Graph flow:
        validate_genes
        → run_enrichment
        → get_interactions
        → detect_modules
        → find_drug_targets
        → synthesize
        → END

    Returns:
        A compiled StateGraph ready to be invoked with a
        PathwayAnalysisState dict.
    """
    graph = StateGraph(PathwayAnalysisState)

    graph.add_node("validate_genes", validate_genes)
    graph.add_node("run_enrichment", run_enrichment)
    graph.add_node("get_interactions", get_interactions_node)
    graph.add_node("detect_modules", detect_modules)
    graph.add_node("find_drug_targets", find_drug_targets)
    graph.add_node("synthesize", synthesize)

    graph.set_entry_point("validate_genes")

    graph.add_conditional_edges("validate_genes", _after_validation, {
        "run_enrichment": "run_enrichment",
        END: END,
    })

    graph.add_edge("run_enrichment", "get_interactions")
    graph.add_edge("get_interactions", "detect_modules")
    graph.add_edge("detect_modules", "find_drug_targets")
    graph.add_edge("find_drug_targets", "synthesize")
    graph.add_edge("synthesize", END)

    return graph.compile()
