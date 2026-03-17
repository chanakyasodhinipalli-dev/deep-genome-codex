"""Notification service business logic."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import NotificationSettings
from .schemas import (
    ChannelPreference,
    DeliveryChannel,
    Notification,
    NotificationList,
    NotificationPreferences,
    NotificationPreferencesUpdate,
    NotificationPriority,
    NotificationReadResponse,
    NotificationType,
    WebSocketMessage,
)

# ── ORM models ───────────────────────────────────────────────────────

from sqlalchemy import Boolean, DateTime, Integer, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base


class NotificationModel(Base):
    """Persisted notification record."""

    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="medium")
    read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    action_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class NotificationPreferencesModel(Base):
    """User notification preferences."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_digest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    digest_frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="daily")
    quiet_hours_start: Mapped[str | None] = mapped_column(String(5), nullable=True)
    quiet_hours_end: Mapped[str | None] = mapped_column(String(5), nullable=True)
    channel_preferences: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ── WebSocket connection manager ────────────────────────────────────


class WebSocketManager:
    """Manages WebSocket connections for real-time notification delivery.

    Supports multiple connections per user and uses Redis pub/sub for
    cross-instance message delivery in multi-pod Kubernetes deployments.
    """

    def __init__(self, settings: NotificationSettings) -> None:
        self.settings = settings
        self._connections: dict[str, list[WebSocket]] = {}  # user_id -> websockets
        self._redis: aioredis.Redis | None = None
        self._pubsub_task: asyncio.Task | None = None

    async def _get_redis(self) -> aioredis.Redis:
        if self._redis is None:
            self._redis = aioredis.from_url(
                self.settings.redis_url,
                decode_responses=True,
            )
        return self._redis

    async def start_pubsub_listener(self) -> None:
        """Start listening for notifications from Redis pub/sub.

        This allows notifications sent from any service instance to be
        delivered to WebSocket clients connected to this instance.
        """
        redis = await self._get_redis()
        pubsub = redis.pubsub()
        await pubsub.subscribe(self.settings.redis_notification_channel)

        async def listener() -> None:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        data = json.loads(message["data"])
                        user_id = data.get("user_id")
                        if user_id and user_id in self._connections:
                            ws_message = WebSocketMessage(
                                type="notification",
                                payload=data.get("notification", {}),
                            )
                            await self._broadcast_to_user(
                                user_id, ws_message.model_dump(mode="json")
                            )
                    except (json.JSONDecodeError, KeyError):
                        continue

        self._pubsub_task = asyncio.create_task(listener())

    async def connect(self, websocket: WebSocket, user_id: str) -> None:
        """Accept a WebSocket connection for a user."""
        await websocket.accept()

        if user_id not in self._connections:
            self._connections[user_id] = []

        # Enforce max connections per user
        while len(self._connections[user_id]) >= self.settings.ws_max_connections_per_user:
            old_ws = self._connections[user_id].pop(0)
            try:
                await old_ws.close(code=1000, reason="Connection limit reached")
            except Exception:
                pass

        self._connections[user_id].append(websocket)

    async def disconnect(self, websocket: WebSocket, user_id: str) -> None:
        """Remove a WebSocket connection."""
        if user_id in self._connections:
            self._connections[user_id] = [
                ws for ws in self._connections[user_id] if ws != websocket
            ]
            if not self._connections[user_id]:
                del self._connections[user_id]

    async def _broadcast_to_user(self, user_id: str, data: dict) -> None:
        """Send a message to all WebSocket connections of a user."""
        if user_id not in self._connections:
            return

        dead_connections: list[WebSocket] = []
        for ws in self._connections[user_id]:
            try:
                await ws.send_json(data)
            except Exception:
                dead_connections.append(ws)

        # Clean up dead connections
        for ws in dead_connections:
            self._connections[user_id].remove(ws)

    async def send_notification(self, user_id: str, notification: Notification) -> None:
        """Send a notification via WebSocket and Redis pub/sub."""
        # Send via local WebSocket connections
        ws_message = WebSocketMessage(
            type="notification",
            payload=notification.model_dump(mode="json"),
        )
        await self._broadcast_to_user(user_id, ws_message.model_dump(mode="json"))

        # Publish to Redis for cross-instance delivery
        redis = await self._get_redis()
        await redis.publish(
            self.settings.redis_notification_channel,
            json.dumps({
                "user_id": user_id,
                "notification": notification.model_dump(mode="json"),
            }, default=str),
        )

    async def handle_websocket(self, websocket: WebSocket, user_id: str) -> None:
        """Handle a WebSocket connection lifecycle.

        Accepts the connection, sends heartbeats, and handles incoming
        messages (acknowledgments, etc.).
        """
        await self.connect(websocket, user_id)

        try:
            # Send initial connection acknowledgment
            await websocket.send_json(
                WebSocketMessage(
                    type="connected",
                    payload={"user_id": user_id},
                ).model_dump(mode="json")
            )

            while True:
                try:
                    data = await asyncio.wait_for(
                        websocket.receive_json(),
                        timeout=self.settings.ws_heartbeat_interval_seconds,
                    )

                    # Handle client messages
                    msg_type = data.get("type", "")
                    if msg_type == "ping":
                        await websocket.send_json(
                            WebSocketMessage(type="pong", payload={}).model_dump(mode="json")
                        )
                    elif msg_type == "ack":
                        # Client acknowledged a notification
                        pass

                except asyncio.TimeoutError:
                    # Send heartbeat
                    try:
                        await websocket.send_json(
                            WebSocketMessage(type="heartbeat", payload={}).model_dump(mode="json")
                        )
                    except Exception:
                        break

        except WebSocketDisconnect:
            pass
        finally:
            await self.disconnect(websocket, user_id)


# ── Notification service ────────────────────────────────────────────


class NotificationService:
    """Manages notifications and WebSocket connections."""

    def __init__(self, settings: NotificationSettings) -> None:
        self.settings = settings
        self.ws_manager = WebSocketManager(settings)

    # ── CRUD ────────────────────────────────────────────────────────

    async def list_notifications(
        self, user_id: uuid.UUID, db: AsyncSession, unread_only: bool = False
    ) -> NotificationList:
        """List notifications for a user."""
        query = select(NotificationModel).where(
            NotificationModel.user_id == user_id
        )
        if unread_only:
            query = query.where(NotificationModel.read.is_(False))

        query = query.order_by(NotificationModel.created_at.desc()).limit(
            self.settings.max_unread_notifications
        )
        result = await db.execute(query)
        notifications_db = result.scalars().all()

        # Get unread count
        from sqlalchemy import func as sa_func

        unread_result = await db.execute(
            select(sa_func.count(NotificationModel.id)).where(
                NotificationModel.user_id == user_id,
                NotificationModel.read.is_(False),
            )
        )
        unread_count = unread_result.scalar_one()

        notifications = [
            Notification(
                id=n.id,
                user_id=n.user_id,
                type=NotificationType(n.type),
                title=n.title,
                message=n.message,
                priority=NotificationPriority(n.priority),
                read=n.read,
                read_at=n.read_at,
                data=n.data,
                action_url=n.action_url,
                created_at=n.created_at,
            )
            for n in notifications_db
        ]

        return NotificationList(
            items=notifications,
            total=len(notifications),
            unread_count=unread_count,
        )

    async def mark_read(
        self, notification_id: uuid.UUID, db: AsyncSession
    ) -> NotificationReadResponse:
        """Mark a notification as read."""
        now = datetime.now(UTC)
        await db.execute(
            update(NotificationModel)
            .where(NotificationModel.id == notification_id)
            .values(read=True, read_at=now)
        )
        return NotificationReadResponse(
            notification_id=notification_id,
            read=True,
            read_at=now,
        )

    async def create_and_dispatch(
        self,
        user_id: uuid.UUID,
        notification_type: NotificationType,
        title: str,
        message: str,
        db: AsyncSession,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        data: dict | None = None,
        action_url: str | None = None,
    ) -> Notification:
        """Create a notification, persist it, and dispatch via configured channels."""
        notification_model = NotificationModel(
            user_id=user_id,
            type=notification_type.value,
            title=title,
            message=message,
            priority=priority.value,
            data=data,
            action_url=action_url,
        )
        db.add(notification_model)
        await db.flush()

        notification = Notification(
            id=notification_model.id,
            user_id=user_id,
            type=notification_type,
            title=title,
            message=message,
            priority=priority,
            data=data,
            action_url=action_url,
            created_at=notification_model.created_at,
        )

        # Dispatch via WebSocket
        await self.ws_manager.send_notification(str(user_id), notification)

        # Check preferences for email delivery
        prefs = await self.get_preferences(user_id, db)
        if prefs.email_enabled and not prefs.email_digest:
            should_email = True
            for cp in prefs.channel_preferences:
                if cp.notification_type == notification_type:
                    should_email = DeliveryChannel.EMAIL in cp.channels and cp.enabled
                    break

            if should_email:
                await self._send_email_notification(user_id, notification)

        return notification

    async def _send_email_notification(
        self, user_id: uuid.UUID, notification: Notification
    ) -> None:
        """Send an email notification via SMTP.

        In production this uses Amazon SES or a transactional email provider.
        """
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        if not self.settings.smtp_host:
            return

        msg = MIMEMultipart("alternative")
        msg["Subject"] = notification.title
        msg["From"] = f"{self.settings.smtp_from_name} <{self.settings.smtp_from_email}>"
        msg["To"] = str(user_id)  # In production, look up email from user service

        html_body = (
            f"<html><body>"
            f"<h2>{notification.title}</h2>"
            f"<p>{notification.message}</p>"
            f"{'<p><a href=' + chr(34) + notification.action_url + chr(34) + '>View Details</a></p>' if notification.action_url else ''}"
            f"<hr><p style='color: #888;'>Deep Genome Research by AI.MeD Technologies</p>"
            f"</body></html>"
        )
        msg.attach(MIMEText(html_body, "html"))

        try:
            if self.settings.smtp_use_tls:
                server = smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port)
                server.starttls()
            else:
                server = smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port)

            if self.settings.smtp_user:
                server.login(self.settings.smtp_user, self.settings.smtp_password)

            server.send_message(msg)
            server.quit()
        except Exception:
            # Email failure is non-fatal; log and continue
            pass

    # ── Preferences ─────────────────────────────────────────────────

    async def get_preferences(
        self, user_id: uuid.UUID, db: AsyncSession
    ) -> NotificationPreferences:
        """Get notification preferences for a user."""
        result = await db.execute(
            select(NotificationPreferencesModel).where(
                NotificationPreferencesModel.user_id == user_id
            )
        )
        prefs = result.scalar_one_or_none()

        if prefs is None:
            return NotificationPreferences(user_id=user_id)

        channel_prefs = [
            ChannelPreference(**cp) for cp in (prefs.channel_preferences or [])
        ]

        return NotificationPreferences(
            user_id=prefs.user_id,
            email_enabled=prefs.email_enabled,
            email_digest=prefs.email_digest,
            digest_frequency=prefs.digest_frequency,
            quiet_hours_start=prefs.quiet_hours_start,
            quiet_hours_end=prefs.quiet_hours_end,
            channel_preferences=channel_prefs,
        )

    async def update_preferences(
        self,
        user_id: uuid.UUID,
        data: NotificationPreferencesUpdate,
        db: AsyncSession,
    ) -> NotificationPreferences:
        """Update notification preferences for a user."""
        result = await db.execute(
            select(NotificationPreferencesModel).where(
                NotificationPreferencesModel.user_id == user_id
            )
        )
        prefs = result.scalar_one_or_none()

        if prefs is None:
            prefs = NotificationPreferencesModel(user_id=user_id)
            db.add(prefs)

        if data.email_enabled is not None:
            prefs.email_enabled = data.email_enabled
        if data.email_digest is not None:
            prefs.email_digest = data.email_digest
        if data.digest_frequency is not None:
            prefs.digest_frequency = data.digest_frequency
        if data.quiet_hours_start is not None:
            prefs.quiet_hours_start = data.quiet_hours_start
        if data.quiet_hours_end is not None:
            prefs.quiet_hours_end = data.quiet_hours_end
        if data.channel_preferences is not None:
            prefs.channel_preferences = [
                cp.model_dump() for cp in data.channel_preferences
            ]

        await db.flush()
        return await self.get_preferences(user_id, db)
