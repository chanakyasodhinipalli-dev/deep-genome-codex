"""State definition for the Report Generation Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class ReportGenerationState(TypedDict):
    """Typed state container for the report generation graph.

    Attributes:
        workflow_id: Identifier for the research workflow whose results to
            compile.
        agent_results: Mapping of agent-type keys to their result payloads.
        report_format: Desired output format — pdf, docx, or markdown.
        template: Report template name — default, clinical, or publication.
        sections: Ordered list of report sections with title and content.
        figures: List of figure dicts with caption, data, and format type.
        tables: List of table dicts with caption, headers, and rows.
        citations: Compiled citation list in a consistent format.
        provenance: Per-claim provenance tracking with source agent, tool,
            confidence score, and supporting evidence.
        final_report: The complete rendered report content.
        render_url: URL for downloading the rendered file (PDF/DOCX).
        status: Current workflow status — one of gathering, planning,
                generating, compiling, formatting, checking, complete, error.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
    """

    workflow_id: str
    agent_results: dict[str, Any]
    report_format: str
    template: str
    sections: list[dict[str, Any]]
    figures: list[dict[str, Any]]
    tables: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    provenance: list[dict[str, Any]]
    final_report: str
    render_url: str
    status: str
    error: str | None
    messages: list[dict]
