"""Agent orchestrator service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.database import get_db

from .config import settings
from .schemas import (
    WorkflowCreateRequest,
    WorkflowResponse,
    WorkflowResumeRequest,
    WorkflowSummary,
)
from .service import OrchestratorService

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])

_orchestrator_service = OrchestratorService(settings)


@router.post(
    "/workflows",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workflow(
    body: WorkflowCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    """Start a new research workflow."""
    return await _orchestrator_service.create_workflow(body, db)


@router.get("/workflows/{workflow_id}", response_model=WorkflowResponse)
async def get_workflow(
    workflow_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    """Get workflow status and results."""
    try:
        return await _orchestrator_service.get_workflow(workflow_id, db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow not found: {workflow_id}",
        ) from exc


@router.get("/workflows", response_model=list[WorkflowSummary])
async def list_workflows(
    project_id: uuid.UUID = Query(..., description="Project ID"),
    db: AsyncSession = Depends(get_db),
) -> list[WorkflowSummary]:
    """List workflows for a project."""
    return await _orchestrator_service.list_workflows(project_id, db)


@router.post(
    "/workflows/{workflow_id}/cancel",
    response_model=WorkflowResponse,
)
async def cancel_workflow(
    workflow_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    """Cancel a running workflow."""
    return await _orchestrator_service.cancel_workflow(workflow_id, db)


@router.post(
    "/workflows/{workflow_id}/resume",
    response_model=WorkflowResponse,
)
async def resume_workflow(
    workflow_id: uuid.UUID,
    body: WorkflowResumeRequest,
    db: AsyncSession = Depends(get_db),
) -> WorkflowResponse:
    """Resume a paused workflow with human input."""
    try:
        return await _orchestrator_service.resume_workflow(workflow_id, body, db)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/workflows/{workflow_id}/stream")
async def stream_workflow(
    workflow_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """SSE stream of workflow progress."""
    return StreamingResponse(
        _orchestrator_service.stream_progress(workflow_id, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
