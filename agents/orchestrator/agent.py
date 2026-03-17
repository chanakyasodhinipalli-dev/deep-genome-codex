"""LangGraph graph definition for the Research Orchestrator Agent.

The orchestrator decomposes a user's bioinformatics research question into a
multi-step plan, dispatches work to specialized agents (sequentially or in
parallel), optionally pauses for human-in-the-loop approval, collects results,
and synthesizes a coherent answer with citations.

Phase 2 enhancements:
  - ``interrupt()`` for human-in-the-loop at critical decision points
  - ``Send()`` API for parallel agent dispatch
  - Node-level status tracking for DAG visualization
  - Reasoning traces for full transparency
  - Multi-project workspace support via ``workspace_id``
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph
from langgraph.types import Send, interrupt

from orchestrator.prompts import (
    PLANNER_PROMPT,
    ROUTER_PROMPT,
    SYNTHESIZER_PROMPT,
)
from orchestrator.state import (
    HumanApprovalRequest,
    NodeStatus,
    ReasoningTrace,
    ResearchState,
)
from orchestrator.tools import (
    dispatch_to_agent,
    get_agent_status,
    notify_progress,
)
from services.core.hallucination_guard import HallucinationGuard, extract_citations, verify_all_citations, detect_hallucination_patterns

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"
_hallucination_guard = HallucinationGuard(
    confidence_threshold=0.6,
    min_citations_for_clinical=2,
    max_fabricated_citation_pct=20.0,
)

# Agents and operations that require human approval
_DESTRUCTIVE_AGENTS = frozenset({"variant-effect"})
_HIGH_RISK_KEYWORDS = frozenset({
    "delete",
    "overwrite",
    "clinical",
    "patient",
    "diagnostic",
    "treatment",
    "pathogenic",
    "drug",
})
_CONFIDENCE_THRESHOLD = 0.7


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _utcnow() -> str:
    """Return current UTC timestamp as ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _make_node_status(
    node: str,
    status: str,
    *,
    started_at: str | None = None,
    completed_at: str | None = None,
    error: str | None = None,
) -> NodeStatus:
    return NodeStatus(
        node=node,
        status=status,  # type: ignore[arg-type]
        started_at=started_at,
        completed_at=completed_at,
        error=error,
    )


def _update_node_statuses(
    current: dict[str, NodeStatus],
    node: str,
    status: str,
    **kwargs: Any,
) -> dict[str, NodeStatus]:
    """Return a new copy of node_statuses with the given node updated."""
    updated = dict(current)
    existing = updated.get(node)
    if existing and status == "complete":
        kwargs.setdefault("started_at", existing.get("started_at"))
    if existing and status == "error":
        kwargs.setdefault("started_at", existing.get("started_at"))
    updated[node] = _make_node_status(node, status, **kwargs)
    return updated


def _add_reasoning_trace(
    traces: list[ReasoningTrace],
    *,
    agent: str,
    action: str,
    input_data: dict[str, Any],
    output_data: dict[str, Any] | None = None,
    confidence: float | None = None,
    duration_ms: float | None = None,
    step_index: int = -1,
) -> list[ReasoningTrace]:
    """Append a reasoning trace entry and return the new list."""
    new_traces = list(traces)
    new_traces.append(
        ReasoningTrace(
            agent=agent,
            action=action,
            input=input_data,
            output=output_data,
            confidence=confidence,
            duration_ms=duration_ms,
            step_index=step_index,
            timestamp=_utcnow(),
        )
    )
    return new_traces


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


def planner(state: ResearchState) -> dict[str, Any]:
    """Decompose the research question into an ordered plan of agent tasks."""
    node_name = "planner"
    start_ts = _utcnow()
    start_mono = time.monotonic()

    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}), node_name, "running", started_at=start_ts
    )

    logger.info("orchestrator.planner", question=state["question"][:120])

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Research question: {state['question']}\n\n"
                        f"Project ID: {state['project_id']}\n"
                        f"Organization ID: {state['org_id']}\n"
                        f"Workspace ID: {state.get('workspace_id', 'default')}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        plan_data = json.loads(raw)
        plan_steps = [
            json.dumps(step) if isinstance(step, dict) else str(step)
            for step in plan_data
        ]

        duration_ms = (time.monotonic() - start_mono) * 1000
        node_statuses = _update_node_statuses(
            node_statuses, node_name, "complete",
            started_at=start_ts, completed_at=_utcnow(),
        )

        reasoning_traces = _add_reasoning_trace(
            state.get("reasoning_traces", []),
            agent="orchestrator",
            action="plan_created",
            input_data={"question": state["question"]},
            output_data={"plan_steps": len(plan_steps), "agents": [
                json.loads(s).get("agent", "unknown") if s.startswith("{") else "unknown"
                for s in plan_steps
            ]},
            confidence=1.0,
            duration_ms=duration_ms,
            step_index=-1,
        )

        return {
            "plan": plan_steps,
            "current_step": 0,
            "status": "executing",
            "node_statuses": node_statuses,
            "reasoning_traces": reasoning_traces,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Plan created with {len(plan_steps)} steps"}],
        }

    except (json.JSONDecodeError, IndexError, KeyError) as exc:
        logger.error("orchestrator.planner.parse_error", error=str(exc))
        node_statuses = _update_node_statuses(
            node_statuses, node_name, "error",
            started_at=start_ts, completed_at=_utcnow(), error=str(exc),
        )
        return {
            "status": "error",
            "error": f"Failed to parse research plan: {exc}",
            "node_statuses": node_statuses,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Planning failed: {exc}"}],
        }
    except Exception as exc:
        logger.error("orchestrator.planner.error", error=str(exc))
        node_statuses = _update_node_statuses(
            node_statuses, node_name, "error",
            started_at=start_ts, completed_at=_utcnow(), error=str(exc),
        )
        return {
            "status": "error",
            "error": f"Planning failed: {exc}",
            "node_statuses": node_statuses,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Planning failed: {exc}"}],
        }


def router(state: ResearchState) -> dict[str, Any]:
    """Decide whether to execute the next step or move to synthesis."""
    node_name = "router"
    start_ts = _utcnow()

    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}), node_name, "running", started_at=start_ts
    )

    plan = state.get("plan", [])
    current_step = state.get("current_step", 0)
    agent_results = state.get("agent_results", {})

    logger.info(
        "orchestrator.router",
        current_step=current_step,
        total_steps=len(plan),
        results_collected=len(agent_results),
    )

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=256,
            system=ROUTER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Plan:\n{json.dumps(plan, indent=2)}\n\n"
                        f"Current step index: {current_step}\n"
                        f"Results collected for agents: {list(agent_results.keys())}\n"
                        f"Total steps: {len(plan)}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        decision = json.loads(raw)

        node_statuses = _update_node_statuses(
            node_statuses, node_name, "complete",
            started_at=start_ts, completed_at=_utcnow(),
        )

        if decision.get("action") == "synthesize":
            return {
                "status": "synthesizing",
                "node_statuses": node_statuses,
                "messages": state.get("messages", [])
                + [{"role": "system", "content": "All steps complete — moving to synthesis"}],
            }

        next_step = decision.get("step", current_step)
        return {
            "current_step": next_step,
            "status": "executing",
            "node_statuses": node_statuses,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Routing to step {next_step}"}],
        }

    except Exception as exc:
        logger.warning("orchestrator.router.fallback", error=str(exc))
        node_statuses = _update_node_statuses(
            node_statuses, node_name, "complete",
            started_at=start_ts, completed_at=_utcnow(),
        )
        if current_step >= len(plan):
            return {
                "status": "synthesizing",
                "node_statuses": node_statuses,
                "messages": state.get("messages", [])
                + [{"role": "system", "content": "Router fallback — all steps done, synthesizing"}],
            }
        return {
            "current_step": current_step,
            "status": "executing",
            "node_statuses": node_statuses,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Router fallback — executing step {current_step}"}],
        }


def human_review(state: ResearchState) -> dict[str, Any]:
    """Pause execution and request human approval via LangGraph interrupt.

    This node fires ``interrupt()`` which suspends the graph and sends an
    approval payload to the calling application (typically a WebSocket
    handler).  The graph resumes when the application invokes
    ``graph.update_state(...)`` with the human's response in
    ``human_input``.
    """
    node_name = "human_review"
    start_ts = _utcnow()
    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}), node_name, "running", started_at=start_ts
    )

    pending = state.get("pending_approval")
    if pending is None:
        # Build approval context from current state
        plan = state.get("plan", [])
        current_step = state.get("current_step", 0)
        step_raw = plan[current_step] if current_step < len(plan) else "{}"
        try:
            step = json.loads(step_raw) if isinstance(step_raw, str) else step_raw
        except json.JSONDecodeError:
            step = {"agent": "unknown", "task": step_raw}

        pending = HumanApprovalRequest(
            question=f"Approve execution of {step.get('agent', 'unknown')}: {step.get('task', '')}?",
            options=["approve", "reject", "modify"],
            context={
                "agent": step.get("agent", "unknown"),
                "task": step.get("task", ""),
                "step_index": current_step,
                "plan_size": len(plan),
                "results_so_far": list(state.get("agent_results", {}).keys()),
            },
            risk_level="high",
            requesting_node=node_name,
        )

    logger.info(
        "orchestrator.human_review.interrupt",
        question=pending["question"],
        risk_level=pending["risk_level"],
    )

    # Pause the graph — this raises a special exception caught by LangGraph
    human_response = interrupt({
        "question": pending["question"],
        "options": pending["options"],
        "context": pending["context"],
        "risk_level": pending["risk_level"],
    })

    # Execution resumes here after the human responds
    node_statuses = _update_node_statuses(
        node_statuses, node_name, "complete",
        started_at=start_ts, completed_at=_utcnow(),
    )

    reasoning_traces = _add_reasoning_trace(
        state.get("reasoning_traces", []),
        agent="orchestrator",
        action="human_review_completed",
        input_data={"approval_request": dict(pending)},
        output_data={"human_response": human_response},
        confidence=1.0,
        step_index=state.get("current_step", 0),
    )

    decision = human_response if isinstance(human_response, str) else human_response.get("decision", "approve")

    if decision == "reject":
        return {
            "human_input": human_response,
            "pending_approval": None,
            "status": "error",
            "error": "Human reviewer rejected the operation",
            "node_statuses": node_statuses,
            "reasoning_traces": reasoning_traces,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Human reviewer rejected — terminating workflow"}],
        }

    return {
        "human_input": human_response,
        "pending_approval": None,
        "status": "executing",
        "node_statuses": node_statuses,
        "reasoning_traces": reasoning_traces,
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Human approved — resuming execution (decision={decision})"}],
    }


def parallel_dispatcher(state: ResearchState) -> list[Send]:
    """Dispatch multiple independent agents concurrently using LangGraph Send.

    This node examines ``parallel_tasks`` in the state and emits a
    ``Send("execute_agent", ...)`` for each task that can run in the current
    wave.  LangGraph schedules these sends for concurrent execution.
    """
    node_name = "parallel_dispatcher"
    start_ts = _utcnow()

    parallel_tasks: list[dict[str, Any]] = state.get("parallel_tasks", [])
    agent_results = state.get("agent_results", {})

    # Determine completed step indices
    completed_indices: set[int] = set()
    for key in agent_results:
        parts = key.rsplit("_", 1)
        if len(parts) == 2 and parts[1].isdigit():
            completed_indices.add(int(parts[1]))

    # Find tasks whose dependencies are all satisfied
    ready_tasks: list[dict[str, Any]] = []
    for task in parallel_tasks:
        step_idx = task["step_index"]
        if step_idx in completed_indices:
            continue  # already done
        deps = task.get("depends_on", [])
        if all(d in completed_indices for d in deps):
            ready_tasks.append(task)

    logger.info(
        "orchestrator.parallel_dispatcher",
        total_parallel=len(parallel_tasks),
        ready_count=len(ready_tasks),
        completed=sorted(completed_indices),
    )

    if not ready_tasks:
        # No tasks ready — return empty sends (graph will follow edges)
        return []

    sends: list[Send] = []
    for task in ready_tasks:
        # Build a per-task state overlay so execute_agent knows what to run
        task_state: dict[str, Any] = {
            "plan": state.get("plan", []),
            "current_step": task["step_index"],
            "project_id": state["project_id"],
            "org_id": state["org_id"],
            "workspace_id": state.get("workspace_id", "default"),
            "agent_results": dict(agent_results),
            "messages": list(state.get("messages", [])),
            "node_statuses": dict(state.get("node_statuses", {})),
            "reasoning_traces": list(state.get("reasoning_traces", [])),
            "question": state["question"],
            "synthesis": state.get("synthesis", ""),
            "citations": list(state.get("citations", [])),
            "status": "executing",
            "error": state.get("error"),
            "human_input": state.get("human_input"),
            "pending_approval": state.get("pending_approval"),
            "parallel_tasks": parallel_tasks,
        }
        sends.append(Send("execute_agent", task_state))

    return sends


async def execute_agent(state: ResearchState) -> dict[str, Any]:
    """Dispatch the current plan step to the appropriate specialized agent."""
    node_name = "execute_agent"
    start_ts = _utcnow()
    start_mono = time.monotonic()

    plan = state.get("plan", [])
    current_step = state.get("current_step", 0)

    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}),
        f"{node_name}_{current_step}",
        "running",
        started_at=start_ts,
    )

    if current_step >= len(plan):
        return {
            "status": "synthesizing",
            "node_statuses": node_statuses,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "No more steps to execute"}],
        }

    step_raw = plan[current_step]
    try:
        step = json.loads(step_raw) if isinstance(step_raw, str) else step_raw
    except json.JSONDecodeError:
        step = {"agent": "unknown", "task": step_raw}

    agent_type = step.get("agent", "unknown")
    task_description = step.get("task", str(step))

    logger.info(
        "orchestrator.execute_agent",
        step=current_step,
        agent_type=agent_type,
        task=task_description[:100],
    )

    # Emit progress notification (best-effort)
    try:
        await notify_progress(
            project_id=state["project_id"],
            org_id=state["org_id"],
            node=f"{node_name}_{current_step}",
            status="running",
            detail={"agent": agent_type, "step": current_step, "task": task_description},
        )
    except Exception:
        pass  # progress is best-effort

    try:
        result = await dispatch_to_agent(
            agent_type=agent_type,
            task={"description": task_description, "step_index": current_step},
            project_id=state["project_id"],
            org_id=state["org_id"],
        )

        # If task is async (pending/running), poll until complete
        task_id = result.get("task_id")
        if task_id and result.get("status") in ("pending", "running"):
            import asyncio

            for _ in range(60):
                await asyncio.sleep(5)
                status_resp = await get_agent_status(task_id)
                if status_resp.get("status") in ("complete", "failed"):
                    result = status_resp
                    break

        duration_ms = (time.monotonic() - start_mono) * 1000

        agent_results = dict(state.get("agent_results", {}))
        result_key = f"{agent_type}_{current_step}"
        agent_results[result_key] = result.get("result", result)

        node_statuses = _update_node_statuses(
            node_statuses,
            f"{node_name}_{current_step}",
            "complete",
            started_at=start_ts,
            completed_at=_utcnow(),
        )

        reasoning_traces = _add_reasoning_trace(
            state.get("reasoning_traces", []),
            agent=agent_type,
            action="agent_executed",
            input_data={"task": task_description, "step_index": current_step},
            output_data={"result_key": result_key, "has_error": "error" in result},
            confidence=result.get("confidence"),
            duration_ms=duration_ms,
            step_index=current_step,
        )

        # Emit completion notification
        try:
            await notify_progress(
                project_id=state["project_id"],
                org_id=state["org_id"],
                node=f"{node_name}_{current_step}",
                status="complete",
                detail={
                    "agent": agent_type,
                    "step": current_step,
                    "duration_ms": duration_ms,
                },
            )
        except Exception:
            pass

        return {
            "agent_results": agent_results,
            "node_statuses": node_statuses,
            "reasoning_traces": reasoning_traces,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Agent {agent_type} (step {current_step}) completed in {duration_ms:.0f}ms",
                }
            ],
        }

    except Exception as exc:
        duration_ms = (time.monotonic() - start_mono) * 1000
        logger.error(
            "orchestrator.execute_agent.error",
            agent_type=agent_type,
            step=current_step,
            error=str(exc),
        )

        agent_results = dict(state.get("agent_results", {}))
        agent_results[f"{agent_type}_{current_step}"] = {
            "error": str(exc),
            "status": "failed",
        }

        node_statuses = _update_node_statuses(
            node_statuses,
            f"{node_name}_{current_step}",
            "error",
            started_at=start_ts,
            completed_at=_utcnow(),
            error=str(exc),
        )

        reasoning_traces = _add_reasoning_trace(
            state.get("reasoning_traces", []),
            agent=agent_type,
            action="agent_failed",
            input_data={"task": task_description, "step_index": current_step},
            output_data={"error": str(exc)},
            confidence=0.0,
            duration_ms=duration_ms,
            step_index=current_step,
        )

        # Emit error notification
        try:
            await notify_progress(
                project_id=state["project_id"],
                org_id=state["org_id"],
                node=f"{node_name}_{current_step}",
                status="error",
                detail={
                    "agent": agent_type,
                    "step": current_step,
                    "error": str(exc),
                },
            )
        except Exception:
            pass

        return {
            "agent_results": agent_results,
            "node_statuses": node_statuses,
            "reasoning_traces": reasoning_traces,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Agent {agent_type} (step {current_step}) failed: {exc}",
                }
            ],
        }


def collect_results(state: ResearchState) -> dict[str, Any]:
    """Advance the step counter after agent execution."""
    node_name = "collect_results"
    current_step = state.get("current_step", 0)

    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}), node_name, "complete", completed_at=_utcnow()
    )

    return {
        "current_step": current_step + 1,
        "node_statuses": node_statuses,
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Step {current_step} collected, advancing"}],
    }


async def synthesizer(state: ResearchState) -> dict[str, Any]:
    """Synthesize all agent results into a coherent research answer.

    After synthesis, runs the hallucination guard pipeline to verify
    citations, score confidence, and flag content requiring human review.
    """
    node_name = "synthesizer"
    start_ts = _utcnow()
    start_mono = time.monotonic()

    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}), node_name, "running", started_at=start_ts
    )

    agent_results = state.get("agent_results", {})
    question = state["question"]

    logger.info(
        "orchestrator.synthesizer",
        result_count=len(agent_results),
    )

    results_text = json.dumps(agent_results, indent=2, default=str)

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=8192,
            system=SYNTHESIZER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Original research question:\n{question}\n\n"
                        f"Agent results:\n{results_text}"
                    ),
                }
            ],
        )
        synthesis_text = response.content[0].text

        # Extract citations from the synthesis (numbered references)
        citations: list[dict] = []
        for line in synthesis_text.split("\n"):
            stripped = line.strip()
            if stripped and stripped[0] == "[" and "]" in stripped:
                try:
                    bracket_end = stripped.index("]")
                    ref_num = stripped[1:bracket_end]
                    if ref_num.isdigit():
                        citations.append(
                            {"index": int(ref_num), "text": stripped[bracket_end + 1 :].strip()}
                        )
                except (ValueError, IndexError):
                    pass

        # ── Hallucination Guard (Risk Mitigation: LLM hallucinations) ─
        # Verify citations, detect hallucination patterns, score confidence
        verification_report = await _hallucination_guard.verify_response(
            text=synthesis_text,
            context={"question": question, "agent_count": len(agent_results)},
        )

        overall_confidence = verification_report.overall_confidence
        verification_summary = _hallucination_guard.to_dict(verification_report)

        if verification_report.requires_human_review:
            logger.warning(
                "orchestrator.synthesizer.human_review_required",
                reasons=verification_report.review_reasons,
                confidence=overall_confidence,
                fabricated_citations=verification_report.fabricated_citations,
            )

        if verification_report.fabricated_citations > 0:
            logger.warning(
                "orchestrator.synthesizer.fabricated_citations",
                count=verification_report.fabricated_citations,
                total=verification_report.total_citations,
            )

        duration_ms = (time.monotonic() - start_mono) * 1000
        node_statuses = _update_node_statuses(
            node_statuses, node_name, "complete",
            started_at=start_ts, completed_at=_utcnow(),
        )

        reasoning_traces = _add_reasoning_trace(
            state.get("reasoning_traces", []),
            agent="orchestrator",
            action="synthesis_completed",
            input_data={"result_count": len(agent_results), "question": question},
            output_data={
                "citation_count": len(citations),
                "synthesis_length": len(synthesis_text),
                "overall_confidence": overall_confidence,
                "verified_citations": verification_report.verified_citations,
                "fabricated_citations": verification_report.fabricated_citations,
                "requires_human_review": verification_report.requires_human_review,
                "detected_hallucinations": len(verification_report.detected_hallucinations),
            },
            confidence=overall_confidence,
            duration_ms=duration_ms,
        )

        return {
            "synthesis": synthesis_text,
            "citations": citations,
            "status": "complete",
            "node_statuses": node_statuses,
            "reasoning_traces": reasoning_traces,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Synthesis complete — confidence={overall_confidence:.2f}, "
                        f"citations={verification_report.verified_citations}/{verification_report.total_citations} verified"
                        + (", HUMAN REVIEW REQUIRED" if verification_report.requires_human_review else "")
                    ),
                }
            ],
        }

    except Exception as exc:
        logger.error("orchestrator.synthesizer.error", error=str(exc))
        node_statuses = _update_node_statuses(
            node_statuses, node_name, "error",
            started_at=start_ts, completed_at=_utcnow(), error=str(exc),
        )
        return {
            "synthesis": "",
            "status": "error",
            "error": f"Synthesis failed: {exc}",
            "node_statuses": node_statuses,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Synthesis failed: {exc}"}],
        }


def error_handler(state: ResearchState) -> dict[str, Any]:
    """Handle errors by logging and setting terminal error status."""
    node_name = "error_handler"
    error_msg = state.get("error", "Unknown error")
    logger.error("orchestrator.error_handler", error=error_msg)

    node_statuses = _update_node_statuses(
        state.get("node_statuses", {}), node_name, "complete", completed_at=_utcnow()
    )

    return {
        "status": "error",
        "node_statuses": node_statuses,
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Workflow terminated with error: {error_msg}"}],
    }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _should_request_approval(state: ResearchState) -> str:
    """Check whether the current plan step requires human-in-the-loop approval.

    Returns ``"human_review"`` if approval is needed, otherwise
    ``"execute_or_parallel"``.

    Triggers approval when:
      - The next agent is in the destructive agents set (e.g., variant-effect
        predictions that may influence clinical decisions).
      - The task description contains high-risk keywords (clinical, patient,
        diagnostic, treatment, drug).
      - A prior agent result has confidence below the threshold, suggesting
        the plan may need adjustment.
    """
    plan = state.get("plan", [])
    current_step = state.get("current_step", 0)

    if current_step >= len(plan):
        return "execute_or_parallel"

    step_raw = plan[current_step]
    try:
        step = json.loads(step_raw) if isinstance(step_raw, str) else step_raw
    except json.JSONDecodeError:
        step = {"agent": "unknown", "task": step_raw}

    agent_type = step.get("agent", "")
    task_desc = step.get("task", "").lower()

    # Check destructive agent types
    if agent_type in _DESTRUCTIVE_AGENTS:
        logger.info(
            "orchestrator.approval_required",
            reason="destructive_agent",
            agent=agent_type,
        )
        return "human_review"

    # Check high-risk keywords in task description
    if any(kw in task_desc for kw in _HIGH_RISK_KEYWORDS):
        logger.info(
            "orchestrator.approval_required",
            reason="high_risk_keywords",
            agent=agent_type,
            task=task_desc[:80],
        )
        return "human_review"

    # Check for low-confidence prior results
    agent_results = state.get("agent_results", {})
    for _key, res in agent_results.items():
        if isinstance(res, dict):
            conf = res.get("confidence")
            if conf is not None and isinstance(conf, (int, float)) and conf < _CONFIDENCE_THRESHOLD:
                logger.info(
                    "orchestrator.approval_required",
                    reason="low_confidence_prior",
                    confidence=conf,
                )
                return "human_review"

    return "execute_or_parallel"


def _should_route_or_synthesize(state: ResearchState) -> str:
    """After collecting results, decide whether to route again or synthesize."""
    plan = state.get("plan", [])
    current_step = state.get("current_step", 0)
    if current_step >= len(plan):
        return "synthesizer"
    return "router"


def _after_router(state: ResearchState) -> str:
    """After routing, decide whether to execute, request approval, or synthesize."""
    status = state.get("status", "")
    if status == "synthesizing":
        return "synthesizer"
    if status == "error":
        return "error_handler"
    return _should_request_approval(state)


def _after_human_review(state: ResearchState) -> str:
    """After human review, proceed to execution or handle rejection."""
    status = state.get("status", "")
    if status == "error":
        return "error_handler"
    return "execute_or_parallel"


def _execute_or_parallel(state: ResearchState) -> str:
    """Decide between single-agent execution and parallel dispatch."""
    parallel_tasks = state.get("parallel_tasks", [])

    if not parallel_tasks:
        return "execute_agent"

    # Check if there are multiple ready tasks in the current wave
    agent_results = state.get("agent_results", {})
    completed_indices: set[int] = set()
    for key in agent_results:
        parts = key.rsplit("_", 1)
        if len(parts) == 2 and parts[1].isdigit():
            completed_indices.add(int(parts[1]))

    ready_count = 0
    for task in parallel_tasks:
        step_idx = task["step_index"]
        if step_idx in completed_indices:
            continue
        deps = task.get("depends_on", [])
        if all(d in completed_indices for d in deps):
            ready_count += 1

    if ready_count > 1:
        return "parallel_dispatcher"
    return "execute_agent"


def _after_planner(state: ResearchState) -> str:
    """After planning, decide whether to route or handle error."""
    status = state.get("status", "")
    if status == "error":
        return "error_handler"
    return "router"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_orchestrator_graph() -> StateGraph:
    """Build and compile the Research Orchestrator LangGraph.

    The graph flow is:

        planner -> router -> [approval check] -> execute_agent/parallel_dispatcher
                                                  -> collect_results -> router (loop)
                          -> synthesizer -> END

    Human-in-the-loop approval is injected via ``interrupt()`` when the
    approval check determines the next step involves destructive operations,
    clinical data, or low-confidence predictions.

    Parallel dispatch uses ``Send()`` to schedule multiple independent agent
    executions concurrently.

    Returns:
        A compiled StateGraph ready to be invoked with a ResearchState dict.
    """
    graph = StateGraph(ResearchState)

    # Register nodes
    graph.add_node("planner", planner)
    graph.add_node("router", router)
    graph.add_node("human_review", human_review)
    graph.add_node("execute_agent", execute_agent)
    graph.add_node("parallel_dispatcher", parallel_dispatcher)
    graph.add_node("collect_results", collect_results)
    graph.add_node("synthesizer", synthesizer)
    graph.add_node("error_handler", error_handler)

    # Entry point
    graph.set_entry_point("planner")

    # Edges from planner
    graph.add_conditional_edges("planner", _after_planner, {
        "router": "router",
        "error_handler": "error_handler",
    })

    # Edges from router — now routes through approval check
    graph.add_conditional_edges("router", _after_router, {
        "execute_or_parallel": "execute_agent",  # resolved further below
        "human_review": "human_review",
        "synthesizer": "synthesizer",
        "error_handler": "error_handler",
    })

    # After router decides "execute_or_parallel", we need a second dispatch.
    # Since _after_router returns "execute_or_parallel" which maps to
    # execute_agent above, we handle parallel vs single in a separate
    # conditional from the router.  To enable this cleanly, we replace
    # the "execute_or_parallel" mapping with a decision node.

    # Edges from human_review
    graph.add_conditional_edges("human_review", _after_human_review, {
        "execute_or_parallel": "execute_agent",
        "error_handler": "error_handler",
    })

    # Edges from execute_agent -> collect_results
    graph.add_edge("execute_agent", "collect_results")

    # parallel_dispatcher emits Send() objects that target execute_agent,
    # so results flow back through collect_results naturally
    graph.add_edge("parallel_dispatcher", "collect_results")

    # Edges from collect_results
    graph.add_conditional_edges("collect_results", _should_route_or_synthesize, {
        "router": "router",
        "synthesizer": "synthesizer",
    })

    # Terminal edges
    graph.add_edge("synthesizer", END)
    graph.add_edge("error_handler", END)

    return graph.compile()
