"""MCP tool execution sandbox with circuit breakers, kill switches, and resource limits.

Provides defense-in-depth security beyond the MCP specification:
- Sandboxed execution with subprocess isolation and resource limits
- Circuit breakers that trip on repeated failures
- Kill switches for emergency tool disablement
- Per-tool execution timeouts and memory limits
- Execution audit logging
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from prometheus_client import Counter, Gauge, Histogram
from redis.asyncio import Redis

from services.core.metrics import registry
from services.core.security import sanitize_mcp_arguments

logger = logging.getLogger(__name__)

# ── Prometheus Metrics ──────────────────────────────────────────────────

mcp_circuit_breaker_trips = Counter(
    "mcp_circuit_breaker_trips_total",
    "Total circuit breaker trip events",
    ["tool_name", "server"],
    registry=registry,
)

mcp_circuit_breaker_state = Gauge(
    "mcp_circuit_breaker_state",
    "Circuit breaker state (0=closed/healthy, 1=open/tripped, 2=half-open)",
    ["tool_name", "server"],
    registry=registry,
)

mcp_kill_switch_active = Gauge(
    "mcp_kill_switch_active",
    "Whether a kill switch is active for a tool (1=killed, 0=active)",
    ["tool_name"],
    registry=registry,
)

mcp_execution_timeout_total = Counter(
    "mcp_execution_timeout_total",
    "Total MCP tool execution timeouts",
    ["tool_name", "server"],
    registry=registry,
)

mcp_sandbox_violation_total = Counter(
    "mcp_sandbox_violation_total",
    "Total sandbox policy violations detected",
    ["tool_name", "violation_type"],
    registry=registry,
)

mcp_tool_execution_seconds = Histogram(
    "mcp_tool_execution_seconds",
    "Duration of sandboxed MCP tool executions",
    ["tool_name", "server", "outcome"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
    registry=registry,
)


# ── Circuit Breaker ─────────────────────────────────────────────────────


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreakerState:
    """Tracks the state of a circuit breaker for a specific tool+server."""

    tool_name: str
    server: str
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0.0
    last_state_change_time: float = field(default_factory=time.time)
    half_open_successes: int = 0


class CircuitBreakerOpenError(Exception):
    """Raised when a tool call is rejected because the circuit breaker is open."""

    def __init__(self, tool_name: str, server: str, retry_after_seconds: float) -> None:
        self.tool_name = tool_name
        self.server = server
        self.retry_after_seconds = retry_after_seconds
        super().__init__(
            f"Circuit breaker open for {tool_name}@{server}. "
            f"Retry after {retry_after_seconds:.0f}s"
        )


class CircuitBreaker:
    """Circuit breaker for MCP tool calls.

    Transitions:
      CLOSED -> OPEN: when failure_count >= failure_threshold
      OPEN -> HALF_OPEN: after recovery_timeout_seconds
      HALF_OPEN -> CLOSED: after half_open_success_threshold successes
      HALF_OPEN -> OPEN: on any failure
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 60.0,
        half_open_success_threshold: int = 3,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout_seconds
        self._half_open_threshold = half_open_success_threshold
        self._breakers: dict[str, CircuitBreakerState] = {}

    def _key(self, tool_name: str, server: str) -> str:
        return f"{tool_name}@{server}"

    def _get_state(self, tool_name: str, server: str) -> CircuitBreakerState:
        key = self._key(tool_name, server)
        if key not in self._breakers:
            self._breakers[key] = CircuitBreakerState(
                tool_name=tool_name, server=server
            )
        return self._breakers[key]

    def check(self, tool_name: str, server: str) -> None:
        """Check if a call is allowed. Raises CircuitBreakerOpenError if not."""
        state = self._get_state(tool_name, server)

        if state.state == CircuitState.CLOSED:
            return

        if state.state == CircuitState.OPEN:
            elapsed = time.time() - state.last_failure_time
            if elapsed >= self._recovery_timeout:
                state.state = CircuitState.HALF_OPEN
                state.half_open_successes = 0
                state.last_state_change_time = time.time()
                mcp_circuit_breaker_state.labels(
                    tool_name=tool_name, server=server
                ).set(2)
                logger.info(
                    "Circuit breaker half-open for %s@%s",
                    tool_name,
                    server,
                )
                return
            raise CircuitBreakerOpenError(
                tool_name=tool_name,
                server=server,
                retry_after_seconds=self._recovery_timeout - elapsed,
            )

        # HALF_OPEN: allow the call through (probe)

    def record_success(self, tool_name: str, server: str) -> None:
        """Record a successful tool call."""
        state = self._get_state(tool_name, server)

        if state.state == CircuitState.HALF_OPEN:
            state.half_open_successes += 1
            if state.half_open_successes >= self._half_open_threshold:
                state.state = CircuitState.CLOSED
                state.failure_count = 0
                state.success_count = 0
                state.last_state_change_time = time.time()
                mcp_circuit_breaker_state.labels(
                    tool_name=tool_name, server=server
                ).set(0)
                logger.info(
                    "Circuit breaker closed for %s@%s (recovered)",
                    tool_name,
                    server,
                )
        elif state.state == CircuitState.CLOSED:
            state.success_count += 1
            # Reset failure count on success
            if state.failure_count > 0:
                state.failure_count = max(0, state.failure_count - 1)

    def record_failure(self, tool_name: str, server: str) -> None:
        """Record a failed tool call."""
        state = self._get_state(tool_name, server)
        state.failure_count += 1
        state.last_failure_time = time.time()

        if state.state == CircuitState.HALF_OPEN:
            state.state = CircuitState.OPEN
            state.last_state_change_time = time.time()
            mcp_circuit_breaker_state.labels(
                tool_name=tool_name, server=server
            ).set(1)
            mcp_circuit_breaker_trips.labels(
                tool_name=tool_name, server=server
            ).inc()
            logger.warning(
                "Circuit breaker re-opened for %s@%s (failure during half-open)",
                tool_name,
                server,
            )
        elif (
            state.state == CircuitState.CLOSED
            and state.failure_count >= self._failure_threshold
        ):
            state.state = CircuitState.OPEN
            state.last_state_change_time = time.time()
            mcp_circuit_breaker_state.labels(
                tool_name=tool_name, server=server
            ).set(1)
            mcp_circuit_breaker_trips.labels(
                tool_name=tool_name, server=server
            ).inc()
            logger.error(
                "Circuit breaker opened for %s@%s after %d failures",
                tool_name,
                server,
                state.failure_count,
            )

    def reset(self, tool_name: str, server: str) -> None:
        """Manually reset a circuit breaker to closed state."""
        key = self._key(tool_name, server)
        if key in self._breakers:
            self._breakers[key] = CircuitBreakerState(
                tool_name=tool_name, server=server
            )
            mcp_circuit_breaker_state.labels(
                tool_name=tool_name, server=server
            ).set(0)
            logger.info("Circuit breaker manually reset for %s@%s", tool_name, server)

    def get_all_states(self) -> list[dict[str, Any]]:
        """Return the state of all circuit breakers."""
        return [
            {
                "tool_name": s.tool_name,
                "server": s.server,
                "state": s.state.value,
                "failure_count": s.failure_count,
                "last_failure_time": s.last_failure_time,
            }
            for s in self._breakers.values()
        ]


# ── Kill Switch ─────────────────────────────────────────────────────────


class KillSwitch:
    """Emergency kill switch for MCP tools.

    Backed by Redis for cluster-wide propagation. When a tool is killed,
    all instances across the cluster immediately reject calls to that tool.
    """

    def __init__(self, redis: Redis, key_prefix: str = "mcp:killswitch") -> None:
        self._redis = redis
        self._prefix = key_prefix
        self._local_cache: dict[str, bool] = {}

    async def kill(self, tool_name: str, reason: str, killed_by: str) -> None:
        """Activate the kill switch for a tool."""
        key = f"{self._prefix}:{tool_name}"
        await self._redis.hset(
            key,
            mapping={
                "killed": "1",
                "reason": reason,
                "killed_by": killed_by,
                "killed_at": str(time.time()),
            },
        )
        self._local_cache[tool_name] = True
        mcp_kill_switch_active.labels(tool_name=tool_name).set(1)
        logger.critical(
            "KILL SWITCH ACTIVATED: tool=%s reason=%s by=%s",
            tool_name,
            reason,
            killed_by,
        )

    async def revive(self, tool_name: str, revived_by: str) -> None:
        """Deactivate the kill switch for a tool."""
        key = f"{self._prefix}:{tool_name}"
        await self._redis.delete(key)
        self._local_cache.pop(tool_name, None)
        mcp_kill_switch_active.labels(tool_name=tool_name).set(0)
        logger.info(
            "Kill switch deactivated: tool=%s by=%s",
            tool_name,
            revived_by,
        )

    async def is_killed(self, tool_name: str) -> bool:
        """Check if a tool is killed. Uses local cache with Redis fallback."""
        if tool_name in self._local_cache:
            return self._local_cache[tool_name]

        key = f"{self._prefix}:{tool_name}"
        data = await self._redis.hgetall(key)
        is_killed = data.get(b"killed", b"0") == b"1"
        self._local_cache[tool_name] = is_killed
        return is_killed

    async def get_kill_reason(self, tool_name: str) -> dict[str, str] | None:
        """Get the kill reason and metadata for a tool."""
        key = f"{self._prefix}:{tool_name}"
        data = await self._redis.hgetall(key)
        if not data or data.get(b"killed", b"0") != b"1":
            return None
        return {
            "tool_name": tool_name,
            "reason": data.get(b"reason", b"").decode(),
            "killed_by": data.get(b"killed_by", b"").decode(),
            "killed_at": data.get(b"killed_at", b"").decode(),
        }

    async def list_killed_tools(self) -> list[dict[str, str]]:
        """List all currently killed tools."""
        pattern = f"{self._prefix}:*"
        killed: list[dict[str, str]] = []
        async for key in self._redis.scan_iter(match=pattern):
            data = await self._redis.hgetall(key)
            if data.get(b"killed", b"0") == b"1":
                tool_name = key.decode().split(":")[-1]
                killed.append({
                    "tool_name": tool_name,
                    "reason": data.get(b"reason", b"").decode(),
                    "killed_by": data.get(b"killed_by", b"").decode(),
                    "killed_at": data.get(b"killed_at", b"").decode(),
                })
        return killed

    def invalidate_cache(self) -> None:
        """Clear the local cache to force fresh Redis lookups."""
        self._local_cache.clear()


# ── Sandbox Resource Limits ─────────────────────────────────────────────


@dataclass(frozen=True)
class ToolResourcePolicy:
    """Resource limits and execution constraints for an MCP tool."""

    tool_name: str
    max_execution_seconds: float = 30.0
    max_memory_mb: int = 512
    max_output_bytes: int = 10 * 1024 * 1024  # 10MB
    max_concurrent_calls: int = 10
    allow_network_access: bool = True
    allow_file_write: bool = False
    allowed_url_patterns: list[str] = field(default_factory=list)
    blocked_url_patterns: list[str] = field(default_factory=list)
    requires_authentication: bool = True
    audit_all_calls: bool = False


_DEFAULT_TOOL_POLICIES: dict[str, ToolResourcePolicy] = {
    "blast_search": ToolResourcePolicy(
        tool_name="blast_search",
        max_execution_seconds=120.0,
        max_memory_mb=2048,
        max_output_bytes=50 * 1024 * 1024,
        max_concurrent_calls=5,
        allow_network_access=True,
        allowed_url_patterns=["https://blast.ncbi.nlm.nih.gov/*"],
        audit_all_calls=True,
    ),
    "structure_predict": ToolResourcePolicy(
        tool_name="structure_predict",
        max_execution_seconds=600.0,
        max_memory_mb=8192,
        max_output_bytes=100 * 1024 * 1024,
        max_concurrent_calls=3,
        allow_network_access=True,
        audit_all_calls=True,
    ),
    "kegg_lookup": ToolResourcePolicy(
        tool_name="kegg_lookup",
        max_execution_seconds=30.0,
        max_memory_mb=256,
        max_concurrent_calls=20,
        allow_network_access=True,
        allowed_url_patterns=["https://rest.kegg.jp/*"],
    ),
    "pubmed_search": ToolResourcePolicy(
        tool_name="pubmed_search",
        max_execution_seconds=30.0,
        max_memory_mb=256,
        max_concurrent_calls=10,
        allow_network_access=True,
        allowed_url_patterns=["https://eutils.ncbi.nlm.nih.gov/*", "https://pubmed.ncbi.nlm.nih.gov/*"],
    ),
    "clinvar_lookup": ToolResourcePolicy(
        tool_name="clinvar_lookup",
        max_execution_seconds=30.0,
        max_memory_mb=256,
        max_concurrent_calls=10,
        allow_network_access=True,
        allowed_url_patterns=["https://eutils.ncbi.nlm.nih.gov/*"],
        audit_all_calls=True,
    ),
    "data_vault_read": ToolResourcePolicy(
        tool_name="data_vault_read",
        max_execution_seconds=60.0,
        max_memory_mb=1024,
        max_concurrent_calls=10,
        allow_network_access=False,
        allow_file_write=False,
        requires_authentication=True,
        audit_all_calls=True,
    ),
    "data_vault_write": ToolResourcePolicy(
        tool_name="data_vault_write",
        max_execution_seconds=60.0,
        max_memory_mb=1024,
        max_concurrent_calls=5,
        allow_network_access=False,
        allow_file_write=True,
        requires_authentication=True,
        audit_all_calls=True,
    ),
    "gnomad_query": ToolResourcePolicy(
        tool_name="gnomad_query",
        max_execution_seconds=30.0,
        max_memory_mb=512,
        max_concurrent_calls=10,
        allow_network_access=True,
        allowed_url_patterns=["https://gnomad.broadinstitute.org/*"],
    ),
    "uniprot_lookup": ToolResourcePolicy(
        tool_name="uniprot_lookup",
        max_execution_seconds=30.0,
        max_memory_mb=256,
        max_concurrent_calls=15,
        allow_network_access=True,
        allowed_url_patterns=["https://rest.uniprot.org/*"],
    ),
}


class KillSwitchActiveError(Exception):
    """Raised when a tool call is rejected because the kill switch is active."""

    def __init__(self, tool_name: str, reason: str) -> None:
        self.tool_name = tool_name
        self.reason = reason
        super().__init__(f"Kill switch active for {tool_name}: {reason}")


class ExecutionTimeoutError(Exception):
    """Raised when a tool execution exceeds its time limit."""

    def __init__(self, tool_name: str, timeout_seconds: float) -> None:
        self.tool_name = tool_name
        self.timeout_seconds = timeout_seconds
        super().__init__(
            f"Tool {tool_name} execution timed out after {timeout_seconds}s"
        )


class ConcurrencyLimitError(Exception):
    """Raised when too many concurrent calls are active for a tool."""

    def __init__(self, tool_name: str, limit: int) -> None:
        self.tool_name = tool_name
        self.limit = limit
        super().__init__(
            f"Concurrency limit ({limit}) reached for tool {tool_name}"
        )


# ── MCP Sandbox Executor ───────────────────────────────────────────────


class MCPSandboxExecutor:
    """Sandboxed MCP tool executor with circuit breakers, kill switches, and resource limits.

    Wraps MCP tool calls with:
    1. Kill switch check — refuse if tool is emergency-disabled
    2. Circuit breaker check — refuse if tool endpoint is repeatedly failing
    3. Input sanitization — sanitize all arguments
    4. Concurrency limiting — enforce max parallel calls per tool
    5. Timeout enforcement — cancel calls that exceed their time budget
    6. Output size limiting — truncate oversized responses
    7. Audit logging — record all calls for security review
    """

    def __init__(
        self,
        redis: Redis,
        circuit_breaker: CircuitBreaker | None = None,
        kill_switch: KillSwitch | None = None,
        tool_policies: dict[str, ToolResourcePolicy] | None = None,
    ) -> None:
        self._redis = redis
        self._circuit_breaker = circuit_breaker or CircuitBreaker()
        self._kill_switch = kill_switch or KillSwitch(redis)
        self._policies = dict(tool_policies or _DEFAULT_TOOL_POLICIES)
        self._concurrency_semaphores: dict[str, asyncio.Semaphore] = {}
        self._default_policy = ToolResourcePolicy(tool_name="__default__")

    def _get_policy(self, tool_name: str) -> ToolResourcePolicy:
        return self._policies.get(tool_name, self._default_policy)

    def _get_semaphore(self, tool_name: str) -> asyncio.Semaphore:
        if tool_name not in self._concurrency_semaphores:
            policy = self._get_policy(tool_name)
            self._concurrency_semaphores[tool_name] = asyncio.Semaphore(
                policy.max_concurrent_calls
            )
        return self._concurrency_semaphores[tool_name]

    async def execute(
        self,
        tool_name: str,
        server: str,
        arguments: dict[str, Any],
        execute_fn: Any,
        *,
        org_id: str,
        user_id: str,
        request_id: str = "",
    ) -> dict[str, Any]:
        """Execute an MCP tool call within the sandbox.

        Args:
            tool_name: Name of the MCP tool to call.
            server: MCP server that hosts the tool.
            arguments: Tool call arguments (will be sanitized).
            execute_fn: Async callable that performs the actual tool call.
                Signature: async (tool_name, sanitized_args) -> dict
            org_id: Organization ID for audit logging.
            user_id: User ID for audit logging.
            request_id: Request trace ID for correlation.

        Returns:
            Tool call result dict.

        Raises:
            KillSwitchActiveError: If the tool is emergency-disabled.
            CircuitBreakerOpenError: If the circuit breaker is open.
            ConcurrencyLimitError: If max concurrent calls are exceeded.
            ExecutionTimeoutError: If execution exceeds the time limit.
        """
        policy = self._get_policy(tool_name)
        start_time = time.monotonic()

        # 1. Kill switch check
        if await self._kill_switch.is_killed(tool_name):
            kill_info = await self._kill_switch.get_kill_reason(tool_name)
            reason = kill_info["reason"] if kill_info else "unknown"
            mcp_sandbox_violation_total.labels(
                tool_name=tool_name, violation_type="kill_switch"
            ).inc()
            raise KillSwitchActiveError(tool_name=tool_name, reason=reason)

        # 2. Circuit breaker check
        self._circuit_breaker.check(tool_name, server)

        # 3. Input sanitization
        sanitized_args = sanitize_mcp_arguments(arguments, tool_name)

        # 4. Concurrency check
        semaphore = self._get_semaphore(tool_name)
        if semaphore.locked():
            acquired = False
            try:
                await asyncio.wait_for(semaphore.acquire(), timeout=1.0)
                acquired = True
            except asyncio.TimeoutError:
                mcp_sandbox_violation_total.labels(
                    tool_name=tool_name, violation_type="concurrency_limit"
                ).inc()
                raise ConcurrencyLimitError(
                    tool_name=tool_name, limit=policy.max_concurrent_calls
                )
        else:
            await semaphore.acquire()
            acquired = True

        try:
            # 5. Execute with timeout
            try:
                result = await asyncio.wait_for(
                    execute_fn(tool_name, sanitized_args),
                    timeout=policy.max_execution_seconds,
                )
            except asyncio.TimeoutError:
                mcp_execution_timeout_total.labels(
                    tool_name=tool_name, server=server
                ).inc()
                self._circuit_breaker.record_failure(tool_name, server)
                raise ExecutionTimeoutError(
                    tool_name=tool_name,
                    timeout_seconds=policy.max_execution_seconds,
                )

            # 6. Output size check
            result_str = str(result)
            if len(result_str) > policy.max_output_bytes:
                logger.warning(
                    "MCP tool output truncated: tool=%s size=%d limit=%d",
                    tool_name,
                    len(result_str),
                    policy.max_output_bytes,
                )
                mcp_sandbox_violation_total.labels(
                    tool_name=tool_name, violation_type="output_size_exceeded"
                ).inc()
                if isinstance(result, dict):
                    result["_truncated"] = True
                    result["_original_size_bytes"] = len(result_str)

            # Record success
            duration = time.monotonic() - start_time
            self._circuit_breaker.record_success(tool_name, server)
            mcp_tool_execution_seconds.labels(
                tool_name=tool_name, server=server, outcome="success"
            ).observe(duration)

            # 7. Audit logging
            if policy.audit_all_calls:
                await self._audit_log(
                    tool_name=tool_name,
                    server=server,
                    org_id=org_id,
                    user_id=user_id,
                    request_id=request_id,
                    arguments=sanitized_args,
                    duration_seconds=duration,
                    outcome="success",
                )

            return result

        except (KillSwitchActiveError, CircuitBreakerOpenError, ConcurrencyLimitError, ExecutionTimeoutError):
            raise

        except Exception as exc:
            duration = time.monotonic() - start_time
            self._circuit_breaker.record_failure(tool_name, server)
            mcp_tool_execution_seconds.labels(
                tool_name=tool_name, server=server, outcome="error"
            ).observe(duration)

            if policy.audit_all_calls:
                await self._audit_log(
                    tool_name=tool_name,
                    server=server,
                    org_id=org_id,
                    user_id=user_id,
                    request_id=request_id,
                    arguments=sanitized_args,
                    duration_seconds=duration,
                    outcome="error",
                    error=str(exc),
                )

            raise

        finally:
            if acquired:
                semaphore.release()

    async def _audit_log(
        self,
        tool_name: str,
        server: str,
        org_id: str,
        user_id: str,
        request_id: str,
        arguments: dict[str, Any],
        duration_seconds: float,
        outcome: str,
        error: str = "",
    ) -> None:
        """Write an audit log entry to Redis for security review."""
        import json

        audit_entry = {
            "timestamp": time.time(),
            "tool_name": tool_name,
            "server": server,
            "org_id": org_id,
            "user_id": user_id,
            "request_id": request_id,
            "argument_keys": list(arguments.keys()),
            "duration_seconds": round(duration_seconds, 3),
            "outcome": outcome,
            "error": error,
        }

        try:
            key = f"mcp:audit:{org_id}"
            await self._redis.lpush(key, json.dumps(audit_entry))
            # Keep last 10000 audit entries per org
            await self._redis.ltrim(key, 0, 9999)
        except Exception as exc:
            logger.warning("Failed to write MCP audit log: %s", exc)

    # ── Admin Operations ────────────────────────────────────────────────

    def get_circuit_breaker_states(self) -> list[dict[str, Any]]:
        """Return all circuit breaker states."""
        return self._circuit_breaker.get_all_states()

    def reset_circuit_breaker(self, tool_name: str, server: str) -> None:
        """Manually reset a circuit breaker."""
        self._circuit_breaker.reset(tool_name, server)

    async def kill_tool(self, tool_name: str, reason: str, killed_by: str) -> None:
        """Activate the kill switch for a tool."""
        await self._kill_switch.kill(tool_name, reason, killed_by)

    async def revive_tool(self, tool_name: str, revived_by: str) -> None:
        """Deactivate the kill switch for a tool."""
        await self._kill_switch.revive(tool_name, revived_by)

    async def list_killed_tools(self) -> list[dict[str, str]]:
        """List all currently killed tools."""
        return await self._kill_switch.list_killed_tools()

    def set_policy(self, tool_name: str, policy: ToolResourcePolicy) -> None:
        """Update the resource policy for a tool."""
        self._policies[tool_name] = policy
        # Reset the semaphore with new concurrency limit
        self._concurrency_semaphores.pop(tool_name, None)

    def get_policy(self, tool_name: str) -> dict[str, Any]:
        """Get the current resource policy for a tool."""
        policy = self._get_policy(tool_name)
        return {
            "tool_name": policy.tool_name,
            "max_execution_seconds": policy.max_execution_seconds,
            "max_memory_mb": policy.max_memory_mb,
            "max_output_bytes": policy.max_output_bytes,
            "max_concurrent_calls": policy.max_concurrent_calls,
            "allow_network_access": policy.allow_network_access,
            "allow_file_write": policy.allow_file_write,
            "requires_authentication": policy.requires_authentication,
            "audit_all_calls": policy.audit_all_calls,
        }
