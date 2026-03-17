"""Tests for data-vault MCP server tools with mocked dependencies."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import respx
from httpx import Response

from ..schemas import (
    DatasetRecordsInput,
    DatasetStatsInput,
    TenantSearchInput,
)
from ..tools import (
    get_dataset_records,
    get_dataset_statistics,
    search_tenant_data,
)

EMBEDDING_SERVICE_URL = "http://localhost:8080/embed"


def _make_qdrant_point(
    point_id: int,
    score: float,
    record_id: str,
    dataset_id: str,
    org_id: str,
    content: str,
    **extra_metadata,
) -> MagicMock:
    """Create a mock Qdrant ScoredPoint."""
    point = MagicMock()
    point.id = point_id
    point.score = score
    point.payload = {
        "record_id": record_id,
        "dataset_id": dataset_id,
        "org_id": org_id,
        "content": content,
        **extra_metadata,
    }
    return point


@pytest.mark.asyncio
@respx.mock
async def test_search_tenant_data():
    """Test tenant data search with mocked Qdrant and embedding service."""
    # Mock embedding service
    respx.post(EMBEDDING_SERVICE_URL).mock(
        return_value=Response(200, json={"embedding": [0.1] * 384})
    )

    mock_points = [
        _make_qdrant_point(
            point_id=1,
            score=0.95,
            record_id="rec-001",
            dataset_id="ds-001",
            org_id="org-123",
            content="MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQ",
            organism="Homo sapiens",
        ),
        _make_qdrant_point(
            point_id=2,
            score=0.82,
            record_id="rec-002",
            dataset_id="ds-001",
            org_id="org-123",
            content="MKFLILLFNILCLFPVLAADNHGVSAMKKVLITKPDGTRLS",
            organism="Mus musculus",
        ),
    ]

    mock_qdrant = AsyncMock()
    mock_qdrant.search.return_value = mock_points
    mock_qdrant.close = AsyncMock()

    with patch("mcp-servers.data-vault.tools._get_qdrant_client".replace("-", "_"), return_value=mock_qdrant):
        # Need to patch by module path — use importlib-style
        pass

    # Patch at the module level using the actual import path
    import importlib
    import sys

    # Direct patching approach
    from .. import tools as vault_tools

    original_get_client = vault_tools._get_qdrant_client
    vault_tools._get_qdrant_client = AsyncMock(return_value=mock_qdrant)

    try:
        params = TenantSearchInput(
            query="protein kinase sequence",
            org_id="org-123",
            dataset_ids=["ds-001"],
            top_k=10,
        )
        result = await search_tenant_data(params)

        assert result.org_id == "org-123"
        assert len(result.results) == 2
        assert result.results[0].record_id == "rec-001"
        assert result.results[0].similarity_score == 0.95
        assert result.results[0].dataset_id == "ds-001"
        assert "MKTAYIAK" in result.results[0].content_preview
        assert result.results[1].similarity_score == 0.82

        # Verify Qdrant was called with tenant filter
        search_call = mock_qdrant.search.call_args
        assert search_call is not None
        used_filter = search_call.kwargs.get("query_filter") or search_call[1].get("query_filter")
        assert used_filter is not None
    finally:
        vault_tools._get_qdrant_client = original_get_client


@pytest.mark.asyncio
@respx.mock
async def test_search_tenant_data_empty_results():
    """Test tenant data search when no results match."""
    respx.post(EMBEDDING_SERVICE_URL).mock(
        return_value=Response(200, json={"embedding": [0.0] * 384})
    )

    mock_qdrant = AsyncMock()
    mock_qdrant.search.return_value = []
    mock_qdrant.close = AsyncMock()

    from .. import tools as vault_tools

    original_get_client = vault_tools._get_qdrant_client
    vault_tools._get_qdrant_client = AsyncMock(return_value=mock_qdrant)

    try:
        params = TenantSearchInput(
            query="nonexistent data",
            org_id="org-999",
            top_k=5,
        )
        result = await search_tenant_data(params)

        assert result.org_id == "org-999"
        assert len(result.results) == 0
    finally:
        vault_tools._get_qdrant_client = original_get_client


@pytest.mark.asyncio
async def test_get_dataset_records():
    """Test dataset record retrieval with mocked PostgreSQL."""
    mock_conn = AsyncMock()
    mock_conn.fetchrow.return_value = {"id": "ds-001", "org_id": "org-123"}
    mock_conn.fetchval.return_value = 2
    mock_conn.fetch.return_value = [
        {"id": "rec-001", "content": "MKTAYIAK...", "metadata": '{"organism": "Homo sapiens"}'},
        {"id": "rec-002", "content": "MKFLILLF...", "metadata": '{"organism": "Mus musculus"}'},
    ]
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", return_value=mock_conn):
        params = DatasetRecordsInput(
            dataset_id="ds-001",
            org_id="org-123",
            page=1,
            page_size=50,
        )
        result = await get_dataset_records(params)

    assert result.dataset_id == "ds-001"
    assert result.total == 2
    assert result.page == 1
    assert len(result.records) == 2
    assert result.records[0].id == "rec-001"
    assert result.records[0].metadata["organism"] == "Homo sapiens"


@pytest.mark.asyncio
async def test_get_dataset_records_unauthorized():
    """Test that unauthorized org_id is rejected."""
    mock_conn = AsyncMock()
    mock_conn.fetchrow.return_value = None  # No matching dataset
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", return_value=mock_conn):
        params = DatasetRecordsInput(
            dataset_id="ds-001",
            org_id="wrong-org",
            page=1,
            page_size=50,
        )
        with pytest.raises(PermissionError, match="not found or not owned"):
            await get_dataset_records(params)


@pytest.mark.asyncio
async def test_get_dataset_statistics():
    """Test dataset statistics retrieval with mocked PostgreSQL."""
    mock_conn = AsyncMock()
    mock_conn.fetchrow.side_effect = [
        # First call: dataset metadata
        {
            "id": "ds-001",
            "org_id": "org-123",
            "format": "fasta",
            "created_at": datetime(2024, 6, 15, 10, 30, 0, tzinfo=timezone.utc),
            "total_size_bytes": 1048576,
        },
        # Third call: length stats
        {
            "min_length": 50,
            "max_length": 2500,
            "mean_length": 350.75,
        },
    ]
    mock_conn.fetchval.return_value = 1500  # record count
    mock_conn.fetch.return_value = [
        {"organism": "Homo sapiens", "cnt": 1200},
        {"organism": "Mus musculus", "cnt": 300},
    ]
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", return_value=mock_conn):
        params = DatasetStatsInput(dataset_id="ds-001", org_id="org-123")
        result = await get_dataset_statistics(params)

    assert result.dataset_id == "ds-001"
    assert result.org_id == "org-123"
    assert result.record_count == 1500
    assert result.total_size_bytes == 1048576
    assert result.format == "fasta"
    assert result.sequence_stats.min_length == 50
    assert result.sequence_stats.max_length == 2500
    assert result.sequence_stats.mean_length == 350.75
    assert result.organism_counts["Homo sapiens"] == 1200
    assert result.organism_counts["Mus musculus"] == 300


@pytest.mark.asyncio
async def test_get_dataset_statistics_unauthorized():
    """Test that statistics query rejects wrong org_id."""
    mock_conn = AsyncMock()
    mock_conn.fetchrow.return_value = None
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", return_value=mock_conn):
        params = DatasetStatsInput(dataset_id="ds-001", org_id="wrong-org")
        with pytest.raises(PermissionError, match="not found or not owned"):
            await get_dataset_statistics(params)
