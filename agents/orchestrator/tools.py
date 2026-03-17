"""Tool bindings for the Research Orchestrator Agent.

These tools communicate with the agent-orchestrator service that manages
sub-agent lifecycle.  In production the service runs inside the Kubernetes
cluster; in development it is available at ``http://localhost:8100``.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

ORCHESTRATOR_SERVICE_URL = os.getenv(
    "AGENT_ORCHESTRATOR_URL", "http://localhost:8100"
)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

_TIMEOUT = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)


async def dispatch_to_agent(
    agent_type: str,
    task: dict[str, Any],
    *,
    project_id: str,
    org_id: str,
) -> dict[str, Any]:
    """Dispatch a task to a specialized agent via the orchestrator service.

    Args:
        agent_type: One of sequence-analysis, structure-prediction,
            pathway-analysis, literature-mining, variant-effect,
            report-generation.
        task: Task payload describing what the agent should do.
        project_id: Project context identifier.
        org_id: Organization/tenant identifier for data isolation.

    Returns:
        Dict containing at minimum ``task_id``, ``status``, and ``result``
        keys.  ``result`` is populated only when the task completes
        synchronously (short-running tasks).

    Raises:
        httpx.HTTPStatusError: On non-2xx response from orchestrator service.
        httpx.RequestError: On connection failure.
    """
    payload = {
        "agent_type": agent_type,
        "task": task,
        "project_id": project_id,
        "org_id": org_id,
    }

    logger.info(
        "orchestrator.dispatch",
        agent_type=agent_type,
        project_id=project_id,
    )

    async with httpx.AsyncClient(
        base_url=ORCHESTRATOR_SERVICE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/api/v1/agents/dispatch", json=payload)
        response.raise_for_status()
        data: dict[str, Any] = response.json()

    logger.info(
        "orchestrator.dispatch.done",
        agent_type=agent_type,
        task_id=data.get("task_id"),
        status=data.get("status"),
    )
    return data


async def get_agent_status(task_id: str) -> dict[str, Any]:
    """Poll the orchestrator service for a sub-agent task's status.

    Args:
        task_id: Unique task identifier returned by ``dispatch_to_agent``.

    Returns:
        Dict with ``task_id``, ``status`` (pending | running | complete |
        failed), and ``result`` (present when status is complete).

    Raises:
        httpx.HTTPStatusError: On non-2xx response.
        httpx.RequestError: On connection failure.
    """
    logger.info("orchestrator.get_status", task_id=task_id)

    async with httpx.AsyncClient(
        base_url=ORCHESTRATOR_SERVICE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.get(f"/api/v1/agents/tasks/{task_id}")
        response.raise_for_status()
        data: dict[str, Any] = response.json()

    logger.info(
        "orchestrator.get_status.done",
        task_id=task_id,
        status=data.get("status"),
    )
    return data


async def dispatch_parallel_agents(
    tasks: list[dict[str, Any]],
    *,
    project_id: str,
    org_id: str,
    poll_interval: float = 5.0,
    max_polls: int = 60,
) -> dict[str, dict[str, Any]]:
    """Dispatch multiple agent tasks concurrently and collect all results.

    Sends all tasks simultaneously using ``asyncio.gather`` and waits for
    each to reach a terminal state (complete or failed).  Async tasks are
    polled at ``poll_interval`` seconds up to ``max_polls`` iterations.

    Args:
        tasks: List of task descriptors.  Each must contain ``agent``,
            ``task`` (description string), and ``step_index``.
        project_id: Project context identifier.
        org_id: Organization/tenant identifier.
        poll_interval: Seconds between status polls for async tasks.
        max_polls: Maximum number of poll attempts before declaring timeout.

    Returns:
        Mapping of ``"{agent}_{step_index}"`` keys to result payloads.
        Failed tasks include an ``"error"`` key.
    """
    logger.info(
        "orchestrator.dispatch_parallel",
        task_count=len(tasks),
        agents=[t["agent"] for t in tasks],
    )

    async def _run_single(task_desc: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        agent_type = task_desc["agent"]
        step_index = task_desc["step_index"]
        result_key = f"{agent_type}_{step_index}"
        start = time.monotonic()

        try:
            result = await dispatch_to_agent(
                agent_type=agent_type,
                task={
                    "description": task_desc["task"],
                    "step_index": step_index,
                },
                project_id=project_id,
                org_id=org_id,
            )

            # Poll async tasks until terminal state
            task_id = result.get("task_id")
            if task_id and result.get("status") in ("pending", "running"):
                for _ in range(max_polls):
                    await asyncio.sleep(poll_interval)
                    status_resp = await get_agent_status(task_id)
                    if status_resp.get("status") in ("complete", "failed"):
                        result = status_resp
                        break
                else:
                    # Exhausted polls — treat as timeout
                    elapsed = time.monotonic() - start
                    result = {
                        "status": "failed",
                        "error": f"Agent {agent_type} timed out after {elapsed:.0f}s",
                    }

            return result_key, result.get("result", result)

        except Exception as exc:
            logger.error(
                "orchestrator.dispatch_parallel.task_error",
                agent_type=agent_type,
                step_index=step_index,
                error=str(exc),
            )
            return result_key, {"error": str(exc), "status": "failed"}

    gathered = await asyncio.gather(
        *[_run_single(t) for t in tasks],
        return_exceptions=False,
    )

    results: dict[str, dict[str, Any]] = {}
    for key, value in gathered:
        results[key] = value

    logger.info(
        "orchestrator.dispatch_parallel.done",
        result_count=len(results),
        keys=list(results.keys()),
    )
    return results


async def notify_progress(
    *,
    project_id: str,
    org_id: str,
    node: str,
    status: str,
    detail: dict[str, Any] | None = None,
    channel_prefix: str = "orchestrator:progress",
) -> None:
    """Publish a progress event to Redis pub/sub for WebSocket consumption.

    The WebSocket gateway subscribes to the channel
    ``orchestrator:progress:{org_id}:{project_id}`` and forwards events
    to connected frontend clients for real-time DAG visualization updates.

    Args:
        project_id: Project context identifier.
        org_id: Organization/tenant identifier.
        node: Name of the graph node emitting the event.
        status: Node execution status (pending, running, complete, error).
        detail: Optional additional context (e.g., agent type, step index,
            error message, duration).
        channel_prefix: Redis channel prefix.  Defaults to
            ``"orchestrator:progress"``.
    """
    import json as _json

    try:
        import redis.asyncio as aioredis
    except ImportError:
        logger.warning(
            "orchestrator.notify_progress.no_redis",
            msg="redis.asyncio not available — skipping progress notification",
        )
        return

    channel = f"{channel_prefix}:{org_id}:{project_id}"
    payload = {
        "node": node,
        "status": status,
        "project_id": project_id,
        "org_id": org_id,
        "detail": detail or {},
    }

    logger.debug(
        "orchestrator.notify_progress",
        channel=channel,
        node=node,
        status=status,
    )

    try:
        client = aioredis.from_url(REDIS_URL, decode_responses=True)
        try:
            await client.publish(channel, _json.dumps(payload, default=str))
        finally:
            await client.aclose()
    except Exception as exc:
        # Progress notifications are best-effort — never fail the workflow
        logger.warning(
            "orchestrator.notify_progress.error",
            channel=channel,
            error=str(exc),
        )
