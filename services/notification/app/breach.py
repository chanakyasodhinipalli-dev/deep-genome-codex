"""Breach notification procedures and incident management.

Implements SOC 2 compliant breach detection, notification, containment,
and remediation workflows. Supports automated and manual incident
reporting with configurable notification channels.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.audit import AuditCategory, AuditOutcome, RiskLevel, audit_logger
from services.core.logging import get_logger

logger = get_logger("breach_notification")


class BreachSeverity(str, Enum):
    """Severity levels for breach incidents."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class BreachCategory(str, Enum):
    """Categories of breach incidents."""

    UNAUTHORIZED_ACCESS = "unauthorized_access"
    DATA_LEAK = "data_leak"
    BRUTE_FORCE = "brute_force"
    PRIVILEGE_ESCALATION = "privilege_escalation"
    INJECTION_ATTACK = "injection_attack"
    MCP_TOOL_ABUSE = "mcp_tool_abuse"
    API_KEY_COMPROMISE = "api_key_compromise"
    SSO_MISCONFIGURATION = "sso_misconfiguration"
    INSIDER_THREAT = "insider_threat"
    MALWARE = "malware"


class BreachStatus(str, Enum):
    """Lifecycle statuses for breach incidents."""

    DETECTED = "detected"
    INVESTIGATING = "investigating"
    CONTAINED = "contained"
    RESOLVED = "resolved"
    CLOSED = "closed"


class DetectionMethod(str, Enum):
    """How the breach was detected."""

    AUTOMATED = "automated"
    MANUAL = "manual"
    USER_REPORT = "user_report"
    THIRD_PARTY = "third_party"


class ContainmentAction(BaseModel):
    """A containment action taken during incident response."""

    action: str
    performed_by: str | None = None
    performed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    details: str | None = None


class NotificationRecipient(BaseModel):
    """A notification recipient with channel and delivery status."""

    recipient_type: str  # email, slack, pagerduty, webhook
    recipient_address: str
    sent_at: datetime | None = None
    delivered: bool = False
    error: str | None = None


# ── Notification Configuration ───────────────────────────────────────

# Response time SLAs by severity
NOTIFICATION_SLAS = {
    BreachSeverity.CRITICAL: timedelta(minutes=15),
    BreachSeverity.HIGH: timedelta(hours=1),
    BreachSeverity.MEDIUM: timedelta(hours=4),
    BreachSeverity.LOW: timedelta(hours=24),
}

# Auto-containment actions by category
AUTO_CONTAINMENT_ACTIONS = {
    BreachCategory.BRUTE_FORCE: [
        "block_source_ip",
        "lock_affected_accounts",
        "increase_rate_limits",
    ],
    BreachCategory.API_KEY_COMPROMISE: [
        "revoke_api_key",
        "rotate_affected_secrets",
        "notify_key_owner",
    ],
    BreachCategory.MCP_TOOL_ABUSE: [
        "kill_switch_server",
        "revoke_mcp_tokens",
        "isolate_tenant",
    ],
    BreachCategory.INJECTION_ATTACK: [
        "block_source_ip",
        "kill_switch_server",
        "review_audit_logs",
    ],
    BreachCategory.DATA_LEAK: [
        "revoke_active_sessions",
        "rotate_encryption_keys",
        "notify_affected_users",
    ],
    BreachCategory.PRIVILEGE_ESCALATION: [
        "lock_affected_accounts",
        "revoke_active_sessions",
        "review_role_assignments",
    ],
}


class BreachNotificationService:
    """Manages breach incident lifecycle from detection to resolution."""

    # ── Incident Creation ────────────────────────────────────────────

    async def create_incident(
        self,
        severity: BreachSeverity,
        category: BreachCategory,
        title: str,
        description: str,
        db: AsyncSession,
        org_id: str | None = None,
        source_ip: str | None = None,
        affected_user_ids: list[str] | None = None,
        affected_resources: list[dict[str, str]] | None = None,
        detection_method: DetectionMethod = DetectionMethod.AUTOMATED,
    ) -> dict[str, Any]:
        """Create a new breach incident and trigger auto-containment."""
        incident_id = uuid.uuid4()
        now = datetime.now(UTC)

        # Auto-containment actions based on category
        containment_actions = []
        auto_actions = AUTO_CONTAINMENT_ACTIONS.get(category, [])
        for action_name in auto_actions:
            containment_actions.append({
                "action": action_name,
                "performed_by": "system:auto_containment",
                "performed_at": now.isoformat(),
                "details": f"Automatic containment action triggered for {category.value}",
            })

        await db.execute(
            text("""
                INSERT INTO breach_incidents (
                    id, org_id, severity, category, title, description,
                    affected_resources, affected_user_ids, source_ip,
                    detection_method, status, containment_actions
                ) VALUES (
                    :id, :org_id, :severity, :category, :title, :description,
                    :affected_resources::jsonb, :affected_user_ids, :source_ip,
                    :detection_method, 'detected', :containment_actions::jsonb
                )
            """),
            {
                "id": incident_id,
                "org_id": uuid.UUID(org_id) if org_id else None,
                "severity": severity.value,
                "category": category.value,
                "title": title,
                "description": description,
                "affected_resources": str(affected_resources or []).replace("'", '"'),
                "affected_user_ids": [uuid.UUID(uid) for uid in (affected_user_ids or [])],
                "source_ip": source_ip,
                "detection_method": detection_method.value,
                "containment_actions": str(containment_actions).replace("'", '"'),
            },
        )

        # Log the security event
        risk_level = {
            BreachSeverity.CRITICAL: RiskLevel.CRITICAL,
            BreachSeverity.HIGH: RiskLevel.HIGH,
            BreachSeverity.MEDIUM: RiskLevel.MEDIUM,
            BreachSeverity.LOW: RiskLevel.LOW,
        }[severity]

        await audit_logger.log_security_event(
            action="breach_incident_created",
            db=db,
            org_id=org_id or "",
            risk_level=risk_level,
            details={
                "incident_id": str(incident_id),
                "severity": severity.value,
                "category": category.value,
                "title": title,
                "auto_containment_actions": auto_actions,
            },
            ip_address=source_ip,
        )

        # Trigger notifications
        await self._send_notifications(
            incident_id=incident_id,
            severity=severity,
            category=category,
            title=title,
            description=description,
            org_id=org_id,
        )

        return {
            "id": str(incident_id),
            "severity": severity.value,
            "category": category.value,
            "title": title,
            "status": "detected",
            "containment_actions": containment_actions,
            "notification_sla": str(NOTIFICATION_SLAS[severity]),
            "created_at": now.isoformat(),
        }

    # ── Incident Management ──────────────────────────────────────────

    async def update_status(
        self,
        incident_id: uuid.UUID,
        new_status: BreachStatus,
        db: AsyncSession,
        updated_by: str | None = None,
        root_cause: str | None = None,
        remediation_steps: list[str] | None = None,
    ) -> dict[str, Any]:
        """Update the status of a breach incident."""
        params: dict[str, Any] = {
            "id": incident_id,
            "status": new_status.value,
        }
        set_clauses = ["status = :status", "updated_at = now()"]

        if new_status == BreachStatus.RESOLVED:
            set_clauses.append("resolved_at = now()")
            if updated_by:
                set_clauses.append("resolved_by = :resolved_by")
                params["resolved_by"] = uuid.UUID(updated_by)
            if root_cause:
                set_clauses.append("root_cause = :root_cause")
                params["root_cause"] = root_cause

        if remediation_steps:
            set_clauses.append("remediation_steps = :remediation_steps::jsonb")
            params["remediation_steps"] = str([{"step": s} for s in remediation_steps]).replace("'", '"')

        set_sql = ", ".join(set_clauses)
        await db.execute(
            text(f"UPDATE breach_incidents SET {set_sql} WHERE id = :id"),
            params,
        )

        return {"id": str(incident_id), "status": new_status.value}

    async def add_containment_action(
        self,
        incident_id: uuid.UUID,
        action: str,
        performed_by: str,
        details: str | None,
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Add a containment action to an existing incident."""
        new_action = {
            "action": action,
            "performed_by": performed_by,
            "performed_at": datetime.now(UTC).isoformat(),
            "details": details,
        }

        await db.execute(
            text("""
                UPDATE breach_incidents
                SET containment_actions = containment_actions || :action::jsonb,
                    updated_at = now()
                WHERE id = :id
            """),
            {"id": incident_id, "action": str([new_action]).replace("'", '"')},
        )

        return {"id": str(incident_id), "action_added": new_action}

    # ── Incident Queries ─────────────────────────────────────────────

    async def list_incidents(
        self,
        db: AsyncSession,
        org_id: str | None = None,
        status: str | None = None,
        severity: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """List breach incidents with filtering and pagination."""
        conditions = []
        params: dict[str, Any] = {"offset": (page - 1) * page_size, "limit": page_size}

        if org_id:
            conditions.append("org_id = :org_id")
            params["org_id"] = uuid.UUID(org_id)
        if status:
            conditions.append("status = :status")
            params["status"] = status
        if severity:
            conditions.append("severity = :severity")
            params["severity"] = severity

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        count_result = await db.execute(
            text(f"SELECT COUNT(*) FROM breach_incidents {where}"),
            params,
        )
        total = count_result.scalar() or 0

        result = await db.execute(
            text(f"""
                SELECT id, org_id, severity, category, title, status,
                       detection_method, source_ip, created_at, resolved_at
                FROM breach_incidents
                {where}
                ORDER BY created_at DESC
                OFFSET :offset LIMIT :limit
            """),
            params,
        )
        rows = result.fetchall()

        return {
            "items": [
                {
                    "id": str(row.id),
                    "org_id": str(row.org_id) if row.org_id else None,
                    "severity": row.severity,
                    "category": row.category,
                    "title": row.title,
                    "status": row.status,
                    "detection_method": row.detection_method,
                    "source_ip": row.source_ip,
                    "created_at": row.created_at.isoformat(),
                    "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
                }
                for row in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": (page * page_size) < total,
        }

    async def get_incident(
        self, incident_id: uuid.UUID, db: AsyncSession
    ) -> dict[str, Any] | None:
        """Get full details of a specific breach incident."""
        result = await db.execute(
            text("SELECT * FROM breach_incidents WHERE id = :id"),
            {"id": incident_id},
        )
        row = result.fetchone()
        if row is None:
            return None

        return {
            "id": str(row.id),
            "org_id": str(row.org_id) if row.org_id else None,
            "severity": row.severity,
            "category": row.category,
            "title": row.title,
            "description": row.description,
            "affected_resources": row.affected_resources,
            "source_ip": row.source_ip,
            "detection_method": row.detection_method,
            "status": row.status,
            "containment_actions": row.containment_actions,
            "root_cause": row.root_cause,
            "remediation_steps": row.remediation_steps,
            "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
            "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        }

    # ── Automated Detection ──────────────────────────────────────────

    async def detect_brute_force(
        self,
        db: AsyncSession,
        ip_address: str,
        threshold: int = 10,
        window_minutes: int = 5,
    ) -> dict[str, Any] | None:
        """Detect brute force attempts from failed login patterns."""
        since = datetime.now(UTC) - timedelta(minutes=window_minutes)

        result = await db.execute(
            text("""
                SELECT COUNT(*) FROM audit_logs
                WHERE category = 'authentication'
                  AND outcome = 'failure'
                  AND ip_address = :ip
                  AND created_at >= :since
            """),
            {"ip": ip_address, "since": since},
        )
        failed_count = result.scalar() or 0

        if failed_count >= threshold:
            incident = await self.create_incident(
                severity=BreachSeverity.HIGH,
                category=BreachCategory.BRUTE_FORCE,
                title=f"Brute force attack detected from {ip_address}",
                description=(
                    f"{failed_count} failed login attempts from {ip_address} "
                    f"in the last {window_minutes} minutes"
                ),
                db=db,
                source_ip=ip_address,
                detection_method=DetectionMethod.AUTOMATED,
            )
            return incident
        return None

    async def detect_mcp_abuse(
        self,
        db: AsyncSession,
        org_id: str,
        user_id: str,
        threshold: int = 100,
        window_minutes: int = 10,
    ) -> dict[str, Any] | None:
        """Detect excessive MCP tool usage that may indicate abuse."""
        since = datetime.now(UTC) - timedelta(minutes=window_minutes)

        result = await db.execute(
            text("""
                SELECT COUNT(*) FROM audit_logs
                WHERE category = 'mcp_tool_call'
                  AND org_id = :org_id
                  AND user_id = :user_id
                  AND created_at >= :since
            """),
            {
                "org_id": uuid.UUID(org_id),
                "user_id": uuid.UUID(user_id),
                "since": since,
            },
        )
        call_count = result.scalar() or 0

        if call_count >= threshold:
            incident = await self.create_incident(
                severity=BreachSeverity.MEDIUM,
                category=BreachCategory.MCP_TOOL_ABUSE,
                title=f"Excessive MCP tool usage by user {user_id}",
                description=(
                    f"{call_count} MCP tool calls in {window_minutes} minutes "
                    f"from user {user_id} in org {org_id}"
                ),
                db=db,
                org_id=org_id,
                affected_user_ids=[user_id],
                detection_method=DetectionMethod.AUTOMATED,
            )
            return incident
        return None

    async def detect_data_exfiltration(
        self,
        db: AsyncSession,
        org_id: str,
        user_id: str,
        threshold: int = 50,
        window_minutes: int = 30,
    ) -> dict[str, Any] | None:
        """Detect potential data exfiltration from excessive data access."""
        since = datetime.now(UTC) - timedelta(minutes=window_minutes)

        result = await db.execute(
            text("""
                SELECT COUNT(*) FROM audit_logs
                WHERE category = 'data_access'
                  AND org_id = :org_id
                  AND user_id = :user_id
                  AND created_at >= :since
            """),
            {
                "org_id": uuid.UUID(org_id),
                "user_id": uuid.UUID(user_id),
                "since": since,
            },
        )
        access_count = result.scalar() or 0

        if access_count >= threshold:
            incident = await self.create_incident(
                severity=BreachSeverity.HIGH,
                category=BreachCategory.DATA_LEAK,
                title=f"Potential data exfiltration by user {user_id}",
                description=(
                    f"{access_count} data access events in {window_minutes} minutes "
                    f"from user {user_id} in org {org_id}"
                ),
                db=db,
                org_id=org_id,
                affected_user_ids=[user_id],
                detection_method=DetectionMethod.AUTOMATED,
            )
            return incident
        return None

    # ── Notification Delivery ────────────────────────────────────────

    async def _send_notifications(
        self,
        incident_id: uuid.UUID,
        severity: BreachSeverity,
        category: BreachCategory,
        title: str,
        description: str,
        org_id: str | None = None,
    ) -> None:
        """Send breach notifications via configured channels.

        Critical and High severity incidents trigger immediate notifications
        to security team via email, Slack, and PagerDuty.
        """
        await logger.awarning(
            "breach_notification",
            incident_id=str(incident_id),
            severity=severity.value,
            category=category.value,
            title=title,
            org_id=org_id,
        )

        # Email notification
        if severity in (BreachSeverity.CRITICAL, BreachSeverity.HIGH):
            await self._send_email_notification(
                subject=f"[{severity.value.upper()}] Security Incident: {title}",
                body=self._format_email_body(incident_id, severity, category, title, description),
                recipients=["security@aimed.ai", "cto@aimed.ai"],
            )

        # Slack notification
        if severity in (BreachSeverity.CRITICAL, BreachSeverity.HIGH, BreachSeverity.MEDIUM):
            await self._send_slack_notification(
                channel="#security-alerts",
                message=self._format_slack_message(incident_id, severity, category, title),
            )

        # PagerDuty for critical incidents
        if severity == BreachSeverity.CRITICAL:
            await self._trigger_pagerduty(
                summary=f"CRITICAL Security Incident: {title}",
                severity="critical",
                source="deep-genome-research",
                details={
                    "incident_id": str(incident_id),
                    "category": category.value,
                    "description": description,
                },
            )

    async def _send_email_notification(
        self,
        subject: str,
        body: str,
        recipients: list[str],
    ) -> None:
        """Send email notification via configured SMTP/SES."""
        import httpx

        try:
            # Uses the notification service's email endpoint
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    "http://notification:8010/api/v1/notifications/email",
                    json={
                        "subject": subject,
                        "body": body,
                        "recipients": recipients,
                        "priority": "high",
                    },
                )
        except Exception as exc:
            await logger.aerror("email_notification_failed", error=str(exc))

    async def _send_slack_notification(
        self,
        channel: str,
        message: str,
    ) -> None:
        """Send Slack notification via webhook."""
        import httpx
        import os

        webhook_url = os.environ.get("SLACK_SECURITY_WEBHOOK_URL")
        if not webhook_url:
            return

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    webhook_url,
                    json={"channel": channel, "text": message},
                )
        except Exception as exc:
            await logger.aerror("slack_notification_failed", error=str(exc))

    async def _trigger_pagerduty(
        self,
        summary: str,
        severity: str,
        source: str,
        details: dict[str, Any],
    ) -> None:
        """Trigger a PagerDuty incident."""
        import httpx
        import os

        routing_key = os.environ.get("PAGERDUTY_ROUTING_KEY")
        if not routing_key:
            return

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    "https://events.pagerduty.com/v2/enqueue",
                    json={
                        "routing_key": routing_key,
                        "event_action": "trigger",
                        "payload": {
                            "summary": summary,
                            "severity": severity,
                            "source": source,
                            "custom_details": details,
                        },
                    },
                )
        except Exception as exc:
            await logger.aerror("pagerduty_trigger_failed", error=str(exc))

    @staticmethod
    def _format_email_body(
        incident_id: uuid.UUID,
        severity: BreachSeverity,
        category: BreachCategory,
        title: str,
        description: str,
    ) -> str:
        """Format an HTML email body for breach notification."""
        color = {
            BreachSeverity.CRITICAL: "#dc2626",
            BreachSeverity.HIGH: "#ea580c",
            BreachSeverity.MEDIUM: "#ca8a04",
            BreachSeverity.LOW: "#2563eb",
        }[severity]

        return f"""
        <html>
        <body style="font-family: -apple-system, sans-serif; padding: 20px;">
            <div style="border-left: 4px solid {color}; padding-left: 16px;">
                <h2 style="color: {color};">Security Incident: {severity.value.upper()}</h2>
                <p><strong>Incident ID:</strong> {incident_id}</p>
                <p><strong>Category:</strong> {category.value}</p>
                <p><strong>Title:</strong> {title}</p>
                <p><strong>Description:</strong> {description}</p>
                <p><strong>Time:</strong> {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}</p>
                <p><strong>SLA:</strong> Respond within {NOTIFICATION_SLAS[severity]}</p>
            </div>
            <hr>
            <p style="color: #6b7280; font-size: 12px;">
                This is an automated notification from Deep Genome Research security monitoring.
                Do not reply to this email. Log in to the admin dashboard to manage this incident.
            </p>
        </body>
        </html>
        """

    @staticmethod
    def _format_slack_message(
        incident_id: uuid.UUID,
        severity: BreachSeverity,
        category: BreachCategory,
        title: str,
    ) -> str:
        """Format a Slack notification message."""
        emoji = {
            BreachSeverity.CRITICAL: ":rotating_light:",
            BreachSeverity.HIGH: ":warning:",
            BreachSeverity.MEDIUM: ":large_yellow_circle:",
            BreachSeverity.LOW: ":information_source:",
        }[severity]

        return (
            f"{emoji} *Security Incident [{severity.value.upper()}]*\n"
            f"*Title:* {title}\n"
            f"*Category:* {category.value}\n"
            f"*Incident ID:* `{incident_id}`\n"
            f"*Time:* {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}\n"
            f"*SLA:* Respond within {NOTIFICATION_SLAS[severity]}"
        )


# Module-level service
breach_service = BreachNotificationService()
