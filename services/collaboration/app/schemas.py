"""Pydantic v2 schemas for the collaboration service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────


class CommentTargetType(str, Enum):
    """Resource types that can receive comments."""

    ANALYSIS = "analysis"
    DATASET = "dataset"
    STRUCTURE = "structure"
    PATHWAY = "pathway"
    REPORT = "report"
    PROJECT = "project"


class ActivityAction(str, Enum):
    """Types of activity actions."""

    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"
    COMMENTED = "commented"
    RESOLVED = "resolved"
    SHARED = "shared"
    STARTED = "started"
    COMPLETED = "completed"
    FAILED = "failed"
    UPLOADED = "uploaded"
    DOWNLOADED = "downloaded"


# ── Comments ──────────────────────────────────────────────────────────


class CommentCreate(BaseModel):
    """Request to create a new comment."""

    project_id: uuid.UUID
    target_type: CommentTargetType
    target_id: uuid.UUID
    body: str = Field(..., min_length=1, max_length=10000)
    parent_id: uuid.UUID | None = Field(
        default=None,
        description="Parent comment ID for threaded replies",
    )
    mentioned_user_ids: list[uuid.UUID] | None = Field(
        default=None,
        max_length=20,
        description="User IDs mentioned in the comment",
    )


class CommentUpdate(BaseModel):
    """Request to update a comment body."""

    body: str = Field(..., min_length=1, max_length=10000)
    mentioned_user_ids: list[uuid.UUID] | None = None


class CommentResponse(BaseModel):
    """A comment record returned from the API."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    author_id: uuid.UUID
    author_name: str | None = None
    author_email: str | None = None
    body: str
    mentioned_user_ids: list[uuid.UUID] | None = None
    is_resolved: bool = False
    edited_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    reply_count: int = 0


class CommentThread(BaseModel):
    """A root comment with its replies."""

    root: CommentResponse
    replies: list[CommentResponse] = Field(default_factory=list)


class CommentListResponse(BaseModel):
    """List of comments with pagination."""

    items: list[CommentResponse]
    total: int
    threads: list[CommentThread] | None = Field(
        default=None,
        description="Threaded view if include_threads=true",
    )


# ── Activity Feed ────────────────────────────────────────────────────


class ActivityEntry(BaseModel):
    """A single activity feed entry."""

    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID | None = None
    user_name: str | None = None
    user_email: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    resource_name: str | None = None
    details: dict | None = None
    created_at: datetime


class ActivityFeedResponse(BaseModel):
    """Paginated activity feed."""

    items: list[ActivityEntry]
    total: int
    page: int
    page_size: int


# ── Shared Workspaces ────────────────────────────────────────────────


class SharedWorkspaceCreate(BaseModel):
    """Request to create a shared workspace."""

    project_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    member_ids: list[uuid.UUID] = Field(
        ...,
        min_length=1,
        description="Initial member user IDs",
    )
    settings: dict | None = None


class SharedWorkspaceUpdate(BaseModel):
    """Request to update a shared workspace."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    settings: dict | None = None
    is_active: bool | None = None


class SharedWorkspaceResponse(BaseModel):
    """A shared workspace record."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None = None
    member_ids: list[uuid.UUID]
    settings: dict | None = None
    is_active: bool = True
    created_at: datetime
    updated_at: datetime


class WorkspaceMemberAdd(BaseModel):
    """Request to add a member to a workspace."""

    user_id: uuid.UUID


class WorkspaceListResponse(BaseModel):
    """List of shared workspaces."""

    items: list[SharedWorkspaceResponse]
    total: int


# ── Analysis Config Versions ─────────────────────────────────────────


class AnalysisConfigVersionCreate(BaseModel):
    """Request to save a new config version."""

    project_id: uuid.UUID
    analysis_type: str = Field(..., min_length=1, max_length=100)
    config: dict = Field(..., description="The configuration snapshot")
    change_summary: str | None = Field(default=None, max_length=1000)


class AnalysisConfigVersionResponse(BaseModel):
    """A versioned analysis configuration."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    analysis_type: str
    version: int
    config: dict
    change_summary: str | None = None
    created_by: uuid.UUID | None = None
    created_by_name: str | None = None
    parent_version_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ConfigVersionListResponse(BaseModel):
    """List of config versions."""

    items: list[AnalysisConfigVersionResponse]
    total: int


class ConfigDiffEntry(BaseModel):
    """A single diff entry between two configs."""

    path: str = Field(..., description="JSON path of the changed field")
    old_value: str | None = None
    new_value: str | None = None
    change_type: str = Field(
        ...,
        description="added, removed, or modified",
    )


class ConfigDiff(BaseModel):
    """Diff between two config versions."""

    version_a_id: uuid.UUID
    version_a_number: int
    version_b_id: uuid.UUID
    version_b_number: int
    analysis_type: str
    changes: list[ConfigDiffEntry]
    total_changes: int
