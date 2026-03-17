"""Notification service configuration."""

from services.core.config import BaseServiceSettings


class NotificationSettings(BaseServiceSettings):
    """Settings specific to the notification service."""

    service_name: str = "notification"
    service_port: int = 8010

    # WebSocket
    ws_heartbeat_interval_seconds: int = 30
    ws_max_connections_per_user: int = 5

    # Email (SES or SMTP)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@deepgenome.ai"
    smtp_from_name: str = "Deep Genome Research"
    smtp_use_tls: bool = True

    # Redis pub/sub channel for cross-instance notifications
    redis_notification_channel: str = "dgr:notifications"

    # Notification retention
    notification_retention_days: int = 90
    max_unread_notifications: int = 500


settings = NotificationSettings()
