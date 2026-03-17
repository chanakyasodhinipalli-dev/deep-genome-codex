"""Prometheus metrics for AI agent workflows, tool calls, and LLM usage.

Exposes counters, histograms, and helpers that LangGraph/CrewAI agents and
the LangSmith tracer can call to record observable telemetry.

All metrics share the registry from ``services.core.metrics`` so they are
served on the same ``/metrics`` endpoint.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Generator

from prometheus_client import Counter, Histogram

from services.core.metrics import registry

# ── Agent Workflow Metrics ───────────────────────────────────────────────

agent_workflow_completed_total = Counter(
    "agent_workflow_completed_total",
    "Total completed agent workflows",
    ["agent_type", "status"],
    registry=registry,
)

agent_workflow_duration_seconds = Histogram(
    "agent_workflow_duration_seconds",
    "Duration of agent workflow execution in seconds",
    ["agent_type"],
    buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 600.0),
    registry=registry,
)

# ── Agent Tool Call Metrics ──────────────────────────────────────────────

agent_tool_call_total = Counter(
    "agent_tool_call_total",
    "Total tool calls made by agents",
    ["agent_type", "tool_name", "status"],
    registry=registry,
)

agent_tool_call_duration_seconds = Histogram(
    "agent_tool_call_duration_seconds",
    "Duration of individual agent tool calls in seconds",
    ["agent_type", "tool_name"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
    registry=registry,
)

# ── LLM Token Usage ─────────────────────────────────────────────────────

agent_llm_tokens_total = Counter(
    "agent_llm_tokens_total",
    "Total LLM tokens consumed by agents",
    ["agent_type", "model", "token_type"],
    registry=registry,
)

# ── Decision Confidence ─────────────────────────────────────────────────

agent_decision_confidence = Histogram(
    "agent_decision_confidence",
    "Confidence score distribution for agent decisions",
    ["agent_type"],
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0),
    registry=registry,
)

# ── MCP Tool Call Metrics ────────────────────────────────────────────────

mcp_tool_call_duration_seconds = Histogram(
    "mcp_tool_call_duration_seconds",
    "Duration of MCP server tool calls in seconds",
    ["tool_name", "server"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
    registry=registry,
)

# ── Helper Functions ─────────────────────────────────────────────────────


def record_workflow_completion(
    agent_type: str,
    status: str,
    duration_seconds: float,
) -> None:
    """Record a completed agent workflow.

    Args:
        agent_type: The type of agent (e.g. "research_orchestrator",
            "sequence_analysis", "structure_prediction").
        status: Outcome — "success", "failure", or "timeout".
        duration_seconds: Wall-clock duration of the workflow.
    """
    agent_workflow_completed_total.labels(
        agent_type=agent_type,
        status=status,
    ).inc()
    agent_workflow_duration_seconds.labels(
        agent_type=agent_type,
    ).observe(duration_seconds)


def record_tool_call(
    agent_type: str,
    tool_name: str,
    status: str,
    duration_seconds: float,
) -> None:
    """Record a single tool call made by an agent.

    Args:
        agent_type: The agent that initiated the call.
        tool_name: Name of the tool invoked.
        status: Outcome — "success" or "error".
        duration_seconds: How long the call took.
    """
    agent_tool_call_total.labels(
        agent_type=agent_type,
        tool_name=tool_name,
        status=status,
    ).inc()
    agent_tool_call_duration_seconds.labels(
        agent_type=agent_type,
        tool_name=tool_name,
    ).observe(duration_seconds)


def record_llm_tokens(
    agent_type: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> None:
    """Record LLM token usage for an agent interaction.

    Args:
        agent_type: The agent that made the LLM call.
        model: Model identifier (e.g. "claude-sonnet-4-20250514").
        prompt_tokens: Number of input tokens.
        completion_tokens: Number of output tokens.
    """
    agent_llm_tokens_total.labels(
        agent_type=agent_type,
        model=model,
        token_type="prompt",
    ).inc(prompt_tokens)
    agent_llm_tokens_total.labels(
        agent_type=agent_type,
        model=model,
        token_type="completion",
    ).inc(completion_tokens)


def record_decision_confidence(
    agent_type: str,
    confidence: float,
) -> None:
    """Record the confidence score of an agent decision.

    Args:
        agent_type: The agent that made the decision.
        confidence: A value between 0.0 and 1.0.
    """
    agent_decision_confidence.labels(
        agent_type=agent_type,
    ).observe(confidence)


def record_mcp_tool_call(
    tool_name: str,
    server: str,
    duration_seconds: float,
) -> None:
    """Record a tool call routed through an MCP server.

    Args:
        tool_name: The MCP tool that was called.
        server: The MCP server that handled the request.
        duration_seconds: How long the call took.
    """
    mcp_tool_call_duration_seconds.labels(
        tool_name=tool_name,
        server=server,
    ).observe(duration_seconds)


@contextmanager
def track_workflow(agent_type: str) -> Generator[None, None, None]:
    """Context manager that times an agent workflow and records its outcome.

    Usage::

        with track_workflow("sequence_analysis"):
            result = await run_sequence_pipeline(...)

    On normal exit the workflow is recorded as ``success``.
    If an exception propagates, it is recorded as ``failure`` and re-raised.
    """
    start = time.perf_counter()
    try:
        yield
    except Exception:
        duration = time.perf_counter() - start
        record_workflow_completion(agent_type, "failure", duration)
        raise
    else:
        duration = time.perf_counter() - start
        record_workflow_completion(agent_type, "success", duration)


@contextmanager
def track_tool_call(
    agent_type: str, tool_name: str
) -> Generator[None, None, None]:
    """Context manager that times a tool call and records its outcome.

    Usage::

        with track_tool_call("pathway_analysis", "kegg_lookup"):
            result = await mcp_client.call_tool("kegg_lookup", params)
    """
    start = time.perf_counter()
    try:
        yield
    except Exception:
        duration = time.perf_counter() - start
        record_tool_call(agent_type, tool_name, "error", duration)
        raise
    else:
        duration = time.perf_counter() - start
        record_tool_call(agent_type, tool_name, "success", duration)


@contextmanager
def track_mcp_call(
    tool_name: str, server: str
) -> Generator[None, None, None]:
    """Context manager that times an MCP tool call.

    Usage::

        with track_mcp_call("blast_search", "bioinformatics-tools"):
            result = await mcp_server.invoke("blast_search", params)
    """
    start = time.perf_counter()
    try:
        yield
    finally:
        duration = time.perf_counter() - start
        record_mcp_tool_call(tool_name, server, duration)
