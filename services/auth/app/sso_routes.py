"""Enterprise SSO API routes for SAML/OIDC authentication."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.auth import JWTPayload, get_current_user, require_role
from services.core.database import get_db

from .config import settings
from .sso import SSOService

router = APIRouter(prefix="/api/v1/sso", tags=["sso"])

_sso_service = SSOService(settings)


# ── Schemas ──────────────────────────────────────────────────────────


class SSOConnectionCreate(BaseModel):
    """Create a new SSO connection."""

    provider: str = Field(..., pattern="^(saml|oidc)$", description="SSO provider type")
    display_name: str = Field(..., min_length=1, max_length=255)
    issuer_url: str | None = None
    metadata_url: str | None = None
    metadata_xml: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    discovery_endpoint: str | None = None
    authorization_endpoint: str | None = None
    token_endpoint: str | None = None
    userinfo_endpoint: str | None = None
    jwks_uri: str | None = None
    scopes: list[str] = Field(default=["openid", "profile", "email"])
    attribute_mapping: dict[str, str] = Field(default_factory=dict)
    default_role: str = "member"
    auto_provision_users: bool = True
    enforce_sso: bool = False


class SSOConnectionUpdate(BaseModel):
    """Update an SSO connection."""

    display_name: str | None = None
    issuer_url: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    discovery_endpoint: str | None = None
    authorization_endpoint: str | None = None
    token_endpoint: str | None = None
    userinfo_endpoint: str | None = None
    jwks_uri: str | None = None
    scopes: list[str] | None = None
    default_role: str | None = None
    auto_provision_users: bool | None = None
    enforce_sso: bool | None = None
    is_active: bool | None = None


class SSOConnectionResponse(BaseModel):
    """SSO connection summary."""

    id: str
    org_id: str
    provider: str
    display_name: str
    issuer_url: str | None = None
    is_active: bool
    enforce_sso: bool = False
    auto_provision_users: bool = True
    default_role: str = "member"
    last_used_at: str | None = None
    created_at: str


class OIDCAuthRequest(BaseModel):
    """Request to initiate OIDC auth flow."""

    redirect_uri: str
    state: str


class OIDCCallbackRequest(BaseModel):
    """Handle OIDC callback."""

    code: str
    redirect_uri: str


class SAMLAuthRequest(BaseModel):
    """Request to initiate SAML auth flow."""

    acs_url: str
    relay_state: str = ""


class SAMLCallbackRequest(BaseModel):
    """Handle SAML callback."""

    saml_response: str


class SSOLoginResponse(BaseModel):
    """Response from SSO login."""

    user: dict
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


# ── Connection Management (Admin only) ──────────────────────────────


@router.get(
    "/connections",
    response_model=list[SSOConnectionResponse],
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def list_connections(
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List all SSO connections for the organization."""
    connections = await _sso_service.list_connections(
        org_id=uuid.UUID(payload.org_id),
        db=db,
    )
    return connections


@router.post(
    "/connections",
    response_model=SSOConnectionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def create_connection(
    body: SSOConnectionCreate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a new SSO connection (SAML or OIDC)."""
    config = body.model_dump(exclude_none=True)
    return await _sso_service.create_connection(
        org_id=uuid.UUID(payload.org_id),
        provider=body.provider,
        display_name=body.display_name,
        config=config,
        db=db,
    )


@router.get(
    "/connections/{connection_id}",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def get_connection(
    connection_id: uuid.UUID,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get details of a specific SSO connection."""
    conn = await _sso_service.get_connection(
        connection_id=connection_id,
        org_id=uuid.UUID(payload.org_id),
        db=db,
    )
    if conn is None:
        raise HTTPException(status_code=404, detail="SSO connection not found")
    return conn


@router.put(
    "/connections/{connection_id}",
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def update_connection(
    connection_id: uuid.UUID,
    body: SSOConnectionUpdate,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update an SSO connection."""
    updates = body.model_dump(exclude_none=True)
    result = await _sso_service.update_connection(
        connection_id=connection_id,
        org_id=uuid.UUID(payload.org_id),
        updates=updates,
        db=db,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="SSO connection not found")
    return result


@router.delete(
    "/connections/{connection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_role("admin", "owner"))],
)
async def delete_connection(
    connection_id: uuid.UUID,
    payload: JWTPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an SSO connection."""
    deleted = await _sso_service.delete_connection(
        connection_id=connection_id,
        org_id=uuid.UUID(payload.org_id),
        db=db,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="SSO connection not found")


# ── OIDC Auth Flow ───────────────────────────────────────────────────


@router.post("/connections/{connection_id}/oidc/authorize")
async def oidc_authorize(
    connection_id: uuid.UUID,
    body: OIDCAuthRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Initiate OIDC authentication flow. Returns the authorization URL."""
    # Look up connection's org_id from connection_id
    conn = await _get_connection_by_id(connection_id, db)
    auth_url = await _sso_service.get_oidc_auth_url(
        connection_id=connection_id,
        org_id=conn["org_id"],
        redirect_uri=body.redirect_uri,
        state=body.state,
        db=db,
    )
    return {"authorization_url": auth_url}


@router.post("/connections/{connection_id}/oidc/callback")
async def oidc_callback(
    connection_id: uuid.UUID,
    body: OIDCCallbackRequest,
    db: AsyncSession = Depends(get_db),
) -> SSOLoginResponse:
    """Handle OIDC callback with authorization code."""
    conn = await _get_connection_by_id(connection_id, db)
    result = await _sso_service.handle_oidc_callback(
        connection_id=connection_id,
        org_id=conn["org_id"],
        code=body.code,
        redirect_uri=body.redirect_uri,
        db=db,
    )
    return SSOLoginResponse(**result)


# ── SAML Auth Flow ───────────────────────────────────────────────────


@router.post("/connections/{connection_id}/saml/authorize")
async def saml_authorize(
    connection_id: uuid.UUID,
    body: SAMLAuthRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Initiate SAML authentication flow. Returns the SSO redirect URL."""
    conn = await _get_connection_by_id(connection_id, db)
    auth_url = await _sso_service.get_saml_auth_url(
        connection_id=connection_id,
        org_id=conn["org_id"],
        acs_url=body.acs_url,
        relay_state=body.relay_state,
        db=db,
    )
    return {"redirect_url": auth_url}


@router.post("/connections/{connection_id}/saml/callback")
async def saml_callback(
    connection_id: uuid.UUID,
    body: SAMLCallbackRequest,
    db: AsyncSession = Depends(get_db),
) -> SSOLoginResponse:
    """Handle SAML assertion response."""
    conn = await _get_connection_by_id(connection_id, db)
    result = await _sso_service.handle_saml_callback(
        connection_id=connection_id,
        org_id=conn["org_id"],
        saml_response=body.saml_response,
        db=db,
    )
    return SSOLoginResponse(**result)


# ── Helpers ──────────────────────────────────────────────────────────

async def _get_connection_by_id(connection_id: uuid.UUID, db: AsyncSession) -> dict:
    """Look up an SSO connection by ID to get its org_id."""
    from sqlalchemy import text

    result = await db.execute(
        text("SELECT id, org_id FROM sso_connections WHERE id = :id AND is_active = true"),
        {"id": connection_id},
    )
    row = result.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="SSO connection not found")
    return {"id": row.id, "org_id": row.org_id}
