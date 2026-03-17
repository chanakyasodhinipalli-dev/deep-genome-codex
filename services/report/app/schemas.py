"""Pydantic v2 schemas for the report service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ReportFormat(str, Enum):
    """Supported report export formats."""

    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    HTML = "html"


class ReportStatus(str, Enum):
    """Report generation statuses."""

    DRAFT = "draft"
    GENERATING = "generating"
    COMPLETE = "complete"
    ERROR = "error"


class ReportTemplate(str, Enum):
    """Available report templates."""

    DEFAULT = "default"
    STANDARD = "standard"
    PUBLICATION = "publication"
    EXECUTIVE = "executive"
    TECHNICAL = "technical"


# ── Report creation ──────────────────────────────────────────────────


class ReportCreateRequest(BaseModel):
    """Create a new report, optionally from workflow results."""

    org_id: uuid.UUID
    project_id: uuid.UUID
    workflow_id: uuid.UUID | None = None
    title: str = Field(..., min_length=1, max_length=500)
    format: ReportFormat = ReportFormat.MARKDOWN
    template: ReportTemplate = ReportTemplate.STANDARD
    include_figures: bool = True
    include_raw_data: bool = False
    include_methodology: bool = True
    custom_sections: list[str] = Field(
        default_factory=list,
        description="Additional custom section titles to include",
    )
    audience: str = Field(
        default="scientific",
        description="Target audience: scientific, executive, technical",
    )


# ── Report sections ─────────────────────────────────────────────────


class ReportFigure(BaseModel):
    """A figure in the report."""

    caption: str
    image_url: str | None = None
    alt_text: str | None = None
    source: str | None = None


class ReportTable(BaseModel):
    """A table in the report."""

    caption: str
    headers: list[str]
    rows: list[list[str]]
    footnotes: list[str] = Field(default_factory=list)


class ReportSection(BaseModel):
    """A section within a report."""

    title: str
    content: str
    order: int
    section_type: str = Field(
        default="text",
        description="Section type: text, figure, table, citation",
    )
    figures: list[ReportFigure] | None = None
    tables: list[ReportTable] | None = None


class ReportCitation(BaseModel):
    """A citation / reference entry."""

    key: str
    authors: str
    title: str
    journal: str | None = None
    year: int | None = None
    doi: str | None = None
    url: str | None = None


# ── Report response ─────────────────────────────────────────────────


class ReportResponse(BaseModel):
    """Report metadata and content."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    workflow_id: uuid.UUID | None = None
    title: str
    template: str
    format: str
    content: str | None = None
    sections: list[ReportSection] | None = None
    figures: list[ReportFigure] = Field(default_factory=list)
    tables: list[ReportTable] = Field(default_factory=list)
    citations: list[ReportCitation] = Field(default_factory=list)
    s3_key: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class ReportSummary(BaseModel):
    """Report list item without full content."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    workflow_id: uuid.UUID | None = None
    title: str
    template: str
    format: str
    status: str
    created_at: datetime
    updated_at: datetime


class ReportListResponse(BaseModel):
    """Paginated list of reports."""

    items: list[ReportSummary]
    total: int
    page: int = 1
    page_size: int = 20


class ReportGenerateRequest(BaseModel):
    """Trigger AI report generation for an existing report."""

    report_id: uuid.UUID


class ReportExportRequest(BaseModel):
    """Export a report to a specific format."""

    format: ReportFormat = ReportFormat.PDF


class ReportExportResponse(BaseModel):
    """Presigned URL for report download."""

    report_id: uuid.UUID
    download_url: str
    filename: str
    format: ReportFormat
    size_bytes: int | None = None
    expires_in_seconds: int = 3600


class ReportSectionUpdateRequest(BaseModel):
    """Update a single section in a report."""

    section_index: int = Field(..., ge=0)
    title: str | None = None
    content: str | None = None


class ReportUpdateRequest(BaseModel):
    """Update report title or content."""

    title: str | None = None
    content: str | None = None
    sections: list[ReportSection] | None = None


class ReportDeleteResponse(BaseModel):
    """Confirmation of report deletion."""

    message: str = "Report deleted"
    report_id: uuid.UUID
