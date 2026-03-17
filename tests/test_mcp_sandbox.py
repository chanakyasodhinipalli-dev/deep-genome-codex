"""Tests for MCP sandbox — circuit breakers, kill switches, sandboxed execution."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from services.core.mcp_sandbox import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
    ConcurrencyLimitError,
    ExecutionTimeoutError,
    KillSwitch,
    KillSwitchActiveError,
    MCPSandboxExecutor,
    ToolResourcePolicy,
)


# ── Circuit Breaker ─────────────────────────────────────────────────────


class TestCircuitBreaker:
    def test_initial_state_is_closed(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        cb.check("tool1", "server1")  # Should not raise

    def test_trips_after_threshold(self) -> None:
        cb = CircuitBreaker(failure_threshold=3)
        for _ in range(3):
            cb.record_failure("tool1", "server1")

        with pytest.raises(CircuitBreakerOpenError):
            cb.check("tool1", "server1")

    def test_does_not_trip_below_threshold(self) -> None:
        cb = CircuitBreaker(failure_threshold=5)
        for _ in range(4):
            cb.record_failure("tool1", "server1")
        cb.check("tool1", "server1")  # Should not raise

    def test_recovery_after_timeout(self) -> None:
        cb = CircuitBreaker(
            failure_threshold=2, recovery_timeout_seconds=0.1
        )
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool1", "server1")

        with pytest.raises(CircuitBreakerOpenError):
            cb.check("tool1", "server1")

        import time
        time.sleep(0.15)

        # Should be half-open now — allows the call
        cb.check("tool1", "server1")

    def test_half_open_success_closes(self) -> None:
        cb = CircuitBreaker(
            failure_threshold=2,
            recovery_timeout_seconds=0.0,
            half_open_success_threshold=2,
        )
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool1", "server1")

        # Transition to half-open
        cb.check("tool1", "server1")
        state = cb._get_state("tool1", "server1")
        assert state.state == CircuitState.HALF_OPEN

        cb.record_success("tool1", "server1")
        cb.record_success("tool1", "server1")
        state = cb._get_state("tool1", "server1")
        assert state.state == CircuitState.CLOSED

    def test_half_open_failure_reopens(self) -> None:
        cb = CircuitBreaker(
            failure_threshold=2,
            recovery_timeout_seconds=0.0,
            half_open_success_threshold=3,
        )
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool1", "server1")

        # Transition to half-open
        cb.check("tool1", "server1")
        cb.record_failure("tool1", "server1")

        state = cb._get_state("tool1", "server1")
        assert state.state == CircuitState.OPEN

    def test_success_decrements_failure_count(self) -> None:
        cb = CircuitBreaker(failure_threshold=5)
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool1", "server1")
        cb.record_success("tool1", "server1")
        state = cb._get_state("tool1", "server1")
        assert state.failure_count == 1

    def test_manual_reset(self) -> None:
        cb = CircuitBreaker(failure_threshold=2)
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool1", "server1")

        with pytest.raises(CircuitBreakerOpenError):
            cb.check("tool1", "server1")

        cb.reset("tool1", "server1")
        cb.check("tool1", "server1")  # Should not raise

    def test_independent_tools(self) -> None:
        cb = CircuitBreaker(failure_threshold=2)
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool1", "server1")

        with pytest.raises(CircuitBreakerOpenError):
            cb.check("tool1", "server1")

        # tool2 should be unaffected
        cb.check("tool2", "server1")

    def test_get_all_states(self) -> None:
        cb = CircuitBreaker(failure_threshold=5)
        cb.record_failure("tool1", "server1")
        cb.record_failure("tool2", "server2")
        states = cb.get_all_states()
        assert len(states) == 2


# ── Kill Switch ─────────────────────────────────────────────────────────


class TestKillSwitch:
    @pytest.fixture
    def mock_redis(self) -> AsyncMock:
        redis = AsyncMock()
        redis.hset = AsyncMock()
        redis.hgetall = AsyncMock(return_value={})
        redis.delete = AsyncMock()
        redis.scan_iter = AsyncMock(return_value=AsyncMock())
        return redis

    @pytest.fixture
    def kill_switch(self, mock_redis: AsyncMock) -> KillSwitch:
        return KillSwitch(redis=mock_redis)

    @pytest.mark.asyncio
    async def test_kill_and_check(self, kill_switch: KillSwitch) -> None:
        await kill_switch.kill("blast_search", "security vulnerability", "admin")
        assert await kill_switch.is_killed("blast_search") is True

    @pytest.mark.asyncio
    async def test_revive(self, kill_switch: KillSwitch) -> None:
        await kill_switch.kill("blast_search", "test", "admin")
        await kill_switch.revive("blast_search", "admin")
        assert await kill_switch.is_killed("blast_search") is False

    @pytest.mark.asyncio
    async def test_not_killed_by_default(self, kill_switch: KillSwitch) -> None:
        assert await kill_switch.is_killed("some_tool") is False

    @pytest.mark.asyncio
    async def test_get_kill_reason(self, kill_switch: KillSwitch, mock_redis: AsyncMock) -> None:
        mock_redis.hgetall.return_value = {
            b"killed": b"1",
            b"reason": b"test reason",
            b"killed_by": b"admin",
            b"killed_at": b"1700000000",
        }
        reason = await kill_switch.get_kill_reason("tool1")
        assert reason is not None
        assert reason["reason"] == "test reason"

    def test_invalidate_cache(self, kill_switch: KillSwitch) -> None:
        kill_switch._local_cache["tool1"] = True
        kill_switch.invalidate_cache()
        assert len(kill_switch._local_cache) == 0


# ── MCPSandboxExecutor ──────────────────────────────────────────────────


class TestMCPSandboxExecutor:
    @pytest.fixture
    def mock_redis(self) -> AsyncMock:
        redis = AsyncMock()
        redis.hgetall = AsyncMock(return_value={})
        redis.hset = AsyncMock()
        redis.lpush = AsyncMock()
        redis.ltrim = AsyncMock()
        return redis

    @pytest.fixture
    def executor(self, mock_redis: AsyncMock) -> MCPSandboxExecutor:
        return MCPSandboxExecutor(redis=mock_redis)

    @pytest.mark.asyncio
    async def test_successful_execution(self, executor: MCPSandboxExecutor) -> None:
        execute_fn = AsyncMock(return_value={"result": "data"})
        result = await executor.execute(
            tool_name="kegg_lookup",
            server="pathway-lookup",
            arguments={"query": "hsa00010"},
            execute_fn=execute_fn,
            org_id="org1",
            user_id="user1",
        )
        assert result == {"result": "data"}
        execute_fn.assert_called_once()

    @pytest.mark.asyncio
    async def test_kill_switch_blocks(self, executor: MCPSandboxExecutor) -> None:
        await executor.kill_tool("blast_search", "vulnerability", "admin")
        execute_fn = AsyncMock()

        with pytest.raises(KillSwitchActiveError):
            await executor.execute(
                tool_name="blast_search",
                server="sequence-search",
                arguments={},
                execute_fn=execute_fn,
                org_id="org1",
                user_id="user1",
            )
        execute_fn.assert_not_called()

    @pytest.mark.asyncio
    async def test_circuit_breaker_blocks(self, executor: MCPSandboxExecutor) -> None:
        # Trip the circuit breaker
        for _ in range(5):
            executor._circuit_breaker.record_failure("tool1", "server1")

        execute_fn = AsyncMock()
        with pytest.raises(CircuitBreakerOpenError):
            await executor.execute(
                tool_name="tool1",
                server="server1",
                arguments={},
                execute_fn=execute_fn,
                org_id="org1",
                user_id="user1",
            )

    @pytest.mark.asyncio
    async def test_timeout_enforcement(self, executor: MCPSandboxExecutor) -> None:
        executor.set_policy(
            "slow_tool",
            ToolResourcePolicy(tool_name="slow_tool", max_execution_seconds=0.1),
        )

        async def slow_fn(tool_name: str, args: dict) -> dict:
            await asyncio.sleep(10)
            return {}

        with pytest.raises(ExecutionTimeoutError):
            await executor.execute(
                tool_name="slow_tool",
                server="server1",
                arguments={},
                execute_fn=slow_fn,
                org_id="org1",
                user_id="user1",
            )

    @pytest.mark.asyncio
    async def test_input_sanitization(self, executor: MCPSandboxExecutor) -> None:
        execute_fn = AsyncMock(return_value={"result": "ok"})
        await executor.execute(
            tool_name="kegg_lookup",
            server="pathway-lookup",
            arguments={"query": "  hsa00010  "},  # whitespace should be stripped
            execute_fn=execute_fn,
            org_id="org1",
            user_id="user1",
        )
        # The function should receive sanitized args
        call_args = execute_fn.call_args[0]
        assert call_args[1]["query"] == "hsa00010"

    @pytest.mark.asyncio
    async def test_error_records_failure(self, executor: MCPSandboxExecutor) -> None:
        execute_fn = AsyncMock(side_effect=RuntimeError("tool crashed"))
        with pytest.raises(RuntimeError):
            await executor.execute(
                tool_name="tool1",
                server="server1",
                arguments={},
                execute_fn=execute_fn,
                org_id="org1",
                user_id="user1",
            )
        state = executor._circuit_breaker._get_state("tool1", "server1")
        assert state.failure_count == 1

    def test_get_policy(self, executor: MCPSandboxExecutor) -> None:
        policy = executor.get_policy("blast_search")
        assert policy["max_execution_seconds"] == 120.0
        assert policy["audit_all_calls"] is True

    def test_get_default_policy(self, executor: MCPSandboxExecutor) -> None:
        policy = executor.get_policy("unknown_tool")
        assert policy["tool_name"] == "__default__"
        assert policy["max_execution_seconds"] == 30.0

    def test_circuit_breaker_states(self, executor: MCPSandboxExecutor) -> None:
        executor._circuit_breaker.record_failure("tool1", "server1")
        states = executor.get_circuit_breaker_states()
        assert len(states) == 1
        assert states[0]["tool_name"] == "tool1"

    @pytest.mark.asyncio
    async def test_revive_tool(self, executor: MCPSandboxExecutor) -> None:
        await executor.kill_tool("tool1", "test", "admin")
        await executor.revive_tool("tool1", "admin")
        execute_fn = AsyncMock(return_value={"ok": True})
        result = await executor.execute(
            tool_name="tool1",
            server="server1",
            arguments={},
            execute_fn=execute_fn,
            org_id="org1",
            user_id="user1",
        )
        assert result == {"ok": True}
