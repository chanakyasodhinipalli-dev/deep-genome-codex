"""State definition for the Research Orchestrator Agent."""

from __future__ import annotations

from typing import Any, Literal, TypedDict


class NodeStatus(TypedDict):
    """Status tracking for a single graph node execution.

    Used by the frontend DAG visualization to render real-time progress.
    """

    node: str
    status: Literal["pending", "running", "complete", "error", "skipped"]
    started_at: str | None
    completed_at: str | None
    error: str | None


class ReasoningTrace(TypedDict):
    """A single reasoning step recorded during orchestrator execution.

    Captures the full provenance of each agent invocation for transparency
    and auditability.
    """

    agent: str
    action: str
    input: dict[str, Any]
    output: dict[str, Any] | None
    confidence: float | None
    duration_ms: float | None
    step_index: int
    timestamp: str


class ParallelTask(TypedDict):
    """Descriptor for a task eligible for parallel execution."""

    step_index: int
    agent: str
    task: str
    depends_on: list[int]


class HumanApprovalRequest(TypedDict):
    """Payload sent to the human-in-the-loop interrupt."""

    question: str
    options: list[str]
    context: dict[str, Any]
    risk_level: Literal["low", "medium", "high"]
    requesting_node: str


class ResearchState(TypedDict):
    """Typed state container for the orchestrator graph.

    Attributes:
        question: The user's original research question.
        project_id: Identifier for the project context.
        org_id: Identifier for the tenant/organization (used for data isolation).
        workspace_id: Multi-project workspace identifier for grouping related
            research projects under a single workspace context.
        plan: Ordered list of agent task descriptions produced by the planner.
        current_step: Zero-based index of the step currently being executed.
        agent_results: Mapping of agent-type keys to their result payloads.
        synthesis: Final synthesized research answer.
        citations: List of citation dicts (keys: source, title, url, doi, snippet).
        status: Current workflow status — one of planning, awaiting_approval,
                executing, synthesizing, complete, error.
        error: Human-readable error message when status is "error".
        messages: Conversation-style message log for debugging/tracing.
        human_input: Response received from a human-in-the-loop approval.
            Contains the chosen option and any free-text feedback.
        pending_approval: The current outstanding approval request, if any.
            Set when the graph pauses at a human_review interrupt.
        parallel_tasks: List of tasks identified as eligible for concurrent
            execution by the parallel planner.
        node_statuses: Mapping of node names to their execution status.
            Updated in real time for DAG visualization on the frontend.
        reasoning_traces: Ordered list of reasoning steps recorded during
            execution. Each entry captures agent, action, I/O, confidence,
            and timing for full transparency.
    """

    question: str
    project_id: str
    org_id: str
    workspace_id: str
    plan: list[str]
    current_step: int
    agent_results: dict[str, Any]
    synthesis: str
    citations: list[dict]
    status: str
    error: str | None
    messages: list[dict]
    human_input: dict[str, Any] | None
    pending_approval: HumanApprovalRequest | None
    parallel_tasks: list[ParallelTask]
    node_statuses: dict[str, NodeStatus]
    reasoning_traces: list[ReasoningTrace]
