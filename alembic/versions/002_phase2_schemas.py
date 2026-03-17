"""Phase 2 schemas - workflow nodes, reasoning traces, structure predictions,
pathway analyses, enhanced reports, embeddings metadata

Revision ID: 002
Revises: 001
Create Date: 2026-03-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Workflow Nodes ────────────────────────────────────────────────
    op.create_table(
        "workflow_nodes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "workflow_id",
            UUID(as_uuid=True),
            sa.ForeignKey("research_workflows.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_type", sa.String(50), nullable=False),
        sa.Column("node_name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("input_data", JSONB),
        sa.Column("output_data", JSONB),
        sa.Column("error_message", sa.Text),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("duration_seconds", sa.Float),
        sa.Column("parent_node_ids", ARRAY(UUID(as_uuid=True)), server_default=sa.text("'{}'::uuid[]")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_workflow_nodes_workflow", "workflow_nodes", ["workflow_id"])

    # ── Reasoning Traces ─────────────────────────────────────────────
    op.create_table(
        "reasoning_traces",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "workflow_id",
            UUID(as_uuid=True),
            sa.ForeignKey("research_workflows.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "node_id",
            UUID(as_uuid=True),
            sa.ForeignKey("workflow_nodes.id", ondelete="CASCADE"),
        ),
        sa.Column("agent_type", sa.String(50), nullable=False),
        sa.Column("step_index", sa.Integer, nullable=False),
        sa.Column("action", sa.String(255), nullable=False),
        sa.Column("tool_name", sa.String(255)),
        sa.Column("tool_arguments", JSONB),
        sa.Column("tool_result_summary", sa.Text),
        sa.Column("reasoning", sa.Text),
        sa.Column("confidence", sa.Float),
        sa.Column("duration_ms", sa.Float),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_reasoning_traces_workflow", "reasoning_traces", ["workflow_id"])
    op.create_index("idx_reasoning_traces_node", "reasoning_traces", ["node_id"])

    # ── Structure Predictions ────────────────────────────────────────
    op.create_table(
        "structure_predictions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("sequences", ARRAY(sa.Text), nullable=False),
        sa.Column("ligands", ARRAY(sa.Text)),
        sa.Column("model", sa.String(50), nullable=False),
        sa.Column("pdb_data", sa.Text),
        sa.Column("mmcif_data", sa.Text),
        sa.Column("quality_metrics", JSONB),
        sa.Column("annotations", JSONB),
        sa.Column("s3_key", sa.String(512)),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_structure_predictions_project", "structure_predictions", ["project_id"])
    op.create_index("idx_structure_predictions_org", "structure_predictions", ["org_id"])

    # ── Pathway Analyses ─────────────────────────────────────────────
    op.create_table(
        "pathway_analyses",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("gene_list", ARRAY(sa.Text), nullable=False),
        sa.Column("organism", sa.String(255), nullable=False, server_default="Homo sapiens"),
        sa.Column("enrichment_results", JSONB),
        sa.Column("interaction_network", JSONB),
        sa.Column("drug_targets", JSONB),
        sa.Column("summary", sa.Text),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_pathway_analyses_project", "pathway_analyses", ["project_id"])

    # ── Enhanced Reports (drop and recreate with new columns) ────────
    # Drop the existing reports table from 001 and recreate with Phase 2 schema.
    # First drop RLS policy and triggers from the old table.
    op.execute("DROP POLICY IF EXISTS tenant_isolation_reports ON reports")
    op.execute("DROP TRIGGER IF EXISTS update_reports_updated_at ON reports")
    op.drop_table("reports")

    op.create_table(
        "reports",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column(
            "workflow_id",
            UUID(as_uuid=True),
            sa.ForeignKey("research_workflows.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("template", sa.String(100), nullable=False, server_default="default"),
        sa.Column("format", sa.String(20), nullable=False, server_default="markdown"),
        sa.Column("content", sa.Text),
        sa.Column("sections", JSONB),
        sa.Column("figures", JSONB, server_default=sa.text("'[]'::jsonb")),
        sa.Column("tables", JSONB, server_default=sa.text("'[]'::jsonb")),
        sa.Column("citations", JSONB, server_default=sa.text("'[]'::jsonb")),
        sa.Column("s3_key", sa.String(512)),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_reports_project", "reports", ["project_id"])
    op.create_index("idx_reports_workflow", "reports", ["workflow_id"])

    # ── Embeddings Metadata ──────────────────────────────────────────
    op.create_table(
        "embeddings_metadata",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False),
        sa.Column("dataset_id", UUID(as_uuid=True)),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("dimensions", sa.Integer, nullable=False),
        sa.Column("record_count", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("qdrant_collection", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_embeddings_metadata_org", "embeddings_metadata", ["org_id"])

    # ── Row Level Security ───────────────────────────────────────────
    op.execute("ALTER TABLE structure_predictions ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_structures ON structure_predictions "
        "USING (org_id = current_setting('app.current_org', true)::uuid)"
    )

    op.execute("ALTER TABLE pathway_analyses ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_pathways ON pathway_analyses "
        "USING (org_id = current_setting('app.current_org', true)::uuid)"
    )

    op.execute("ALTER TABLE reports ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_reports ON reports "
        "USING (org_id = current_setting('app.current_org', true)::uuid)"
    )

    op.execute("ALTER TABLE embeddings_metadata ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_embeddings ON embeddings_metadata "
        "USING (org_id = current_setting('app.current_org', true)::uuid)"
    )

    # ── updated_at triggers for new tables ───────────────────────────
    for table in [
        "structure_predictions",
        "pathway_analyses",
        "reports",
        "embeddings_metadata",
    ]:
        op.execute(f"""
            CREATE TRIGGER update_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """)


def downgrade() -> None:
    # Drop triggers
    for table in [
        "structure_predictions",
        "pathway_analyses",
        "reports",
        "embeddings_metadata",
    ]:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table}_updated_at ON {table}")

    # Drop RLS policies
    op.execute("DROP POLICY IF EXISTS tenant_isolation_embeddings ON embeddings_metadata")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_reports ON reports")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_pathways ON pathway_analyses")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_structures ON structure_predictions")

    # Drop new tables
    op.drop_table("embeddings_metadata")
    op.drop_table("reports")
    op.drop_table("pathway_analyses")
    op.drop_table("structure_predictions")
    op.drop_table("reasoning_traces")
    op.drop_table("workflow_nodes")

    # Recreate original reports table from 001
    op.create_table(
        "reports",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "workflow_id",
            UUID(as_uuid=True),
            sa.ForeignKey("research_workflows.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("content", sa.Text),
        sa.Column("format", sa.String(50), nullable=False, server_default="markdown"),
        sa.Column("s3_key", sa.String(1024)),
        sa.Column("metadata", JSONB, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_reports_org_id", "reports", ["org_id"])
    op.create_index("ix_reports_project_id", "reports", ["project_id"])

    op.execute("ALTER TABLE reports ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation_reports ON reports "
        "USING (org_id = current_setting('app.current_org', true)::uuid)"
    )

    op.execute("""
        CREATE TRIGGER update_reports_updated_at
        BEFORE UPDATE ON reports
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    """)
