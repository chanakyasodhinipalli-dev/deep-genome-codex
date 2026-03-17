"""Pydantic v2 schemas for the agent orchestrator service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class WorkflowStatus(str, Enum):
    """Workflow execution statuses."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"  # Human-in-the-loop waiting
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentType(str, Enum):
    """Types of specialized agents."""

    RESEARCH_ORCHESTRATOR = "research_orchestrator"
    SEQUENCE_ANALYSIS = "sequence_analysis"
    STRUCTURE_PREDICTION = "structure_prediction"
    PATHWAY_ANALYSIS = "pathway_analysis"
    LITERATURE_MINING = "literature_mining"
    VARIANT_EFFECT = "variant_effect"
    REPORT_GENERATION = "report_generation"


class TaskStatus(str, Enum):
    """Individual agent task statuses."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


# ── Workflow creation ────────────────────────────────────────────────


class AgentConfig(BaseModel):
    """Configuration for agent behavior."""

    agents_to_use: list[AgentType] = Field(
        default_factory=lambda: list(AgentType),
        description="Which agents to include in the workflow",
    )
    max_iterations: int = Field(default=10, ge=1, le=50)
    auto_approve: bool = Field(
        default=True,
        description="Auto-approve agent actions or pause for human review",
    )
    include_report: bool = Field(
        default=True,
        description="Generate a report at the end of the workflow",
    )


class WorkflowCreateRequest(BaseModel):
    """Start a new research workflow."""

    project_id: uuid.UUID
    question: str = Field(
        ...,
        min_length=10,
        max_length=5000,
        description="Research question to investigate",
    )
    agent_config: AgentConfig = Field(default_factory=AgentConfig)
    context: dict | None = Field(
        default=None,
        description="Additional context (e.g., gene list, sequence data)",
    )


# ── Agent task status ────────────────────────────────────────────────


class AgentTaskStatus(BaseModel):
    """Status of a single agent task within a workflow."""

    task_id: uuid.UUID
    agent_type: AgentType
    status: TaskStatus
    started_at: datetime | None = None
    completed_at: datetime | None = None
    input_summary: str | None = None
    output_summary: str | None = None
    error_message: str | None = None
    tool_calls: list[ToolCallRecord] | None = None
    duration_seconds: float | None = None


class ToolCallRecord(BaseModel):
    """Record of a tool call made by an agent."""

    tool_name: str
    arguments: dict = Field(default_factory=dict)
    result_summary: str | None = None
    duration_ms: float | None = None
    success: bool = True


# Fix forward reference
AgentTaskStatus.model_rebuild()


# ── Workflow response ────────────────────────────────────────────────


class WorkflowResult(BaseModel):
    """Final results from a completed workflow."""

    summary: str
    key_findings: list[str] = Field(default_factory=list)
    confidence_score: float = Field(default=0.0, ge=0, le=1)
    citations: list[dict] = Field(default_factory=list)
    data: dict = Field(default_factory=dict, description="Structured result data")
    report_id: uuid.UUID | None = None


class WorkflowResponse(BaseModel):
    """Workflow status and results."""

    id: uuid.UUID
    project_id: uuid.UUID
    question: str
    status: WorkflowStatus
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    agent_tasks: list[AgentTaskStatus] = Field(default_factory=list)
    current_agent: AgentType | None = None
    progress_percent: float = 0.0
    result: WorkflowResult | None = None
    error_message: str | None = None
    total_steps: int = 0
    completed_steps: int = 0


class WorkflowSummary(BaseModel):
    """Workflow list item without full task details."""

    id: uuid.UUID
    project_id: uuid.UUID
    question: str
    status: WorkflowStatus
    created_at: datetime
    updated_at: datetime
    progress_percent: float = 0.0
    current_agent: AgentType | None = None


# ── Workflow progress (SSE) ──────────────────────────────────────────


class WorkflowProgress(BaseModel):
    """SSE event for workflow progress updates."""

    workflow_id: uuid.UUID
    event_type: str = Field(
        ..., description="Type: agent_start, agent_complete, tool_call, thinking, error, done"
    )
    agent_type: AgentType | None = None
    message: str
    progress_percent: float = 0.0
    data: dict | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now())


# ── Resume ───────────────────────────────────────────────────────────


class WorkflowResumeRequest(BaseModel):
    """Resume a paused workflow with human input."""

    approved: bool = Field(..., description="Whether the human approves the pending action")
    feedback: str | None = Field(
        default=None, max_length=2000, description="Optional human feedback"
    )
    modified_input: dict | None = Field(
        default=None, description="Modified input for the next agent step"
    )
