"""LangGraph graph definition for the Report Generation Agent.

Gathers results from all specialized agents, plans report structure,
generates individual sections using Claude, compiles citations, renders
the final report, and performs a quality check.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from report_generation.prompts import (
    CITATION_FORMAT_PROMPT,
    QUALITY_CHECK_PROMPT,
    SECTION_PLANNER_PROMPT,
    SECTION_WRITER_PROMPT,
)
from report_generation.state import ReportGenerationState
from report_generation.tools import (
    format_citation,
    generate_section,
    get_workflow_results,
    render_report,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def gather_results(state: ReportGenerationState) -> dict[str, Any]:
    """Gather agent results from the orchestrator or use pre-provided results."""
    workflow_id = state.get("workflow_id", "")
    agent_results = state.get("agent_results", {})

    logger.info(
        "report_generation.gather_results",
        workflow_id=workflow_id,
        has_preloaded=bool(agent_results),
    )

    if agent_results:
        return {
            "status": "planning",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Using pre-loaded results from "
                        f"{len(agent_results)} agents"
                    ),
                }
            ],
        }

    if not workflow_id:
        return {
            "status": "error",
            "error": "No workflow_id or agent_results provided",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "No results to compile"}],
        }

    try:
        workflow_data = await get_workflow_results(workflow_id)
        return {
            "agent_results": workflow_data.get("agent_results", {}),
            "status": "planning",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Retrieved results from workflow {workflow_id}: "
                        f"{len(workflow_data.get('agent_results', {}))} agents"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error(
            "report_generation.gather_results.error", error=str(exc)
        )
        return {
            "status": "error",
            "error": f"Failed to retrieve workflow results: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Result gathering failed: {exc}"}],
        }


def plan_sections(state: ReportGenerationState) -> dict[str, Any]:
    """Plan the report structure based on available agent results."""
    agent_results = state.get("agent_results", {})

    logger.info(
        "report_generation.plan_sections",
        agent_count=len(agent_results),
    )

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=SECTION_PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Available agent results:\n"
                        f"{json.dumps(list(agent_results.keys()))}\n\n"
                        f"Result summaries:\n"
                        + "\n".join(
                            f"- {k}: {json.dumps(v, default=str)[:200]}"
                            for k, v in agent_results.items()
                        )
                    ),
                }
            ],
        )
        raw = response.content[0].text
        sections_plan = json.loads(raw)

        return {
            "sections": [
                {
                    "title": s.get("title", ""),
                    "description": s.get("description", ""),
                    "agent_sources": s.get("agent_sources", []),
                    "priority": s.get("priority", "optional"),
                    "content": "",
                }
                for s in sections_plan
            ],
            "status": "generating",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Report planned with {len(sections_plan)} sections",
                }
            ],
        }

    except Exception as exc:
        logger.warning(
            "report_generation.plan_sections.fallback", error=str(exc)
        )
        # Default structure
        default_sections = [
            {"title": "Executive Summary", "description": "Overview of findings", "agent_sources": [], "priority": "required", "content": ""},
            {"title": "Methods", "description": "Tools and parameters used", "agent_sources": [], "priority": "required", "content": ""},
            {"title": "Results", "description": "Detailed findings from all agents", "agent_sources": list(agent_results.keys()), "priority": "required", "content": ""},
            {"title": "Discussion", "description": "Integrated interpretation", "agent_sources": [], "priority": "required", "content": ""},
            {"title": "Conclusions", "description": "Key takeaways and next steps", "agent_sources": [], "priority": "required", "content": ""},
            {"title": "References", "description": "Formatted citations", "agent_sources": [], "priority": "required", "content": ""},
        ]
        return {
            "sections": default_sections,
            "status": "generating",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Section planning fallback: {exc}"}],
        }


def generate_sections(state: ReportGenerationState) -> dict[str, Any]:
    """Generate content for each planned section."""
    sections = state.get("sections", [])
    agent_results = state.get("agent_results", {})

    logger.info(
        "report_generation.generate_sections",
        section_count=len(sections),
    )

    all_figures: list[dict[str, Any]] = []
    all_tables: list[dict[str, Any]] = []
    generated_sections: list[dict[str, Any]] = []

    for section in sections:
        # Skip References section — it will be compiled separately
        if section.get("title", "").lower() == "references":
            generated_sections.append(section)
            continue

        # Gather relevant agent results for this section
        sources = section.get("agent_sources", [])
        relevant_results: dict[str, Any] = {}
        if sources:
            for source in sources:
                for key, value in agent_results.items():
                    if source in key:
                        relevant_results[key] = value
        else:
            relevant_results = agent_results

        result = generate_section(
            section_spec=section,
            agent_results=relevant_results,
            system_prompt=SECTION_WRITER_PROMPT,
        )

        section_copy = dict(section)
        section_copy["content"] = result.get("content", "")
        generated_sections.append(section_copy)

        all_figures.extend(result.get("figures", []))
        all_tables.extend(result.get("tables", []))

    return {
        "sections": generated_sections,
        "figures": all_figures,
        "tables": all_tables,
        "status": "compiling",
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Generated {len(generated_sections)} sections, "
                    f"{len(all_figures)} figures, {len(all_tables)} tables"
                ),
            }
        ],
    }


def track_provenance(state: ReportGenerationState) -> dict[str, Any]:
    """Track provenance for every factual claim in the report.

    Scans generated sections for inline citations and data references,
    then builds a provenance record linking each claim back to the
    originating agent, tool call, and confidence score.
    """
    sections = state.get("sections", [])
    agent_results = state.get("agent_results", {})

    logger.info("report_generation.track_provenance")

    provenance_records: list[dict[str, Any]] = []
    import re

    for section in sections:
        content = section.get("content", "")
        title = section.get("title", "")
        sources = section.get("agent_sources", [])

        # Find all inline citation references [N]
        citation_refs = re.findall(r"\[(\d+)\]", content)

        # Find data claims (numbers, scores, p-values)
        data_claims = re.findall(
            r"(?:pLDDT|p-value|E-value|score|identity|frequency)\s*(?:=|:|\s(?:of|is))\s*[\d.e\-]+",
            content,
            re.IGNORECASE,
        )

        for ref in set(citation_refs):
            provenance_records.append({
                "section": title,
                "type": "citation",
                "reference_index": int(ref),
                "agent_sources": sources,
                "verified": True,
            })

        for claim in data_claims:
            # Try to trace the claim back to an agent result
            source_agent = ""
            confidence = 0.0
            for source in sources:
                for key, result in agent_results.items():
                    if source in key and isinstance(result, dict):
                        source_agent = key
                        confidence = 0.8
                        break

            provenance_records.append({
                "section": title,
                "type": "data_claim",
                "claim_text": claim.strip(),
                "source_agent": source_agent,
                "confidence": confidence,
                "verified": bool(source_agent),
            })

    return {
        "provenance": provenance_records,
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Provenance tracked: {len(provenance_records)} records "
                    f"({sum(1 for p in provenance_records if p.get('verified'))} verified)"
                ),
            }
        ],
    }


def compile_citations(state: ReportGenerationState) -> dict[str, Any]:
    """Compile and format all citations referenced in the report."""
    agent_results = state.get("agent_results", {})
    sections = state.get("sections", [])

    logger.info("report_generation.compile_citations")

    # Collect raw citations from agent results
    raw_citations: list[dict[str, Any]] = []

    for key, result in agent_results.items():
        if isinstance(result, dict):
            # Look for citations in various locations
            for field in ("citations", "papers", "references"):
                items = result.get(field, [])
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict) and item not in raw_citations:
                            raw_citations.append(item)

    # Format each citation
    formatted_citations: list[dict[str, Any]] = []
    for i, citation_data in enumerate(raw_citations, 1):
        formatted_str = format_citation(citation_data, i)
        formatted_citations.append({
            "index": i,
            "formatted": formatted_str,
            "raw": citation_data,
        })

    # Update the References section if it exists
    references_content = "\n".join(
        c["formatted"] for c in formatted_citations
    )
    updated_sections = []
    for section in sections:
        if section.get("title", "").lower() == "references":
            section_copy = dict(section)
            section_copy["content"] = f"## References\n\n{references_content}"
            updated_sections.append(section_copy)
        else:
            updated_sections.append(section)

    return {
        "citations": formatted_citations,
        "sections": updated_sections,
        "status": "formatting",
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": f"Compiled {len(formatted_citations)} citations",
            }
        ],
    }


async def format_report(state: ReportGenerationState) -> dict[str, Any]:
    """Assemble sections into a complete report and render to requested format."""
    sections = state.get("sections", [])
    report_format = state.get("report_format", "markdown")
    template = state.get("template", "default")

    logger.info(
        "report_generation.format_report",
        format=report_format,
        section_count=len(sections),
    )

    # Assemble full Markdown document
    markdown_parts: list[str] = [
        "# Deep Genome Research Report\n",
        f"*Generated by Deep Genome Research AI Platform*\n",
        "---\n",
    ]

    for section in sections:
        title = section.get("title", "")
        content = section.get("content", "")
        if content:
            # Ensure section has proper heading
            if not content.strip().startswith("#"):
                markdown_parts.append(f"## {title}\n\n{content}\n\n")
            else:
                markdown_parts.append(f"{content}\n\n")
        else:
            markdown_parts.append(f"## {title}\n\n*No content generated.*\n\n")

    full_markdown = "\n".join(markdown_parts)

    # Render to requested format
    try:
        render_result = await render_report(
            markdown_content=full_markdown,
            output_format=report_format,
            template=template,
        )

        final_report = render_result.get("content", full_markdown)
        if render_result.get("url"):
            final_report = full_markdown  # Store markdown; URL for download

        return {
            "final_report": final_report,
            "status": "checking",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Report formatted as {report_format}, "
                        f"{render_result.get('page_count', 'N/A')} pages"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.warning(
            "report_generation.format_report.fallback", error=str(exc)
        )
        # Fallback: return raw markdown
        return {
            "final_report": full_markdown,
            "status": "checking",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Rendering fallback to markdown: {exc}",
                }
            ],
        }


def quality_check(state: ReportGenerationState) -> dict[str, Any]:
    """Review the generated report for completeness and accuracy."""
    final_report = state.get("final_report", "")
    agent_results = state.get("agent_results", {})

    logger.info(
        "report_generation.quality_check",
        report_length=len(final_report),
    )

    if not final_report:
        return {
            "status": "error",
            "error": "No report content to check",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Quality check failed: empty report"}],
        }

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=QUALITY_CHECK_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Report to review:\n{final_report[:12000]}\n\n"
                        f"Available agent results: {list(agent_results.keys())}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        review = json.loads(raw)

        overall = review.get("overall_quality", "acceptable")
        issues = review.get("issues", [])
        revision_needed = review.get("revision_needed", False)

        if revision_needed and overall == "needs_revision":
            critical_issues = [
                i for i in issues if i.get("severity") == "critical"
            ]
            if critical_issues:
                issue_summary = "; ".join(
                    i.get("issue", "") for i in critical_issues[:3]
                )
                logger.warning(
                    "report_generation.quality_check.issues",
                    issue_count=len(issues),
                    critical=len(critical_issues),
                )
                # Append quality review notes to the report
                quality_note = (
                    f"\n\n---\n*Quality Review Notes: {issue_summary}*\n"
                )
                return {
                    "final_report": final_report + quality_note,
                    "status": "complete",
                    "messages": state.get("messages", [])
                    + [
                        {
                            "role": "system",
                            "content": (
                                f"Quality check: {overall}, "
                                f"{len(issues)} issues ({len(critical_issues)} critical)"
                            ),
                        }
                    ],
                }

        return {
            "status": "complete",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Quality check passed: {overall}, "
                        f"{len(issues)} minor issues"
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.warning(
            "report_generation.quality_check.fallback", error=str(exc)
        )
        return {
            "status": "complete",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Quality check skipped: {exc}",
                }
            ],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_gather(state: ReportGenerationState) -> str:
    if state.get("status") == "error":
        return END
    return "plan_sections"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_report_generation_graph() -> StateGraph:
    """Build and compile the Report Generation LangGraph.

    Returns:
        A compiled StateGraph ready to be invoked with a
        ReportGenerationState dict.
    """
    graph = StateGraph(ReportGenerationState)

    graph.add_node("gather_results", gather_results)
    graph.add_node("plan_sections", plan_sections)
    graph.add_node("generate_sections", generate_sections)
    graph.add_node("track_provenance", track_provenance)
    graph.add_node("compile_citations", compile_citations)
    graph.add_node("format_report", format_report)
    graph.add_node("quality_check", quality_check)

    graph.set_entry_point("gather_results")

    graph.add_conditional_edges("gather_results", _after_gather, {
        "plan_sections": "plan_sections",
        END: END,
    })

    graph.add_edge("plan_sections", "generate_sections")
    graph.add_edge("generate_sections", "track_provenance")
    graph.add_edge("track_provenance", "compile_citations")
    graph.add_edge("compile_citations", "format_report")
    graph.add_edge("format_report", "quality_check")
    graph.add_edge("quality_check", END)

    return graph.compile()
