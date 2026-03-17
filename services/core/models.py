"""Shared SQLAlchemy 2.0 ORM models for the Deep Genome Research platform."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.core.database import Base, TenantMixin


# ── Enums ────────────────────────────────────────────────────────────


class PlanType(str, enum.Enum):
    """Subscription plan tiers."""

    ACADEMIC = "academic"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


class UserRole(str, enum.Enum):
    """Roles a user can hold within an organisation."""

    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class WorkflowNodeStatus(str, enum.Enum):
    """Statuses for individual workflow nodes."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    ERROR = "error"
    SKIPPED = "skipped"


class PredictionStatus(str, enum.Enum):
    """Statuses for async prediction / analysis jobs."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    ERROR = "error"


class ReportStatus(str, enum.Enum):
    """Report lifecycle statuses."""

    DRAFT = "draft"
    GENERATING = "generating"
    COMPLETE = "complete"
    ERROR = "error"


class EmbeddingSourceType(str, enum.Enum):
    """Source types for embedded datasets."""

    PROTEIN = "protein"
    DNA = "dna"
    LITERATURE = "literature"
    STRUCTURE = "structure"


class EmbeddingStatus(str, enum.Enum):
    """Embedding job statuses."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    ERROR = "error"


class PipelineStatus(str, enum.Enum):
    """Nextflow pipeline run statuses."""

    SUBMITTED = "submitted"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CommentTargetType(str, enum.Enum):
    """Resource types that can receive comments."""

    ANALYSIS = "analysis"
    DATASET = "dataset"
    STRUCTURE = "structure"
    PATHWAY = "pathway"
    REPORT = "report"
    PROJECT = "project"


class WebhookEventType(str, enum.Enum):
    """Webhook event types for API marketplace."""

    ANALYSIS_COMPLETE = "analysis.complete"
    DATASET_READY = "dataset.ready"
    STRUCTURE_PREDICTED = "structure.predicted"
    REPORT_GENERATED = "report.generated"
    PIPELINE_COMPLETE = "pipeline.complete"


class BAAStatus(str, enum.Enum):
    """HIPAA BAA agreement statuses."""

    DRAFT = "draft"
    SENT = "sent"
    SIGNED = "signed"
    EXPIRED = "expired"
    REVOKED = "revoked"


# ── Phase 1 Models ──────────────────────────────────────────────────


class Organization(Base):
    """A tenant organisation."""

    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    plan: Mapped[PlanType] = mapped_column(
        Enum(PlanType, name="plan_type", create_constraint=True),
        nullable=False,
        default=PlanType.STARTER,
    )
    settings: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # relationships
    users: Mapped[list[User]] = relationship("User", back_populates="organization", lazy="selectin")
    projects: Mapped[list[Project]] = relationship("Project", back_populates="organization", lazy="selectin")


class User(Base):
    """An authenticated platform user."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", create_constraint=True),
        nullable=False,
        default=UserRole.MEMBER,
    )
    auth0_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # relationships
    organization: Mapped[Organization] = relationship("Organization", back_populates="users")
    projects_created: Mapped[list[Project]] = relationship("Project", back_populates="created_by_user", lazy="selectin")


class Project(TenantMixin, Base):
    """A research project scoped to an organisation.

    Row-Level Security is enabled so that queries automatically filter
    by ``org_id`` when ``app.current_org`` is set on the DB session.
    """

    __tablename__ = "projects"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    # org_id is inherited from TenantMixin but we declare FK explicitly.
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    settings: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # relationships
    organization: Mapped[Organization] = relationship("Organization", back_populates="projects")
    created_by_user: Mapped[User | None] = relationship("User", back_populates="projects_created")


class AuditLog(Base):
    """Immutable audit trail of user and system actions.

    Phase 3 enhanced with additional metadata for SOC 2 compliance:
    user_agent, session_id, geo_location, risk_level, category,
    outcome, duration_ms, and request_id.
    """

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(255), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(255), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)

    # Phase 3 enhanced audit fields
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    geo_location: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False, default="low")
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
    outcome: Mapped[str] = mapped_column(String(20), nullable=False, default="success")
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


# ── Phase 2 Models ──────────────────────────────────────────────────


class WorkflowNode(Base):
    """An individual agent execution node within a research workflow DAG.

    Each node represents one agent invocation; the ``parent_node_ids`` array
    encodes DAG edges so the frontend can render an execution graph.
    """

    __tablename__ = "workflow_nodes"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_type: Mapped[str] = mapped_column(String(50), nullable=False)
    node_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=WorkflowNodeStatus.PENDING.value,
    )
    input_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    output_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    parent_node_ids: Mapped[list[uuid.UUID] | None] = mapped_column(
        ARRAY(Uuid(as_uuid=True)),
        nullable=True,
        default=list,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # relationships
    reasoning_traces: Mapped[list[ReasoningTrace]] = relationship(
        "ReasoningTrace",
        back_populates="node",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class ReasoningTrace(Base):
    """A single reasoning step recorded by an agent for transparency.

    Captures the action, tool invocation, result summary, and confidence
    so users can inspect exactly how a conclusion was reached.
    """

    __tablename__ = "reasoning_traces"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    node_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workflow_nodes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    agent_type: Mapped[str] = mapped_column(String(50), nullable=False)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(255), nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tool_arguments: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    tool_result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # relationships
    node: Mapped[WorkflowNode | None] = relationship(
        "WorkflowNode",
        back_populates="reasoning_traces",
    )


class StructurePrediction(TenantMixin, Base):
    """A predicted protein / complex structure with quality metrics.

    RLS-protected by ``org_id`` so tenants only see their own predictions.
    """

    __tablename__ = "structure_predictions"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    sequences: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
    )
    ligands: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text),
        nullable=True,
    )
    model: Mapped[str] = mapped_column(String(50), nullable=False)
    pdb_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    mmcif_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    annotations: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    s3_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=PredictionStatus.PENDING.value,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class PathwayAnalysis(TenantMixin, Base):
    """A stored pathway enrichment / interaction analysis.

    RLS-protected by ``org_id``.
    """

    __tablename__ = "pathway_analyses"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    gene_list: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
    )
    organism: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="Homo sapiens",
    )
    enrichment_results: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    interaction_network: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    drug_targets: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=PredictionStatus.PENDING.value,
    )


class Report(TenantMixin, Base):
    """A generated research report (Phase 2 enhanced schema).

    RLS-protected by ``org_id``.
    """

    __tablename__ = "reports"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    workflow_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("research_workflows.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    template: Mapped[str] = mapped_column(String(100), nullable=False, default="default")
    format: Mapped[str] = mapped_column(String(20), nullable=False, default="markdown")
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    sections: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    figures: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    tables: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    citations: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    s3_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=ReportStatus.DRAFT.value,
    )


class EmbeddingsMetadata(TenantMixin, Base):
    """Tracks which datasets have been embedded into Qdrant collections.

    RLS-protected by ``org_id``.
    """

    __tablename__ = "embeddings_metadata"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qdrant_collection: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=EmbeddingStatus.PENDING.value,
    )


# ── Phase 4 Models ──────────────────────────────────────────────────


class NextflowPipeline(TenantMixin, Base):
    """A registered Nextflow pipeline template.

    Stores metadata about available nf-core and custom pipelines
    that users can execute within the platform.
    """

    __tablename__ = "nextflow_pipelines"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    pipeline_url: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[str] = mapped_column(String(100), nullable=False, default="main")
    pipeline_type: Mapped[str] = mapped_column(String(50), nullable=False, default="nf-core")
    default_params: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    resource_requirements: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class NextflowRun(TenantMixin, Base):
    """An individual Nextflow pipeline execution.

    Tracks the lifecycle of a pipeline run from submission through
    completion, including resource usage and output artifacts.
    """

    __tablename__ = "nextflow_runs"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    pipeline_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("nextflow_pipelines.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    pipeline_name: Mapped[str] = mapped_column(String(255), nullable=False)
    pipeline_url: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[str] = mapped_column(String(100), nullable=False, default="main")
    params: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    config_overrides: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PipelineStatus.SUBMITTED.value,
    )
    session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    work_dir: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_dir: Mapped[str | None] = mapped_column(Text, nullable=True)
    log_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    memory_gb_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_counts: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    output_files: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)


class ProteinDesignJob(TenantMixin, Base):
    """An ESM-3 protein design job for generating novel sequences.

    Tracks design parameters, generated candidates, quality metrics,
    and validation results. RLS-protected by org_id.
    """

    __tablename__ = "protein_design_jobs"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    design_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="sequence_generation",
    )
    template_sequence: Mapped[str | None] = mapped_column(Text, nullable=True)
    design_constraints: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    target_properties: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    model: Mapped[str] = mapped_column(String(50), nullable=False, default="esm3")
    num_candidates: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    generated_sequences: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    quality_scores: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    validation_results: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    selected_candidates: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PredictionStatus.PENDING.value,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )


class ComparativeGenomicsJob(TenantMixin, Base):
    """A comparative genomics analysis job.

    Stores parameters, alignment results, phylogenetic trees,
    and synteny analysis data. RLS-protected by org_id.
    """

    __tablename__ = "comparative_genomics_jobs"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    analysis_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="whole_genome_alignment",
    )
    reference_genome: Mapped[str] = mapped_column(String(255), nullable=False)
    query_genomes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    parameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    alignment_results: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    phylogenetic_tree: Mapped[str | None] = mapped_column(Text, nullable=True)
    synteny_blocks: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    conserved_regions: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    divergent_regions: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PredictionStatus.PENDING.value,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class MultiOmicsIntegration(TenantMixin, Base):
    """A multi-omics data integration analysis.

    Combines proteomics, genomics, and transcriptomics data for
    cross-modal analysis. RLS-protected by org_id.
    """

    __tablename__ = "multi_omics_integrations"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    dataset_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid(as_uuid=True)), nullable=False,
    )
    omics_types: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    integration_method: Mapped[str] = mapped_column(
        String(100), nullable=False, default="concatenation",
    )
    parameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    correlation_matrix: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    enrichment_results: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    pathway_overlaps: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    key_findings: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    visualization_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PredictionStatus.PENDING.value,
    )


class UsageRecord(TenantMixin, Base):
    """Tracks resource consumption for billing and analytics.

    Records per-request usage of AI predictions, pipeline runs,
    storage, and API calls. RLS-protected by org_id.
    """

    __tablename__ = "usage_records"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True,
    )
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    unit: Mapped[str] = mapped_column(String(50), nullable=False, default="request")
    cost_credits: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    billing_period: Mapped[str | None] = mapped_column(String(7), nullable=True)


class BillingSubscription(Base):
    """Stripe-backed subscription for an organization.

    Stores the relationship between an organization and its billing
    details including plan, credits, and Stripe references.
    """

    __tablename__ = "billing_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    plan: Mapped[str] = mapped_column(String(50), nullable=False, default="academic")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="active")
    ai_credits_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ai_credits_used_this_period: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    billing_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    billing_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    monthly_invoice_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    payment_method_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    payment_method_brand: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class Comment(TenantMixin, Base):
    """A user comment on an analysis, dataset, structure, or report.

    Supports threaded replies via parent_id and mentions via
    mentioned_user_ids. RLS-protected by org_id.
    """

    __tablename__ = "comments"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("comments.id", ondelete="CASCADE"),
        nullable=True,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    mentioned_user_ids: Mapped[list[uuid.UUID] | None] = mapped_column(
        ARRAY(Uuid(as_uuid=True)), nullable=True,
    )
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ActivityFeedEntry(TenantMixin, Base):
    """An activity feed entry for team collaboration.

    Records meaningful events within a project for the activity
    timeline. RLS-protected by org_id.
    """

    __tablename__ = "activity_feed"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resource_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class AnalysisConfigVersion(TenantMixin, Base):
    """Versioned analysis configuration for reproducibility.

    Stores snapshots of analysis parameters so researchers can
    track changes and reproduce prior analyses. RLS-protected by org_id.
    """

    __tablename__ = "analysis_config_versions"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    analysis_type: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    parent_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analysis_config_versions.id", ondelete="SET NULL"),
        nullable=True,
    )


class Webhook(TenantMixin, Base):
    """A registered webhook endpoint for the API marketplace.

    Receives event notifications when analyses complete, datasets
    are processed, etc. RLS-protected by org_id.
    """

    __tablename__ = "webhooks"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    secret: Mapped[str] = mapped_column(String(512), nullable=False)
    events: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_response_code: Mapped[int | None] = mapped_column(Integer, nullable=True)


class WebhookDelivery(Base):
    """A record of an individual webhook delivery attempt.

    Tracks the request payload, response, and any errors for
    debugging and retry purposes.
    """

    __tablename__ = "webhook_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    webhook_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("webhooks.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    response_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


class SharedWorkspace(TenantMixin, Base):
    """A shared workspace for team collaboration on projects.

    Enables multiple users to collaborate on analyses within a
    project with fine-grained access control. RLS-protected by org_id.
    """

    __tablename__ = "shared_workspaces"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    member_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid(as_uuid=True)), nullable=False,
    )
    settings: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DataRetentionPolicy(Base):
    """Data retention policy for an organization.

    Defines how long different types of data are retained and
    when automated purging should occur. One per organization.
    """

    __tablename__ = "data_retention_policies"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    analysis_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)
    dataset_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=730)
    audit_log_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=2555)
    report_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1825)
    deleted_data_purge_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    auto_purge_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_purge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_purge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class HIPAABusinessAssociate(Base):
    """HIPAA Business Associate Agreement tracking.

    Records the status of BAA agreements between the platform
    and enterprise customers handling PHI.
    """

    __tablename__ = "hipaa_business_associates"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    covered_entity_name: Mapped[str] = mapped_column(String(500), nullable=False)
    covered_entity_contact: Mapped[str] = mapped_column(String(320), nullable=False)
    baa_document_s3_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    signed_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expiry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=BAAStatus.DRAFT.value,
    )
    phi_types_authorized: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    permitted_uses: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    encryption_requirements: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    breach_notification_contact: Mapped[str | None] = mapped_column(String(320), nullable=True)
    breach_notification_timeline_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class HIPAAAuditEntry(Base):
    """HIPAA-specific audit trail for PHI access.

    Extends the general audit log with HIPAA-required fields for
    tracking all access to Protected Health Information.
    """

    __tablename__ = "hipaa_audit_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    phi_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), nullable=False)
    access_reason: Mapped[str] = mapped_column(Text, nullable=False)
    data_classification: Mapped[str] = mapped_column(
        String(50), nullable=False, default="restricted",
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    encryption_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cmk_key_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


# ── Phase 5: Scale & Go-to-Market ────────────────────────────────────


class DesignPartner(Base):
    """Design partner program tracking.

    Manages relationships with early-access design partners across
    pharma, biotech, diagnostics, academic, and CRO segments.
    """

    __tablename__ = "design_partners"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str] = mapped_column(String(100), nullable=False)
    company_size: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="applied")
    region: Mapped[str] = mapped_column(String(50), nullable=False, default="us")
    partnership_start_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    partnership_end_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    use_case_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class OnboardingRecord(Base):
    """Tracks user onboarding progress.

    Stores each user's onboarding answers (role, research areas,
    first project) to personalise the experience. One record per user.
    """

    __tablename__ = "onboarding_records"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    organization_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    research_areas: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    first_project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_project_organism: Mapped[str | None] = mapped_column(String(100), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    skipped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


class PLGEvent(Base):
    """Product-led growth analytics event.

    Captures user actions across the conversion funnel for cohort
    analysis, activation tracking, and growth metrics.
    """

    __tablename__ = "plg_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    event_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    utm_medium: Mapped[str | None] = mapped_column(String(255), nullable=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


class BlogSubscriber(Base):
    """Email newsletter subscriber.

    Tracks subscriptions to the Deep Genome Research blog and
    technical newsletter with opt-in / opt-out lifecycle.
    """

    __tablename__ = "blog_subscribers"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    institution: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subscribed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    unsubscribed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ContactRequest(Base):
    """Enterprise contact form submission.

    Captures inbound leads from the website contact form for
    demos, partnerships, and general enquiries.
    """

    __tablename__ = "contact_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    first_name: Mapped[str] = mapped_column(String(255), nullable=False)
    last_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_size: Mapped[str | None] = mapped_column(String(50), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_type: Mapped[str] = mapped_column(String(50), nullable=False, default="general")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="new")
    assigned_to: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class MarketplaceListing(Base):
    """AWS / GCP Marketplace listing tracking.

    Records the status and configuration of marketplace product
    listings, including plan mapping and metering configuration.
    """

    __tablename__ = "marketplace_listings"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    product_id: Mapped[str] = mapped_column(String(255), nullable=False)
    listing_status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft")
    plan_mapping: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    metering_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


# ── Phase 6: Enterprise Maturity ─────────────────────────────────────


class HITRUSTControlStatus(str, enum.Enum):
    """Status of a HITRUST CSF control assessment."""

    NOT_ASSESSED = "not_assessed"
    IN_PROGRESS = "in_progress"
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    NOT_APPLICABLE = "not_applicable"


class FederatedLearningJobStatus(str, enum.Enum):
    """Lifecycle status of a federated learning job."""

    CREATED = "created"
    RECRUITING = "recruiting"
    TRAINING = "training"
    AGGREGATING = "aggregating"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


class FineTuningJobStatus(str, enum.Enum):
    """Lifecycle status of a model fine-tuning job."""

    CREATED = "created"
    VALIDATING = "validating"
    VALIDATED = "validated"
    QUEUED = "queued"
    PREPARING = "preparing"
    TRAINING = "training"
    EVALUATING = "evaluating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WetlabPlatformType(str, enum.Enum):
    """Supported wet-lab automation platforms."""

    OPENTRONS = "opentrons"
    HAMILTON = "hamilton"
    BECKMAN = "beckman"
    TECAN = "tecan"
    CUSTOM = "custom"


class WetlabExperimentStatus(str, enum.Enum):
    """Lifecycle status of a wet-lab experiment."""

    DESIGNED = "designed"
    SUBMITTED = "submitted"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ClinicalTrialPhase(str, enum.Enum):
    """Clinical trial phase classification."""

    PRECLINICAL = "preclinical"
    PHASE_1 = "phase_1"
    PHASE_2 = "phase_2"
    PHASE_3 = "phase_3"
    PHASE_4 = "phase_4"
    POST_MARKET = "post_market"


class HITRUSTAssessment(Base):
    """HITRUST CSF assessment for an organization.

    Tracks the overall HITRUST Common Security Framework assessment
    including maturity scoring, assessor details, and corrective
    action plans for enterprise compliance certification.
    """

    __tablename__ = "hitrust_assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    assessment_id: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    assessor_organization: Mapped[str] = mapped_column(String(500), nullable=False)
    assessment_type: Mapped[str] = mapped_column(String(100), nullable=False, default="validated")
    csf_version: Mapped[str] = mapped_column(String(20), nullable=False, default="11.3")
    overall_maturity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_maturity_level: Mapped[str] = mapped_column(String(50), nullable=False, default="3")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="not_started")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_assessment_due: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    corrective_action_plan: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    # Relationships
    control_mappings: Mapped[list["HITRUSTControlMapping"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan", lazy="selectin",
    )


class HITRUSTControlMapping(Base):
    """Individual HITRUST CSF control mapping within an assessment.

    Maps specific HITRUST controls to their implementation status,
    maturity level, evidence, and remediation plans for gap analysis.
    """

    __tablename__ = "hitrust_control_mappings"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hitrust_assessments.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    control_reference: Mapped[str] = mapped_column(String(50), nullable=False)
    control_category: Mapped[str] = mapped_column(String(255), nullable=False)
    control_name: Mapped[str] = mapped_column(String(500), nullable=False)
    control_objective: Mapped[str] = mapped_column(Text, nullable=False)
    implementation_status: Mapped[HITRUSTControlStatus] = mapped_column(
        Enum(HITRUSTControlStatus, name="hitrust_control_status", create_type=False),
        nullable=False, default=HITRUSTControlStatus.NOT_ASSESSED,
    )
    maturity_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evidence_references: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    gap_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    remediation_plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    remediation_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    responsible_party: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_assessed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    # Relationships
    assessment: Mapped["HITRUSTAssessment"] = relationship(
        back_populates="control_mappings", lazy="selectin",
    )


class FederatedLearningJob(TenantMixin, Base):
    """A federated learning training job across multiple organizations.

    Coordinates distributed model training where each participating
    organization trains locally on their private data and only shares
    model updates. Supports differential privacy and secure aggregation.
    RLS-protected by org_id.
    """

    __tablename__ = "federated_learning_jobs"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_type: Mapped[str] = mapped_column(String(100), nullable=False)
    base_model_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    aggregation_strategy: Mapped[str] = mapped_column(String(50), nullable=False, default="fedavg")
    differential_privacy_epsilon: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0,
    )
    differential_privacy_delta: Mapped[float] = mapped_column(
        Float, nullable=False, default=1e-5,
    )
    secure_aggregation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    min_participants: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    current_round: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[FederatedLearningJobStatus] = mapped_column(
        Enum(FederatedLearningJobStatus, name="federated_learning_job_status", create_type=False),
        nullable=False, default=FederatedLearningJobStatus.CREATED,
    )
    participating_org_ids: Mapped[list[uuid.UUID] | None] = mapped_column(
        ARRAY(Uuid(as_uuid=True)), nullable=True,
    )
    global_model_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    hyperparameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )

    # Relationships
    participants: Mapped[list["FederatedLearningParticipant"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", lazy="selectin",
    )


class FederatedLearningParticipant(Base):
    """A participant in a federated learning job.

    Tracks each organization's participation, local training metrics,
    consent, and data use agreement for a specific federated
    learning job.
    """

    __tablename__ = "federated_learning_participants"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("federated_learning_jobs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="enrolled")
    local_dataset_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    local_sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rounds_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_contribution_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    local_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    consent_given_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
    )
    data_use_agreement_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    # Relationships
    job: Mapped["FederatedLearningJob"] = relationship(
        back_populates="participants", lazy="selectin",
    )


class FineTuningJob(TenantMixin, Base):
    """A custom model fine-tuning job.

    Manages the lifecycle of fine-tuning a base model (e.g. ESM-2,
    DNABERT-2, scBERT, ProtGPT2, Evo 2) on a tenant's proprietary
    dataset. Tracks training configuration, hyperparameters, LoRA
    settings, GPU resources, costs, and output artifacts.
    RLS-protected by org_id.
    """

    __tablename__ = "finetuning_jobs"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_model: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    target_task: Mapped[str] = mapped_column(String(100), nullable=False)
    dataset_uri: Mapped[str] = mapped_column(Text, nullable=False)
    dataset_format: Mapped[str] = mapped_column(String(50), nullable=False)
    training_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    validation_split: Mapped[float] = mapped_column(Float, nullable=False, default=0.1)
    test_split: Mapped[float] = mapped_column(Float, nullable=False, default=0.1)
    num_epochs: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    batch_size: Mapped[int] = mapped_column(Integer, nullable=False, default=16)
    learning_rate: Mapped[float] = mapped_column(Float, nullable=False, default=5e-5)
    gpu_type: Mapped[str] = mapped_column(String(50), nullable=False, default="a100")
    gpu_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    early_stopping_patience: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    warmup_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    weight_decay: Mapped[float] = mapped_column(Float, nullable=False, default=0.01)
    max_sequence_length: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    lora_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=16)
    lora_alpha: Mapped[float] = mapped_column(Float, nullable=False, default=32.0)
    use_lora: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FineTuningJobStatus.CREATED.value, index=True,
    )
    execution_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    model_artifact_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_pct: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    current_epoch: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    best_val_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WetlabExperiment(TenantMixin, Base):
    """A wet-lab experiment linked to computational analysis.

    Bridges in-silico predictions with wet-lab validation by tracking
    automated experiments on platforms like Opentrons, Hamilton, Beckman,
    or Tecan. Includes protocol definitions, plate layouts, sample
    manifests, and results. RLS-protected by org_id.
    """

    __tablename__ = "wetlab_experiments"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    platform_type: Mapped[WetlabPlatformType] = mapped_column(
        Enum(WetlabPlatformType, name="wetlab_platform_type", create_type=False),
        nullable=False,
    )
    platform_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    protocol_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    protocol_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    protocol_definition: Mapped[dict] = mapped_column(JSONB, nullable=False)
    experiment_parameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    plate_layout: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    sample_manifest: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[WetlabExperimentStatus] = mapped_column(
        Enum(WetlabExperimentStatus, name="wetlab_experiment_status", create_type=False),
        nullable=False, default=WetlabExperimentStatus.DESIGNED,
    )
    external_experiment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    results_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    results_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    quality_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    linked_analysis_ids: Mapped[list[uuid.UUID] | None] = mapped_column(
        ARRAY(Uuid(as_uuid=True)), nullable=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )


class ClinicalTrial(TenantMixin, Base):
    """A clinical trial linked to genomic research.

    Manages clinical trial metadata, enrollment tracking, FHIR/REDCap
    integrations, biomarker panels, and regulatory status. Connects
    computational genomic discoveries to clinical validation pathways.
    RLS-protected by org_id.
    """

    __tablename__ = "clinical_trials"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    trial_id: Mapped[str] = mapped_column(
        String(100), nullable=False, unique=True, index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    phase: Mapped[ClinicalTrialPhase] = mapped_column(
        Enum(ClinicalTrialPhase, name="clinical_trial_phase", create_type=False),
        nullable=False,
    )
    sponsor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    principal_investigator: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_end_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    actual_end_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="planning")
    indication: Mapped[str | None] = mapped_column(String(255), nullable=True)
    target_enrollment: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_enrollment: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fhir_endpoint_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    redcap_project_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    data_sources: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    genomic_data_types: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    biomarker_panel: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    regulatory_status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    irb_approval_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )

    # Relationships
    cohorts: Mapped[list["ClinicalTrialCohort"]] = relationship(
        back_populates="trial", cascade="all, delete-orphan", lazy="selectin",
    )


class ClinicalTrialCohort(Base):
    """A cohort (arm) within a clinical trial.

    Defines patient cohorts with inclusion/exclusion criteria,
    biomarker requirements, and genomic inclusion criteria for
    stratified trial design.
    """

    __tablename__ = "clinical_trial_cohorts"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    trial_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("clinical_trials.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria: Mapped[dict] = mapped_column(JSONB, nullable=False)
    cohort_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    arm_type: Mapped[str] = mapped_column(String(100), nullable=False)
    biomarker_criteria: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    genomic_inclusion_criteria: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    # Relationships
    trial: Mapped["ClinicalTrial"] = relationship(
        back_populates="cohorts", lazy="selectin",
    )


class ThirdPartyIntegration(TenantMixin, Base):
    """A registered third-party integration for an organization.

    Manages external tool and service integrations including API
    endpoints, authentication configuration, usage tracking, and
    health monitoring. RLS-protected by org_id.
    """

    __tablename__ = "third_party_integrations"
    __table_args__ = {"info": {"rls": True}}

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(String(255), nullable=False)
    integration_type: Mapped[str] = mapped_column(String(100), nullable=False)
    api_endpoint: Mapped[str] = mapped_column(String(512), nullable=False)
    auth_config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    scopes: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    documentation_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    health_status: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")
    health_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )


class ProjectRoleAssignment(TenantMixin, Base):
    """Fine-grained role assignment for a user within a project.

    Enables project-level RBAC with roles like project_lead, analyst,
    reviewer, and viewer. Supports permission arrays and expiration
    for temporary access grants. RLS-protected by org_id.
    """

    __tablename__ = "project_role_assignments"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_role_assignments_project_user"),
        {"info": {"rls": True}},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(  # type: ignore[assignment]
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    role: Mapped[str] = mapped_column(String(50), nullable=False)
    permissions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
