"""Phase 6: Enterprise Maturity.

Adds HITRUST compliance tracking, federated learning orchestration,
custom model fine-tuning, wet-lab integration, clinical trial
management, third-party integrations, and project role assignments.

Revision ID: 006
Revises: 005
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Enum types ────────────────────────────────────────────────────
    hitrust_control_status = sa.Enum(
        "not_assessed", "in_progress", "compliant", "non_compliant", "not_applicable",
        name="hitrust_control_status",
    )
    hitrust_control_status.create(op.get_bind(), checkfirst=True)

    federated_learning_job_status = sa.Enum(
        "created", "recruiting", "training", "aggregating", "complete", "failed", "cancelled",
        name="federated_learning_job_status",
    )
    federated_learning_job_status.create(op.get_bind(), checkfirst=True)

    finetuning_job_status = sa.Enum(
        "queued", "preparing", "training", "evaluating", "complete", "failed", "cancelled",
        name="finetuning_job_status",
    )
    finetuning_job_status.create(op.get_bind(), checkfirst=True)

    wetlab_platform_type = sa.Enum(
        "opentrons", "hamilton", "beckman", "tecan", "custom",
        name="wetlab_platform_type",
    )
    wetlab_platform_type.create(op.get_bind(), checkfirst=True)

    wetlab_experiment_status = sa.Enum(
        "designed", "submitted", "running", "complete", "failed", "cancelled",
        name="wetlab_experiment_status",
    )
    wetlab_experiment_status.create(op.get_bind(), checkfirst=True)

    clinical_trial_phase = sa.Enum(
        "preclinical", "phase_1", "phase_2", "phase_3", "phase_4", "post_market",
        name="clinical_trial_phase",
    )
    clinical_trial_phase.create(op.get_bind(), checkfirst=True)

    # ── HITRUST Assessments ───────────────────────────────────────────
    op.create_table(
        "hitrust_assessments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("assessment_id", sa.String(255), nullable=False, unique=True),
        sa.Column("assessor_organization", sa.String(500), nullable=False),
        sa.Column("assessment_type", sa.String(100), nullable=False, server_default="'validated'"),
        sa.Column("csf_version", sa.String(20), nullable=False, server_default="'11.3'"),
        sa.Column("overall_maturity_score", sa.Float, nullable=True),
        sa.Column("target_maturity_level", sa.String(50), nullable=False, server_default="'3'"),
        sa.Column("status", sa.String(50), nullable=False, server_default="'not_started'"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_assessment_due", sa.DateTime(timezone=True), nullable=True),
        sa.Column("corrective_action_plan", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_hitrust_assessments_status", "hitrust_assessments", ["status"])

    # ── HITRUST Control Mappings ──────────────────────────────────────
    op.create_table(
        "hitrust_control_mappings",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("assessment_id", UUID(as_uuid=True), sa.ForeignKey("hitrust_assessments.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("control_reference", sa.String(50), nullable=False),
        sa.Column("control_category", sa.String(255), nullable=False),
        sa.Column("control_name", sa.String(500), nullable=False),
        sa.Column("control_objective", sa.Text, nullable=False),
        sa.Column("implementation_status", hitrust_control_status, nullable=False, server_default="'not_assessed'"),
        sa.Column("maturity_level", sa.Integer, nullable=False, server_default="0"),
        sa.Column("evidence_references", ARRAY(sa.Text), nullable=True),
        sa.Column("gap_description", sa.Text, nullable=True),
        sa.Column("remediation_plan", sa.Text, nullable=True),
        sa.Column("remediation_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responsible_party", sa.String(255), nullable=True),
        sa.Column("last_assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_hitrust_control_mappings_control_reference", "hitrust_control_mappings", ["control_reference"])
    op.create_index("ix_hitrust_control_mappings_implementation_status", "hitrust_control_mappings", ["implementation_status"])

    # ── Federated Learning Jobs ───────────────────────────────────────
    op.create_table(
        "federated_learning_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("model_type", sa.String(100), nullable=False),
        sa.Column("base_model_uri", sa.String(512), nullable=False),
        sa.Column("aggregation_strategy", sa.String(50), nullable=False, server_default="'fedavg'"),
        sa.Column("differential_privacy_epsilon", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("differential_privacy_delta", sa.Float, nullable=False, server_default="0.00001"),
        sa.Column("secure_aggregation", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("min_participants", sa.Integer, nullable=False, server_default="3"),
        sa.Column("max_rounds", sa.Integer, nullable=False, server_default="100"),
        sa.Column("current_round", sa.Integer, nullable=False, server_default="0"),
        sa.Column("status", federated_learning_job_status, nullable=False, server_default="'created'"),
        sa.Column("participating_org_ids", ARRAY(UUID(as_uuid=True)), nullable=True),
        sa.Column("global_model_uri", sa.String(512), nullable=True),
        sa.Column("metrics", JSONB, nullable=True),
        sa.Column("hyperparameters", JSONB, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_federated_learning_jobs_status", "federated_learning_jobs", ["status"])
    op.create_index("ix_federated_learning_jobs_model_type", "federated_learning_jobs", ["model_type"])
    op.create_index("ix_federated_learning_jobs_created_by", "federated_learning_jobs", ["created_by"])

    # ── Federated Learning Participants ───────────────────────────────
    op.create_table(
        "federated_learning_participants",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("job_id", UUID(as_uuid=True), sa.ForeignKey("federated_learning_jobs.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="'enrolled'"),
        sa.Column("local_dataset_hash", sa.String(128), nullable=True),
        sa.Column("local_sample_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("rounds_completed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_contribution_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("local_metrics", JSONB, nullable=True),
        sa.Column("consent_given_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_use_agreement_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_federated_learning_participants_status", "federated_learning_participants", ["status"])

    # ── Fine-tuning Jobs ──────────────────────────────────────────────
    op.create_table(
        "finetuning_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("base_model", sa.String(255), nullable=False),
        sa.Column("target_task", sa.String(100), nullable=False),
        sa.Column("dataset_uri", sa.String(512), nullable=False),
        sa.Column("dataset_format", sa.String(50), nullable=False),
        sa.Column("training_config", JSONB, nullable=False),
        sa.Column("validation_split", sa.Float, nullable=False, server_default="0.1"),
        sa.Column("test_split", sa.Float, nullable=False, server_default="0.1"),
        sa.Column("num_epochs", sa.Integer, nullable=False, server_default="10"),
        sa.Column("batch_size", sa.Integer, nullable=False, server_default="32"),
        sa.Column("learning_rate", sa.Float, nullable=False, server_default="0.0001"),
        sa.Column("gpu_type", sa.String(50), nullable=False, server_default="'h100'"),
        sa.Column("gpu_count", sa.Integer, nullable=False, server_default="1"),
        sa.Column("status", finetuning_job_status, nullable=False, server_default="'queued'"),
        sa.Column("output_model_uri", sa.String(512), nullable=True),
        sa.Column("training_metrics", JSONB, nullable=True),
        sa.Column("evaluation_metrics", JSONB, nullable=True),
        sa.Column("estimated_cost_usd", sa.Float, nullable=True),
        sa.Column("actual_cost_usd", sa.Float, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_finetuning_jobs_status", "finetuning_jobs", ["status"])
    op.create_index("ix_finetuning_jobs_base_model", "finetuning_jobs", ["base_model"])
    op.create_index("ix_finetuning_jobs_created_by", "finetuning_jobs", ["created_by"])

    # ── Wet-lab Experiments ───────────────────────────────────────────
    op.create_table(
        "wetlab_experiments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("platform_type", wetlab_platform_type, nullable=False),
        sa.Column("platform_id", sa.String(255), nullable=True),
        sa.Column("protocol_id", sa.String(255), nullable=True),
        sa.Column("protocol_version", sa.String(50), nullable=True),
        sa.Column("protocol_definition", JSONB, nullable=False),
        sa.Column("experiment_parameters", JSONB, nullable=True),
        sa.Column("plate_layout", JSONB, nullable=True),
        sa.Column("sample_manifest", JSONB, nullable=True),
        sa.Column("status", wetlab_experiment_status, nullable=False, server_default="'designed'"),
        sa.Column("external_experiment_id", sa.String(255), nullable=True),
        sa.Column("results_uri", sa.String(512), nullable=True),
        sa.Column("results_summary", JSONB, nullable=True),
        sa.Column("quality_metrics", JSONB, nullable=True),
        sa.Column("linked_analysis_ids", ARRAY(UUID(as_uuid=True)), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_log", sa.Text, nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_wetlab_experiments_status", "wetlab_experiments", ["status"])
    op.create_index("ix_wetlab_experiments_platform_type", "wetlab_experiments", ["platform_type"])
    op.create_index("ix_wetlab_experiments_created_by", "wetlab_experiments", ["created_by"])

    # ── Clinical Trials ───────────────────────────────────────────────
    op.create_table(
        "clinical_trials",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("trial_id", sa.String(100), nullable=False, unique=True, index=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("phase", clinical_trial_phase, nullable=False),
        sa.Column("sponsor", sa.String(255), nullable=True),
        sa.Column("principal_investigator", sa.String(255), nullable=True),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="'planning'"),
        sa.Column("indication", sa.String(255), nullable=True),
        sa.Column("target_enrollment", sa.Integer, nullable=True),
        sa.Column("current_enrollment", sa.Integer, nullable=False, server_default="0"),
        sa.Column("fhir_endpoint_url", sa.String(512), nullable=True),
        sa.Column("redcap_project_id", sa.String(100), nullable=True),
        sa.Column("data_sources", JSONB, nullable=True),
        sa.Column("genomic_data_types", ARRAY(sa.Text), nullable=True),
        sa.Column("biomarker_panel", JSONB, nullable=True),
        sa.Column("regulatory_status", sa.String(100), nullable=True),
        sa.Column("irb_approval_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_clinical_trials_status", "clinical_trials", ["status"])
    op.create_index("ix_clinical_trials_phase", "clinical_trials", ["phase"])
    op.create_index("ix_clinical_trials_created_by", "clinical_trials", ["created_by"])

    # ── Clinical Trial Cohorts ────────────────────────────────────────
    op.create_table(
        "clinical_trial_cohorts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("trial_id", UUID(as_uuid=True), sa.ForeignKey("clinical_trials.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("criteria", JSONB, nullable=False),
        sa.Column("cohort_size", sa.Integer, nullable=False, server_default="0"),
        sa.Column("arm_type", sa.String(100), nullable=False),
        sa.Column("biomarker_criteria", JSONB, nullable=True),
        sa.Column("genomic_inclusion_criteria", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_clinical_trial_cohorts_arm_type", "clinical_trial_cohorts", ["arm_type"])

    # ── Third-Party Integrations ──────────────────────────────────────
    op.create_table(
        "third_party_integrations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("provider", sa.String(255), nullable=False),
        sa.Column("integration_type", sa.String(100), nullable=False),
        sa.Column("api_endpoint", sa.String(512), nullable=False),
        sa.Column("auth_config", JSONB, nullable=False),
        sa.Column("scopes", ARRAY(sa.Text), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("version", sa.String(50), nullable=True),
        sa.Column("documentation_url", sa.String(512), nullable=True),
        sa.Column("usage_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("health_status", sa.String(50), nullable=False, server_default="'unknown'"),
        sa.Column("health_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_index("ix_third_party_integrations_provider", "third_party_integrations", ["provider"])
    op.create_index("ix_third_party_integrations_integration_type", "third_party_integrations", ["integration_type"])
    op.create_index("ix_third_party_integrations_is_active", "third_party_integrations", ["is_active"])
    op.create_index("ix_third_party_integrations_created_by", "third_party_integrations", ["created_by"])

    # ── Project Role Assignments ──────────────────────────────────────
    op.create_table(
        "project_role_assignments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("project_id", UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("role", sa.String(50), nullable=False),
        sa.Column("permissions", ARRAY(sa.Text), nullable=False),
        sa.Column("granted_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_role_assignments_project_user"),
    )

    op.create_index("ix_project_role_assignments_role", "project_role_assignments", ["role"])
    op.create_index("ix_project_role_assignments_granted_by", "project_role_assignments", ["granted_by"])

    # ── RLS policies for tenant-scoped tables ────────────────────────
    rls_tables = [
        "federated_learning_jobs",
        "finetuning_jobs",
        "wetlab_experiments",
        "clinical_trials",
        "third_party_integrations",
        "project_role_assignments",
    ]
    for table in rls_tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (org_id = current_setting('app.current_org')::uuid)
        """)

    # ── Updated_at triggers ──────────────────────────────────────────
    trigger_tables = [
        "hitrust_assessments",
        "hitrust_control_mappings",
        "federated_learning_jobs",
        "federated_learning_participants",
        "finetuning_jobs",
        "wetlab_experiments",
        "clinical_trials",
        "clinical_trial_cohorts",
        "third_party_integrations",
        "project_role_assignments",
    ]
    for table in trigger_tables:
        op.execute(f"""
            CREATE TRIGGER set_{table}_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column()
        """)


def downgrade() -> None:
    # Drop tables in reverse dependency order
    op.drop_table("project_role_assignments")
    op.drop_table("third_party_integrations")
    op.drop_table("clinical_trial_cohorts")
    op.drop_table("clinical_trials")
    op.drop_table("wetlab_experiments")
    op.drop_table("finetuning_jobs")
    op.drop_table("federated_learning_participants")
    op.drop_table("federated_learning_jobs")
    op.drop_table("hitrust_control_mappings")
    op.drop_table("hitrust_assessments")

    # Drop enum types
    sa.Enum(name="clinical_trial_phase").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="wetlab_experiment_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="wetlab_platform_type").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="finetuning_job_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="federated_learning_job_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="hitrust_control_status").drop(op.get_bind(), checkfirst=True)
