"""Collaboration service business logic."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
import structlog
from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import (
    ActivityFeedEntry,
    AnalysisConfigVersion,
    Comment,
    SharedWorkspace,
    User,
)

from .config import CollaborationSettings
from .schemas import (
    ActivityEntry,
    ActivityFeedResponse,
    AnalysisConfigVersionCreate,
    AnalysisConfigVersionResponse,
    CommentCreate,
    CommentListResponse,
    CommentResponse,
    CommentThread,
    CommentUpdate,
    ConfigDiff,
    ConfigDiffEntry,
    ConfigVersionListResponse,
    SharedWorkspaceCreate,
    SharedWorkspaceResponse,
    SharedWorkspaceUpdate,
    WorkspaceListResponse,
    WorkspaceMemberAdd,
)

logger = structlog.get_logger(__name__)


class CollaborationService:
    """Manages team collaboration features."""

    def __init__(self, settings: CollaborationSettings) -> None:
        self.settings = settings
        self._redis: aioredis.Redis | None = None

    async def _get_redis(self) -> aioredis.Redis:
        """Get or create a Redis connection for pub/sub notifications."""
        if self._redis is None:
            self._redis = aioredis.from_url(
                self.settings.redis_url,
                decode_responses=True,
            )
        return self._redis

    async def _publish_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Publish a collaboration event via Redis pub/sub."""
        try:
            redis = await self._get_redis()
            payload = json.dumps(
                {"event_type": event_type, "data": data},
                default=str,
            )
            await redis.publish(self.settings.redis_collaboration_channel, payload)
        except Exception as exc:
            logger.warning(
                "redis_publish_failed",
                event_type=event_type,
                error=str(exc),
            )

    async def _get_user_info(
        self, user_id: uuid.UUID, db: AsyncSession
    ) -> tuple[str | None, str | None]:
        """Fetch user name and email for enriching responses."""
        result = await db.execute(
            select(User.name, User.email).where(User.id == user_id)
        )
        row = result.one_or_none()
        if row:
            return row.name, row.email
        return None, None

    # ── Comments ──────────────────────────────────────────────────────

    async def create_comment(
        self,
        org_id: uuid.UUID,
        author_id: uuid.UUID,
        body: CommentCreate,
        db: AsyncSession,
    ) -> CommentResponse:
        """Create a new comment on a target resource."""
        # Validate parent comment belongs to same target if threaded
        if body.parent_id:
            parent_result = await db.execute(
                select(Comment).where(
                    Comment.id == body.parent_id,
                    Comment.org_id == org_id,
                    Comment.target_id == body.target_id,
                )
            )
            parent = parent_result.scalar_one_or_none()
            if parent is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Parent comment not found or belongs to a different target.",
                )

        comment = Comment(
            org_id=org_id,
            project_id=body.project_id,
            target_type=body.target_type.value,
            target_id=body.target_id,
            parent_id=body.parent_id,
            author_id=author_id,
            body=body.body,
            mentioned_user_ids=body.mentioned_user_ids,
        )
        db.add(comment)
        await db.flush()

        author_name, author_email = await self._get_user_info(author_id, db)

        # Record activity
        activity = ActivityFeedEntry(
            org_id=org_id,
            project_id=body.project_id,
            user_id=author_id,
            action="commented",
            resource_type=body.target_type.value,
            resource_id=str(body.target_id),
            resource_name=f"Comment on {body.target_type.value}",
            details={"comment_id": str(comment.id)},
        )
        db.add(activity)
        await db.flush()

        # Notify via Redis
        await self._publish_event("comment.created", {
            "comment_id": str(comment.id),
            "project_id": str(body.project_id),
            "target_type": body.target_type.value,
            "target_id": str(body.target_id),
            "author_id": str(author_id),
            "mentioned_user_ids": [str(uid) for uid in (body.mentioned_user_ids or [])],
        })

        return CommentResponse(
            id=comment.id,
            org_id=org_id,
            project_id=body.project_id,
            target_type=body.target_type.value,
            target_id=body.target_id,
            parent_id=body.parent_id,
            author_id=author_id,
            author_name=author_name,
            author_email=author_email,
            body=body.body,
            mentioned_user_ids=body.mentioned_user_ids,
            is_resolved=False,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
        )

    async def list_comments(
        self,
        org_id: uuid.UUID,
        target_id: uuid.UUID,
        db: AsyncSession,
        target_type: str | None = None,
        include_threads: bool = False,
    ) -> CommentListResponse:
        """List comments for a target resource, optionally threaded."""
        query = select(Comment).where(
            Comment.org_id == org_id,
            Comment.target_id == target_id,
        )
        if target_type:
            query = query.where(Comment.target_type == target_type)

        query = query.order_by(Comment.created_at.asc())
        result = await db.execute(query)
        comments = result.scalars().all()

        # Fetch author info for all comments
        author_ids = list({c.author_id for c in comments})
        author_map: dict[uuid.UUID, tuple[str | None, str | None]] = {}
        if author_ids:
            authors_result = await db.execute(
                select(User.id, User.name, User.email).where(User.id.in_(author_ids))
            )
            for row in authors_result.all():
                author_map[row.id] = (row.name, row.email)

        # Count replies per root comment
        reply_counts: dict[uuid.UUID, int] = {}
        for c in comments:
            if c.parent_id:
                reply_counts[c.parent_id] = reply_counts.get(c.parent_id, 0) + 1

        items = [
            CommentResponse(
                id=c.id,
                org_id=c.org_id,
                project_id=c.project_id,
                target_type=c.target_type,
                target_id=c.target_id,
                parent_id=c.parent_id,
                author_id=c.author_id,
                author_name=author_map.get(c.author_id, (None, None))[0],
                author_email=author_map.get(c.author_id, (None, None))[1],
                body=c.body,
                mentioned_user_ids=c.mentioned_user_ids,
                is_resolved=c.is_resolved,
                edited_at=c.edited_at,
                created_at=c.created_at,
                updated_at=c.updated_at,
                reply_count=reply_counts.get(c.id, 0),
            )
            for c in comments
        ]

        threads: list[CommentThread] | None = None
        if include_threads:
            # Group into threads
            root_comments = [i for i in items if i.parent_id is None]
            reply_map: dict[uuid.UUID, list[CommentResponse]] = {}
            for i in items:
                if i.parent_id:
                    reply_map.setdefault(i.parent_id, []).append(i)
            threads = [
                CommentThread(
                    root=root,
                    replies=reply_map.get(root.id, []),
                )
                for root in root_comments
            ]

        return CommentListResponse(
            items=items,
            total=len(items),
            threads=threads,
        )

    async def update_comment(
        self,
        org_id: uuid.UUID,
        comment_id: uuid.UUID,
        author_id: uuid.UUID,
        body: CommentUpdate,
        db: AsyncSession,
    ) -> CommentResponse:
        """Update a comment body. Only the author can edit."""
        result = await db.execute(
            select(Comment).where(
                Comment.id == comment_id,
                Comment.org_id == org_id,
            )
        )
        comment = result.scalar_one_or_none()

        if comment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found.",
            )

        if comment.author_id != author_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the comment author can edit this comment.",
            )

        now = datetime.now(UTC)
        update_values: dict[str, Any] = {
            "body": body.body,
            "edited_at": now,
        }
        if body.mentioned_user_ids is not None:
            update_values["mentioned_user_ids"] = body.mentioned_user_ids

        await db.execute(
            update(Comment)
            .where(Comment.id == comment_id)
            .values(**update_values)
        )
        await db.flush()

        author_name, author_email = await self._get_user_info(author_id, db)

        # Re-fetch the comment
        result = await db.execute(
            select(Comment).where(Comment.id == comment_id)
        )
        updated = result.scalar_one()

        return CommentResponse(
            id=updated.id,
            org_id=updated.org_id,
            project_id=updated.project_id,
            target_type=updated.target_type,
            target_id=updated.target_id,
            parent_id=updated.parent_id,
            author_id=updated.author_id,
            author_name=author_name,
            author_email=author_email,
            body=updated.body,
            mentioned_user_ids=updated.mentioned_user_ids,
            is_resolved=updated.is_resolved,
            edited_at=updated.edited_at,
            created_at=updated.created_at,
            updated_at=updated.updated_at,
        )

    async def delete_comment(
        self,
        org_id: uuid.UUID,
        comment_id: uuid.UUID,
        user_id: uuid.UUID,
        user_permissions: list[str],
        db: AsyncSession,
    ) -> dict[str, str]:
        """Delete a comment. Author or admin/owner can delete."""
        result = await db.execute(
            select(Comment).where(
                Comment.id == comment_id,
                Comment.org_id == org_id,
            )
        )
        comment = result.scalar_one_or_none()

        if comment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found.",
            )

        is_author = comment.author_id == user_id
        is_admin = bool({"admin", "owner"}.intersection(user_permissions))
        if not is_author and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the comment author or an admin can delete this comment.",
            )

        # Delete the comment and its replies (cascade via FK)
        await db.execute(
            delete(Comment).where(Comment.id == comment_id)
        )
        await db.flush()

        return {"status": "deleted", "comment_id": str(comment_id)}

    async def resolve_comment(
        self,
        org_id: uuid.UUID,
        comment_id: uuid.UUID,
        db: AsyncSession,
    ) -> CommentResponse:
        """Mark a comment thread as resolved."""
        result = await db.execute(
            select(Comment).where(
                Comment.id == comment_id,
                Comment.org_id == org_id,
            )
        )
        comment = result.scalar_one_or_none()

        if comment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found.",
            )

        await db.execute(
            update(Comment)
            .where(Comment.id == comment_id)
            .values(is_resolved=True)
        )
        await db.flush()

        author_name, author_email = await self._get_user_info(comment.author_id, db)

        await self._publish_event("comment.resolved", {
            "comment_id": str(comment_id),
            "project_id": str(comment.project_id),
            "target_type": comment.target_type,
            "target_id": str(comment.target_id),
        })

        return CommentResponse(
            id=comment.id,
            org_id=comment.org_id,
            project_id=comment.project_id,
            target_type=comment.target_type,
            target_id=comment.target_id,
            parent_id=comment.parent_id,
            author_id=comment.author_id,
            author_name=author_name,
            author_email=author_email,
            body=comment.body,
            mentioned_user_ids=comment.mentioned_user_ids,
            is_resolved=True,
            edited_at=comment.edited_at,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
        )

    # ── Activity Feed ────────────────────────────────────────────────

    async def get_activity_feed(
        self,
        org_id: uuid.UUID,
        project_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
    ) -> ActivityFeedResponse:
        """Get the activity feed for a project."""
        offset = (page - 1) * page_size

        # Count total
        count_result = await db.execute(
            select(func.count()).where(
                ActivityFeedEntry.org_id == org_id,
                ActivityFeedEntry.project_id == project_id,
            )
        )
        total = count_result.scalar_one()

        # Fetch entries with user info
        query = (
            select(ActivityFeedEntry, User.name, User.email)
            .outerjoin(User, ActivityFeedEntry.user_id == User.id)
            .where(
                ActivityFeedEntry.org_id == org_id,
                ActivityFeedEntry.project_id == project_id,
            )
            .order_by(ActivityFeedEntry.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await db.execute(query)
        rows = result.all()

        items = [
            ActivityEntry(
                id=row.ActivityFeedEntry.id,
                project_id=row.ActivityFeedEntry.project_id,
                user_id=row.ActivityFeedEntry.user_id,
                user_name=row.name,
                user_email=row.email,
                action=row.ActivityFeedEntry.action,
                resource_type=row.ActivityFeedEntry.resource_type,
                resource_id=row.ActivityFeedEntry.resource_id,
                resource_name=row.ActivityFeedEntry.resource_name,
                details=row.ActivityFeedEntry.details,
                created_at=row.ActivityFeedEntry.created_at,
            )
            for row in rows
        ]

        return ActivityFeedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    # ── Shared Workspaces ────────────────────────────────────────────

    async def create_workspace(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: SharedWorkspaceCreate,
        db: AsyncSession,
    ) -> SharedWorkspaceResponse:
        """Create a new shared workspace."""
        # Check workspace limit for the project
        count_result = await db.execute(
            select(func.count()).where(
                SharedWorkspace.org_id == org_id,
                SharedWorkspace.project_id == body.project_id,
            )
        )
        count = count_result.scalar_one()
        if count >= self.settings.max_workspaces_per_project:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum of {self.settings.max_workspaces_per_project} workspaces per project.",
            )

        if len(body.member_ids) > self.settings.max_workspace_members:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum of {self.settings.max_workspace_members} members per workspace.",
            )

        workspace = SharedWorkspace(
            org_id=org_id,
            project_id=body.project_id,
            name=body.name,
            description=body.description,
            member_ids=body.member_ids,
            settings=body.settings,
        )
        db.add(workspace)

        # Record activity
        activity = ActivityFeedEntry(
            org_id=org_id,
            project_id=body.project_id,
            user_id=user_id,
            action="created",
            resource_type="workspace",
            resource_id=str(workspace.id),
            resource_name=body.name,
        )
        db.add(activity)
        await db.flush()

        await self._publish_event("workspace.created", {
            "workspace_id": str(workspace.id),
            "project_id": str(body.project_id),
            "member_ids": [str(mid) for mid in body.member_ids],
        })

        return SharedWorkspaceResponse(
            id=workspace.id,
            org_id=org_id,
            project_id=body.project_id,
            name=body.name,
            description=body.description,
            member_ids=body.member_ids,
            settings=body.settings,
            is_active=True,
            created_at=workspace.created_at,
            updated_at=workspace.updated_at,
        )

    async def list_workspaces(
        self,
        org_id: uuid.UUID,
        project_id: uuid.UUID,
        db: AsyncSession,
    ) -> WorkspaceListResponse:
        """List shared workspaces for a project."""
        result = await db.execute(
            select(SharedWorkspace)
            .where(
                SharedWorkspace.org_id == org_id,
                SharedWorkspace.project_id == project_id,
            )
            .order_by(SharedWorkspace.created_at.desc())
        )
        workspaces = result.scalars().all()

        items = [
            SharedWorkspaceResponse(
                id=ws.id,
                org_id=ws.org_id,
                project_id=ws.project_id,
                name=ws.name,
                description=ws.description,
                member_ids=ws.member_ids or [],
                settings=ws.settings,
                is_active=ws.is_active,
                created_at=ws.created_at,
                updated_at=ws.updated_at,
            )
            for ws in workspaces
        ]

        return WorkspaceListResponse(items=items, total=len(items))

    async def update_workspace(
        self,
        org_id: uuid.UUID,
        workspace_id: uuid.UUID,
        body: SharedWorkspaceUpdate,
        db: AsyncSession,
    ) -> SharedWorkspaceResponse:
        """Update a shared workspace."""
        result = await db.execute(
            select(SharedWorkspace).where(
                SharedWorkspace.id == workspace_id,
                SharedWorkspace.org_id == org_id,
            )
        )
        workspace = result.scalar_one_or_none()

        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )

        update_values: dict[str, Any] = {}
        if body.name is not None:
            update_values["name"] = body.name
        if body.description is not None:
            update_values["description"] = body.description
        if body.settings is not None:
            current = workspace.settings or {}
            current.update(body.settings)
            update_values["settings"] = current
        if body.is_active is not None:
            update_values["is_active"] = body.is_active

        if update_values:
            await db.execute(
                update(SharedWorkspace)
                .where(SharedWorkspace.id == workspace_id)
                .values(**update_values)
            )
            await db.flush()

        # Re-fetch
        result = await db.execute(
            select(SharedWorkspace).where(SharedWorkspace.id == workspace_id)
        )
        updated = result.scalar_one()

        return SharedWorkspaceResponse(
            id=updated.id,
            org_id=updated.org_id,
            project_id=updated.project_id,
            name=updated.name,
            description=updated.description,
            member_ids=updated.member_ids or [],
            settings=updated.settings,
            is_active=updated.is_active,
            created_at=updated.created_at,
            updated_at=updated.updated_at,
        )

    async def delete_workspace(
        self,
        org_id: uuid.UUID,
        workspace_id: uuid.UUID,
        db: AsyncSession,
    ) -> dict[str, str]:
        """Delete a shared workspace."""
        result = await db.execute(
            select(SharedWorkspace).where(
                SharedWorkspace.id == workspace_id,
                SharedWorkspace.org_id == org_id,
            )
        )
        workspace = result.scalar_one_or_none()

        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )

        await db.execute(
            delete(SharedWorkspace).where(SharedWorkspace.id == workspace_id)
        )
        await db.flush()

        return {"status": "deleted", "workspace_id": str(workspace_id)}

    async def add_workspace_member(
        self,
        org_id: uuid.UUID,
        workspace_id: uuid.UUID,
        member: WorkspaceMemberAdd,
        db: AsyncSession,
    ) -> SharedWorkspaceResponse:
        """Add a member to a shared workspace."""
        result = await db.execute(
            select(SharedWorkspace).where(
                SharedWorkspace.id == workspace_id,
                SharedWorkspace.org_id == org_id,
            )
        )
        workspace = result.scalar_one_or_none()

        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )

        current_members = list(workspace.member_ids or [])
        if member.user_id in current_members:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member of this workspace.",
            )

        if len(current_members) >= self.settings.max_workspace_members:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Workspace has reached the maximum of {self.settings.max_workspace_members} members.",
            )

        # Verify user exists in org
        user_result = await db.execute(
            select(User).where(User.id == member.user_id, User.org_id == org_id)
        )
        if user_result.scalar_one_or_none() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found in this organization.",
            )

        current_members.append(member.user_id)
        await db.execute(
            update(SharedWorkspace)
            .where(SharedWorkspace.id == workspace_id)
            .values(member_ids=current_members)
        )
        await db.flush()

        await self._publish_event("workspace.member_added", {
            "workspace_id": str(workspace_id),
            "user_id": str(member.user_id),
        })

        return await self.update_workspace(
            org_id, workspace_id, SharedWorkspaceUpdate(), db
        )

    async def remove_workspace_member(
        self,
        org_id: uuid.UUID,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        db: AsyncSession,
    ) -> SharedWorkspaceResponse:
        """Remove a member from a shared workspace."""
        result = await db.execute(
            select(SharedWorkspace).where(
                SharedWorkspace.id == workspace_id,
                SharedWorkspace.org_id == org_id,
            )
        )
        workspace = result.scalar_one_or_none()

        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )

        current_members = list(workspace.member_ids or [])
        if user_id not in current_members:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User is not a member of this workspace.",
            )

        current_members.remove(user_id)
        await db.execute(
            update(SharedWorkspace)
            .where(SharedWorkspace.id == workspace_id)
            .values(member_ids=current_members)
        )
        await db.flush()

        await self._publish_event("workspace.member_removed", {
            "workspace_id": str(workspace_id),
            "user_id": str(user_id),
        })

        # Re-fetch
        result = await db.execute(
            select(SharedWorkspace).where(SharedWorkspace.id == workspace_id)
        )
        updated = result.scalar_one()

        return SharedWorkspaceResponse(
            id=updated.id,
            org_id=updated.org_id,
            project_id=updated.project_id,
            name=updated.name,
            description=updated.description,
            member_ids=updated.member_ids or [],
            settings=updated.settings,
            is_active=updated.is_active,
            created_at=updated.created_at,
            updated_at=updated.updated_at,
        )

    # ── Analysis Config Versions ─────────────────────────────────────

    async def save_config_version(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        body: AnalysisConfigVersionCreate,
        db: AsyncSession,
    ) -> AnalysisConfigVersionResponse:
        """Save a new version of an analysis configuration."""
        # Determine the next version number
        max_version_result = await db.execute(
            select(func.max(AnalysisConfigVersion.version)).where(
                AnalysisConfigVersion.org_id == org_id,
                AnalysisConfigVersion.project_id == body.project_id,
                AnalysisConfigVersion.analysis_type == body.analysis_type,
            )
        )
        max_version = max_version_result.scalar_one() or 0
        next_version = max_version + 1

        if next_version > self.settings.max_config_versions_per_analysis:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum of {self.settings.max_config_versions_per_analysis} versions per analysis type.",
            )

        # Find the previous version to set as parent
        parent_version_id: uuid.UUID | None = None
        if max_version > 0:
            parent_result = await db.execute(
                select(AnalysisConfigVersion.id).where(
                    AnalysisConfigVersion.org_id == org_id,
                    AnalysisConfigVersion.project_id == body.project_id,
                    AnalysisConfigVersion.analysis_type == body.analysis_type,
                    AnalysisConfigVersion.version == max_version,
                )
            )
            parent_row = parent_result.scalar_one_or_none()
            parent_version_id = parent_row

        config_version = AnalysisConfigVersion(
            org_id=org_id,
            project_id=body.project_id,
            analysis_type=body.analysis_type,
            version=next_version,
            config=body.config,
            change_summary=body.change_summary,
            created_by=user_id,
            parent_version_id=parent_version_id,
        )
        db.add(config_version)

        # Record activity
        activity = ActivityFeedEntry(
            org_id=org_id,
            project_id=body.project_id,
            user_id=user_id,
            action="created",
            resource_type="config_version",
            resource_id=str(config_version.id),
            resource_name=f"{body.analysis_type} v{next_version}",
            details={"version": next_version, "change_summary": body.change_summary},
        )
        db.add(activity)
        await db.flush()

        user_name, _ = await self._get_user_info(user_id, db)

        return AnalysisConfigVersionResponse(
            id=config_version.id,
            org_id=org_id,
            project_id=body.project_id,
            analysis_type=body.analysis_type,
            version=next_version,
            config=body.config,
            change_summary=body.change_summary,
            created_by=user_id,
            created_by_name=user_name,
            parent_version_id=parent_version_id,
            created_at=config_version.created_at,
            updated_at=config_version.updated_at,
        )

    async def list_config_versions(
        self,
        org_id: uuid.UUID,
        project_id: uuid.UUID,
        db: AsyncSession,
        analysis_type: str | None = None,
    ) -> ConfigVersionListResponse:
        """List config versions for a project."""
        query = select(AnalysisConfigVersion).where(
            AnalysisConfigVersion.org_id == org_id,
            AnalysisConfigVersion.project_id == project_id,
        )
        if analysis_type:
            query = query.where(AnalysisConfigVersion.analysis_type == analysis_type)

        query = query.order_by(
            AnalysisConfigVersion.analysis_type.asc(),
            AnalysisConfigVersion.version.desc(),
        )
        result = await db.execute(query)
        versions = result.scalars().all()

        # Fetch user names
        user_ids = list({v.created_by for v in versions if v.created_by})
        user_map: dict[uuid.UUID, str] = {}
        if user_ids:
            users_result = await db.execute(
                select(User.id, User.name).where(User.id.in_(user_ids))
            )
            for row in users_result.all():
                user_map[row.id] = row.name

        items = [
            AnalysisConfigVersionResponse(
                id=v.id,
                org_id=v.org_id,
                project_id=v.project_id,
                analysis_type=v.analysis_type,
                version=v.version,
                config=v.config,
                change_summary=v.change_summary,
                created_by=v.created_by,
                created_by_name=user_map.get(v.created_by) if v.created_by else None,
                parent_version_id=v.parent_version_id,
                created_at=v.created_at,
                updated_at=v.updated_at,
            )
            for v in versions
        ]

        return ConfigVersionListResponse(items=items, total=len(items))

    async def get_config_version(
        self,
        org_id: uuid.UUID,
        config_id: uuid.UUID,
        db: AsyncSession,
    ) -> AnalysisConfigVersionResponse:
        """Get a specific config version."""
        result = await db.execute(
            select(AnalysisConfigVersion).where(
                AnalysisConfigVersion.id == config_id,
                AnalysisConfigVersion.org_id == org_id,
            )
        )
        version = result.scalar_one_or_none()

        if version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Config version not found.",
            )

        user_name = None
        if version.created_by:
            user_name, _ = await self._get_user_info(version.created_by, db)

        return AnalysisConfigVersionResponse(
            id=version.id,
            org_id=version.org_id,
            project_id=version.project_id,
            analysis_type=version.analysis_type,
            version=version.version,
            config=version.config,
            change_summary=version.change_summary,
            created_by=version.created_by,
            created_by_name=user_name,
            parent_version_id=version.parent_version_id,
            created_at=version.created_at,
            updated_at=version.updated_at,
        )

    async def diff_config_versions(
        self,
        org_id: uuid.UUID,
        config_id: uuid.UUID,
        compare_to: uuid.UUID,
        db: AsyncSession,
    ) -> ConfigDiff:
        """Compute the diff between two config versions."""
        # Fetch both versions
        result_a = await db.execute(
            select(AnalysisConfigVersion).where(
                AnalysisConfigVersion.id == config_id,
                AnalysisConfigVersion.org_id == org_id,
            )
        )
        version_a = result_a.scalar_one_or_none()

        result_b = await db.execute(
            select(AnalysisConfigVersion).where(
                AnalysisConfigVersion.id == compare_to,
                AnalysisConfigVersion.org_id == org_id,
            )
        )
        version_b = result_b.scalar_one_or_none()

        if version_a is None or version_b is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or both config versions not found.",
            )

        changes = self._compute_config_diff(
            version_a.config, version_b.config, prefix=""
        )

        return ConfigDiff(
            version_a_id=version_a.id,
            version_a_number=version_a.version,
            version_b_id=version_b.id,
            version_b_number=version_b.version,
            analysis_type=version_a.analysis_type,
            changes=changes,
            total_changes=len(changes),
        )

    def _compute_config_diff(
        self,
        config_a: dict,
        config_b: dict,
        prefix: str,
    ) -> list[ConfigDiffEntry]:
        """Recursively compute differences between two config dictionaries."""
        changes: list[ConfigDiffEntry] = []

        all_keys = set(config_a.keys()) | set(config_b.keys())
        for key in sorted(all_keys):
            path = f"{prefix}.{key}" if prefix else key
            in_a = key in config_a
            in_b = key in config_b

            if in_a and not in_b:
                changes.append(ConfigDiffEntry(
                    path=path,
                    old_value=json.dumps(config_a[key], default=str),
                    new_value=None,
                    change_type="removed",
                ))
            elif not in_a and in_b:
                changes.append(ConfigDiffEntry(
                    path=path,
                    old_value=None,
                    new_value=json.dumps(config_b[key], default=str),
                    change_type="added",
                ))
            elif config_a[key] != config_b[key]:
                # If both are dicts, recurse
                if isinstance(config_a[key], dict) and isinstance(config_b[key], dict):
                    changes.extend(
                        self._compute_config_diff(config_a[key], config_b[key], path)
                    )
                else:
                    changes.append(ConfigDiffEntry(
                        path=path,
                        old_value=json.dumps(config_a[key], default=str),
                        new_value=json.dumps(config_b[key], default=str),
                        change_type="modified",
                    ))

        return changes
