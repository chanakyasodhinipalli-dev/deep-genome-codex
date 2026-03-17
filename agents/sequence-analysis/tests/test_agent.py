"""Tests for the Sequence Analysis Agent."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sequence_analysis.agent import (
    annotate,
    determine_analyses,
    run_blast,
    run_hmmer,
    run_similarity,
    summarize,
    validate_input,
)
from sequence_analysis.state import SequenceAnalysisState


def _base_state(**overrides: Any) -> SequenceAnalysisState:
    defaults: SequenceAnalysisState = {
        "sequence": "MKWVTFISLLFLFSSAYSRGVFRRDAHKSEVAHRFKDLGEENFKALVLIA",
        "sequence_type": "protein",
        "analysis_type": "full",
        "parameters": {},
        "blast_results": None,
        "hmmer_results": None,
        "similarity_results": None,
        "annotations": None,
        "summary": "",
        "status": "validating",
        "error": None,
        "messages": [],
    }
    defaults.update(overrides)  # type: ignore[typeddict-item]
    return defaults


class TestValidateInput:
    @pytest.mark.asyncio
    async def test_valid_protein_sequence(self) -> None:
        state = _base_state()
        result = await validate_input(state)
        assert result["status"] == "analyzing"
        assert result["sequence_type"] == "protein"

    @pytest.mark.asyncio
    async def test_empty_sequence(self) -> None:
        state = _base_state(sequence="")
        result = await validate_input(state)
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_autodetect_dna(self) -> None:
        state = _base_state(
            sequence="ATCGATCGATCGATCG",
            sequence_type="",
        )
        result = await validate_input(state)
        assert result["sequence_type"] == "dna"
        assert result["status"] == "analyzing"

    @pytest.mark.asyncio
    async def test_invalid_characters(self) -> None:
        state = _base_state(sequence="ATCG1234ZZZZ", sequence_type="dna")
        result = await validate_input(state)
        assert result["status"] == "error"


class TestDetermineAnalyses:
    @patch("sequence_analysis.agent._client")
    def test_explicit_analysis_type(self, mock_client: MagicMock) -> None:
        state = _base_state(analysis_type="blast")
        result = determine_analyses(state)
        assert result["parameters"]["selected_analyses"] == ["blast"]
        mock_client.messages.create.assert_not_called()

    @patch("sequence_analysis.agent._client")
    def test_full_analysis_with_llm(self, mock_client: MagicMock) -> None:
        plan = {
            "analyses": ["blast", "hmmer"],
            "blast_program": "blastp",
            "blast_database": "swissprot",
            "evalue_threshold": 1e-10,
        }
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(analysis_type="full")
        result = determine_analyses(state)

        assert "blast" in result["parameters"]["selected_analyses"]
        assert "hmmer" in result["parameters"]["selected_analyses"]
        assert result["parameters"]["blast_program"] == "blastp"

    @patch("sequence_analysis.agent._client")
    def test_fallback_on_llm_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(analysis_type="full", sequence_type="protein")
        result = determine_analyses(state)

        assert "blast" in result["parameters"]["selected_analyses"]
        assert "hmmer" in result["parameters"]["selected_analyses"]


class TestRunBlast:
    @pytest.mark.asyncio
    @patch("sequence_analysis.agent.blast_search", new_callable=AsyncMock)
    async def test_blast_runs_when_selected(self, mock_blast: AsyncMock) -> None:
        mock_blast.return_value = {
            "hits": [{"id": "P38398", "evalue": 1e-50, "identity": 99.5}],
            "statistics": {"db_size": 1000000},
        }
        state = _base_state(parameters={"selected_analyses": ["blast"]})
        result = await run_blast(state)
        assert result["blast_results"]["hits"][0]["id"] == "P38398"
        mock_blast.assert_called_once()

    @pytest.mark.asyncio
    async def test_blast_skipped_when_not_selected(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["hmmer"]})
        result = await run_blast(state)
        assert "blast_results" not in result

    @pytest.mark.asyncio
    @patch("sequence_analysis.agent.blast_search", new_callable=AsyncMock)
    async def test_blast_handles_error(self, mock_blast: AsyncMock) -> None:
        mock_blast.side_effect = RuntimeError("Timeout")
        state = _base_state(parameters={"selected_analyses": ["blast"]})
        result = await run_blast(state)
        assert result["blast_results"]["error"] == "Timeout"


class TestRunHmmer:
    @pytest.mark.asyncio
    @patch("sequence_analysis.agent.hmmer_search", new_callable=AsyncMock)
    async def test_hmmer_runs_when_selected(self, mock_hmmer: AsyncMock) -> None:
        mock_hmmer.return_value = {
            "domains": [
                {"name": "Kinase", "accession": "PF00069", "evalue": 1e-30}
            ],
        }
        state = _base_state(parameters={"selected_analyses": ["hmmer"]})
        result = await run_hmmer(state)
        assert result["hmmer_results"]["domains"][0]["name"] == "Kinase"

    @pytest.mark.asyncio
    async def test_hmmer_skipped_when_not_selected(self) -> None:
        state = _base_state(parameters={"selected_analyses": ["blast"]})
        result = await run_hmmer(state)
        assert "hmmer_results" not in result


class TestRunSimilarity:
    @pytest.mark.asyncio
    async def test_similarity_skipped_single_sequence(self) -> None:
        state = _base_state(
            parameters={"selected_analyses": ["similarity"]},
            sequence="MKWVTFISLLFLFSSAYS",
        )
        result = await run_similarity(state)
        assert result["similarity_results"]["error"] is not None

    @pytest.mark.asyncio
    @patch("sequence_analysis.agent.similarity_search", new_callable=AsyncMock)
    async def test_similarity_with_fasta_input(
        self, mock_sim: AsyncMock
    ) -> None:
        mock_sim.return_value = {
            "method": "clustalo",
            "sequence_count": 2,
            "avg_identity": 85.3,
        }
        fasta = ">seq1\nMKWVTFISL\n>seq2\nMKWVAFISL"
        state = _base_state(
            sequence=fasta,
            parameters={"selected_analyses": ["similarity"]},
        )
        result = await run_similarity(state)
        assert result["similarity_results"]["avg_identity"] == 85.3


class TestAnnotate:
    def test_annotate_extracts_from_blast_and_hmmer(self) -> None:
        state = _base_state(
            blast_results={
                "hits": [
                    {
                        "accession": "P38398",
                        "description": "BRCA1",
                        "identity": 99.5,
                        "evalue": 1e-50,
                        "organism": "Homo sapiens",
                    }
                ]
            },
            hmmer_results={
                "domains": [
                    {
                        "name": "BRCT",
                        "accession": "PF00533",
                        "description": "BRCA1 C-terminal domain",
                        "evalue": 1e-20,
                        "env_from": 1650,
                        "env_to": 1750,
                    }
                ]
            },
        )
        result = annotate(state)
        assert len(result["annotations"]["top_homologs"]) == 1
        assert result["annotations"]["top_homologs"][0]["accession"] == "P38398"
        assert result["annotations"]["domains"][0]["name"] == "BRCT"

    def test_annotate_handles_no_results(self) -> None:
        state = _base_state()
        result = annotate(state)
        assert result["annotations"] == {}


class TestSummarize:
    @patch("sequence_analysis.agent._client")
    def test_summarize_generates_text(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="## Overview\nBRCA1 is a tumor suppressor.")]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            blast_results={"hits": [{"id": "P38398"}]},
            annotations={"top_homologs": [{"accession": "P38398"}]},
        )
        result = summarize(state)
        assert result["status"] == "complete"
        assert "BRCA1" in result["summary"]

    @patch("sequence_analysis.agent._client")
    def test_summarize_handles_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota")
        state = _base_state(blast_results={"hits": []})
        result = summarize(state)
        assert result["status"] == "error"
