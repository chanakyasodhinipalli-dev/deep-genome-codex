"""Phase 5: Scale & Go-to-Market.

Adds design partners, onboarding tracking, PLG analytics events,
blog subscribers, enterprise contact requests, and marketplace
listing management tables.

Revision ID: 005
Revises: 004
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Design Partners ──────────────────────────────────────────────
    op.create_table(
        "design_partners",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("contact_name", sa.String(255), nullable=False),
        sa.Column("contact_email", sa.String(255), nullable=False),
        sa.Column("industry", sa.String(100), nullable=False),
        sa.Column("company_size", sa.String(50), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="'applied'"),
        sa.Column("region", sa.String(50), nullable=False, server_default="'us'"),
        sa.Column("partnership_start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("partnership_end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("feedback_score", sa.Integer, nullable=True),
        sa.Column("use_case_summary", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_design_partners_status", "design_partners", ["status"])
    op.create_index("ix_design_partners_industry", "design_partners", ["industry"])
    op.create_index("ix_design_partners_region", "design_partners", ["region"])

    # ── Onboarding Records ───────────────────────────────────────────
    op.create_table(
        "onboarding_records",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("role", sa.String(100), nullable=True),
        sa.Column("organization_type", sa.String(100), nullable=True),
        sa.Column("research_areas", ARRAY(sa.Text), nullable=True),
        sa.Column("first_project_name", sa.String(255), nullable=True),
        sa.Column("first_project_organism", sa.String(100), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("skipped", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # ── PLG Events ───────────────────────────────────────────────────
    op.create_table(
        "plg_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("event_data", JSONB, nullable=True),
        sa.Column("session_id", sa.String(255), nullable=True),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("utm_source", sa.String(255), nullable=True),
        sa.Column("utm_medium", sa.String(255), nullable=True),
        sa.Column("utm_campaign", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_plg_events_event_type_created_at", "plg_events", ["event_type", "created_at"])
    op.create_index("ix_plg_events_org_id_created_at", "plg_events", ["org_id", "created_at"])
    op.create_index("ix_plg_events_source", "plg_events", ["source"])

    # ── Blog Subscribers ─────────────────────────────────────────────
    op.create_table(
        "blog_subscribers",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("institution", sa.String(255), nullable=True),
        sa.Column("subscribed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("unsubscribed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
    )

    op.create_index("ix_blog_subscribers_is_active", "blog_subscribers", ["is_active"])

    # ── Contact Requests ─────────────────────────────────────────────
    op.create_table(
        "contact_requests",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("first_name", sa.String(255), nullable=False),
        sa.Column("last_name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("company", sa.String(255), nullable=True),
        sa.Column("job_title", sa.String(255), nullable=True),
        sa.Column("company_size", sa.String(50), nullable=True),
        sa.Column("message", sa.Text, nullable=True),
        sa.Column("request_type", sa.String(50), nullable=False, server_default="'general'"),
        sa.Column("status", sa.String(50), nullable=False, server_default="'new'"),
        sa.Column("assigned_to", sa.String(255), nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_contact_requests_status", "contact_requests", ["status"])
    op.create_index("ix_contact_requests_request_type", "contact_requests", ["request_type"])
    op.create_index("ix_contact_requests_created_at", "contact_requests", ["created_at"])

    # ── Marketplace Listings ─────────────────────────────────────────
    op.create_table(
        "marketplace_listings",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("product_id", sa.String(255), nullable=False),
        sa.Column("listing_status", sa.String(50), nullable=False, server_default="'draft'"),
        sa.Column("plan_mapping", JSONB, nullable=True),
        sa.Column("metering_config", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_marketplace_listings_provider", "marketplace_listings", ["provider"])
    op.create_index("ix_marketplace_listings_listing_status", "marketplace_listings", ["listing_status"])

    # ── RLS policies for tenant-scoped tables ────────────────────────
    rls_tables = ["design_partners", "onboarding_records"]
    for table in rls_tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (org_id = current_setting('app.current_org')::uuid)
        """)

    # ── Updated_at triggers ──────────────────────────────────────────
    trigger_tables = [
        "design_partners",
        "contact_requests",
        "marketplace_listings",
    ]
    for table in trigger_tables:
        op.execute(f"""
            CREATE TRIGGER set_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column()
        """)

    # ── PLG funnel aggregation function ──────────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION get_plg_funnel(
            p_start_date timestamptz DEFAULT now() - interval '30 days',
            p_end_date timestamptz DEFAULT now()
        )
        RETURNS TABLE(
            stage_name text,
            user_count bigint,
            conversion_rate numeric
        ) AS $$
        DECLARE
            total_signups bigint;
        BEGIN
            SELECT count(DISTINCT user_id) INTO total_signups
            FROM plg_events
            WHERE event_type = 'signup'
              AND created_at BETWEEN p_start_date AND p_end_date;

            IF total_signups = 0 THEN
                total_signups := 1;
            END IF;

            RETURN QUERY
            WITH stages AS (
                SELECT
                    e.event_type::text AS stage,
                    count(DISTINCT e.user_id) AS cnt,
                    CASE
                        WHEN e.event_type = 'signup' THEN 1
                        WHEN e.event_type = 'onboarding_complete' THEN 2
                        WHEN e.event_type = 'first_upload' THEN 3
                        WHEN e.event_type = 'first_analysis' THEN 4
                        WHEN e.event_type = 'first_report' THEN 5
                        WHEN e.event_type = 'upgrade_click' THEN 6
                        WHEN e.event_type = 'checkout_started' THEN 7
                        WHEN e.event_type = 'checkout_completed' THEN 8
                        ELSE 99
                    END AS sort_order
                FROM plg_events e
                WHERE e.created_at BETWEEN p_start_date AND p_end_date
                  AND e.event_type IN (
                    'signup', 'onboarding_complete', 'first_upload',
                    'first_analysis', 'first_report', 'upgrade_click',
                    'checkout_started', 'checkout_completed'
                  )
                GROUP BY e.event_type
            )
            SELECT
                s.stage,
                s.cnt,
                round((s.cnt::numeric / total_signups) * 100, 2)
            FROM stages s
            ORDER BY s.sort_order;
        END;
        $$ LANGUAGE plpgsql
    """)

    # ── Weekly cohort retention function ──────────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION get_plg_cohort_retention(
            p_weeks integer DEFAULT 12
        )
        RETURNS TABLE(
            cohort_week date,
            signup_count bigint,
            week_number integer,
            active_count bigint,
            retention_rate numeric
        ) AS $$
        BEGIN
            RETURN QUERY
            WITH cohorts AS (
                SELECT
                    date_trunc('week', e.created_at)::date AS cw,
                    e.user_id
                FROM plg_events e
                WHERE e.event_type = 'signup'
                  AND e.created_at >= now() - (p_weeks || ' weeks')::interval
                GROUP BY 1, 2
            ),
            activity AS (
                SELECT DISTINCT
                    e.user_id,
                    date_trunc('week', e.created_at)::date AS activity_week
                FROM plg_events e
                WHERE e.created_at >= now() - (p_weeks || ' weeks')::interval
            )
            SELECT
                c.cw,
                count(DISTINCT c.user_id),
                ((a.activity_week - c.cw) / 7)::integer AS wn,
                count(DISTINCT a.user_id),
                round(
                    count(DISTINCT a.user_id)::numeric /
                    NULLIF(count(DISTINCT c.user_id), 0) * 100,
                    2
                )
            FROM cohorts c
            LEFT JOIN activity a ON a.user_id = c.user_id
                AND a.activity_week >= c.cw
            GROUP BY c.cw, wn
            ORDER BY c.cw, wn;
        END;
        $$ LANGUAGE plpgsql
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS get_plg_cohort_retention(integer)")
    op.execute("DROP FUNCTION IF EXISTS get_plg_funnel(timestamptz, timestamptz)")

    op.drop_table("marketplace_listings")
    op.drop_table("contact_requests")
    op.drop_table("blog_subscribers")
    op.drop_table("plg_events")
    op.drop_table("onboarding_records")
    op.drop_table("design_partners")
