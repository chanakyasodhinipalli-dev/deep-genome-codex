"""Tool implementation functions for data vault MCP server.

Provides per-tenant data access through Qdrant vector search (for semantic search)
and PostgreSQL (for structured dataset records and statistics). All queries are
scoped by org_id to enforce tenant isolation.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
)

from .schemas import (
    DatasetRecord,
    DatasetRecords,
    DatasetRecordsInput,
    DatasetStats,
    DatasetStatsInput,
    SequenceStats,
    TenantSearchInput,
    TenantSearchResult,
    TenantSearchResults,
)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "tenant_data")
EMBEDDING_SERVICE_URL = os.getenv("EMBEDDING_SERVICE_URL", "http://localhost:8080/embed")
PG_DSN = os.getenv("DATABASE_URL", "postgresql://dgr:dgr@localhost:5432/dgr")

_HTTP_TIMEOUT = 30.0


async def _get_qdrant_client() -> AsyncQdrantClient:
    """Create an async Qdrant client."""
    return AsyncQdrantClient(url=QDRANT_URL, timeout=_HTTP_TIMEOUT)


async def _embed_text(text: str) -> list[float]:
    """Get embedding vector for a text query via the embedding service.

    The embedding service wraps ESM-2 for protein sequences and a general
    text embedding model for natural language queries.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            EMBEDDING_SERVICE_URL,
            json={"text": text, "model": "auto"},
        )
        resp.raise_for_status()
        data = resp.json()
    return data["embedding"]


# ── Tenant data search ──────────────────────────────────────────────────────

async def search_tenant_data(params: TenantSearchInput) -> TenantSearchResults:
    """Search tenant's uploaded data via Qdrant vector search with tenant filtering.

    Embeds the query text, then performs approximate nearest neighbor search
    in Qdrant with a payload filter on org_id to enforce tenant isolation.
    Optionally restricts search to specific dataset_ids.
    """
    # Get query embedding
    query_vector = await _embed_text(params.query)

    # Build Qdrant filter for tenant isolation
    must_conditions = [
        FieldCondition(key="org_id", match=MatchValue(value=params.org_id))
    ]

    if params.dataset_ids:
        must_conditions.append(
            FieldCondition(key="dataset_id", match=MatchAny(any=params.dataset_ids))
        )

    search_filter = Filter(must=must_conditions)

    # Execute vector search
    qdrant = await _get_qdrant_client()
    try:
        search_results = await qdrant.search(
            collection_name=QDRANT_COLLECTION,
            query_vector=query_vector,
            query_filter=search_filter,
            limit=params.top_k,
            with_payload=True,
            score_threshold=0.0,
        )
    finally:
        await qdrant.close()

    results: list[TenantSearchResult] = []
    for point in search_results:
        payload = point.payload or {}
        content = payload.get("content", "")
        content_preview = content[:500] if isinstance(content, str) else str(content)[:500]

        # Extract metadata (everything except internal fields)
        metadata = {
            k: v for k, v in payload.items()
            if k not in ("org_id", "dataset_id", "content", "record_id")
        }

        results.append(TenantSearchResult(
            record_id=payload.get("record_id", str(point.id)),
            dataset_id=payload.get("dataset_id", ""),
            content_preview=content_preview,
            similarity_score=round(max(0.0, min(1.0, point.score)), 4),
            metadata=metadata,
        ))

    return TenantSearchResults(
        query=params.query,
        org_id=params.org_id,
        results=results,
    )


# ── Dataset records ─────────────────────────────────────────────────────────

async def get_dataset_records(params: DatasetRecordsInput) -> DatasetRecords:
    """Retrieve paginated records from a tenant's dataset.

    Queries PostgreSQL with RLS-enforced tenant isolation. The org_id is passed
    as a query parameter and checked against the dataset's owner.
    """
    import asyncpg

    conn = await asyncpg.connect(PG_DSN)
    try:
        # Verify dataset belongs to org
        ownership = await conn.fetchrow(
            """
            SELECT id, org_id FROM datasets
            WHERE id = $1 AND org_id = $2
            """,
            params.dataset_id,
            params.org_id,
        )

        if not ownership:
            raise PermissionError(
                f"Dataset '{params.dataset_id}' not found or not owned by org '{params.org_id}'."
            )

        # Get total count
        total = await conn.fetchval(
            """
            SELECT COUNT(*) FROM dataset_records
            WHERE dataset_id = $1
            """,
            params.dataset_id,
        )

        # Get paginated records
        offset = (params.page - 1) * params.page_size
        rows = await conn.fetch(
            """
            SELECT id, content, metadata
            FROM dataset_records
            WHERE dataset_id = $1
            ORDER BY id
            LIMIT $2 OFFSET $3
            """,
            params.dataset_id,
            params.page_size,
            offset,
        )
    finally:
        await conn.close()

    records = []
    for row in rows:
        import json
        metadata = row["metadata"]
        if isinstance(metadata, str):
            metadata = json.loads(metadata)
        elif metadata is None:
            metadata = {}

        records.append(DatasetRecord(
            id=str(row["id"]),
            content=row["content"],
            metadata=metadata,
        ))

    return DatasetRecords(
        dataset_id=params.dataset_id,
        records=records,
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


# ── Dataset statistics ──────────────────────────────────────────────────────

async def get_dataset_statistics(params: DatasetStatsInput) -> DatasetStats:
    """Return statistics about a dataset (record count, sequence lengths, organisms).

    Queries PostgreSQL for aggregate statistics. All queries are scoped by org_id
    to enforce tenant isolation.
    """
    import asyncpg

    conn = await asyncpg.connect(PG_DSN)
    try:
        # Verify ownership and get dataset metadata
        dataset = await conn.fetchrow(
            """
            SELECT id, org_id, format, created_at, total_size_bytes
            FROM datasets
            WHERE id = $1 AND org_id = $2
            """,
            params.dataset_id,
            params.org_id,
        )

        if not dataset:
            raise PermissionError(
                f"Dataset '{params.dataset_id}' not found or not owned by org '{params.org_id}'."
            )

        # Get record count
        record_count = await conn.fetchval(
            "SELECT COUNT(*) FROM dataset_records WHERE dataset_id = $1",
            params.dataset_id,
        )

        # Get sequence length statistics
        length_stats = await conn.fetchrow(
            """
            SELECT
                COALESCE(MIN(LENGTH(content)), 0) AS min_length,
                COALESCE(MAX(LENGTH(content)), 0) AS max_length,
                COALESCE(AVG(LENGTH(content)), 0) AS mean_length
            FROM dataset_records
            WHERE dataset_id = $1
            """,
            params.dataset_id,
        )

        # Get organism breakdown from metadata
        organism_rows = await conn.fetch(
            """
            SELECT
                metadata->>'organism' AS organism,
                COUNT(*) AS cnt
            FROM dataset_records
            WHERE dataset_id = $1
              AND metadata->>'organism' IS NOT NULL
            GROUP BY metadata->>'organism'
            ORDER BY cnt DESC
            LIMIT 50
            """,
            params.dataset_id,
        )
    finally:
        await conn.close()

    organism_counts = {
        row["organism"]: int(row["cnt"])
        for row in organism_rows
        if row["organism"]
    }

    created_at = dataset["created_at"]
    if created_at and not created_at.tzinfo:
        created_at = created_at.replace(tzinfo=timezone.utc)

    return DatasetStats(
        dataset_id=params.dataset_id,
        org_id=params.org_id,
        record_count=record_count,
        total_size_bytes=int(dataset["total_size_bytes"] or 0),
        format=dataset["format"] or "",
        created_at=created_at,
        sequence_stats=SequenceStats(
            min_length=int(length_stats["min_length"]),
            max_length=int(length_stats["max_length"]),
            mean_length=round(float(length_stats["mean_length"]), 2),
        ),
        organism_counts=organism_counts,
    )
