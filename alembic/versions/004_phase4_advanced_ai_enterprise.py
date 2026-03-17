"""Phase 4: Advanced AI & Bioinformatics, Enterprise Features, HIPAA.

Adds Nextflow pipelines, protein design jobs, comparative genomics,
multi-omics integration, billing, collaboration, webhooks,
shared workspaces, data retention, and HIPAA compliance tables.

Revision ID: 004
Revises: 003
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Nextflow Pipelines ──────────────────────────────────────────
    op.create_table(
        "nextflow_pipelines",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("pipeline_url", sa.Text, nullable=False),
        sa.Column("revision", sa.String(100), nullable=False, server_default="'main'"),
        sa.Column("pipeline_type", sa.String(50), nullable=False, server_default="'nf-core'"),
        sa.Column("default_params", JSONB, nullable=True, server_default="'{}'"),
        sa.Column("resource_requirements", JSONB, nullable=True),
        sa.Column("is_public", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Nextflow Runs ───────────────────────────────────────────────
    op.create_table(
        "nextflow_runs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("pipeline_id", UUID(as_uuid=True), sa.ForeignKey("nextflow_pipelines.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("pipeline_name", sa.String(255), nullable=False),
        sa.Column("pipeline_url", sa.Text, nullable=False),
        sa.Column("revision", sa.String(100), nullable=False, server_default="'main'"),
        sa.Column("params", JSONB, nullable=True),
        sa.Column("config_overrides", JSONB, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="'submitted'"),
        sa.Column("session_id", sa.String(255), nullable=True),
        sa.Column("work_dir", sa.Text, nullable=True),
        sa.Column("output_dir", sa.Text, nullable=True),
        sa.Column("log_url", sa.Text, nullable=True),
        sa.Column("started_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Float, nullable=True),
        sa.Column("cpu_hours", sa.Float, nullable=True),
        sa.Column("memory_gb_hours", sa.Float, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("task_counts", JSONB, nullable=True),
        sa.Column("output_files", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_nextflow_runs_status", "nextflow_runs", ["status"])

    # ── Protein Design Jobs ─────────────────────────────────────────
    op.create_table(
        "protein_design_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("design_type", sa.String(50), nullable=False, server_default="'sequence_generation'"),
        sa.Column("template_sequence", sa.Text, nullable=True),
        sa.Column("design_constraints", JSONB, nullable=True),
        sa.Column("target_properties", JSONB, nullable=True),
        sa.Column("model", sa.String(50), nullable=False, server_default="'esm3'"),
        sa.Column("num_candidates", sa.Integer, nullable=False, server_default="10"),
        sa.Column("generated_sequences", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("quality_scores", JSONB, nullable=True),
        sa.Column("validation_results", JSONB, nullable=True),
        sa.Column("selected_candidates", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("status", sa.String(20), nullable=False, server_default="'pending'"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("started_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Comparative Genomics Jobs ───────────────────────────────────
    op.create_table(
        "comparative_genomics_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("analysis_type", sa.String(50), nullable=False, server_default="'whole_genome_alignment'"),
        sa.Column("reference_genome", sa.String(255), nullable=False),
        sa.Column("query_genomes", ARRAY(sa.Text), nullable=False),
        sa.Column("parameters", JSONB, nullable=True),
        sa.Column("alignment_results", JSONB, nullable=True),
        sa.Column("phylogenetic_tree", sa.Text, nullable=True),
        sa.Column("synteny_blocks", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("conserved_regions", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("divergent_regions", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("summary", sa.Text, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="'pending'"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Multi-Omics Integrations ────────────────────────────────────
    op.create_table(
        "multi_omics_integrations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("dataset_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
        sa.Column("omics_types", ARRAY(sa.Text), nullable=False),
        sa.Column("integration_method", sa.String(100), nullable=False, server_default="'concatenation'"),
        sa.Column("parameters", JSONB, nullable=True),
        sa.Column("correlation_matrix", JSONB, nullable=True),
        sa.Column("enrichment_results", JSONB, nullable=True),
        sa.Column("pathway_overlaps", JSONB, nullable=True),
        sa.Column("key_findings", JSONB, nullable=True, server_default="'[]'"),
        sa.Column("visualization_data", JSONB, nullable=True),
        sa.Column("summary", sa.Text, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="'pending'"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Usage Records (Billing) ─────────────────────────────────────
    op.create_table(
        "usage_records",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("resource_type", sa.String(50), nullable=False),
        sa.Column("resource_id", sa.String(255), nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("quantity", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("unit", sa.String(50), nullable=False, server_default="'request'"),
        sa.Column("cost_credits", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("metadata", JSONB, nullable=True),
        sa.Column("billing_period", sa.String(7), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_usage_records_resource_type", "usage_records", ["resource_type"])
    op.create_index("ix_usage_records_billing_period", "usage_records", ["billing_period"])

    # ── Billing Subscriptions ───────────────────────────────────────
    op.create_table(
        "billing_subscriptions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("stripe_customer_id", sa.String(255), nullable=True, unique=True),
        sa.Column("stripe_subscription_id", sa.String(255), nullable=True, unique=True),
        sa.Column("plan", sa.String(50), nullable=False, server_default="'academic'"),
        sa.Column("status", sa.String(50), nullable=False, server_default="'active'"),
        sa.Column("ai_credits_balance", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("ai_credits_used_this_period", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("billing_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("monthly_invoice_amount", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("payment_method_last4", sa.String(4), nullable=True),
        sa.Column("payment_method_brand", sa.String(20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Comments ────────────────────────────────────────────────────
    op.create_table(
        "comments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("target_type", sa.String(50), nullable=False),
        sa.Column("target_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("parent_id", UUID(as_uuid=True), sa.ForeignKey("comments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("author_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("mentioned_user_ids", ARRAY(UUID(as_uuid=True)), nullable=True),
        sa.Column("is_resolved", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_comments_target", "comments", ["target_type", "target_id"])

    # ── Activity Feed ───────────────────────────────────────────────
    op.create_table(
        "activity_feed",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(50), nullable=False),
        sa.Column("resource_id", sa.String(255), nullable=True),
        sa.Column("resource_name", sa.String(500), nullable=True),
        sa.Column("details", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_activity_feed_created_at", "activity_feed", ["created_at"])

    # ── Analysis Config Versions ────────────────────────────────────
    op.create_table(
        "analysis_config_versions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("analysis_type", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("change_summary", sa.Text, nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_version_id", UUID(as_uuid=True), sa.ForeignKey("analysis_config_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Webhooks ────────────────────────────────────────────────────
    op.create_table(
        "webhooks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("secret", sa.String(512), nullable=False),
        sa.Column("events", ARRAY(sa.Text), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_response_code", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Webhook Deliveries ──────────────────────────────────────────
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("webhook_id", UUID(as_uuid=True), sa.ForeignKey("webhooks.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("response_code", sa.Integer, nullable=True),
        sa.Column("response_body", sa.Text, nullable=True),
        sa.Column("duration_ms", sa.Float, nullable=True),
        sa.Column("success", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("attempt_number", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Shared Workspaces ───────────────────────────────────────────
    op.create_table(
        "shared_workspaces",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("member_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
        sa.Column("settings", JSONB, nullable=True, server_default="'{}'"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── Data Retention Policies ─────────────────────────────────────
    op.create_table(
        "data_retention_policies",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("analysis_retention_days", sa.Integer, nullable=False, server_default="365"),
        sa.Column("dataset_retention_days", sa.Integer, nullable=False, server_default="730"),
        sa.Column("audit_log_retention_days", sa.Integer, nullable=False, server_default="2555"),
        sa.Column("report_retention_days", sa.Integer, nullable=False, server_default="1825"),
        sa.Column("deleted_data_purge_days", sa.Integer, nullable=False, server_default="30"),
        sa.Column("auto_purge_enabled", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("last_purge_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_purge_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── HIPAA Business Associate Agreements ─────────────────────────
    op.create_table(
        "hipaa_business_associates",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("covered_entity_name", sa.String(500), nullable=False),
        sa.Column("covered_entity_contact", sa.String(320), nullable=False),
        sa.Column("baa_document_s3_key", sa.String(512), nullable=True),
        sa.Column("signed_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expiry_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="'draft'"),
        sa.Column("phi_types_authorized", ARRAY(sa.Text), nullable=True),
        sa.Column("permitted_uses", ARRAY(sa.Text), nullable=True),
        sa.Column("encryption_requirements", JSONB, nullable=True),
        sa.Column("breach_notification_contact", sa.String(320), nullable=True),
        sa.Column("breach_notification_timeline_hours", sa.Integer, nullable=False, server_default="24"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── HIPAA Audit Entries ─────────────────────────────────────────
    op.create_table(
        "hipaa_audit_entries",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("phi_type", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", sa.String(255), nullable=False),
        sa.Column("access_reason", sa.Text, nullable=False),
        sa.Column("data_classification", sa.String(50), nullable=False, server_default="'restricted'"),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.Text, nullable=True),
        sa.Column("encryption_used", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("cmk_key_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_hipaa_audit_entries_phi_type", "hipaa_audit_entries", ["phi_type"])
    op.create_index("ix_hipaa_audit_entries_created_at", "hipaa_audit_entries", ["created_at"])

    # ── RLS policies for tenant-scoped tables ───────────────────────
    rls_tables = [
        "nextflow_pipelines", "nextflow_runs", "protein_design_jobs",
        "comparative_genomics_jobs", "multi_omics_integrations",
        "usage_records", "comments", "activity_feed",
        "analysis_config_versions", "webhooks", "shared_workspaces",
    ]
    for table in rls_tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (org_id = current_setting('app.current_org')::uuid)
        """)

    # ── Updated_at triggers for new tables ───────────────────────────
    trigger_tables = [
        "nextflow_pipelines", "nextflow_runs", "protein_design_jobs",
        "comparative_genomics_jobs", "multi_omics_integrations",
        "usage_records", "billing_subscriptions", "comments",
        "activity_feed", "analysis_config_versions", "webhooks",
        "shared_workspaces", "data_retention_policies",
        "hipaa_business_associates",
    ]
    for table in trigger_tables:
        op.execute(f"""
            CREATE TRIGGER set_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column()
        """)

    # ── Usage aggregation function ──────────────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION get_org_usage_summary(
            p_org_id uuid,
            p_period text DEFAULT NULL
        )
        RETURNS TABLE(
            resource_type text,
            total_quantity numeric,
            total_credits numeric,
            request_count bigint
        ) AS $$
        BEGIN
            RETURN QUERY
            SELECT
                ur.resource_type::text,
                SUM(ur.quantity)::numeric,
                SUM(ur.cost_credits)::numeric,
                COUNT(*)::bigint
            FROM usage_records ur
            WHERE ur.org_id = p_org_id
              AND (p_period IS NULL OR ur.billing_period = p_period)
            GROUP BY ur.resource_type;
        END;
        $$ LANGUAGE plpgsql
    """)

    # ── HIPAA audit cleanup function ────────────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION archive_hipaa_audit_entries(retention_days integer DEFAULT 2555)
        RETURNS integer AS $$
        DECLARE
            archived_count integer;
        BEGIN
            WITH archived AS (
                DELETE FROM hipaa_audit_entries
                WHERE created_at < now() - (retention_days || ' days')::interval
                RETURNING *
            )
            SELECT count(*) INTO archived_count FROM archived;
            RETURN archived_count;
        END;
        $$ LANGUAGE plpgsql
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS archive_hipaa_audit_entries(integer)")
    op.execute("DROP FUNCTION IF EXISTS get_org_usage_summary(uuid, text)")

    op.drop_table("hipaa_audit_entries")
    op.drop_table("hipaa_business_associates")
    op.drop_table("data_retention_policies")
    op.drop_table("shared_workspaces")
    op.drop_table("webhook_deliveries")
    op.drop_table("webhooks")
    op.drop_table("analysis_config_versions")
    op.drop_table("activity_feed")
    op.drop_table("comments")
    op.drop_table("billing_subscriptions")
    op.drop_table("usage_records")
    op.drop_table("multi_omics_integrations")
    op.drop_table("comparative_genomics_jobs")
    op.drop_table("protein_design_jobs")
    op.drop_table("nextflow_runs")
    op.drop_table("nextflow_pipelines")
