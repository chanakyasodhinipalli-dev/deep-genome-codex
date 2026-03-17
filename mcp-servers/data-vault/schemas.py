"""Input/output Pydantic models for data vault tools."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


# ── Tenant search ───────────────────────────────────────────────────────────

class TenantSearchInput(BaseModel):
    query: str = Field(..., min_length=1, description="Search query (natural language or sequence)")
    org_id: str = Field(..., min_length=1, description="Organization/tenant identifier")
    dataset_ids: list[str] | None = Field(
        None,
        description="Optional list of dataset IDs to restrict search to",
    )
    top_k: int = Field(10, ge=1, le=100, description="Number of top results to return")


class TenantSearchResult(BaseModel):
    record_id: str
    dataset_id: str
    content_preview: str = Field("", description="First ~500 chars of content")
    similarity_score: float = Field(..., ge=0, le=1)
    metadata: dict = Field(default_factory=dict)


class TenantSearchResults(BaseModel):
    query: str
    org_id: str
    results: list[TenantSearchResult]


# ── Dataset records ─────────────────────────────────────────────────────────

class DatasetRecordsInput(BaseModel):
    dataset_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)
    page: int = Field(1, ge=1, description="Page number (1-based)")
    page_size: int = Field(50, ge=1, le=500, description="Records per page")


class DatasetRecord(BaseModel):
    id: str
    content: str
    metadata: dict = Field(default_factory=dict)


class DatasetRecords(BaseModel):
    dataset_id: str
    records: list[DatasetRecord]
    page: int
    page_size: int
    total: int


# ── Dataset statistics ──────────────────────────────────────────────────────

class DatasetStatsInput(BaseModel):
    dataset_id: str = Field(..., min_length=1)
    org_id: str = Field(..., min_length=1)


class SequenceStats(BaseModel):
    min_length: int = Field(0, ge=0)
    max_length: int = Field(0, ge=0)
    mean_length: float = Field(0, ge=0)


class DatasetStats(BaseModel):
    dataset_id: str
    org_id: str
    record_count: int = Field(0, ge=0)
    total_size_bytes: int = Field(0, ge=0)
    format: str = Field("", description="Data format (e.g. fasta, vcf, csv)")
    created_at: datetime | None = None
    sequence_stats: SequenceStats = Field(default_factory=SequenceStats)
    organism_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Count of records per organism",
    )
