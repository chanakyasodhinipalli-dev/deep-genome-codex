"""Tool bindings for the Report Generation Agent.

Includes tools for retrieving workflow results from the orchestrator service,
generating report sections via Claude, formatting citations, and rendering
the final report.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
import structlog
from anthropic import Anthropic

logger = structlog.get_logger(__name__)

ORCHESTRATOR_SERVICE_URL = os.getenv(
    "AGENT_ORCHESTRATOR_URL", "http://localhost:8100"
)
REPORT_RENDERER_URL = os.getenv(
    "REPORT_RENDERER_URL", "http://localhost:8105"
)

_TIMEOUT = httpx.Timeout(connect=5.0, read=60.0, write=10.0, pool=5.0)
_RENDER_TIMEOUT = httpx.Timeout(connect=5.0, read=300.0, write=30.0, pool=5.0)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"


async def get_workflow_results(workflow_id: str) -> dict[str, Any]:
    """Retrieve all agent results for a completed research workflow.

    Args:
        workflow_id: Unique workflow identifier.

    Returns:
        Dict with ``workflow_id``, ``status``, ``agent_results`` mapping,
        ``question``, and ``metadata``.

    Raises:
        httpx.HTTPStatusError: On non-2xx response.
    """
    logger.info("report_generation.get_workflow_results", workflow_id=workflow_id)

    async with httpx.AsyncClient(
        base_url=ORCHESTRATOR_SERVICE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.get(
            f"/api/v1/workflows/{workflow_id}/results"
        )
        response.raise_for_status()
        data: dict[str, Any] = response.json()

    logger.info(
        "report_generation.get_workflow_results.done",
        workflow_id=workflow_id,
        agent_count=len(data.get("agent_results", {})),
    )
    return data


def generate_section(
    section_spec: dict[str, Any],
    agent_results: dict[str, Any],
    *,
    system_prompt: str,
) -> dict[str, Any]:
    """Generate a single report section using Claude.

    Args:
        section_spec: Section specification with title, description, and
            agent_sources keys.
        agent_results: The relevant subset of agent results for this section.
        system_prompt: System prompt for the section writer.

    Returns:
        Dict with ``title``, ``content`` (Markdown text), ``figures``
        (suggested figures), and ``tables`` (suggested tables).
    """
    title = section_spec.get("title", "Untitled Section")
    description = section_spec.get("description", "")

    logger.info("report_generation.generate_section", title=title)

    import json

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=system_prompt,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Section title: {title}\n"
                        f"Section description: {description}\n\n"
                        f"Agent results to incorporate:\n"
                        f"{json.dumps(agent_results, indent=2, default=str)}"
                    ),
                }
            ],
        )
        content = response.content[0].text

        # Extract figure and table suggestions from the content
        figures: list[dict[str, str]] = []
        tables: list[dict[str, str]] = []

        import re

        for match in re.finditer(r"\[Figure \d+:\s*(.+?)\]", content):
            figures.append({"caption": match.group(1), "placeholder": match.group(0)})

        for match in re.finditer(r"\[Table \d+:\s*(.+?)\]", content):
            tables.append({"caption": match.group(1), "placeholder": match.group(0)})

        return {
            "title": title,
            "content": content,
            "figures": figures,
            "tables": tables,
        }

    except Exception as exc:
        logger.error(
            "report_generation.generate_section.error",
            title=title,
            error=str(exc),
        )
        return {
            "title": title,
            "content": f"*Section generation failed: {exc}*",
            "figures": [],
            "tables": [],
        }


def format_citation(
    citation_data: dict[str, Any],
    index: int,
) -> str:
    """Format a single citation in Vancouver style.

    Args:
        citation_data: Raw citation data with authors, title, journal, date,
            doi, pmid keys.
        index: Citation number (1-based).

    Returns:
        Formatted citation string.
    """
    authors = citation_data.get("authors", "Unknown authors")
    title = citation_data.get("title", "Untitled")
    journal = citation_data.get("journal", "Unknown journal")
    date = citation_data.get("date", "")
    year = date[:4] if date and len(date) >= 4 else "n.d."
    doi = citation_data.get("doi", "")
    pmid = citation_data.get("pmid", "")

    # Truncate long author lists
    if isinstance(authors, list):
        if len(authors) > 6:
            authors_str = ", ".join(authors[:3]) + ", et al"
        else:
            authors_str = ", ".join(authors)
    else:
        authors_str = str(authors)

    citation = f"[{index}] {authors_str}. {title}. {journal}. {year}."
    if doi:
        citation += f" doi:{doi}"
    elif pmid:
        citation += f" PMID:{pmid}"

    return citation


async def render_report(
    markdown_content: str,
    *,
    output_format: str = "pdf",
    template: str = "default",
) -> dict[str, Any]:
    """Render a Markdown report into the requested output format.

    Sends the Markdown content to the report renderer service which
    handles PDF/DOCX conversion with proper formatting, headers, footers,
    and embedded figures.

    Args:
        markdown_content: Complete report in Markdown format.
        output_format: Target format — pdf, docx, or markdown.
        template: Template name for styling.

    Returns:
        Dict with ``format``, ``url`` (download URL for the rendered file),
        ``size_bytes``, and ``page_count``.
    """
    if output_format == "markdown":
        return {
            "format": "markdown",
            "content": markdown_content,
            "size_bytes": len(markdown_content.encode("utf-8")),
            "page_count": markdown_content.count("\n# ") + 1,
        }

    logger.info(
        "report_generation.render_report",
        output_format=output_format,
        content_length=len(markdown_content),
    )

    payload = {
        "content": markdown_content,
        "format": output_format,
        "template": template,
    }

    async with httpx.AsyncClient(
        base_url=REPORT_RENDERER_URL, timeout=_RENDER_TIMEOUT
    ) as client:
        response = await client.post("/api/v1/render", json=payload)
        response.raise_for_status()
        data: dict[str, Any] = response.json()

    logger.info(
        "report_generation.render_report.done",
        format=output_format,
        url=data.get("url"),
    )
    return data
