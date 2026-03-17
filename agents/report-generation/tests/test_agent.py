"""Tests for the Report Generation Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from report_generation.agent import (
    compile_citations,
    format_report,
    gather_results,
    generate_sections,
    plan_sections,
    quality_check,
)
from report_generation.state import ReportGenerationState
from report_generation.tools import format_citation


def _base_state(**overrides: Any) -> ReportGenerationState:
    defaults: ReportGenerationState = {
        "workflow_id": "wf_001",
        "agent_results": {
            "sequence-analysis_0": {
                "hits": [{"id": "P38398", "evalue": 1e-50}],
                "summary": "BRCA1 homologs found",
            },
            "literature-mining_1": {
                "papers": [
                    {
                        "title": "BRCA1 in DNA repair",
                        "authors": "Smith J",
                        "journal": "Nature",
                        "date": "2024-01-15",
                        "doi": "10.1038/s12345",
                    }
                ],
                "citations": [
                    {
                        "title": "BRCA1 in DNA repair",
                        "authors": "Smith J",
                        "journal": "Nature",
                        "date": "2024-01-15",
                        "doi": "10.1038/s12345",
                    }
                ],
            },
        },
        "report_format": "markdown",
        "template": "default",
        "sections": [],
        "figures": [],
        "tables": [],
        "citations": [],
        "final_report": "",
        "status": "gathering",
        "error": None,
        "messages": [],
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestGatherResults:
    @pytest.mark.asyncio
    async def test_preloaded_results(self) -> None:
        state = _base_state()
        result = await gather_results(state)
        assert result["status"] == "planning"

    @pytest.mark.asyncio
    async def test_no_workflow_no_results(self) -> None:
        state = _base_state(workflow_id="", agent_results={})
        result = await gather_results(state)
        assert result["status"] == "error"

    @pytest.mark.asyncio
    @patch(
        "report_generation.agent.get_workflow_results",
        new_callable=AsyncMock,
    )
    async def test_fetch_from_orchestrator(
        self, mock_fetch: AsyncMock
    ) -> None:
        mock_fetch.return_value = {
            "workflow_id": "wf_001",
            "agent_results": {"seq_0": {"hits": []}},
        }
        state = _base_state(agent_results={})
        result = await gather_results(state)
        assert result["status"] == "planning"
        assert "seq_0" in result["agent_results"]

    @pytest.mark.asyncio
    @patch(
        "report_generation.agent.get_workflow_results",
        new_callable=AsyncMock,
    )
    async def test_fetch_failure(self, mock_fetch: AsyncMock) -> None:
        mock_fetch.side_effect = RuntimeError("connection refused")
        state = _base_state(agent_results={})
        result = await gather_results(state)
        assert result["status"] == "error"


class TestPlanSections:
    @patch("report_generation.agent._client")
    def test_successful_planning(self, mock_client: MagicMock) -> None:
        plan = [
            {"title": "Executive Summary", "description": "Overview", "agent_sources": [], "priority": "required"},
            {"title": "Results", "description": "Detailed findings", "agent_sources": ["sequence-analysis_0"], "priority": "required"},
            {"title": "References", "description": "Citations", "agent_sources": [], "priority": "required"},
        ]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state()
        result = plan_sections(state)

        assert result["status"] == "generating"
        assert len(result["sections"]) == 3

    @patch("report_generation.agent._client")
    def test_fallback_planning(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")
        state = _base_state()
        result = plan_sections(state)

        assert result["status"] == "generating"
        assert len(result["sections"]) >= 4  # Default structure


class TestGenerateSections:
    @patch("report_generation.agent.generate_section")
    def test_sections_generated(self, mock_gen: MagicMock) -> None:
        mock_gen.return_value = {
            "title": "Results",
            "content": "## Results\nBRCA1 was identified with high confidence.",
            "figures": [],
            "tables": [],
        }
        state = _base_state(
            sections=[
                {"title": "Results", "description": "Findings", "agent_sources": ["sequence-analysis_0"], "content": ""},
            ]
        )
        result = generate_sections(state)

        assert result["status"] == "compiling"
        assert "BRCA1" in result["sections"][0]["content"]

    @patch("report_generation.agent.generate_section")
    def test_references_section_skipped(self, mock_gen: MagicMock) -> None:
        state = _base_state(
            sections=[
                {"title": "References", "description": "Citations", "agent_sources": [], "content": ""},
            ]
        )
        result = generate_sections(state)
        mock_gen.assert_not_called()


class TestCompileCitations:
    def test_citations_extracted_and_formatted(self) -> None:
        state = _base_state(
            sections=[
                {"title": "Results", "content": "Some results."},
                {"title": "References", "content": ""},
            ]
        )
        result = compile_citations(state)

        assert len(result["citations"]) >= 1
        assert result["citations"][0]["formatted"].startswith("[1]")
        # References section should be updated
        ref_section = [
            s for s in result["sections"] if s["title"] == "References"
        ][0]
        assert "References" in ref_section["content"]

    def test_no_citations_available(self) -> None:
        state = _base_state(
            agent_results={"seq_0": {"hits": []}},
            sections=[{"title": "Results", "content": "Data."}],
        )
        result = compile_citations(state)
        assert result["citations"] == []


class TestFormatCitation:
    def test_basic_citation(self) -> None:
        citation_data = {
            "authors": "Smith J, Doe A",
            "title": "BRCA1 in DNA repair",
            "journal": "Nature",
            "date": "2024-01-15",
            "doi": "10.1038/s12345",
        }
        formatted = format_citation(citation_data, 1)
        assert formatted.startswith("[1]")
        assert "Smith J, Doe A" in formatted
        assert "Nature" in formatted
        assert "doi:10.1038/s12345" in formatted

    def test_many_authors(self) -> None:
        citation_data = {
            "authors": ["A", "B", "C", "D", "E", "F", "G", "H"],
            "title": "Test",
            "journal": "J",
            "date": "2024",
        }
        formatted = format_citation(citation_data, 2)
        assert "et al" in formatted
        assert formatted.startswith("[2]")


class TestFormatReport:
    @pytest.mark.asyncio
    @patch("report_generation.agent.render_report", new_callable=AsyncMock)
    async def test_markdown_format(self, mock_render: AsyncMock) -> None:
        mock_render.return_value = {
            "format": "markdown",
            "content": "# Report",
            "size_bytes": 100,
            "page_count": 1,
        }
        state = _base_state(
            report_format="markdown",
            sections=[
                {"title": "Summary", "content": "## Summary\nFindings here."},
            ],
        )
        result = await format_report(state)

        assert result["status"] == "checking"
        assert "Summary" in result["final_report"]

    @pytest.mark.asyncio
    @patch("report_generation.agent.render_report", new_callable=AsyncMock)
    async def test_render_failure_fallback(
        self, mock_render: AsyncMock
    ) -> None:
        mock_render.side_effect = RuntimeError("renderer down")
        state = _base_state(
            sections=[{"title": "Summary", "content": "Data."}]
        )
        result = await format_report(state)

        assert result["status"] == "checking"
        assert "Summary" in result["final_report"]


class TestQualityCheck:
    @patch("report_generation.agent._client")
    def test_quality_pass(self, mock_client: MagicMock) -> None:
        review = {
            "overall_quality": "high",
            "issues": [],
            "revision_needed": False,
            "summary": "Report is complete and accurate.",
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(review))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(final_report="# Report\nContent here.")
        result = quality_check(state)

        assert result["status"] == "complete"

    @patch("report_generation.agent._client")
    def test_quality_with_critical_issues(
        self, mock_client: MagicMock
    ) -> None:
        review = {
            "overall_quality": "needs_revision",
            "issues": [
                {
                    "section": "Results",
                    "severity": "critical",
                    "issue": "Missing E-values",
                    "suggestion": "Add E-values",
                }
            ],
            "revision_needed": True,
            "summary": "Critical issues found.",
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(review))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(final_report="# Report\nContent here.")
        result = quality_check(state)

        assert result["status"] == "complete"
        assert "Quality Review Notes" in result["final_report"]

    def test_empty_report(self) -> None:
        state = _base_state(final_report="")
        result = quality_check(state)
        assert result["status"] == "error"

    @patch("report_generation.agent._client")
    def test_quality_check_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(final_report="# Report\nContent.")
        result = quality_check(state)
        assert result["status"] == "complete"
