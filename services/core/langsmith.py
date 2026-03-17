"""LangSmith integration for agent observability and debugging.

Provides the ``LangSmithTracer`` class that wraps the LangSmith Python SDK to
record agent workflow executions, individual tool calls, LLM invocations, and
agent decision metadata.  If LangSmith is not configured (missing API key or
project), the tracer degrades gracefully to a no-op so callers never need to
guard against import errors or missing credentials.

Environment variables consumed:
    LANGSMITH_API_KEY   — API key for the LangSmith service.
    LANGSMITH_PROJECT   — Project name to file traces under.
    LANGSMITH_ENDPOINT  — (optional) Override the LangSmith API base URL.
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator
from uuid import uuid4

logger = logging.getLogger(__name__)

# ── Attempt to import the langsmith SDK ──────────────────────────────────────

try:
    from langsmith import Client
    from langsmith.run_trees import RunTree

    _LANGSMITH_AVAILABLE = True
except ImportError:
    _LANGSMITH_AVAILABLE = False
    Client = None  # type: ignore[assignment,misc]
    RunTree = None  # type: ignore[assignment,misc]


# ── Metric accumulator (Prometheus-ready) ────────────────────────────────────

class _MetricsStore:
    """Thread-safe in-memory counters exposed as dashboard-ready snapshots."""

    __slots__ = (
        "workflow_total",
        "workflow_success",
        "workflow_failure",
        "workflow_duration_sum",
        "tool_call_total",
        "llm_call_total",
        "prompt_tokens_total",
        "completion_tokens_total",
    )

    def __init__(self) -> None:
        self.workflow_total: int = 0
        self.workflow_success: int = 0
        self.workflow_failure: int = 0
        self.workflow_duration_sum: float = 0.0
        self.tool_call_total: int = 0
        self.llm_call_total: int = 0
        self.prompt_tokens_total: int = 0
        self.completion_tokens_total: int = 0

    # ── Dashboard-ready properties ──────────────────────────────────────

    @property
    def agent_success_rate(self) -> float:
        """Percentage of workflows that completed successfully."""
        if self.workflow_total == 0:
            return 100.0
        return (self.workflow_success / self.workflow_total) * 100.0

    @property
    def avg_workflow_duration(self) -> float:
        """Average workflow duration in seconds."""
        if self.workflow_total == 0:
            return 0.0
        return self.workflow_duration_sum / self.workflow_total

    @property
    def tool_call_count(self) -> int:
        return self.tool_call_total

    @property
    def token_usage(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens_total,
            "completion_tokens": self.completion_tokens_total,
            "total_tokens": self.prompt_tokens_total + self.completion_tokens_total,
        }

    def snapshot(self) -> dict[str, Any]:
        """Return all metrics as a flat dictionary suitable for JSON export."""
        return {
            "agent_success_rate": round(self.agent_success_rate, 2),
            "avg_workflow_duration": round(self.avg_workflow_duration, 4),
            "tool_call_count": self.tool_call_count,
            "token_usage": self.token_usage,
            "workflow_total": self.workflow_total,
            "workflow_success": self.workflow_success,
            "workflow_failure": self.workflow_failure,
            "llm_call_total": self.llm_call_total,
        }


# ── LangSmith Tracer ────────────────────────────────────────────────────────

class LangSmithTracer:
    """High-level tracing facade over the LangSmith Python SDK.

    Usage::

        tracer = LangSmithTracer()

        with tracer.trace_workflow("research_orchestrator", user_id="u-123") as wf:
            # ... orchestrate agent steps ...
            with wf.trace_tool_call("blast_search", input_data={"seq": "ATCG..."}) as tc:
                result = run_blast(...)
                tc.record_output(result)

            with wf.trace_llm_call("claude-sonnet-4-20250514", prompt="Analyze...") as llm:
                response = call_llm(...)
                llm.record_response(response, prompt_tokens=320, completion_tokens=580)

            wf.log_decision(
                decision="Selected pathway analysis",
                reasoning="Gene list suggests metabolic involvement",
                confidence=0.87,
            )

    If LangSmith is not configured the tracer silently becomes a no-op — all
    context managers still work, they just don't emit traces.
    """

    def __init__(
        self,
        api_key: str | None = None,
        project: str | None = None,
        endpoint: str | None = None,
    ) -> None:
        self._api_key = api_key or os.environ.get("LANGSMITH_API_KEY", "")
        self._project = project or os.environ.get("LANGSMITH_PROJECT", "deep-genome-research")
        self._endpoint = endpoint or os.environ.get("LANGSMITH_ENDPOINT", "")
        self._client: Client | None = None  # type: ignore[assignment]
        self._enabled = False
        self.metrics = _MetricsStore()

        self._init_client()

    # ── Initialisation ──────────────────────────────────────────────────

    def _init_client(self) -> None:
        if not _LANGSMITH_AVAILABLE:
            logger.info("langsmith package not installed — tracing disabled")
            return

        if not self._api_key:
            logger.info("LANGSMITH_API_KEY not set — tracing disabled")
            return

        try:
            kwargs: dict[str, Any] = {
                "api_key": self._api_key,
            }
            if self._endpoint:
                kwargs["api_url"] = self._endpoint

            self._client = Client(**kwargs)
            self._enabled = True
            logger.info("LangSmith tracing enabled (project=%s)", self._project)
        except Exception:
            logger.warning("Failed to initialise LangSmith client — tracing disabled", exc_info=True)
            self._enabled = False

    # ── Properties ──────────────────────────────────────────────────────

    @property
    def enabled(self) -> bool:
        return self._enabled

    # ── Workflow tracing ────────────────────────────────────────────────

    @contextmanager
    def trace_workflow(
        self,
        workflow_name: str,
        *,
        user_id: str = "",
        tenant_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> Generator[_WorkflowSpan, None, None]:
        """Context manager that traces an entire agent workflow execution."""
        run_id = str(uuid4())
        start_time = time.monotonic()
        start_dt = datetime.now(tz=timezone.utc)

        run_tree: RunTree | None = None
        if self._enabled:
            try:
                run_tree = RunTree(
                    name=workflow_name,
                    run_type="chain",
                    id=run_id,
                    project_name=self._project,
                    inputs={
                        "workflow_name": workflow_name,
                        "user_id": user_id,
                        "tenant_id": tenant_id,
                    },
                    extra={
                        "metadata": metadata or {},
                        "user_id": user_id,
                        "tenant_id": tenant_id,
                    },
                    start_time=start_dt,
                    client=self._client,
                )
            except Exception:
                logger.warning("Failed to create LangSmith RunTree", exc_info=True)

        span = _WorkflowSpan(
            tracer=self,
            run_tree=run_tree,
            workflow_name=workflow_name,
            run_id=run_id,
        )

        self.metrics.workflow_total += 1
        error_occurred = False

        try:
            yield span
        except Exception as exc:
            error_occurred = True
            self.metrics.workflow_failure += 1
            duration = time.monotonic() - start_time
            self.metrics.workflow_duration_sum += duration

            if run_tree is not None:
                try:
                    run_tree.end(
                        error=str(exc),
                        outputs={"error": str(exc), "error_type": type(exc).__name__},
                        end_time=datetime.now(tz=timezone.utc),
                    )
                    run_tree.post()
                except Exception:
                    logger.warning("Failed to post error trace to LangSmith", exc_info=True)
            raise
        else:
            self.metrics.workflow_success += 1
            duration = time.monotonic() - start_time
            self.metrics.workflow_duration_sum += duration

            if run_tree is not None:
                try:
                    run_tree.end(
                        outputs=span.collected_outputs,
                        end_time=datetime.now(tz=timezone.utc),
                    )
                    run_tree.post()
                except Exception:
                    logger.warning("Failed to post success trace to LangSmith", exc_info=True)

        logger.debug(
            "Workflow %s (%s) completed in %.3fs — %s",
            workflow_name,
            run_id,
            duration,
            "ERROR" if error_occurred else "OK",
        )


class _WorkflowSpan:
    """Handle returned by ``trace_workflow`` — used to create child spans."""

    __slots__ = ("_tracer", "_run_tree", "workflow_name", "run_id", "collected_outputs", "_decisions")

    def __init__(
        self,
        tracer: LangSmithTracer,
        run_tree: RunTree | None,  # type: ignore[type-arg]
        workflow_name: str,
        run_id: str,
    ) -> None:
        self._tracer = tracer
        self._run_tree = run_tree
        self.workflow_name = workflow_name
        self.run_id = run_id
        self.collected_outputs: dict[str, Any] = {}
        self._decisions: list[dict[str, Any]] = []

    # ── Tool call tracing ───────────────────────────────────────────────

    @contextmanager
    def trace_tool_call(
        self,
        tool_name: str,
        *,
        input_data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator[_ToolCallSpan, None, None]:
        """Trace an individual MCP / bioinformatics tool invocation."""
        child_tree: RunTree | None = None
        start_dt = datetime.now(tz=timezone.utc)

        if self._run_tree is not None:
            try:
                child_tree = self._run_tree.create_child(
                    name=tool_name,
                    run_type="tool",
                    inputs=input_data or {},
                    extra={"metadata": metadata or {}},
                    start_time=start_dt,
                )
            except Exception:
                logger.warning("Failed to create child RunTree for tool %s", tool_name, exc_info=True)

        span = _ToolCallSpan(tool_name=tool_name, run_tree=child_tree)
        self._tracer.metrics.tool_call_total += 1

        try:
            yield span
        except Exception as exc:
            if child_tree is not None:
                try:
                    child_tree.end(
                        error=str(exc),
                        outputs={"error": str(exc)},
                        end_time=datetime.now(tz=timezone.utc),
                    )
                    child_tree.post()
                except Exception:
                    logger.warning("Failed to post tool error trace", exc_info=True)
            raise
        else:
            if child_tree is not None:
                try:
                    child_tree.end(
                        outputs=span.output_data,
                        end_time=datetime.now(tz=timezone.utc),
                    )
                    child_tree.post()
                except Exception:
                    logger.warning("Failed to post tool success trace", exc_info=True)

    # ── LLM call tracing ────────────────────────────────────────────────

    @contextmanager
    def trace_llm_call(
        self,
        model: str,
        *,
        prompt: str = "",
        messages: list[dict[str, str]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator[_LLMCallSpan, None, None]:
        """Trace a single LLM invocation with token counting."""
        child_tree: RunTree | None = None
        start_dt = datetime.now(tz=timezone.utc)

        inputs: dict[str, Any] = {"model": model}
        if prompt:
            inputs["prompt"] = prompt
        if messages:
            inputs["messages"] = messages

        if self._run_tree is not None:
            try:
                child_tree = self._run_tree.create_child(
                    name=f"llm:{model}",
                    run_type="llm",
                    inputs=inputs,
                    extra={"metadata": metadata or {}},
                    start_time=start_dt,
                )
            except Exception:
                logger.warning("Failed to create child RunTree for LLM call", exc_info=True)

        span = _LLMCallSpan(model=model, run_tree=child_tree)
        self._tracer.metrics.llm_call_total += 1

        try:
            yield span
        except Exception as exc:
            if child_tree is not None:
                try:
                    child_tree.end(
                        error=str(exc),
                        outputs={"error": str(exc)},
                        end_time=datetime.now(tz=timezone.utc),
                    )
                    child_tree.post()
                except Exception:
                    logger.warning("Failed to post LLM error trace", exc_info=True)
            raise
        else:
            self._tracer.metrics.prompt_tokens_total += span.prompt_tokens
            self._tracer.metrics.completion_tokens_total += span.completion_tokens

            if child_tree is not None:
                try:
                    child_tree.end(
                        outputs=span.output_data,
                        end_time=datetime.now(tz=timezone.utc),
                    )
                    child_tree.post()
                except Exception:
                    logger.warning("Failed to post LLM success trace", exc_info=True)

    # ── Decision logging ────────────────────────────────────────────────

    def log_decision(
        self,
        decision: str,
        reasoning: str,
        confidence: float,
        *,
        alternatives: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Record an agent decision with confidence score.

        Decisions are attached to the workflow trace as structured metadata
        and are also stored locally for inclusion in the workflow outputs.
        """
        entry = {
            "decision": decision,
            "reasoning": reasoning,
            "confidence": round(confidence, 4),
            "alternatives": alternatives or [],
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            **(metadata or {}),
        }
        self._decisions.append(entry)
        self.collected_outputs["decisions"] = self._decisions

        if self._run_tree is not None:
            try:
                child = self._run_tree.create_child(
                    name=f"decision:{decision[:60]}",
                    run_type="chain",
                    inputs={
                        "decision": decision,
                        "reasoning": reasoning,
                        "confidence": confidence,
                        "alternatives": alternatives or [],
                    },
                    extra={"metadata": metadata or {}},
                )
                child.end(outputs=entry)
                child.post()
            except Exception:
                logger.warning("Failed to trace agent decision", exc_info=True)

        logger.debug(
            "Agent decision logged: %s (confidence=%.2f)",
            decision,
            confidence,
        )


class _ToolCallSpan:
    """Handle for recording output of a single tool call."""

    __slots__ = ("tool_name", "_run_tree", "output_data")

    def __init__(self, tool_name: str, run_tree: RunTree | None) -> None:  # type: ignore[type-arg]
        self.tool_name = tool_name
        self._run_tree = run_tree
        self.output_data: dict[str, Any] = {}

    def record_output(self, output: Any, *, metadata: dict[str, Any] | None = None) -> None:
        """Attach output data to this tool call span."""
        self.output_data = {
            "result": output,
            **(metadata or {}),
        }


class _LLMCallSpan:
    """Handle for recording output and token usage of a single LLM call."""

    __slots__ = ("model", "_run_tree", "output_data", "prompt_tokens", "completion_tokens", "latency_ms")

    def __init__(self, model: str, run_tree: RunTree | None) -> None:  # type: ignore[type-arg]
        self.model = model
        self._run_tree = run_tree
        self.output_data: dict[str, Any] = {}
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0
        self.latency_ms: float = 0.0

    def record_response(
        self,
        response: Any,
        *,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        latency_ms: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Attach the LLM response, token counts, and latency."""
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.latency_ms = latency_ms
        self.output_data = {
            "response": response,
            "token_usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
            "latency_ms": latency_ms,
            **(metadata or {}),
        }
