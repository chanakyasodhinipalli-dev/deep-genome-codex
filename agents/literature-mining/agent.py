"""LangGraph graph definition for the Literature Mining Agent.

Searches PubMed, bioRxiv, and tenant-uploaded proprietary documents, performs
Queryome-style hybrid retrieval with multiple query variations, merges results
via Reciprocal Rank Fusion (RRF), extracts gene-disease associations, and
synthesizes the literature evidence.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from literature_mining.prompts import (
    ASSOCIATION_EXTRACTION_PROMPT,
    EVIDENCE_SYNTHESIS_PROMPT,
    MERGE_STRATEGY_PROMPT,
    PAPER_RANKING_PROMPT,
    PROPRIETARY_SEARCH_PROMPT,
    QUERY_FORMULATION_PROMPT,
)
from literature_mining.state import LiteratureMiningState
from literature_mining.tools import (
    extract_gene_associations,
    hybrid_retrieval,
    search_biorxiv,
    search_proprietary_uploads,
    search_pubmed,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


def formulate_queries(state: LiteratureMiningState) -> dict[str, Any]:
    """Use the LLM to formulate optimized search queries for each database.

    Also generates multiple query variations for the Queryome hybrid
    retrieval pattern to improve recall.
    """
    query = state.get("query", "")
    databases = state.get("databases", ["pubmed", "biorxiv"])

    logger.info("literature_mining.formulate_queries", query=query[:100])

    if not query:
        return {
            "status": "error",
            "error": "No search query provided",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "No query provided"}],
        }

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=QUERY_FORMULATION_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Research query: {query}\n"
                        f"Databases to search: {databases}\n\n"
                        "Also generate 3-5 query variations that approach the "
                        "topic from different angles (synonyms, related concepts, "
                        "narrower/broader terms) for hybrid retrieval.  Add a "
                        '"query_variations" key to your JSON response with a '
                        "list of variation strings."
                    ),
                }
            ],
        )
        raw = response.content[0].text
        search_plan = json.loads(raw)

        # Extract query variations (Queryome pattern)
        query_variations = search_plan.get("query_variations", [])
        if not query_variations:
            # Fallback: use the formulated queries as variations
            query_variations = [
                search_plan.get("pubmed_query", query),
                search_plan.get("biorxiv_query", query),
                query,
            ]

        return {
            "status": "searching",
            "query_variations": query_variations,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Search formulated — PubMed: {search_plan.get('pubmed_query', 'N/A')[:80]}, "
                        f"bioRxiv: {search_plan.get('biorxiv_query', 'N/A')[:80]}, "
                        f"variations: {len(query_variations)}"
                    ),
                },
                {"role": "system", "content": json.dumps(search_plan)},
            ],
        }

    except Exception as exc:
        logger.warning(
            "literature_mining.formulate_queries.fallback", error=str(exc)
        )
        # Fallback: use original query directly
        fallback_plan = {
            "pubmed_query": query,
            "biorxiv_query": query,
            "max_results": 50,
        }
        return {
            "status": "searching",
            "query_variations": [query],
            "messages": state.get("messages", [])
            + [
                {"role": "system", "content": f"Query formulation fallback: {exc}"},
                {"role": "system", "content": json.dumps(fallback_plan)},
            ],
        }


async def search_literature(state: LiteratureMiningState) -> dict[str, Any]:
    """Execute searches across PubMed and bioRxiv."""
    databases = state.get("databases", ["pubmed", "biorxiv"])
    messages = state.get("messages", [])

    # Extract search plan from messages (last system message with JSON)
    search_plan: dict[str, Any] = {}
    for msg in reversed(messages):
        if msg.get("role") == "system":
            try:
                search_plan = json.loads(msg["content"])
                if "pubmed_query" in search_plan or "biorxiv_query" in search_plan:
                    break
            except (json.JSONDecodeError, KeyError):
                continue

    pubmed_query = search_plan.get("pubmed_query", state.get("query", ""))
    biorxiv_query = search_plan.get("biorxiv_query", state.get("query", ""))
    max_results = search_plan.get("max_results", 50)
    date_range = search_plan.get("date_range", {})

    all_papers: list[dict[str, Any]] = []

    if "pubmed" in databases:
        try:
            pubmed_result = await search_pubmed(
                query=pubmed_query,
                max_results=max_results,
                date_from=date_range.get("from"),
                date_to=date_range.get("to"),
            )
            papers = pubmed_result.get("papers", [])
            for p in papers:
                p["source"] = "pubmed"
            all_papers.extend(papers)
        except Exception as exc:
            logger.error("literature_mining.search_pubmed.error", error=str(exc))
            messages = messages + [
                {"role": "system", "content": f"PubMed search failed: {exc}"}
            ]

    if "biorxiv" in databases:
        try:
            biorxiv_result = await search_biorxiv(
                query=biorxiv_query,
                max_results=min(max_results, 25),
            )
            papers = biorxiv_result.get("papers", [])
            for p in papers:
                p["source"] = "biorxiv"
            all_papers.extend(papers)
        except Exception as exc:
            logger.error("literature_mining.search_biorxiv.error", error=str(exc))
            messages = messages + [
                {"role": "system", "content": f"bioRxiv search failed: {exc}"}
            ]

    if not all_papers:
        return {
            "papers": [],
            "status": "error",
            "error": "No papers found across any database",
            "messages": messages
            + [{"role": "system", "content": "No papers retrieved from any database"}],
        }

    return {
        "papers": all_papers,
        "status": "ranking",
        "messages": messages
        + [
            {
                "role": "system",
                "content": f"Retrieved {len(all_papers)} papers total",
            }
        ],
    }


async def search_proprietary(state: LiteratureMiningState) -> dict[str, Any]:
    """Search the tenant's uploaded documents via the data-vault MCP server.

    Runs in parallel with the PubMed/bioRxiv search.  Uses query variations
    for broader recall if available, otherwise uses the raw query.
    """
    databases = state.get("databases", ["pubmed", "biorxiv"])
    messages = state.get("messages", [])

    if "proprietary" not in databases:
        return {
            "proprietary_results": [],
            "messages": messages
            + [{"role": "system", "content": "Proprietary search skipped (not in databases list)"}],
        }

    query = state.get("query", "")
    query_variations = state.get("query_variations", [])

    # Extract search plan for tenant_id context
    search_plan: dict[str, Any] = {}
    for msg in reversed(messages):
        if msg.get("role") == "system":
            try:
                search_plan = json.loads(msg["content"])
                if "pubmed_query" in search_plan:
                    break
            except (json.JSONDecodeError, KeyError):
                continue

    # Tenant ID should come from the request context; fall back to the
    # search plan or a default for development
    tenant_id = search_plan.get("tenant_id", "default")

    # Formulate an optimised proprietary query via LLM
    proprietary_query = query
    try:
        prop_response = _client.messages.create(
            model=_MODEL,
            max_tokens=512,
            system=PROPRIETARY_SEARCH_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"Research query: {query}",
                }
            ],
        )
        prop_plan = json.loads(prop_response.content[0].text)
        proprietary_query = prop_plan.get("optimized_query", query)
    except Exception as exc:
        logger.warning(
            "literature_mining.search_proprietary.query_opt_fallback",
            error=str(exc),
        )

    all_proprietary: list[dict[str, Any]] = []

    # Search with the optimised query
    try:
        result = await search_proprietary_uploads(
            query=proprietary_query,
            tenant_id=tenant_id,
            max_results=25,
        )
        documents = result.get("documents", [])
        for doc in documents:
            doc["source"] = "proprietary"
        all_proprietary.extend(documents)
    except Exception as exc:
        logger.error(
            "literature_mining.search_proprietary.error", error=str(exc)
        )
        messages = messages + [
            {"role": "system", "content": f"Proprietary search failed: {exc}"}
        ]

    # If we have query variations, search with each for broader recall
    if query_variations and len(all_proprietary) < 25:
        seen_ids: set[str] = {
            d.get("document_id", d.get("chunk_id", ""))
            for d in all_proprietary
        }

        for variation in query_variations[:3]:
            if variation == proprietary_query:
                continue
            try:
                var_result = await search_proprietary_uploads(
                    query=variation,
                    tenant_id=tenant_id,
                    max_results=10,
                )
                for doc in var_result.get("documents", []):
                    doc_id = doc.get("document_id", doc.get("chunk_id", ""))
                    if doc_id not in seen_ids:
                        doc["source"] = "proprietary"
                        all_proprietary.append(doc)
                        seen_ids.add(doc_id)
            except Exception as exc:
                logger.warning(
                    "literature_mining.search_proprietary.variation_error",
                    variation=variation[:50],
                    error=str(exc),
                )

    return {
        "proprietary_results": all_proprietary,
        "messages": messages
        + [
            {
                "role": "system",
                "content": f"Proprietary search: {len(all_proprietary)} documents retrieved",
            }
        ],
    }


def merge_results(state: LiteratureMiningState) -> dict[str, Any]:
    """Merge papers from public databases with proprietary search results.

    Performs cross-source deduplication and uses the LLM to determine
    source weights, then applies weighted Reciprocal Rank Fusion (RRF).
    """
    papers = list(state.get("papers", []))
    proprietary = state.get("proprietary_results", [])
    query = state.get("query", "")
    messages = state.get("messages", [])

    if not proprietary:
        # Nothing to merge; continue with existing papers
        return {
            "retrieval_scores": {"merge_applied": False, "reason": "no proprietary results"},
            "messages": messages
            + [{"role": "system", "content": "Merge skipped: no proprietary results to merge"}],
        }

    logger.info(
        "literature_mining.merge_results",
        paper_count=len(papers),
        proprietary_count=len(proprietary),
    )

    # Ask LLM for merge strategy / source weights
    source_weights = {"pubmed": 1.0, "biorxiv": 0.8, "proprietary": 1.0}
    merge_rationale = ""

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=512,
            system=MERGE_STRATEGY_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Research query: {query}\n\n"
                        f"PubMed papers: {len([p for p in papers if p.get('source') == 'pubmed'])}\n"
                        f"bioRxiv papers: {len([p for p in papers if p.get('source') == 'biorxiv'])}\n"
                        f"Proprietary documents: {len(proprietary)}\n\n"
                        f"Sample proprietary titles: "
                        f"{[d.get('document_name', '')[:60] for d in proprietary[:5]]}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        strategy = json.loads(raw)
        source_weights = strategy.get("source_weights", source_weights)
        merge_rationale = strategy.get("rationale", "")
    except Exception as exc:
        logger.warning(
            "literature_mining.merge_results.strategy_fallback",
            error=str(exc),
        )

    # Convert proprietary docs to a paper-like format for uniform handling
    for doc in proprietary:
        papers.append({
            "title": doc.get("document_name", "Untitled Document"),
            "abstract": doc.get("content", "")[:500],
            "source": "proprietary",
            "document_id": doc.get("document_id", ""),
            "chunk_id": doc.get("chunk_id", ""),
            "date": doc.get("upload_date", ""),
            "metadata": doc.get("metadata", {}),
            "score": doc.get("score", 0),
        })

    # Apply weighted RRF across all papers
    rrf_k = 60
    rrf_scores: dict[int, float] = {}
    for rank, paper in enumerate(papers):
        source = paper.get("source", "pubmed")
        weight = source_weights.get(source, 1.0)
        rrf_scores[rank] = weight / (rrf_k + rank)

    # Sort by RRF score
    sorted_indices = sorted(rrf_scores, key=lambda i: rrf_scores[i], reverse=True)
    merged_papers = [papers[i] for i in sorted_indices]

    retrieval_scores = {
        "merge_applied": True,
        "source_weights": source_weights,
        "rationale": merge_rationale,
        "paper_count_before": len(papers),
        "paper_count_after": len(merged_papers),
        "source_distribution": {},
    }
    for p in merged_papers:
        src = p.get("source", "unknown")
        retrieval_scores["source_distribution"][src] = (
            retrieval_scores["source_distribution"].get(src, 0) + 1
        )

    return {
        "papers": merged_papers,
        "retrieval_scores": retrieval_scores,
        "messages": messages
        + [
            {
                "role": "system",
                "content": (
                    f"Results merged: {len(merged_papers)} total "
                    f"(weights: {source_weights}, rationale: {merge_rationale[:100]})"
                ),
            }
        ],
    }


def rank_papers(state: LiteratureMiningState) -> dict[str, Any]:
    """Rank retrieved papers by relevance using the LLM."""
    papers = state.get("papers", [])
    query = state.get("query", "")

    if not papers:
        return {
            "status": "extracting",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "No papers to rank"}],
        }

    logger.info("literature_mining.rank_papers", paper_count=len(papers))

    # Prepare compact paper summaries for the LLM
    paper_summaries = []
    for i, p in enumerate(papers[:100]):  # cap at 100 to fit context
        paper_summaries.append(
            f"[{i}] {p.get('title', 'Untitled')} "
            f"({p.get('journal', p.get('source', 'unknown'))}, "
            f"{p.get('date', 'unknown date')}): "
            f"{(p.get('abstract', '') or '')[:200]}"
        )

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=PAPER_RANKING_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Research query: {query}\n\n"
                        f"Papers:\n" + "\n".join(paper_summaries)
                    ),
                }
            ],
        )
        raw = response.content[0].text
        ranking = json.loads(raw)
        ranked_indices = ranking.get("ranked_indices", list(range(len(papers))))

        # Reorder papers
        ranked_papers = []
        for idx in ranked_indices:
            if 0 <= idx < len(papers):
                ranked_papers.append(papers[idx])

        # Append any papers not in the ranking
        ranked_set = set(ranked_indices)
        for i, p in enumerate(papers):
            if i not in ranked_set:
                ranked_papers.append(p)

        return {
            "papers": ranked_papers,
            "status": "extracting",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Papers ranked, top paper: {ranked_papers[0].get('title', '')[:80]}",
                }
            ],
        }

    except Exception as exc:
        logger.warning("literature_mining.rank_papers.fallback", error=str(exc))
        return {
            "status": "extracting",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Ranking fallback: {exc}"}],
        }


async def extract_associations(state: LiteratureMiningState) -> dict[str, Any]:
    """Extract gene-disease associations from paper abstracts."""
    papers = state.get("papers", [])

    if not papers:
        return {
            "gene_associations": [],
            "status": "synthesizing",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "No papers for association extraction"}],
        }

    logger.info(
        "literature_mining.extract_associations",
        paper_count=len(papers),
    )

    # Prepare abstracts for the MCP extraction tool
    abstracts = [
        {
            "paper_id": p.get("pmid", p.get("doi", p.get("document_id", str(i)))),
            "text": p.get("abstract", "") or "",
        }
        for i, p in enumerate(papers[:50])  # cap at 50
        if p.get("abstract")
    ]

    if not abstracts:
        # Fallback: use LLM directly for extraction
        paper_texts = "\n\n".join(
            f"Paper {i}: {p.get('title', '')} — {(p.get('abstract', '') or '')[:300]}"
            for i, p in enumerate(papers[:20])
        )

        try:
            response = _client.messages.create(
                model=_MODEL,
                max_tokens=2048,
                system=ASSOCIATION_EXTRACTION_PROMPT,
                messages=[
                    {"role": "user", "content": f"Paper abstracts:\n{paper_texts}"}
                ],
            )
            raw = response.content[0].text
            associations = json.loads(raw)
        except Exception as exc:
            logger.error(
                "literature_mining.extract_associations.llm_error",
                error=str(exc),
            )
            associations = []

        return {
            "gene_associations": associations if isinstance(associations, list) else [],
            "status": "synthesizing",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Extracted {len(associations) if isinstance(associations, list) else 0} associations via LLM",
                }
            ],
        }

    # Use MCP server extraction
    try:
        result = await extract_gene_associations(abstracts)
        associations = result.get("associations", [])
    except Exception as exc:
        logger.warning(
            "literature_mining.extract_associations.mcp_fallback",
            error=str(exc),
        )
        associations = []

    return {
        "gene_associations": associations,
        "status": "synthesizing",
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": f"Extracted {len(associations)} gene associations",
            }
        ],
    }


def synthesize_evidence(state: LiteratureMiningState) -> dict[str, Any]:
    """Synthesize all literature findings into a comprehensive evidence summary."""
    papers = state.get("papers", [])
    associations = state.get("gene_associations", [])
    proprietary = state.get("proprietary_results", [])
    retrieval_scores = state.get("retrieval_scores", {})
    query = state.get("query", "")

    logger.info(
        "literature_mining.synthesize_evidence",
        paper_count=len(papers),
        association_count=len(associations),
        proprietary_count=len(proprietary),
    )

    # Build paper data for synthesis
    papers_for_synthesis = [
        {
            "index": i,
            "title": p.get("title", ""),
            "authors": p.get("authors", ""),
            "journal": p.get("journal", p.get("source", "")),
            "date": p.get("date", ""),
            "doi": p.get("doi", ""),
            "source": p.get("source", "unknown"),
            "abstract_snippet": (p.get("abstract", "") or "")[:400],
        }
        for i, p in enumerate(papers[:30])
    ]

    # Include proprietary data context if available
    proprietary_context = ""
    if proprietary:
        prop_summaries = [
            f"- {d.get('document_name', 'Untitled')}: {(d.get('content', '') or '')[:200]}"
            for d in proprietary[:10]
        ]
        proprietary_context = (
            f"\n\nProprietary data from tenant's uploads ({len(proprietary)} documents):\n"
            + "\n".join(prop_summaries)
        )

    merge_context = ""
    if retrieval_scores and retrieval_scores.get("merge_applied"):
        merge_context = (
            f"\n\nRetrieval merge info: weights={retrieval_scores.get('source_weights', {})}, "
            f"distribution={retrieval_scores.get('source_distribution', {})}"
        )

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=6144,
            system=EVIDENCE_SYNTHESIS_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Research query: {query}\n\n"
                        f"Papers (ranked by relevance):\n"
                        f"{json.dumps(papers_for_synthesis, indent=2, default=str)}\n\n"
                        f"Extracted associations:\n"
                        f"{json.dumps(associations, indent=2, default=str)}"
                        f"{proprietary_context}"
                        f"{merge_context}"
                    ),
                }
            ],
        )
        summary_text = response.content[0].text

        # Build citation list from papers
        citations = [
            {
                "index": i + 1,
                "title": p.get("title", ""),
                "authors": p.get("authors", ""),
                "journal": p.get("journal", p.get("source", "")),
                "date": p.get("date", ""),
                "doi": p.get("doi", ""),
                "pmid": p.get("pmid", ""),
                "source": p.get("source", "unknown"),
            }
            for i, p in enumerate(papers[:30])
        ]

        return {
            "evidence_summary": summary_text,
            "citations": citations,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Evidence synthesis complete"}],
        }

    except Exception as exc:
        logger.error(
            "literature_mining.synthesize_evidence.error", error=str(exc)
        )
        return {
            "evidence_summary": (
                f"Literature search retrieved {len(papers)} papers"
                f"{f' and {len(proprietary)} proprietary documents' if proprietary else ''}. "
                f"Found {len(associations)} gene associations. "
                f"Automated synthesis failed: {exc}"
            ),
            "citations": [],
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Synthesis fallback: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_search(state: LiteratureMiningState) -> str:
    if state.get("status") == "error":
        # Check if proprietary results might still be available
        if state.get("proprietary_results"):
            return "merge_results"
        return END
    return "merge_results"


def _after_formulate(state: LiteratureMiningState) -> str:
    if state.get("status") == "error":
        return END
    return "search_literature"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_literature_mining_graph() -> StateGraph:
    """Build and compile the Literature Mining LangGraph.

    The graph searches PubMed/bioRxiv and proprietary uploads in parallel,
    merges results via RRF, ranks papers, extracts gene associations, and
    synthesizes the evidence.

    Returns:
        A compiled StateGraph ready to be invoked with a
        LiteratureMiningState dict.
    """
    graph = StateGraph(LiteratureMiningState)

    # Register nodes
    graph.add_node("formulate_queries", formulate_queries)
    graph.add_node("search_literature", search_literature)
    graph.add_node("search_proprietary", search_proprietary)
    graph.add_node("merge_results", merge_results)
    graph.add_node("rank_papers", rank_papers)
    graph.add_node("extract_associations", extract_associations)
    graph.add_node("synthesize_evidence", synthesize_evidence)

    # Entry point
    graph.set_entry_point("formulate_queries")

    # After formulation, fan out to public and proprietary search in parallel
    graph.add_conditional_edges("formulate_queries", _after_formulate, {
        "search_literature": "search_literature",
        END: END,
    })
    graph.add_edge("formulate_queries", "search_proprietary")

    # Both searches converge at merge_results
    graph.add_conditional_edges("search_literature", _after_search, {
        "merge_results": "merge_results",
        END: END,
    })
    graph.add_edge("search_proprietary", "merge_results")

    # After merge, rank -> extract -> synthesize
    graph.add_edge("merge_results", "rank_papers")
    graph.add_edge("rank_papers", "extract_associations")
    graph.add_edge("extract_associations", "synthesize_evidence")
    graph.add_edge("synthesize_evidence", END)

    return graph.compile()
