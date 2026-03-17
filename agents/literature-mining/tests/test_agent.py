"""Tests for the Literature Mining Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from literature_mining.agent import (
    extract_associations,
    formulate_queries,
    rank_papers,
    search_literature,
    synthesize_evidence,
)
from literature_mining.state import LiteratureMiningState


def _base_state(**overrides: Any) -> LiteratureMiningState:
    defaults: LiteratureMiningState = {
        "query": "BRCA1 role in DNA damage repair mechanisms",
        "databases": ["pubmed", "biorxiv"],
        "papers": [],
        "gene_associations": [],
        "evidence_summary": "",
        "citations": [],
        "status": "formulating",
        "error": None,
        "messages": [],
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


def _sample_papers() -> list[dict[str, Any]]:
    return [
        {
            "pmid": "12345678",
            "title": "BRCA1 and homologous recombination repair",
            "authors": "Smith J, Doe A",
            "abstract": "BRCA1 is essential for homologous recombination DNA repair.",
            "journal": "Nature",
            "date": "2024-01-15",
            "doi": "10.1038/s12345",
            "source": "pubmed",
        },
        {
            "pmid": "87654321",
            "title": "TP53 and BRCA1 crosstalk in cancer",
            "authors": "Johnson B, Lee C",
            "abstract": "TP53 and BRCA1 interact to regulate cell cycle checkpoints.",
            "journal": "Cell",
            "date": "2023-06-20",
            "doi": "10.1016/j.cell.2023.001",
            "source": "pubmed",
        },
    ]


class TestFormulateQueries:
    @patch("literature_mining.agent._client")
    def test_successful_formulation(self, mock_client: MagicMock) -> None:
        plan = {
            "pubmed_query": "BRCA1[Gene] AND DNA repair[MeSH]",
            "biorxiv_query": "BRCA1 DNA repair",
            "max_results": 50,
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state()
        result = formulate_queries(state)
        assert result["status"] == "searching"

    def test_empty_query(self) -> None:
        state = _base_state(query="")
        result = formulate_queries(state)
        assert result["status"] == "error"

    @patch("literature_mining.agent._client")
    def test_fallback_on_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API error")
        state = _base_state()
        result = formulate_queries(state)
        assert result["status"] == "searching"


class TestSearchLiterature:
    @pytest.mark.asyncio
    @patch("literature_mining.agent.search_biorxiv", new_callable=AsyncMock)
    @patch("literature_mining.agent.search_pubmed", new_callable=AsyncMock)
    async def test_successful_search(
        self, mock_pubmed: AsyncMock, mock_biorxiv: AsyncMock
    ) -> None:
        mock_pubmed.return_value = {"papers": _sample_papers(), "total_count": 2}
        mock_biorxiv.return_value = {"papers": [], "total_count": 0}

        search_plan = json.dumps({
            "pubmed_query": "BRCA1 DNA repair",
            "biorxiv_query": "BRCA1 DNA repair",
            "max_results": 50,
        })
        state = _base_state(
            messages=[{"role": "system", "content": search_plan}]
        )
        result = await search_literature(state)

        assert len(result["papers"]) == 2
        assert result["status"] == "ranking"

    @pytest.mark.asyncio
    @patch("literature_mining.agent.search_biorxiv", new_callable=AsyncMock)
    @patch("literature_mining.agent.search_pubmed", new_callable=AsyncMock)
    async def test_no_papers_found(
        self, mock_pubmed: AsyncMock, mock_biorxiv: AsyncMock
    ) -> None:
        mock_pubmed.return_value = {"papers": [], "total_count": 0}
        mock_biorxiv.return_value = {"papers": [], "total_count": 0}

        state = _base_state(messages=[])
        result = await search_literature(state)

        assert result["status"] == "error"

    @pytest.mark.asyncio
    @patch("literature_mining.agent.search_biorxiv", new_callable=AsyncMock)
    @patch("literature_mining.agent.search_pubmed", new_callable=AsyncMock)
    async def test_partial_failure(
        self, mock_pubmed: AsyncMock, mock_biorxiv: AsyncMock
    ) -> None:
        mock_pubmed.return_value = {"papers": _sample_papers()[:1]}
        mock_biorxiv.side_effect = RuntimeError("timeout")

        state = _base_state(messages=[])
        result = await search_literature(state)

        assert len(result["papers"]) == 1
        assert result["status"] == "ranking"


class TestRankPapers:
    @patch("literature_mining.agent._client")
    def test_successful_ranking(self, mock_client: MagicMock) -> None:
        ranking = {"ranked_indices": [1, 0], "top_5_justifications": []}
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(ranking))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(papers=_sample_papers())
        result = rank_papers(state)

        assert result["status"] == "extracting"
        # Paper at index 1 should now be first
        assert result["papers"][0]["pmid"] == "87654321"

    def test_empty_papers(self) -> None:
        state = _base_state(papers=[])
        result = rank_papers(state)
        assert result["status"] == "extracting"


class TestExtractAssociations:
    @pytest.mark.asyncio
    @patch(
        "literature_mining.agent.extract_gene_associations",
        new_callable=AsyncMock,
    )
    async def test_mcp_extraction(self, mock_extract: AsyncMock) -> None:
        mock_extract.return_value = {
            "associations": [
                {
                    "gene": "BRCA1",
                    "association_type": "gene-disease",
                    "target": "breast cancer",
                    "evidence_level": "strong",
                }
            ]
        }

        state = _base_state(papers=_sample_papers())
        result = await extract_associations(state)

        assert len(result["gene_associations"]) == 1
        assert result["gene_associations"][0]["gene"] == "BRCA1"

    @pytest.mark.asyncio
    async def test_no_papers(self) -> None:
        state = _base_state(papers=[])
        result = await extract_associations(state)
        assert result["gene_associations"] == []


class TestSynthesizeEvidence:
    @patch("literature_mining.agent._client")
    def test_successful_synthesis(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text="## Key Findings\nBRCA1 is essential for HR repair [1].")
        ]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            papers=_sample_papers(),
            gene_associations=[
                {"gene": "BRCA1", "target": "breast cancer"}
            ],
        )
        result = synthesize_evidence(state)

        assert result["status"] == "complete"
        assert "BRCA1" in result["evidence_summary"]
        assert len(result["citations"]) == 2

    @patch("literature_mining.agent._client")
    def test_synthesis_fallback(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(papers=_sample_papers())
        result = synthesize_evidence(state)
        assert result["status"] == "complete"
        assert "2 papers" in result["evidence_summary"]
