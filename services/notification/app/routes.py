"""Notification service API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, verify_token
from services.core.database import get_db

from .config import settings
from .schemas import (
    Notification,
    NotificationList,
    NotificationPreferences,
    NotificationPreferencesUpdate,
    NotificationReadResponse,
)
from .service import NotificationService

router = APIRouter(tags=["notifications"])

_notification_service = NotificationService(settings)


# ── WebSocket ────────────────────────────────────────────────────────


@router.websocket("/ws/notifications")
async def websocket_notifications(
    websocket: WebSocket,
    token: str = Query(default=""),
) -> None:
    """WebSocket endpoint for real-time notifications.

    Clients connect with a JWT token as a query parameter. The token is
    verified to extract the user ID, and the connection is registered
    with the WebSocket manager.
    """
    from services.core.config import BaseServiceSettings

    user_id = "anonymous"
    if token:
        try:
            ws_settings = BaseServiceSettings()
            payload = await verify_token(token, ws_settings)
            user_id = payload.sub
        except HTTPException:
            user_id = "anonymous"

    await _notification_service.ws_manager.handle_websocket(websocket, user_id)


# ── REST endpoints ──────────────────────────────────────────────────


@router.get("/api/v1/notifications", response_model=NotificationList)
async def list_notifications(
    payload: JWTPayload = Depends(get_current_user),
    unread_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> NotificationList:
    """List notifications for the current user."""
    user_id = uuid.UUID(payload.sub)
    return await _notification_service.list_notifications(user_id, db, unread_only)


@router.put(
    "/api/v1/notifications/{notification_id}/read",
    response_model=NotificationReadResponse,
)
async def mark_notification_read(
    notification_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> NotificationReadResponse:
    """Mark a notification as read."""
    return await _notification_service.mark_read(notification_id, db)


@router.post(
    "/api/v1/notifications/preferences",
    response_model=NotificationPreferences,
)
async def update_preferences(
    body: NotificationPreferencesUpdate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferences:
    """Update notification preferences."""
    user_id = uuid.UUID(payload.sub)
    return await _notification_service.update_preferences(user_id, body, db)
