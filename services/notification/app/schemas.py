"""Pydantic v2 schemas for the notification service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class NotificationType(str, Enum):
    """Types of notifications."""

    WORKFLOW_STARTED = "workflow_started"
    WORKFLOW_COMPLETED = "workflow_completed"
    WORKFLOW_FAILED = "workflow_failed"
    WORKFLOW_PAUSED = "workflow_paused"
    DATASET_PROCESSED = "dataset_processed"
    DATASET_FAILED = "dataset_failed"
    REPORT_READY = "report_ready"
    MEMBER_INVITED = "member_invited"
    MEMBER_JOINED = "member_joined"
    SYSTEM_ALERT = "system_alert"
    BLAST_COMPLETED = "blast_completed"
    STRUCTURE_PREDICTED = "structure_predicted"


class NotificationPriority(str, Enum):
    """Notification priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class DeliveryChannel(str, Enum):
    """Notification delivery channels."""

    IN_APP = "in_app"
    EMAIL = "email"
    WEBSOCKET = "websocket"


# ── Notification ─────────────────────────────────────────────────────


class Notification(BaseModel):
    """A notification record."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    user_id: uuid.UUID
    type: NotificationType
    title: str
    message: str
    priority: NotificationPriority = NotificationPriority.MEDIUM
    read: bool = False
    read_at: datetime | None = None
    data: dict | None = Field(
        default=None, description="Additional structured data (e.g., workflow_id, report_id)"
    )
    action_url: str | None = Field(
        default=None, description="URL to navigate to when notification is clicked"
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now())


class NotificationList(BaseModel):
    """List of notifications with unread count."""

    items: list[Notification]
    total: int
    unread_count: int


class NotificationReadResponse(BaseModel):
    """Confirmation of marking a notification as read."""

    notification_id: uuid.UUID
    read: bool = True
    read_at: datetime


# ── Preferences ──────────────────────────────────────────────────────


class ChannelPreference(BaseModel):
    """Per-type delivery channel preferences."""

    notification_type: NotificationType
    channels: list[DeliveryChannel] = Field(
        default_factory=lambda: [DeliveryChannel.IN_APP, DeliveryChannel.WEBSOCKET]
    )
    enabled: bool = True


class NotificationPreferences(BaseModel):
    """User notification preferences."""

    user_id: uuid.UUID
    email_enabled: bool = True
    email_digest: bool = False
    digest_frequency: str = Field(
        default="daily", description="Digest frequency: realtime, daily, weekly"
    )
    quiet_hours_start: str | None = Field(
        default=None, description="Quiet hours start (HH:MM UTC)"
    )
    quiet_hours_end: str | None = Field(
        default=None, description="Quiet hours end (HH:MM UTC)"
    )
    channel_preferences: list[ChannelPreference] = Field(default_factory=list)


class NotificationPreferencesUpdate(BaseModel):
    """Update notification preferences."""

    email_enabled: bool | None = None
    email_digest: bool | None = None
    digest_frequency: str | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    channel_preferences: list[ChannelPreference] | None = None


# ── WebSocket ────────────────────────────────────────────────────────


class WebSocketMessage(BaseModel):
    """Message sent over WebSocket."""

    type: str = Field(..., description="Message type: notification, heartbeat, ack")
    payload: dict = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now())
