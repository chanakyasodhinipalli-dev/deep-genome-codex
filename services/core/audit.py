"""Enhanced audit logging service.

Provides comprehensive audit trail of all data access, MCP tool calls,
agent decisions, authentication events, and administrative actions.
SOC 2 Type 2 compliant logging with structured metadata.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from fastapi import Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.logging import get_logger
from services.core.middleware import get_request_id

logger = get_logger("audit")


class AuditCategory(str, Enum):
    """Categories for audit log entries."""

    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    DATA_ACCESS = "data_access"
    DATA_MODIFICATION = "data_modification"
    MCP_TOOL_CALL = "mcp_tool_call"
    AGENT_DECISION = "agent_decision"
    ADMIN_ACTION = "admin_action"
    SECURITY_EVENT = "security_event"
    SSO_EVENT = "sso_event"
    API_KEY_EVENT = "api_key_event"
    SYSTEM_EVENT = "system_event"


class AuditOutcome(str, Enum):
    """Outcome of the audited action."""

    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"
    ERROR = "error"


class RiskLevel(str, Enum):
    """Risk level assessment for audit events."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AuditEntry(BaseModel):
    """Structured audit log entry for SOC 2 compliance."""

    org_id: str
    user_id: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    category: AuditCategory = AuditCategory.SYSTEM_EVENT
    outcome: AuditOutcome = AuditOutcome.SUCCESS
    risk_level: RiskLevel = RiskLevel.LOW
    details: dict[str, Any] = Field(default_factory=dict)
    ip_address: str | None = None
    user_agent: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    geo_location: dict[str, Any] | None = None
    duration_ms: float | None = None


class AuditLogger:
    """Service for creating and querying audit log entries.

    All write operations are performed through this service to ensure
    consistent formatting and compliance with SOC 2 requirements.
    """

    def __init__(self, db_session_factory: Any = None) -> None:
        self._session_factory = db_session_factory

    @staticmethod
    def _extract_request_context(request: Request | None) -> dict[str, Any]:
        """Extract audit-relevant context from a FastAPI request."""
        if request is None:
            return {}

        client_ip = None
        if request.client:
            client_ip = request.client.host
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip()

        return {
            "ip_address": client_ip,
            "user_agent": request.headers.get("user-agent"),
            "request_id": get_request_id(),
            "session_id": getattr(request.state, "session_id", None),
        }

    async def log(
        self,
        entry: AuditEntry,
        db: AsyncSession,
    ) -> None:
        """Write an audit log entry to the database."""
        from services.core.models import AuditLog

        if entry.request_id is None:
            entry.request_id = get_request_id()

        audit_record = AuditLog(
            id=uuid.uuid4(),
            org_id=uuid.UUID(entry.org_id) if entry.org_id else None,
            user_id=uuid.UUID(entry.user_id) if entry.user_id else None,
            action=entry.action,
            resource_type=entry.resource_type,
            resource_id=entry.resource_id,
            details=entry.details,
            ip_address=entry.ip_address,
            user_agent=entry.user_agent,
            session_id=entry.session_id,
            geo_location=entry.geo_location,
            risk_level=entry.risk_level.value,
            category=entry.category.value,
            outcome=entry.outcome.value,
            duration_ms=entry.duration_ms,
            request_id=entry.request_id,
        )
        db.add(audit_record)

        # Log critical/high risk events to structured logger as well
        if entry.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            await logger.awarning(
                "high_risk_audit_event",
                action=entry.action,
                resource_type=entry.resource_type,
                risk_level=entry.risk_level.value,
                outcome=entry.outcome.value,
                user_id=entry.user_id,
                org_id=entry.org_id,
                ip_address=entry.ip_address,
            )

    async def log_from_request(
        self,
        request: Request,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        category: AuditCategory = AuditCategory.SYSTEM_EVENT,
        outcome: AuditOutcome = AuditOutcome.SUCCESS,
        risk_level: RiskLevel = RiskLevel.LOW,
        details: dict[str, Any] | None = None,
        duration_ms: float | None = None,
        db: AsyncSession | None = None,
    ) -> None:
        """Create an audit entry from a FastAPI request with auto-extracted context."""
        if db is None:
            return

        ctx = self._extract_request_context(request)
        user = getattr(request.state, "user", None)
        org_id = getattr(request.state, "org_id", None) or (getattr(user, "org_id", "") if user else "")
        user_id = getattr(user, "sub", None) if user else None

        entry = AuditEntry(
            org_id=str(org_id) if org_id else "",
            user_id=str(user_id) if user_id else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            category=category,
            outcome=outcome,
            risk_level=risk_level,
            details=details or {},
            duration_ms=duration_ms,
            **ctx,
        )
        await self.log(entry, db)

    async def log_auth_event(
        self,
        action: str,
        outcome: AuditOutcome,
        db: AsyncSession,
        org_id: str = "",
        user_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Log an authentication event (login, logout, SSO, token refresh)."""
        risk = RiskLevel.HIGH if outcome == AuditOutcome.FAILURE else RiskLevel.LOW
        entry = AuditEntry(
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type="session",
            category=AuditCategory.AUTHENTICATION,
            outcome=outcome,
            risk_level=risk,
            details=details or {},
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.log(entry, db)

    async def log_data_access(
        self,
        action: str,
        resource_type: str,
        resource_id: str,
        db: AsyncSession,
        org_id: str = "",
        user_id: str | None = None,
        details: dict[str, Any] | None = None,
        request: Request | None = None,
    ) -> None:
        """Log a data access event (read, download, export)."""
        ctx = self._extract_request_context(request)
        entry = AuditEntry(
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            category=AuditCategory.DATA_ACCESS,
            outcome=AuditOutcome.SUCCESS,
            risk_level=RiskLevel.LOW,
            details=details or {},
            **ctx,
        )
        await self.log(entry, db)

    async def log_mcp_tool_call(
        self,
        tool_name: str,
        server_name: str,
        arguments: dict[str, Any],
        outcome: AuditOutcome,
        duration_ms: float,
        db: AsyncSession,
        org_id: str = "",
        user_id: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """Log an MCP tool invocation with full parameter tracking."""
        # Redact sensitive argument values
        safe_args = {k: "***" if "secret" in k.lower() or "password" in k.lower() or "key" in k.lower() else v
                     for k, v in arguments.items()}

        details: dict[str, Any] = {
            "server_name": server_name,
            "arguments": safe_args,
            "duration_ms": duration_ms,
        }
        if error_message:
            details["error"] = error_message

        entry = AuditEntry(
            org_id=org_id,
            user_id=user_id,
            action=f"mcp_tool_call:{tool_name}",
            resource_type="mcp_tool",
            resource_id=tool_name,
            category=AuditCategory.MCP_TOOL_CALL,
            outcome=outcome,
            risk_level=RiskLevel.MEDIUM if outcome == AuditOutcome.FAILURE else RiskLevel.LOW,
            details=details,
            duration_ms=duration_ms,
        )
        await self.log(entry, db)

    async def log_agent_decision(
        self,
        agent_type: str,
        decision: str,
        reasoning: str,
        confidence: float,
        db: AsyncSession,
        org_id: str = "",
        user_id: str | None = None,
        workflow_id: str | None = None,
    ) -> None:
        """Log an AI agent decision with reasoning transparency."""
        entry = AuditEntry(
            org_id=org_id,
            user_id=user_id,
            action=f"agent_decision:{agent_type}",
            resource_type="agent",
            resource_id=workflow_id,
            category=AuditCategory.AGENT_DECISION,
            outcome=AuditOutcome.SUCCESS,
            risk_level=RiskLevel.LOW,
            details={
                "agent_type": agent_type,
                "decision": decision,
                "reasoning": reasoning,
                "confidence": confidence,
            },
        )
        await self.log(entry, db)

    async def log_security_event(
        self,
        action: str,
        db: AsyncSession,
        org_id: str = "",
        user_id: str | None = None,
        risk_level: RiskLevel = RiskLevel.HIGH,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Log a security-relevant event (suspicious activity, policy violation)."""
        entry = AuditEntry(
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type="security",
            category=AuditCategory.SECURITY_EVENT,
            outcome=AuditOutcome.SUCCESS,
            risk_level=risk_level,
            details=details or {},
            ip_address=ip_address,
        )
        await self.log(entry, db)

    # ── Query methods ────────────────────────────────────────────────

    async def query_logs(
        self,
        db: AsyncSession,
        org_id: str,
        category: str | None = None,
        risk_level: str | None = None,
        user_id: str | None = None,
        resource_type: str | None = None,
        action: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        """Query audit logs with filtering and pagination."""
        from services.core.models import AuditLog

        conditions = [AuditLog.org_id == uuid.UUID(org_id)]

        if category:
            conditions.append(AuditLog.category == category)
        if risk_level:
            conditions.append(AuditLog.risk_level == risk_level)
        if user_id:
            conditions.append(AuditLog.user_id == uuid.UUID(user_id))
        if resource_type:
            conditions.append(AuditLog.resource_type == resource_type)
        if action:
            conditions.append(AuditLog.action == action)
        if start_date:
            conditions.append(AuditLog.created_at >= start_date)
        if end_date:
            conditions.append(AuditLog.created_at <= end_date)

        # Count total
        count_q = select(func.count()).select_from(AuditLog).where(and_(*conditions))
        total_result = await db.execute(count_q)
        total = total_result.scalar() or 0

        # Fetch page
        offset = (page - 1) * page_size
        query = (
            select(AuditLog)
            .where(and_(*conditions))
            .order_by(desc(AuditLog.created_at))
            .offset(offset)
            .limit(page_size)
        )
        result = await db.execute(query)
        logs = result.scalars().all()

        return {
            "items": [
                {
                    "id": str(log.id),
                    "org_id": str(log.org_id),
                    "user_id": str(log.user_id) if log.user_id else None,
                    "action": log.action,
                    "resource_type": log.resource_type,
                    "resource_id": log.resource_id,
                    "category": log.category,
                    "outcome": log.outcome,
                    "risk_level": log.risk_level,
                    "ip_address": log.ip_address,
                    "user_agent": log.user_agent,
                    "details": log.details,
                    "duration_ms": log.duration_ms,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                }
                for log in logs
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": (page * page_size) < total,
        }

    async def get_summary(
        self,
        db: AsyncSession,
        org_id: str,
        hours: int = 24,
    ) -> dict[str, Any]:
        """Get audit log summary statistics for the dashboard."""
        from services.core.models import AuditLog

        since = datetime.now(UTC).replace(hour=0, minute=0, second=0)

        base = and_(
            AuditLog.org_id == uuid.UUID(org_id),
            AuditLog.created_at >= since,
        )

        # Total events
        total_q = select(func.count()).select_from(AuditLog).where(base)
        total_result = await db.execute(total_q)
        total_events = total_result.scalar() or 0

        # Events by category
        cat_q = (
            select(AuditLog.category, func.count())
            .where(base)
            .group_by(AuditLog.category)
        )
        cat_result = await db.execute(cat_q)
        by_category = {row[0]: row[1] for row in cat_result.all()}

        # Events by risk level
        risk_q = (
            select(AuditLog.risk_level, func.count())
            .where(base)
            .group_by(AuditLog.risk_level)
        )
        risk_result = await db.execute(risk_q)
        by_risk = {row[0]: row[1] for row in risk_result.all()}

        # Failed events
        fail_q = (
            select(func.count())
            .select_from(AuditLog)
            .where(and_(base, AuditLog.outcome.in_(["failure", "denied", "error"])))
        )
        fail_result = await db.execute(fail_q)
        failed_events = fail_result.scalar() or 0

        return {
            "total_events": total_events,
            "failed_events": failed_events,
            "by_category": by_category,
            "by_risk_level": by_risk,
            "period_hours": hours,
        }


# Module-level audit logger
audit_logger = AuditLogger()
