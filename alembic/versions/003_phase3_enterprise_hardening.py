"""Phase 3: Enterprise Hardening schemas.

Adds SSO connections, enhanced audit logging, security policies,
session management, API keys, and breach notification tracking.

Revision ID: 003
Revises: 002
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── SSO Connections ──────────────────────────────────────────────
    op.create_table(
        "sso_connections",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("provider", sa.String(50), nullable=False),  # saml, oidc
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("issuer_url", sa.Text, nullable=True),
        sa.Column("metadata_url", sa.Text, nullable=True),
        sa.Column("metadata_xml", sa.Text, nullable=True),
        sa.Column("client_id", sa.String(512), nullable=True),
        sa.Column("client_secret_encrypted", sa.Text, nullable=True),
        sa.Column("discovery_endpoint", sa.Text, nullable=True),
        sa.Column("authorization_endpoint", sa.Text, nullable=True),
        sa.Column("token_endpoint", sa.Text, nullable=True),
        sa.Column("userinfo_endpoint", sa.Text, nullable=True),
        sa.Column("jwks_uri", sa.Text, nullable=True),
        sa.Column("scopes", ARRAY(sa.Text), server_default="{openid,profile,email}"),
        sa.Column("attribute_mapping", JSONB, server_default="{}"),
        sa.Column("default_role", sa.String(50), server_default="'member'"),
        sa.Column("auto_provision_users", sa.Boolean, server_default="true"),
        sa.Column("enforce_sso", sa.Boolean, server_default="false"),
        sa.Column("is_active", sa.Boolean, server_default="true"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_sso_connections_org_provider", "sso_connections", ["org_id", "provider"], unique=True)

    # ── Enhanced Audit Log ───────────────────────────────────────────
    # Add new columns to existing audit_logs table
    op.add_column("audit_logs", sa.Column("user_agent", sa.Text, nullable=True))
    op.add_column("audit_logs", sa.Column("session_id", sa.String(255), nullable=True))
    op.add_column("audit_logs", sa.Column("geo_location", JSONB, nullable=True))
    op.add_column("audit_logs", sa.Column("risk_level", sa.String(20), server_default="'low'"))
    op.add_column("audit_logs", sa.Column("category", sa.String(50), server_default="'general'"))
    op.add_column("audit_logs", sa.Column("outcome", sa.String(20), server_default="'success'"))
    op.add_column("audit_logs", sa.Column("duration_ms", sa.Float, nullable=True))
    op.add_column("audit_logs", sa.Column("request_id", sa.String(255), nullable=True))

    op.create_index("ix_audit_logs_category", "audit_logs", ["category"])
    op.create_index("ix_audit_logs_risk_level", "audit_logs", ["risk_level"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_resource_type_action", "audit_logs", ["resource_type", "action"])

    # ── Security Policies ────────────────────────────────────────────
    op.create_table(
        "security_policies",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("password_min_length", sa.Integer, server_default="12"),
        sa.Column("password_require_uppercase", sa.Boolean, server_default="true"),
        sa.Column("password_require_number", sa.Boolean, server_default="true"),
        sa.Column("password_require_special", sa.Boolean, server_default="true"),
        sa.Column("mfa_required", sa.Boolean, server_default="false"),
        sa.Column("mfa_methods", ARRAY(sa.Text), server_default="{totp,webauthn}"),
        sa.Column("session_timeout_minutes", sa.Integer, server_default="480"),
        sa.Column("max_concurrent_sessions", sa.Integer, server_default="5"),
        sa.Column("ip_allowlist", ARRAY(sa.Text), nullable=True),
        sa.Column("ip_denylist", ARRAY(sa.Text), nullable=True),
        sa.Column("allowed_email_domains", ARRAY(sa.Text), nullable=True),
        sa.Column("data_retention_days", sa.Integer, server_default="365"),
        sa.Column("require_encryption_at_rest", sa.Boolean, server_default="true"),
        sa.Column("api_rate_limit_per_minute", sa.Integer, server_default="60"),
        sa.Column("max_api_keys_per_user", sa.Integer, server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── API Keys ─────────────────────────────────────────────────────
    op.create_table(
        "api_keys",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("key_hash", sa.String(512), nullable=False, unique=True),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("scopes", ARRAY(sa.Text), server_default="{read}"),
        sa.Column("rate_limit_per_minute", sa.Integer, server_default="60"),
        sa.Column("allowed_ips", ARRAY(sa.Text), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_ip", sa.String(45), nullable=True),
        sa.Column("is_active", sa.Boolean, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_api_keys_key_prefix", "api_keys", ["key_prefix"])

    # ── User Sessions ────────────────────────────────────────────────
    op.create_table(
        "user_sessions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("token_hash", sa.String(512), nullable=False, unique=True),
        sa.Column("refresh_token_hash", sa.String(512), nullable=True, unique=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.Text, nullable=True),
        sa.Column("geo_location", JSONB, nullable=True),
        sa.Column("device_fingerprint", sa.String(512), nullable=True),
        sa.Column("is_sso_session", sa.Boolean, server_default="false"),
        sa.Column("sso_connection_id", UUID(as_uuid=True), sa.ForeignKey("sso_connections.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])

    # ── Breach Incidents ─────────────────────────────────────────────
    op.create_table(
        "breach_incidents",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("severity", sa.String(20), nullable=False),  # critical, high, medium, low
        sa.Column("category", sa.String(100), nullable=False),  # unauthorized_access, data_leak, brute_force, etc.
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("affected_resources", JSONB, server_default="[]"),
        sa.Column("affected_user_ids", ARRAY(UUID(as_uuid=True)), nullable=True),
        sa.Column("source_ip", sa.String(45), nullable=True),
        sa.Column("detection_method", sa.String(100), nullable=False),  # automated, manual, user_report
        sa.Column("status", sa.String(50), nullable=False, server_default="'detected'"),  # detected, investigating, contained, resolved, closed
        sa.Column("containment_actions", JSONB, server_default="[]"),
        sa.Column("notification_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", UUID(as_uuid=True), nullable=True),
        sa.Column("root_cause", sa.Text, nullable=True),
        sa.Column("remediation_steps", JSONB, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_breach_incidents_severity", "breach_incidents", ["severity"])
    op.create_index("ix_breach_incidents_status", "breach_incidents", ["status"])
    op.create_index("ix_breach_incidents_created_at", "breach_incidents", ["created_at"])

    # ── MCP Tool Access Tokens (scoped tokens) ───────────────────────
    op.create_table(
        "mcp_access_tokens",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("token_hash", sa.String(512), nullable=False, unique=True),
        sa.Column("resource_type", sa.String(50), nullable=False),  # sequence, structure, variant, pathway, literature
        sa.Column("allowed_tools", ARRAY(sa.Text), nullable=False),
        sa.Column("allowed_servers", ARRAY(sa.Text), nullable=False),
        sa.Column("max_calls_per_hour", sa.Integer, server_default="100"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("call_count", sa.Integer, server_default="0"),
        sa.Column("is_active", sa.Boolean, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_mcp_access_tokens_resource_type", "mcp_access_tokens", ["resource_type"])

    # ── MCP Server Kill Switch State ─────────────────────────────────
    op.create_table(
        "mcp_kill_switches",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("server_name", sa.String(255), nullable=False, unique=True),
        sa.Column("is_killed", sa.Boolean, server_default="false"),
        sa.Column("killed_by", UUID(as_uuid=True), nullable=True),
        sa.Column("kill_reason", sa.Text, nullable=True),
        sa.Column("killed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auto_resume_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Vendor Risk Assessments ──────────────────────────────────────
    op.create_table(
        "vendor_assessments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("vendor_name", sa.String(255), nullable=False),
        sa.Column("vendor_type", sa.String(100), nullable=False),  # cloud_provider, data_processor, api_provider, tool_provider
        sa.Column("risk_level", sa.String(20), nullable=False),  # critical, high, medium, low
        sa.Column("data_classification", sa.String(50), nullable=False),  # public, internal, confidential, restricted
        sa.Column("data_types_shared", ARRAY(sa.Text), server_default="{}"),
        sa.Column("encryption_in_transit", sa.Boolean, server_default="true"),
        sa.Column("encryption_at_rest", sa.Boolean, server_default="true"),
        sa.Column("soc2_certified", sa.Boolean, server_default="false"),
        sa.Column("hipaa_compliant", sa.Boolean, server_default="false"),
        sa.Column("gdpr_compliant", sa.Boolean, server_default="false"),
        sa.Column("subprocessors", JSONB, server_default="[]"),
        sa.Column("dpa_signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_notes", sa.Text, nullable=True),
        sa.Column("status", sa.String(50), server_default="'pending_review'"),  # pending_review, approved, conditionally_approved, rejected
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── RLS policies for new tenant-scoped tables ────────────────────
    for table in ["sso_connections", "api_keys", "user_sessions", "mcp_access_tokens"]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (org_id = current_setting('app.current_org')::uuid)
        """)

    # ── Updated_at triggers for new tables ───────────────────────────
    for table in ["sso_connections", "security_policies", "breach_incidents", "mcp_kill_switches", "vendor_assessments"]:
        op.execute(f"""
            CREATE TRIGGER set_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column()
        """)

    # ── Partition audit_logs by month for performance ────────────────
    # Create a function for automatic audit log cleanup based on retention
    op.execute("""
        CREATE OR REPLACE FUNCTION cleanup_expired_audit_logs(retention_days integer DEFAULT 365)
        RETURNS integer AS $$
        DECLARE
            deleted_count integer;
        BEGIN
            DELETE FROM audit_logs
            WHERE created_at < now() - (retention_days || ' days')::interval;
            GET DIAGNOSTICS deleted_count = ROW_COUNT;
            RETURN deleted_count;
        END;
        $$ LANGUAGE plpgsql
    """)

    # ── Function to clean up expired sessions ────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION cleanup_expired_sessions()
        RETURNS integer AS $$
        DECLARE
            deleted_count integer;
        BEGIN
            DELETE FROM user_sessions
            WHERE expires_at < now() OR revoked_at IS NOT NULL;
            GET DIAGNOSTICS deleted_count = ROW_COUNT;
            RETURN deleted_count;
        END;
        $$ LANGUAGE plpgsql
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS cleanup_expired_sessions()")
    op.execute("DROP FUNCTION IF EXISTS cleanup_expired_audit_logs(integer)")

    op.drop_table("vendor_assessments")
    op.drop_table("mcp_kill_switches")
    op.drop_table("mcp_access_tokens")
    op.drop_table("breach_incidents")
    op.drop_table("user_sessions")
    op.drop_table("api_keys")
    op.drop_table("security_policies")
    op.drop_table("sso_connections")

    op.drop_column("audit_logs", "request_id")
    op.drop_column("audit_logs", "duration_ms")
    op.drop_column("audit_logs", "outcome")
    op.drop_column("audit_logs", "category")
    op.drop_column("audit_logs", "risk_level")
    op.drop_column("audit_logs", "geo_location")
    op.drop_column("audit_logs", "session_id")
    op.drop_column("audit_logs", "user_agent")
