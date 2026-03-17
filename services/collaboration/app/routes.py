"""Collaboration service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user
from services.core.database import get_db

from .config import settings
from .schemas import (
    ActivityFeedResponse,
    AnalysisConfigVersionCreate,
    AnalysisConfigVersionResponse,
    CommentCreate,
    CommentListResponse,
    CommentResponse,
    CommentUpdate,
    ConfigDiff,
    ConfigVersionListResponse,
    SharedWorkspaceCreate,
    SharedWorkspaceResponse,
    SharedWorkspaceUpdate,
    WorkspaceListResponse,
    WorkspaceMemberAdd,
)
from .service import CollaborationService

router = APIRouter(prefix="/api/v1/collaboration", tags=["collaboration"])

_collab_service = CollaborationService(settings)


# ── Comments ──────────────────────────────────────────────────────────


@router.post("/comments", response_model=CommentResponse)
async def create_comment(
    body: CommentCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    """Create a comment on a target resource."""
    org_id = uuid.UUID(user.org_id)
    author_id = uuid.UUID(user.sub)
    return await _collab_service.create_comment(org_id, author_id, body, db)


@router.get("/comments", response_model=CommentListResponse)
async def list_comments(
    target_id: uuid.UUID = Query(...),
    user: JWTPayload = Depends(get_current_user),
    target_type: str | None = Query(default=None),
    include_threads: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> CommentListResponse:
    """List comments for a target resource."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.list_comments(
        org_id=org_id,
        target_id=target_id,
        db=db,
        target_type=target_type,
        include_threads=include_threads,
    )


@router.put("/comments/{comment_id}", response_model=CommentResponse)
async def update_comment(
    comment_id: uuid.UUID,
    body: CommentUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    """Update a comment body."""
    org_id = uuid.UUID(user.org_id)
    author_id = uuid.UUID(user.sub)
    return await _collab_service.update_comment(org_id, comment_id, author_id, body, db)


@router.delete("/comments/{comment_id}")
async def delete_comment(
    comment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a comment."""
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _collab_service.delete_comment(
        org_id, comment_id, user_id, user.permissions, db
    )


@router.post("/comments/{comment_id}/resolve", response_model=CommentResponse)
async def resolve_comment(
    comment_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    """Mark a comment thread as resolved."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.resolve_comment(org_id, comment_id, db)


# ── Activity Feed ────────────────────────────────────────────────────


@router.get("/activity", response_model=ActivityFeedResponse)
async def get_activity_feed(
    project_id: uuid.UUID = Query(...),
    user: JWTPayload = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ActivityFeedResponse:
    """Get the activity feed for a project."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.get_activity_feed(
        org_id=org_id,
        project_id=project_id,
        db=db,
        page=page,
        page_size=page_size,
    )


# ── Shared Workspaces ────────────────────────────────────────────────


@router.post("/workspaces", response_model=SharedWorkspaceResponse)
async def create_workspace(
    body: SharedWorkspaceCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SharedWorkspaceResponse:
    """Create a shared workspace."""
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _collab_service.create_workspace(org_id, user_id, body, db)


@router.get("/workspaces", response_model=WorkspaceListResponse)
async def list_workspaces(
    project_id: uuid.UUID = Query(...),
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceListResponse:
    """List shared workspaces for a project."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.list_workspaces(org_id, project_id, db)


@router.put("/workspaces/{workspace_id}", response_model=SharedWorkspaceResponse)
async def update_workspace(
    workspace_id: uuid.UUID,
    body: SharedWorkspaceUpdate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SharedWorkspaceResponse:
    """Update a shared workspace."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.update_workspace(org_id, workspace_id, body, db)


@router.delete("/workspaces/{workspace_id}")
async def delete_workspace(
    workspace_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a shared workspace."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.delete_workspace(org_id, workspace_id, db)


@router.post(
    "/workspaces/{workspace_id}/members",
    response_model=SharedWorkspaceResponse,
)
async def add_workspace_member(
    workspace_id: uuid.UUID,
    body: WorkspaceMemberAdd,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SharedWorkspaceResponse:
    """Add a member to a shared workspace."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.add_workspace_member(org_id, workspace_id, body, db)


@router.delete(
    "/workspaces/{workspace_id}/members/{member_user_id}",
    response_model=SharedWorkspaceResponse,
)
async def remove_workspace_member(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SharedWorkspaceResponse:
    """Remove a member from a shared workspace."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.remove_workspace_member(
        org_id, workspace_id, member_user_id, db
    )


# ── Analysis Config Versions ─────────────────────────────────────────


@router.post("/configs", response_model=AnalysisConfigVersionResponse)
async def save_config_version(
    body: AnalysisConfigVersionCreate,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalysisConfigVersionResponse:
    """Save a new version of an analysis configuration."""
    org_id = uuid.UUID(user.org_id)
    user_id = uuid.UUID(user.sub)
    return await _collab_service.save_config_version(org_id, user_id, body, db)


@router.get("/configs", response_model=ConfigVersionListResponse)
async def list_config_versions(
    project_id: uuid.UUID = Query(...),
    user: JWTPayload = Depends(get_current_user),
    analysis_type: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> ConfigVersionListResponse:
    """List config versions for a project."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.list_config_versions(
        org_id=org_id,
        project_id=project_id,
        db=db,
        analysis_type=analysis_type,
    )


@router.get("/configs/{config_id}", response_model=AnalysisConfigVersionResponse)
async def get_config_version(
    config_id: uuid.UUID,
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalysisConfigVersionResponse:
    """Get a specific config version."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.get_config_version(org_id, config_id, db)


@router.get("/configs/{config_id}/diff", response_model=ConfigDiff)
async def diff_config_versions(
    config_id: uuid.UUID,
    compare_to: uuid.UUID = Query(..., description="ID of the version to compare against"),
    user: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConfigDiff:
    """Diff two config versions."""
    org_id = uuid.UUID(user.org_id)
    return await _collab_service.diff_config_versions(org_id, config_id, compare_to, db)
