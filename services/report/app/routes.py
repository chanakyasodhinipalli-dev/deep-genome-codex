"""Report service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    ReportCreateRequest,
    ReportDeleteResponse,
    ReportExportRequest,
    ReportExportResponse,
    ReportGenerateRequest,
    ReportListResponse,
    ReportResponse,
    ReportSectionUpdateRequest,
    ReportUpdateRequest,
)
from .service import ReportService

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

_report_service = ReportService(settings)


@router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_report(
    body: ReportCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Create a new report, optionally generating from workflow results."""
    return await _report_service.create_report(body, db)


@router.post("/{report_id}/generate", response_model=ReportResponse)
async def generate_report(
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Trigger AI report generation for an existing draft report."""
    try:
        return await _report_service.generate_report(report_id, db)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        ) from exc


@router.get("", response_model=ReportListResponse)
async def list_reports(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ReportListResponse:
    """List reports for a project."""
    return await _report_service.list_reports(project_id, db, page, page_size)


@router.get("/{report_id}", response_model=ReportResponse)
async def get_report(
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Get report details and content."""
    try:
        return await _report_service.get_report(report_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        ) from exc


@router.put("/{report_id}", response_model=ReportResponse)
async def update_report(
    report_id: uuid.UUID,
    body: ReportUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Update report title, content, or sections."""
    try:
        return await _report_service.update_report(report_id, body, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        ) from exc


@router.patch("/{report_id}/sections", response_model=ReportResponse)
async def update_section(
    report_id: uuid.UUID,
    body: ReportSectionUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Update an individual section within a report."""
    try:
        return await _report_service.update_section(report_id, body, db)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        ) from exc


@router.post("/{report_id}/export", response_model=ReportExportResponse)
async def export_report(
    report_id: uuid.UUID,
    body: ReportExportRequest,
    db: AsyncSession = Depends(get_db),
) -> ReportExportResponse:
    """Export report to PDF, DOCX, Markdown, or HTML."""
    try:
        return await _report_service.export_report(report_id, body, db)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        ) from exc


@router.delete("/{report_id}", response_model=ReportDeleteResponse)
async def delete_report(
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ReportDeleteResponse:
    """Delete a report and its associated files."""
    try:
        return await _report_service.delete_report(report_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        ) from exc
