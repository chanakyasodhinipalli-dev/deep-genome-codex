"""Admin API routes for security policies, breach incidents, and vendor assessments."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db
from services.notification.app.breach import (
    BreachSeverity,
    BreachStatus,
    breach_service,
)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


# ── Security Policy Schemas ──────────────────────────────────────────


class SecurityPolicyResponse(BaseModel):
    mfa_required: bool = False
    mfa_methods: list[str] = ["totp", "webauthn"]
    session_timeout_minutes: int = 480
    max_concurrent_sessions: int = 5
    ip_allowlist: list[str] | None = None
    ip_denylist: list[str] | None = None
    allowed_email_domains: list[str] | None = None
    data_retention_days: int = 365
    api_rate_limit_per_minute: int = 60
    max_api_keys_per_user: int = 5
    password_min_length: int = 12
    password_require_uppercase: bool = True
    password_require_number: bool = True
    password_require_special: bool = True


class SecurityPolicyUpdate(BaseModel):
    mfa_required: bool | None = None
    mfa_methods: list[str] | None = None
    session_timeout_minutes: int | None = Field(default=None, ge=15, le=10080)
    max_concurrent_sessions: int | None = Field(default=None, ge=1, le=50)
    ip_allowlist: list[str] | None = None
    ip_denylist: list[str] | None = None
    allowed_email_domains: list[str] | None = None
    data_retention_days: int | None = Field(default=None, ge=30, le=3650)
    api_rate_limit_per_minute: int | None = Field(default=None, ge=10, le=10000)
    max_api_keys_per_user: int | None = Field(default=None, ge=1, le=20)
    password_min_length: int | None = Field(default=None, ge=8, le=64)
    password_require_uppercase: bool | None = None
    password_require_number: bool | None = None
    password_require_special: bool | None = None


# ── Security Policy Routes ───────────────────────────────────────────


@router.get(
    "/security-policy",
    response_model=SecurityPolicyResponse,
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def get_security_policy(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SecurityPolicyResponse:
    """Get the organization's security policy."""
    result = await db.execute(
        text("SELECT * FROM security_policies WHERE org_id = :org_id"),
        {"org_id": uuid.UUID(payload.org_id)},
    )
    row = result.fetchone()
    if row is None:
        return SecurityPolicyResponse()

    return SecurityPolicyResponse(
        mfa_required=row.mfa_required,
        mfa_methods=row.mfa_methods or ["totp", "webauthn"],
        session_timeout_minutes=row.session_timeout_minutes,
        max_concurrent_sessions=row.max_concurrent_sessions,
        ip_allowlist=row.ip_allowlist,
        ip_denylist=row.ip_denylist,
        allowed_email_domains=row.allowed_email_domains,
        data_retention_days=row.data_retention_days,
        api_rate_limit_per_minute=row.api_rate_limit_per_minute,
        max_api_keys_per_user=row.max_api_keys_per_user,
        password_min_length=row.password_min_length,
        password_require_uppercase=row.password_require_uppercase,
        password_require_number=row.password_require_number,
        password_require_special=row.password_require_special,
    )


@router.put(
    "/security-policy",
    response_model=SecurityPolicyResponse,
    dependencies=[Depends(require_role("owner"))],
)
async def update_security_policy(
    body: SecurityPolicyUpdate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SecurityPolicyResponse:
    """Update the organization's security policy. Owner-only."""
    org_id = uuid.UUID(payload.org_id)

    # Check if policy exists
    result = await db.execute(
        text("SELECT id FROM security_policies WHERE org_id = :org_id"),
        {"org_id": org_id},
    )
    exists = result.fetchone() is not None

    updates = body.model_dump(exclude_none=True)
    if not updates:
        return await get_security_policy(payload=payload, db=db)

    if exists:
        set_clauses = ", ".join(f"{k} = :{k}" for k in updates)
        updates["org_id"] = org_id
        await db.execute(
            text(f"UPDATE security_policies SET {set_clauses}, updated_at = now() WHERE org_id = :org_id"),
            updates,
        )
    else:
        updates["org_id"] = org_id
        columns = ", ".join(updates.keys())
        values = ", ".join(f":{k}" for k in updates.keys())
        await db.execute(
            text(f"INSERT INTO security_policies ({columns}) VALUES ({values})"),
            updates,
        )

    return await get_security_policy(payload=payload, db=db)


# ── Breach Incident Routes ──────────────────────────────────────────


@router.get(
    "/breach-incidents",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def list_breach_incidents(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    breach_status: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict:
    """List breach incidents for the organization."""
    return await breach_service.list_incidents(
        db=db,
        org_id=payload.org_id,
        status=breach_status,
        severity=severity,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/breach-incidents/{incident_id}",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def get_breach_incident(
    incident_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get details of a specific breach incident."""
    incident = await breach_service.get_incident(incident_id, db)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


class IncidentStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(investigating|contained|resolved|closed)$")
    root_cause: str | None = None
    remediation_steps: list[str] | None = None


@router.put(
    "/breach-incidents/{incident_id}/status",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def update_incident_status(
    incident_id: uuid.UUID,
    body: IncidentStatusUpdate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update the status of a breach incident."""
    return await breach_service.update_status(
        incident_id=incident_id,
        new_status=BreachStatus(body.status),
        db=db,
        updated_by=payload.sub,
        root_cause=body.root_cause,
        remediation_steps=body.remediation_steps,
    )


# ── Vendor Assessment Routes ────────────────────────────────────────


@router.get(
    "/vendor-assessments",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def list_vendor_assessments(
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List all vendor risk assessments."""
    result = await db.execute(
        text("""
            SELECT id, vendor_name, vendor_type, risk_level, data_classification,
                   soc2_certified, hipaa_compliant, status, last_review_at, next_review_at
            FROM vendor_assessments
            ORDER BY risk_level DESC, vendor_name
        """)
    )
    rows = result.fetchall()
    return [
        {
            "id": str(row.id),
            "vendor_name": row.vendor_name,
            "vendor_type": row.vendor_type,
            "risk_level": row.risk_level,
            "data_classification": row.data_classification,
            "soc2_certified": row.soc2_certified,
            "hipaa_compliant": row.hipaa_compliant,
            "status": row.status,
            "last_review_at": row.last_review_at.isoformat() if row.last_review_at else None,
            "next_review_at": row.next_review_at.isoformat() if row.next_review_at else None,
        }
        for row in rows
    ]
