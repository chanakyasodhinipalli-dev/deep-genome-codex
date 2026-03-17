"""Enterprise SSO service supporting SAML 2.0 and OIDC federation.

Enables organizations to connect their identity providers (Okta, Azure AD,
Google Workspace, etc.) for single sign-on. Supports both SAML and OIDC
protocols with automatic user provisioning.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from jose import jwt as jose_jwt
from sqlalchemy import select, update, delete, and_
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.audit import AuditCategory, AuditOutcome, audit_logger
from services.core.logging import get_logger
from services.core.models import Organization, User, UserRole
from services.core.security import FieldEncryptor, get_encryptor

from .config import AuthSettings

logger = get_logger("sso")


class SSOConnection:
    """Represents a configured SSO connection from the database."""

    def __init__(self, row: Any) -> None:
        self.id = row.id
        self.org_id = row.org_id
        self.provider = row.provider
        self.display_name = row.display_name
        self.issuer_url = row.issuer_url
        self.metadata_url = row.metadata_url
        self.metadata_xml = row.metadata_xml
        self.client_id = row.client_id
        self.client_secret_encrypted = row.client_secret_encrypted
        self.discovery_endpoint = row.discovery_endpoint
        self.authorization_endpoint = row.authorization_endpoint
        self.token_endpoint = row.token_endpoint
        self.userinfo_endpoint = row.userinfo_endpoint
        self.jwks_uri = row.jwks_uri
        self.scopes = row.scopes or ["openid", "profile", "email"]
        self.attribute_mapping = row.attribute_mapping or {}
        self.default_role = row.default_role or "member"
        self.auto_provision_users = row.auto_provision_users
        self.enforce_sso = row.enforce_sso
        self.is_active = row.is_active


class SSOService:
    """Manages enterprise SSO connections and authentication flows."""

    def __init__(self, settings: AuthSettings) -> None:
        self.settings = settings
        self._encryptor: FieldEncryptor | None = None

    @property
    def encryptor(self) -> FieldEncryptor:
        if self._encryptor is None:
            self._encryptor = get_encryptor(self.settings)
        return self._encryptor

    # ── Connection CRUD ──────────────────────────────────────────────

    async def create_connection(
        self,
        org_id: uuid.UUID,
        provider: str,
        display_name: str,
        config: dict[str, Any],
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Create a new SSO connection for an organization."""
        from sqlalchemy import text

        # Encrypt client secret if provided
        client_secret_enc = None
        if config.get("client_secret"):
            client_secret_enc = self.encryptor.encrypt(config["client_secret"])

        conn_id = uuid.uuid4()

        # If OIDC, auto-discover endpoints from discovery URL
        endpoints = {}
        if provider == "oidc" and config.get("discovery_endpoint"):
            endpoints = await self._discover_oidc_endpoints(config["discovery_endpoint"])

        await db.execute(
            text("""
                INSERT INTO sso_connections (
                    id, org_id, provider, display_name, issuer_url,
                    metadata_url, metadata_xml, client_id, client_secret_encrypted,
                    discovery_endpoint, authorization_endpoint, token_endpoint,
                    userinfo_endpoint, jwks_uri, scopes, attribute_mapping,
                    default_role, auto_provision_users, enforce_sso, is_active
                ) VALUES (
                    :id, :org_id, :provider, :display_name, :issuer_url,
                    :metadata_url, :metadata_xml, :client_id, :client_secret_encrypted,
                    :discovery_endpoint, :authorization_endpoint, :token_endpoint,
                    :userinfo_endpoint, :jwks_uri, :scopes, :attribute_mapping::jsonb,
                    :default_role, :auto_provision_users, :enforce_sso, true
                )
            """),
            {
                "id": conn_id,
                "org_id": org_id,
                "provider": provider,
                "display_name": display_name,
                "issuer_url": config.get("issuer_url") or endpoints.get("issuer"),
                "metadata_url": config.get("metadata_url"),
                "metadata_xml": config.get("metadata_xml"),
                "client_id": config.get("client_id"),
                "client_secret_encrypted": client_secret_enc,
                "discovery_endpoint": config.get("discovery_endpoint"),
                "authorization_endpoint": config.get("authorization_endpoint") or endpoints.get("authorization_endpoint"),
                "token_endpoint": config.get("token_endpoint") or endpoints.get("token_endpoint"),
                "userinfo_endpoint": config.get("userinfo_endpoint") or endpoints.get("userinfo_endpoint"),
                "jwks_uri": config.get("jwks_uri") or endpoints.get("jwks_uri"),
                "scopes": config.get("scopes", ["openid", "profile", "email"]),
                "attribute_mapping": str(config.get("attribute_mapping", {})).replace("'", '"'),
                "default_role": config.get("default_role", "member"),
                "auto_provision_users": config.get("auto_provision_users", True),
                "enforce_sso": config.get("enforce_sso", False),
            },
        )

        await audit_logger.log_security_event(
            action="sso_connection_created",
            db=db,
            org_id=str(org_id),
            details={"provider": provider, "display_name": display_name, "connection_id": str(conn_id)},
        )

        return {
            "id": str(conn_id),
            "org_id": str(org_id),
            "provider": provider,
            "display_name": display_name,
            "is_active": True,
        }

    async def list_connections(
        self, org_id: uuid.UUID, db: AsyncSession
    ) -> list[dict[str, Any]]:
        """List all SSO connections for an organization."""
        from sqlalchemy import text

        result = await db.execute(
            text("""
                SELECT id, org_id, provider, display_name, issuer_url,
                       is_active, enforce_sso, auto_provision_users,
                       default_role, last_used_at, created_at
                FROM sso_connections
                WHERE org_id = :org_id
                ORDER BY created_at DESC
            """),
            {"org_id": org_id},
        )
        rows = result.fetchall()
        return [
            {
                "id": str(row.id),
                "org_id": str(row.org_id),
                "provider": row.provider,
                "display_name": row.display_name,
                "issuer_url": row.issuer_url,
                "is_active": row.is_active,
                "enforce_sso": row.enforce_sso,
                "auto_provision_users": row.auto_provision_users,
                "default_role": row.default_role,
                "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]

    async def get_connection(
        self, connection_id: uuid.UUID, org_id: uuid.UUID, db: AsyncSession
    ) -> dict[str, Any] | None:
        """Get a specific SSO connection."""
        from sqlalchemy import text

        result = await db.execute(
            text("""
                SELECT id, org_id, provider, display_name, issuer_url,
                       client_id, discovery_endpoint, authorization_endpoint,
                       token_endpoint, userinfo_endpoint, jwks_uri,
                       scopes, attribute_mapping, default_role,
                       auto_provision_users, enforce_sso, is_active,
                       last_used_at, created_at, updated_at
                FROM sso_connections
                WHERE id = :id AND org_id = :org_id
            """),
            {"id": connection_id, "org_id": org_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return {
            "id": str(row.id),
            "org_id": str(row.org_id),
            "provider": row.provider,
            "display_name": row.display_name,
            "issuer_url": row.issuer_url,
            "client_id": row.client_id,
            "discovery_endpoint": row.discovery_endpoint,
            "authorization_endpoint": row.authorization_endpoint,
            "token_endpoint": row.token_endpoint,
            "userinfo_endpoint": row.userinfo_endpoint,
            "jwks_uri": row.jwks_uri,
            "scopes": row.scopes,
            "attribute_mapping": row.attribute_mapping,
            "default_role": row.default_role,
            "auto_provision_users": row.auto_provision_users,
            "enforce_sso": row.enforce_sso,
            "is_active": row.is_active,
            "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
            "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
        }

    async def update_connection(
        self,
        connection_id: uuid.UUID,
        org_id: uuid.UUID,
        updates: dict[str, Any],
        db: AsyncSession,
    ) -> dict[str, Any] | None:
        """Update an SSO connection."""
        from sqlalchemy import text

        set_clauses = []
        params: dict[str, Any] = {"id": connection_id, "org_id": org_id}

        allowed_fields = {
            "display_name", "issuer_url", "metadata_url", "client_id",
            "discovery_endpoint", "authorization_endpoint", "token_endpoint",
            "userinfo_endpoint", "jwks_uri", "scopes", "default_role",
            "auto_provision_users", "enforce_sso", "is_active",
        }

        for field, value in updates.items():
            if field in allowed_fields:
                set_clauses.append(f"{field} = :{field}")
                params[field] = value
            elif field == "client_secret" and value:
                set_clauses.append("client_secret_encrypted = :client_secret_encrypted")
                params["client_secret_encrypted"] = self.encryptor.encrypt(value)

        if not set_clauses:
            return await self.get_connection(connection_id, org_id, db)

        set_clauses.append("updated_at = now()")
        set_sql = ", ".join(set_clauses)

        await db.execute(
            text(f"UPDATE sso_connections SET {set_sql} WHERE id = :id AND org_id = :org_id"),
            params,
        )

        await audit_logger.log_security_event(
            action="sso_connection_updated",
            db=db,
            org_id=str(org_id),
            details={"connection_id": str(connection_id), "updated_fields": list(updates.keys())},
        )

        return await self.get_connection(connection_id, org_id, db)

    async def delete_connection(
        self, connection_id: uuid.UUID, org_id: uuid.UUID, db: AsyncSession
    ) -> bool:
        """Delete an SSO connection."""
        from sqlalchemy import text

        result = await db.execute(
            text("DELETE FROM sso_connections WHERE id = :id AND org_id = :org_id"),
            {"id": connection_id, "org_id": org_id},
        )

        await audit_logger.log_security_event(
            action="sso_connection_deleted",
            db=db,
            org_id=str(org_id),
            details={"connection_id": str(connection_id)},
        )

        return result.rowcount > 0

    # ── OIDC Authentication Flow ─────────────────────────────────────

    async def get_oidc_auth_url(
        self,
        connection_id: uuid.UUID,
        org_id: uuid.UUID,
        redirect_uri: str,
        state: str,
        db: AsyncSession,
    ) -> str:
        """Generate the OIDC authorization URL for the SSO flow."""
        conn = await self.get_connection(connection_id, org_id, db)
        if conn is None or conn["provider"] != "oidc":
            raise ValueError("Invalid OIDC connection")

        params = {
            "client_id": conn["client_id"],
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": " ".join(conn.get("scopes") or ["openid", "profile", "email"]),
            "state": state,
            "nonce": hashlib.sha256(state.encode()).hexdigest()[:16],
        }

        auth_endpoint = conn.get("authorization_endpoint", "")
        return f"{auth_endpoint}?{urlencode(params)}"

    async def handle_oidc_callback(
        self,
        connection_id: uuid.UUID,
        org_id: uuid.UUID,
        code: str,
        redirect_uri: str,
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Handle the OIDC callback, exchange code for tokens, provision user."""
        from sqlalchemy import text

        conn_data = await self.get_connection(connection_id, org_id, db)
        if conn_data is None:
            raise ValueError("SSO connection not found")

        # Decrypt client secret
        client_secret = ""
        enc_result = await db.execute(
            text("SELECT client_secret_encrypted FROM sso_connections WHERE id = :id"),
            {"id": connection_id},
        )
        enc_row = enc_result.fetchone()
        if enc_row and enc_row.client_secret_encrypted:
            client_secret = self.encryptor.decrypt(enc_row.client_secret_encrypted)

        # Exchange authorization code for tokens
        token_data = await self._exchange_oidc_code(
            token_endpoint=conn_data["token_endpoint"],
            client_id=conn_data["client_id"],
            client_secret=client_secret,
            code=code,
            redirect_uri=redirect_uri,
        )

        # Get user info
        userinfo = await self._get_oidc_userinfo(
            userinfo_endpoint=conn_data["userinfo_endpoint"],
            access_token=token_data["access_token"],
        )

        # Map attributes
        mapping = conn_data.get("attribute_mapping") or {}
        email = userinfo.get(mapping.get("email", "email"), "")
        name = userinfo.get(mapping.get("name", "name"), email.split("@")[0] if email else "")
        sub = userinfo.get("sub", "")

        # Provision or update user
        user = await self._provision_sso_user(
            org_id=org_id,
            email=email,
            name=name,
            auth0_id=f"sso:{connection_id}:{sub}",
            default_role=conn_data.get("default_role", "member"),
            auto_provision=conn_data.get("auto_provision_users", True),
            db=db,
        )

        # Update last_used_at
        await db.execute(
            text("UPDATE sso_connections SET last_used_at = now() WHERE id = :id"),
            {"id": connection_id},
        )

        # Create session tokens
        access_token = self._create_token(str(user["id"]), str(org_id), "access")
        refresh_token = self._create_token(str(user["id"]), str(org_id), "refresh")

        await audit_logger.log_auth_event(
            action="sso_login",
            outcome=AuditOutcome.SUCCESS,
            db=db,
            org_id=str(org_id),
            user_id=str(user["id"]),
            details={"provider": "oidc", "connection_id": str(connection_id)},
        )

        return {
            "user": user,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": self.settings.access_token_expire_minutes * 60,
        }

    # ── SAML Authentication Flow ─────────────────────────────────────

    async def get_saml_auth_url(
        self,
        connection_id: uuid.UUID,
        org_id: uuid.UUID,
        acs_url: str,
        relay_state: str,
        db: AsyncSession,
    ) -> str:
        """Generate a SAML AuthnRequest URL.

        Constructs a redirect URL to the IdP's SSO endpoint with a
        base64-encoded, deflated SAML AuthnRequest.
        """
        import base64
        import zlib
        from xml.etree.ElementTree import Element, SubElement, tostring

        conn = await self.get_connection(connection_id, org_id, db)
        if conn is None or conn["provider"] != "saml":
            raise ValueError("Invalid SAML connection")

        issuer_url = conn.get("issuer_url", "")
        request_id = f"_dgr_{uuid.uuid4().hex}"

        # Build SAML AuthnRequest
        saml_ns = "urn:oasis:names:tc:SAML:2.0:protocol"
        assertion_ns = "urn:oasis:names:tc:SAML:2.0:assertion"

        authn_request = Element(f"{{{saml_ns}}}AuthnRequest")
        authn_request.set("xmlns:saml", assertion_ns)
        authn_request.set("ID", request_id)
        authn_request.set("Version", "2.0")
        authn_request.set("IssueInstant", datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        authn_request.set("Destination", issuer_url)
        authn_request.set("AssertionConsumerServiceURL", acs_url)
        authn_request.set("ProtocolBinding", "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST")

        issuer_elem = SubElement(authn_request, f"{{{assertion_ns}}}Issuer")
        issuer_elem.text = f"https://api.deepgenomeresearch.com/sso/saml/{connection_id}"

        name_id_policy = SubElement(authn_request, f"{{{saml_ns}}}NameIDPolicy")
        name_id_policy.set("Format", "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress")
        name_id_policy.set("AllowCreate", "true")

        xml_bytes = tostring(authn_request, encoding="unicode").encode("utf-8")
        deflated = zlib.compress(xml_bytes)[2:-4]
        encoded = base64.b64encode(deflated).decode()

        params = {
            "SAMLRequest": encoded,
            "RelayState": relay_state,
        }

        return f"{issuer_url}?{urlencode(params)}"

    async def handle_saml_callback(
        self,
        connection_id: uuid.UUID,
        org_id: uuid.UUID,
        saml_response: str,
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Handle the SAML assertion response from the IdP."""
        import base64
        from xml.etree.ElementTree import fromstring

        decoded = base64.b64decode(saml_response)
        root = fromstring(decoded)

        # Extract user attributes from SAML assertion
        ns = {
            "saml": "urn:oasis:names:tc:SAML:2.0:assertion",
            "samlp": "urn:oasis:names:tc:SAML:2.0:protocol",
        }

        # Check status
        status_elem = root.find(".//samlp:Status/samlp:StatusCode", ns)
        if status_elem is not None:
            status_value = status_elem.get("Value", "")
            if "Success" not in status_value:
                raise ValueError(f"SAML authentication failed: {status_value}")

        # Extract NameID (email)
        name_id_elem = root.find(".//saml:Subject/saml:NameID", ns)
        email = name_id_elem.text if name_id_elem is not None else ""

        # Extract attributes
        attributes: dict[str, str] = {}
        attr_statements = root.findall(".//saml:AttributeStatement/saml:Attribute", ns)
        for attr in attr_statements:
            attr_name = attr.get("Name", "")
            value_elem = attr.find("saml:AttributeValue", ns)
            if value_elem is not None and value_elem.text:
                attributes[attr_name] = value_elem.text

        conn_data = await self.get_connection(connection_id, org_id, db)
        mapping = conn_data.get("attribute_mapping", {}) if conn_data else {}

        name = attributes.get(mapping.get("name", "displayName"), email.split("@")[0] if email else "")
        subject_id = attributes.get("uid", email)

        user = await self._provision_sso_user(
            org_id=org_id,
            email=email,
            name=name,
            auth0_id=f"saml:{connection_id}:{subject_id}",
            default_role=conn_data.get("default_role", "member") if conn_data else "member",
            auto_provision=conn_data.get("auto_provision_users", True) if conn_data else True,
            db=db,
        )

        # Update last_used_at
        from sqlalchemy import text
        await db.execute(
            text("UPDATE sso_connections SET last_used_at = now() WHERE id = :id"),
            {"id": connection_id},
        )

        access_token = self._create_token(str(user["id"]), str(org_id), "access")
        refresh_token = self._create_token(str(user["id"]), str(org_id), "refresh")

        await audit_logger.log_auth_event(
            action="sso_login",
            outcome=AuditOutcome.SUCCESS,
            db=db,
            org_id=str(org_id),
            user_id=str(user["id"]),
            details={"provider": "saml", "connection_id": str(connection_id)},
        )

        return {
            "user": user,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": self.settings.access_token_expire_minutes * 60,
        }

    # ── Helper methods ───────────────────────────────────────────────

    async def _discover_oidc_endpoints(self, discovery_url: str) -> dict[str, str]:
        """Fetch OIDC discovery document and extract endpoints."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(discovery_url)
            resp.raise_for_status()
            doc = resp.json()

        return {
            "issuer": doc.get("issuer", ""),
            "authorization_endpoint": doc.get("authorization_endpoint", ""),
            "token_endpoint": doc.get("token_endpoint", ""),
            "userinfo_endpoint": doc.get("userinfo_endpoint", ""),
            "jwks_uri": doc.get("jwks_uri", ""),
            "end_session_endpoint": doc.get("end_session_endpoint", ""),
        }

    async def _exchange_oidc_code(
        self,
        token_endpoint: str,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str,
    ) -> dict[str, Any]:
        """Exchange an OIDC authorization code for tokens."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                token_endpoint,
                data={
                    "grant_type": "authorization_code",
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            return resp.json()

    async def _get_oidc_userinfo(
        self,
        userinfo_endpoint: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Fetch user info from the OIDC userinfo endpoint."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            return resp.json()

    async def _provision_sso_user(
        self,
        org_id: uuid.UUID,
        email: str,
        name: str,
        auth0_id: str,
        default_role: str,
        auto_provision: bool,
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Provision or update a user from SSO authentication."""
        result = await db.execute(
            select(User).where(User.auth0_id == auth0_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            # Try to find by email in the same org
            result = await db.execute(
                select(User).where(and_(User.email == email, User.org_id == org_id))
            )
            user = result.scalar_one_or_none()

        if user is None:
            if not auto_provision:
                raise ValueError(f"User {email} not found and auto-provisioning is disabled")

            user = User(
                email=email,
                name=name,
                org_id=org_id,
                role=UserRole(default_role),
                auth0_id=auth0_id,
                is_active=True,
                last_login_at=datetime.now(UTC),
            )
            db.add(user)
            await db.flush()
        else:
            user.last_login_at = datetime.now(UTC)
            user.name = name
            if user.auth0_id.startswith("pending:"):
                user.auth0_id = auth0_id
                user.is_active = True
            await db.flush()

        return {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role.value if isinstance(user.role, UserRole) else user.role,
            "org_id": str(user.org_id),
        }

    def _create_token(self, user_id: str, org_id: str, token_type: str) -> str:
        """Create a JWT token."""
        now = datetime.now(UTC)
        if token_type == "access":
            exp = now + timedelta(minutes=self.settings.access_token_expire_minutes)
        else:
            exp = now + timedelta(days=self.settings.refresh_token_expire_days)

        payload = {
            "sub": user_id,
            "org": org_id,
            "iat": now,
            "exp": exp,
            "type": token_type,
        }
        return jose_jwt.encode(payload, self.settings.session_secret_key, algorithm="HS256")
