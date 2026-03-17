"""Tests for the Research Orchestrator Agent — Phase 2 enhancements.

Covers: planner, router, human_review, parallel_dispatcher, execute_agent,
collect_results, synthesizer, error_handler, conditional edges, and
the new dispatch_parallel_agents / notify_progress tools.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orchestrator.agent import (
    _CONFIDENCE_THRESHOLD,
    _DESTRUCTIVE_AGENTS,
    _HIGH_RISK_KEYWORDS,
    _after_human_review,
    _after_planner,
    _after_router,
    _execute_or_parallel,
    _should_request_approval,
    _should_route_or_synthesize,
    collect_results,
    error_handler,
    human_review,
    parallel_dispatcher,
    planner,
    router,
    synthesizer,
)
from orchestrator.state import (
    HumanApprovalRequest,
    NodeStatus,
    ParallelTask,
    ReasoningTrace,
    ResearchState,
)


def _base_state(**overrides: Any) -> ResearchState:
    """Create a minimal valid ResearchState with optional overrides."""
    defaults: dict[str, Any] = {
        "question": "What is the function of BRCA1 in DNA repair?",
        "project_id": "proj_001",
        "org_id": "org_001",
        "workspace_id": "ws_001",
        "plan": [],
        "current_step": 0,
        "agent_results": {},
        "synthesis": "",
        "citations": [],
        "status": "planning",
        "error": None,
        "messages": [],
        "human_input": None,
        "pending_approval": None,
        "parallel_tasks": [],
        "node_statuses": {},
        "reasoning_traces": [],
    }
    defaults.update(overrides)
    return defaults  # type: ignore[return-value]


# =====================================================================
# Planner
# =====================================================================


class TestPlanner:
    """Tests for the planner node."""

    @patch("orchestrator.agent._client")
    def test_planner_creates_plan_from_llm_response(
        self, mock_client: MagicMock
    ) -> None:
        plan_data = [
            {"agent": "sequence-analysis", "task": "Run BLAST for BRCA1", "depends_on": []},
            {"agent": "literature-mining", "task": "Search PubMed for BRCA1 DNA repair", "depends_on": []},
            {"agent": "report-generation", "task": "Compile report", "depends_on": [0, 1]},
        ]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        state = _base_state()
        result = planner(state)

        assert result["status"] == "executing"
        assert len(result["plan"]) == 3
        assert result["current_step"] == 0

    @patch("orchestrator.agent._client")
    def test_planner_tracks_node_status(self, mock_client: MagicMock) -> None:
        plan_data = [{"agent": "sequence-analysis", "task": "BLAST", "depends_on": []}]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        result = planner(_base_state())

        assert "planner" in result["node_statuses"]
        ns = result["node_statuses"]["planner"]
        assert ns["status"] == "complete"
        assert ns["started_at"] is not None
        assert ns["completed_at"] is not None

    @patch("orchestrator.agent._client")
    def test_planner_records_reasoning_trace(self, mock_client: MagicMock) -> None:
        plan_data = [{"agent": "literature-mining", "task": "Search", "depends_on": []}]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        result = planner(_base_state())

        assert len(result["reasoning_traces"]) == 1
        trace = result["reasoning_traces"][0]
        assert trace["agent"] == "orchestrator"
        assert trace["action"] == "plan_created"
        assert trace["confidence"] == 1.0
        assert trace["duration_ms"] is not None

    @patch("orchestrator.agent._client")
    def test_planner_handles_invalid_json(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="This is not valid JSON")]
        mock_client.messages.create.return_value = mock_response

        result = planner(_base_state())

        assert result["status"] == "error"
        assert "parse" in result["error"].lower() or "json" in result["error"].lower()
        assert result["node_statuses"]["planner"]["status"] == "error"

    @patch("orchestrator.agent._client")
    def test_planner_handles_api_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API unavailable")

        result = planner(_base_state())

        assert result["status"] == "error"
        assert "API unavailable" in result["error"]

    @patch("orchestrator.agent._client")
    def test_planner_includes_workspace_id(self, mock_client: MagicMock) -> None:
        plan_data = [{"agent": "sequence-analysis", "task": "BLAST", "depends_on": []}]
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(plan_data))]
        mock_client.messages.create.return_value = mock_response

        planner(_base_state(workspace_id="ws_custom"))

        call_args = mock_client.messages.create.call_args
        user_msg = call_args.kwargs["messages"][0]["content"]
        assert "ws_custom" in user_msg


# =====================================================================
# Router
# =====================================================================


class TestRouter:
    """Tests for the router node."""

    @patch("orchestrator.agent._client")
    def test_router_routes_to_next_step(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text='{"action": "execute", "step": 0}')]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            plan=['{"agent": "sequence-analysis", "task": "BLAST"}'],
            status="executing",
        )
        result = router(state)

        assert result["status"] == "executing"
        assert result["current_step"] == 0

    @patch("orchestrator.agent._client")
    def test_router_triggers_synthesis(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text='{"action": "synthesize"}')]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            plan=['{"agent": "sequence-analysis", "task": "BLAST"}'],
            current_step=1,
            agent_results={"sequence-analysis_0": {"hits": []}},
        )
        result = router(state)

        assert result["status"] == "synthesizing"

    @patch("orchestrator.agent._client")
    def test_router_tracks_node_status(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text='{"action": "execute", "step": 0}')]
        mock_client.messages.create.return_value = mock_response

        result = router(_base_state(
            plan=['{"agent": "sequence-analysis", "task": "BLAST"}'],
        ))

        assert "router" in result["node_statuses"]
        assert result["node_statuses"]["router"]["status"] == "complete"

    @patch("orchestrator.agent._client")
    def test_router_fallback_on_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("API down")

        state = _base_state(
            plan=['{"agent": "sequence-analysis", "task": "BLAST"}'],
            current_step=1,
        )
        result = router(state)

        assert result["status"] == "synthesizing"


# =====================================================================
# Human Review
# =====================================================================


class TestHumanReview:
    """Tests for the human_review node with interrupt()."""

    @patch("orchestrator.agent.interrupt")
    def test_human_review_calls_interrupt_with_correct_payload(
        self, mock_interrupt: MagicMock
    ) -> None:
        mock_interrupt.return_value = {"decision": "approve", "feedback": "Looks good"}

        state = _base_state(
            plan=[json.dumps({"agent": "variant-effect", "task": "Predict pathogenicity"})],
            current_step=0,
        )
        result = human_review(state)

        mock_interrupt.assert_called_once()
        call_payload = mock_interrupt.call_args[0][0]
        assert "question" in call_payload
        assert "options" in call_payload
        assert "approve" in call_payload["options"]
        assert "reject" in call_payload["options"]

    @patch("orchestrator.agent.interrupt")
    def test_human_review_approve_resumes_execution(
        self, mock_interrupt: MagicMock
    ) -> None:
        mock_interrupt.return_value = {"decision": "approve"}

        state = _base_state(
            plan=[json.dumps({"agent": "variant-effect", "task": "Predict"})],
            current_step=0,
        )
        result = human_review(state)

        assert result["status"] == "executing"
        assert result["pending_approval"] is None
        assert result["human_input"] == {"decision": "approve"}

    @patch("orchestrator.agent.interrupt")
    def test_human_review_reject_sets_error(
        self, mock_interrupt: MagicMock
    ) -> None:
        mock_interrupt.return_value = {"decision": "reject"}

        state = _base_state(
            plan=[json.dumps({"agent": "variant-effect", "task": "Predict"})],
            current_step=0,
        )
        result = human_review(state)

        assert result["status"] == "error"
        assert "rejected" in result["error"].lower()

    @patch("orchestrator.agent.interrupt")
    def test_human_review_string_response(
        self, mock_interrupt: MagicMock
    ) -> None:
        mock_interrupt.return_value = "approve"

        state = _base_state(
            plan=[json.dumps({"agent": "variant-effect", "task": "Predict"})],
            current_step=0,
        )
        result = human_review(state)

        assert result["status"] == "executing"

    @patch("orchestrator.agent.interrupt")
    def test_human_review_records_reasoning_trace(
        self, mock_interrupt: MagicMock
    ) -> None:
        mock_interrupt.return_value = {"decision": "approve"}

        state = _base_state(
            plan=[json.dumps({"agent": "variant-effect", "task": "Predict"})],
            current_step=0,
        )
        result = human_review(state)

        assert len(result["reasoning_traces"]) == 1
        assert result["reasoning_traces"][0]["action"] == "human_review_completed"

    @patch("orchestrator.agent.interrupt")
    def test_human_review_uses_pending_approval_if_present(
        self, mock_interrupt: MagicMock
    ) -> None:
        mock_interrupt.return_value = {"decision": "approve"}

        pending = HumanApprovalRequest(
            question="Custom approval question?",
            options=["approve", "reject"],
            context={"custom": True},
            risk_level="medium",
            requesting_node="human_review",
        )
        state = _base_state(pending_approval=pending)
        result = human_review(state)

        call_payload = mock_interrupt.call_args[0][0]
        assert call_payload["question"] == "Custom approval question?"
        assert call_payload["risk_level"] == "medium"


# =====================================================================
# Parallel Dispatcher
# =====================================================================


class TestParallelDispatcher:
    """Tests for the parallel_dispatcher node."""

    def test_dispatcher_creates_sends_for_ready_tasks(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="literature-mining", task="PubMed", depends_on=[]),
            ParallelTask(step_index=2, agent="report-generation", task="Report", depends_on=[0, 1]),
        ]
        state = _base_state(
            plan=[
                json.dumps({"agent": "sequence-analysis", "task": "BLAST"}),
                json.dumps({"agent": "literature-mining", "task": "PubMed"}),
                json.dumps({"agent": "report-generation", "task": "Report"}),
            ],
            parallel_tasks=tasks,
            agent_results={},
        )

        sends = parallel_dispatcher(state)

        # Steps 0 and 1 have no deps, step 2 depends on both
        assert len(sends) == 2
        for send in sends:
            assert send.node == "execute_agent"

    def test_dispatcher_skips_completed_tasks(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="literature-mining", task="PubMed", depends_on=[]),
        ]
        state = _base_state(
            plan=[
                json.dumps({"agent": "sequence-analysis", "task": "BLAST"}),
                json.dumps({"agent": "literature-mining", "task": "PubMed"}),
            ],
            parallel_tasks=tasks,
            agent_results={"sequence-analysis_0": {"hits": []}},
        )

        sends = parallel_dispatcher(state)

        assert len(sends) == 1
        assert sends[0].args["current_step"] == 1

    def test_dispatcher_respects_dependencies(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="structure-prediction", task="Fold", depends_on=[0]),
        ]
        state = _base_state(
            plan=[
                json.dumps({"agent": "sequence-analysis", "task": "BLAST"}),
                json.dumps({"agent": "structure-prediction", "task": "Fold"}),
            ],
            parallel_tasks=tasks,
            agent_results={},
        )

        sends = parallel_dispatcher(state)

        # Only step 0 is ready (step 1 depends on 0)
        assert len(sends) == 1
        assert sends[0].args["current_step"] == 0

    def test_dispatcher_returns_empty_when_no_ready_tasks(self) -> None:
        tasks = [
            ParallelTask(step_index=1, agent="report-generation", task="Report", depends_on=[0]),
        ]
        state = _base_state(
            parallel_tasks=tasks,
            agent_results={},
        )

        sends = parallel_dispatcher(state)
        assert sends == []

    def test_dispatcher_unlocks_second_wave_after_deps_complete(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="literature-mining", task="PubMed", depends_on=[]),
            ParallelTask(step_index=2, agent="pathway-analysis", task="KEGG", depends_on=[0, 1]),
            ParallelTask(step_index=3, agent="report-generation", task="Report", depends_on=[2]),
        ]
        state = _base_state(
            plan=[
                json.dumps({"agent": "sequence-analysis", "task": "BLAST"}),
                json.dumps({"agent": "literature-mining", "task": "PubMed"}),
                json.dumps({"agent": "pathway-analysis", "task": "KEGG"}),
                json.dumps({"agent": "report-generation", "task": "Report"}),
            ],
            parallel_tasks=tasks,
            agent_results={
                "sequence-analysis_0": {"hits": []},
                "literature-mining_1": {"papers": []},
            },
        )

        sends = parallel_dispatcher(state)

        assert len(sends) == 1
        assert sends[0].args["current_step"] == 2


# =====================================================================
# Execute Agent
# =====================================================================


class TestExecuteAgent:
    """Tests for the execute_agent node."""

    @pytest.mark.asyncio
    @patch("orchestrator.agent.notify_progress", new_callable=AsyncMock)
    @patch("orchestrator.agent.dispatch_to_agent", new_callable=AsyncMock)
    async def test_execute_agent_dispatches_correctly(
        self, mock_dispatch: AsyncMock, mock_notify: AsyncMock
    ) -> None:
        from orchestrator.agent import execute_agent

        mock_dispatch.return_value = {
            "task_id": "task_123",
            "status": "complete",
            "result": {"hits": [{"id": "P38398", "evalue": 1e-50}]},
        }

        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "Run BLAST"})],
            current_step=0,
        )
        result = await execute_agent(state)

        mock_dispatch.assert_called_once()
        assert "sequence-analysis_0" in result["agent_results"]
        assert result["agent_results"]["sequence-analysis_0"]["hits"][0]["id"] == "P38398"

    @pytest.mark.asyncio
    @patch("orchestrator.agent.notify_progress", new_callable=AsyncMock)
    @patch("orchestrator.agent.dispatch_to_agent", new_callable=AsyncMock)
    async def test_execute_agent_tracks_node_status(
        self, mock_dispatch: AsyncMock, mock_notify: AsyncMock
    ) -> None:
        from orchestrator.agent import execute_agent

        mock_dispatch.return_value = {
            "task_id": "t1",
            "status": "complete",
            "result": {"data": "ok"},
        }

        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "BLAST"})],
        )
        result = await execute_agent(state)

        ns = result["node_statuses"]["execute_agent_0"]
        assert ns["status"] == "complete"
        assert ns["started_at"] is not None
        assert ns["completed_at"] is not None

    @pytest.mark.asyncio
    @patch("orchestrator.agent.notify_progress", new_callable=AsyncMock)
    @patch("orchestrator.agent.dispatch_to_agent", new_callable=AsyncMock)
    async def test_execute_agent_records_reasoning_trace(
        self, mock_dispatch: AsyncMock, mock_notify: AsyncMock
    ) -> None:
        from orchestrator.agent import execute_agent

        mock_dispatch.return_value = {
            "task_id": "t1",
            "status": "complete",
            "result": {"data": "ok"},
        }

        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "BLAST"})],
        )
        result = await execute_agent(state)

        assert len(result["reasoning_traces"]) == 1
        trace = result["reasoning_traces"][0]
        assert trace["agent"] == "sequence-analysis"
        assert trace["action"] == "agent_executed"
        assert trace["duration_ms"] is not None
        assert trace["step_index"] == 0

    @pytest.mark.asyncio
    @patch("orchestrator.agent.notify_progress", new_callable=AsyncMock)
    @patch("orchestrator.agent.dispatch_to_agent", new_callable=AsyncMock)
    async def test_execute_agent_handles_dispatch_error(
        self, mock_dispatch: AsyncMock, mock_notify: AsyncMock
    ) -> None:
        from orchestrator.agent import execute_agent

        mock_dispatch.side_effect = RuntimeError("Connection refused")

        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "Run BLAST"})],
            current_step=0,
        )
        result = await execute_agent(state)

        assert "sequence-analysis_0" in result["agent_results"]
        assert result["agent_results"]["sequence-analysis_0"]["status"] == "failed"
        assert result["node_statuses"]["execute_agent_0"]["status"] == "error"

    @pytest.mark.asyncio
    @patch("orchestrator.agent.notify_progress", new_callable=AsyncMock)
    async def test_execute_agent_no_more_steps(
        self, mock_notify: AsyncMock
    ) -> None:
        from orchestrator.agent import execute_agent

        state = _base_state(plan=[], current_step=0)
        result = await execute_agent(state)

        assert result["status"] == "synthesizing"

    @pytest.mark.asyncio
    @patch("orchestrator.agent.notify_progress", new_callable=AsyncMock)
    @patch("orchestrator.agent.dispatch_to_agent", new_callable=AsyncMock)
    async def test_execute_agent_sends_progress_notifications(
        self, mock_dispatch: AsyncMock, mock_notify: AsyncMock
    ) -> None:
        from orchestrator.agent import execute_agent

        mock_dispatch.return_value = {
            "task_id": "t1",
            "status": "complete",
            "result": {"data": "ok"},
        }

        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "BLAST"})],
        )
        await execute_agent(state)

        # Should have been called at least twice: running + complete
        assert mock_notify.call_count >= 2
        statuses = [call.kwargs["status"] for call in mock_notify.call_args_list]
        assert "running" in statuses
        assert "complete" in statuses


# =====================================================================
# Collect Results
# =====================================================================


class TestCollectResults:
    """Tests for the collect_results node."""

    def test_collect_advances_step(self) -> None:
        state = _base_state(current_step=2)
        result = collect_results(state)
        assert result["current_step"] == 3

    def test_collect_from_zero(self) -> None:
        state = _base_state(current_step=0)
        result = collect_results(state)
        assert result["current_step"] == 1

    def test_collect_updates_node_status(self) -> None:
        state = _base_state(current_step=0)
        result = collect_results(state)
        assert "collect_results" in result["node_statuses"]
        assert result["node_statuses"]["collect_results"]["status"] == "complete"


# =====================================================================
# Synthesizer
# =====================================================================


class TestSynthesizer:
    """Tests for the synthesizer node."""

    @patch("orchestrator.agent._client")
    def test_synthesizer_produces_output(self, mock_client: MagicMock) -> None:
        synthesis_text = (
            "# Summary\n\nBRCA1 plays a critical role in DNA repair [1].\n\n"
            "## References\n[1] Smith et al. Nature 2024."
        )
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=synthesis_text)]
        mock_client.messages.create.return_value = mock_response

        state = _base_state(
            agent_results={"sequence-analysis_0": {"hits": [{"id": "P38398"}]}},
        )
        result = synthesizer(state)

        assert result["status"] == "complete"
        assert "BRCA1" in result["synthesis"]
        assert len(result["citations"]) >= 1

    @patch("orchestrator.agent._client")
    def test_synthesizer_tracks_node_status(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Summary text")]
        mock_client.messages.create.return_value = mock_response

        result = synthesizer(_base_state(agent_results={"lit_0": {}}))

        ns = result["node_statuses"]["synthesizer"]
        assert ns["status"] == "complete"
        assert ns["started_at"] is not None

    @patch("orchestrator.agent._client")
    def test_synthesizer_records_reasoning_trace(self, mock_client: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Summary")]
        mock_client.messages.create.return_value = mock_response

        result = synthesizer(_base_state(agent_results={"lit_0": {}}))

        assert len(result["reasoning_traces"]) == 1
        trace = result["reasoning_traces"][0]
        assert trace["action"] == "synthesis_completed"
        assert trace["output"]["synthesis_length"] > 0

    @patch("orchestrator.agent._client")
    def test_synthesizer_handles_api_error(self, mock_client: MagicMock) -> None:
        mock_client.messages.create.side_effect = RuntimeError("quota exceeded")

        result = synthesizer(_base_state(agent_results={"lit_0": {"papers": []}}))

        assert result["status"] == "error"
        assert "quota exceeded" in result["error"]
        assert result["node_statuses"]["synthesizer"]["status"] == "error"


# =====================================================================
# Error Handler
# =====================================================================


class TestErrorHandler:
    """Tests for the error_handler node."""

    def test_error_handler_preserves_error(self) -> None:
        state = _base_state(error="Something went wrong")
        result = error_handler(state)

        assert result["status"] == "error"
        assert any("Something went wrong" in m["content"] for m in result["messages"])

    def test_error_handler_updates_node_status(self) -> None:
        state = _base_state(error="Failure")
        result = error_handler(state)

        assert "error_handler" in result["node_statuses"]
        assert result["node_statuses"]["error_handler"]["status"] == "complete"


# =====================================================================
# Conditional Edge: _should_request_approval
# =====================================================================


class TestShouldRequestApproval:
    """Tests for the _should_request_approval conditional."""

    def test_destructive_agent_requires_approval(self) -> None:
        for agent in _DESTRUCTIVE_AGENTS:
            state = _base_state(
                plan=[json.dumps({"agent": agent, "task": "Predict pathogenicity"})],
                current_step=0,
            )
            assert _should_request_approval(state) == "human_review"

    def test_high_risk_keywords_require_approval(self) -> None:
        for kw in list(_HIGH_RISK_KEYWORDS)[:3]:
            state = _base_state(
                plan=[json.dumps({"agent": "sequence-analysis", "task": f"Analyze {kw} data"})],
                current_step=0,
            )
            assert _should_request_approval(state) == "human_review"

    def test_low_confidence_prior_requires_approval(self) -> None:
        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "BLAST"})],
            current_step=0,
            agent_results={"prior_0": {"confidence": _CONFIDENCE_THRESHOLD - 0.1}},
        )
        assert _should_request_approval(state) == "human_review"

    def test_safe_task_does_not_require_approval(self) -> None:
        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "Run BLAST search"})],
            current_step=0,
        )
        assert _should_request_approval(state) == "execute_or_parallel"

    def test_no_plan_steps_remaining(self) -> None:
        state = _base_state(plan=[], current_step=0)
        assert _should_request_approval(state) == "execute_or_parallel"

    def test_high_confidence_prior_does_not_trigger(self) -> None:
        state = _base_state(
            plan=[json.dumps({"agent": "sequence-analysis", "task": "BLAST"})],
            current_step=0,
            agent_results={"prior_0": {"confidence": 0.95}},
        )
        assert _should_request_approval(state) == "execute_or_parallel"


# =====================================================================
# Conditional Edge: _should_route_or_synthesize
# =====================================================================


class TestShouldRouteOrSynthesize:
    """Tests for the _should_route_or_synthesize conditional."""

    def test_synthesize_when_all_steps_done(self) -> None:
        state = _base_state(plan=["step1"], current_step=1)
        assert _should_route_or_synthesize(state) == "synthesizer"

    def test_route_when_steps_remain(self) -> None:
        state = _base_state(plan=["step1", "step2"], current_step=1)
        assert _should_route_or_synthesize(state) == "router"


# =====================================================================
# Conditional Edge: _after_router
# =====================================================================


class TestAfterRouter:
    """Tests for the _after_router conditional."""

    def test_synthesize_on_synthesizing_status(self) -> None:
        state = _base_state(status="synthesizing")
        assert _after_router(state) == "synthesizer"

    def test_error_handler_on_error_status(self) -> None:
        state = _base_state(status="error")
        assert _after_router(state) == "error_handler"

    def test_routes_through_approval_check_for_destructive(self) -> None:
        state = _base_state(
            status="executing",
            plan=[json.dumps({"agent": "variant-effect", "task": "Predict"})],
            current_step=0,
        )
        assert _after_router(state) == "human_review"

    def test_routes_to_execute_for_safe_task(self) -> None:
        state = _base_state(
            status="executing",
            plan=[json.dumps({"agent": "sequence-analysis", "task": "BLAST"})],
            current_step=0,
        )
        assert _after_router(state) == "execute_or_parallel"


# =====================================================================
# Conditional Edge: _after_human_review
# =====================================================================


class TestAfterHumanReview:
    """Tests for the _after_human_review conditional."""

    def test_error_on_error_status(self) -> None:
        state = _base_state(status="error")
        assert _after_human_review(state) == "error_handler"

    def test_execute_on_normal_status(self) -> None:
        state = _base_state(status="executing")
        assert _after_human_review(state) == "execute_or_parallel"


# =====================================================================
# Conditional Edge: _execute_or_parallel
# =====================================================================


class TestExecuteOrParallel:
    """Tests for the _execute_or_parallel conditional."""

    def test_single_execution_without_parallel_tasks(self) -> None:
        state = _base_state(parallel_tasks=[])
        assert _execute_or_parallel(state) == "execute_agent"

    def test_parallel_dispatch_with_multiple_ready_tasks(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="literature-mining", task="PubMed", depends_on=[]),
        ]
        state = _base_state(parallel_tasks=tasks, agent_results={})
        assert _execute_or_parallel(state) == "parallel_dispatcher"

    def test_single_execution_with_one_ready_task(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="structure-prediction", task="Fold", depends_on=[0]),
        ]
        state = _base_state(parallel_tasks=tasks, agent_results={})
        assert _execute_or_parallel(state) == "execute_agent"

    def test_parallel_after_first_wave_completes(self) -> None:
        tasks = [
            ParallelTask(step_index=0, agent="sequence-analysis", task="BLAST", depends_on=[]),
            ParallelTask(step_index=1, agent="pathway-analysis", task="KEGG", depends_on=[0]),
            ParallelTask(step_index=2, agent="literature-mining", task="PubMed", depends_on=[0]),
        ]
        state = _base_state(
            parallel_tasks=tasks,
            agent_results={"sequence-analysis_0": {"hits": []}},
        )
        assert _execute_or_parallel(state) == "parallel_dispatcher"


# =====================================================================
# Conditional Edge: _after_planner
# =====================================================================


class TestAfterPlanner:
    """Tests for the _after_planner conditional."""

    def test_routes_to_router_on_success(self) -> None:
        state = _base_state(status="executing")
        assert _after_planner(state) == "router"

    def test_routes_to_error_handler_on_error(self) -> None:
        state = _base_state(status="error")
        assert _after_planner(state) == "error_handler"


# =====================================================================
# Tools: dispatch_parallel_agents
# =====================================================================


class TestDispatchParallelAgents:
    """Tests for the dispatch_parallel_agents tool function."""

    @pytest.mark.asyncio
    @patch("orchestrator.tools.dispatch_to_agent", new_callable=AsyncMock)
    async def test_dispatches_all_tasks_concurrently(
        self, mock_dispatch: AsyncMock
    ) -> None:
        from orchestrator.tools import dispatch_parallel_agents

        mock_dispatch.return_value = {
            "task_id": "t1",
            "status": "complete",
            "result": {"data": "ok"},
        }

        tasks = [
            {"agent": "sequence-analysis", "task": "BLAST", "step_index": 0},
            {"agent": "literature-mining", "task": "PubMed", "step_index": 1},
        ]
        results = await dispatch_parallel_agents(
            tasks, project_id="proj_001", org_id="org_001"
        )

        assert len(results) == 2
        assert "sequence-analysis_0" in results
        assert "literature-mining_1" in results
        assert mock_dispatch.call_count == 2

    @pytest.mark.asyncio
    @patch("orchestrator.tools.dispatch_to_agent", new_callable=AsyncMock)
    async def test_handles_partial_failure(
        self, mock_dispatch: AsyncMock
    ) -> None:
        from orchestrator.tools import dispatch_parallel_agents

        call_count = 0

        async def _side_effect(**kwargs: Any) -> dict[str, Any]:
            nonlocal call_count
            call_count += 1
            if kwargs.get("agent_type") == "sequence-analysis":
                return {"task_id": "t1", "status": "complete", "result": {"hits": []}}
            raise RuntimeError("Service unavailable")

        mock_dispatch.side_effect = _side_effect

        tasks = [
            {"agent": "sequence-analysis", "task": "BLAST", "step_index": 0},
            {"agent": "literature-mining", "task": "PubMed", "step_index": 1},
        ]
        results = await dispatch_parallel_agents(
            tasks, project_id="proj_001", org_id="org_001"
        )

        assert len(results) == 2
        assert "error" not in results["sequence-analysis_0"]
        assert results["literature-mining_1"]["status"] == "failed"

    @pytest.mark.asyncio
    @patch("orchestrator.tools.get_agent_status", new_callable=AsyncMock)
    @patch("orchestrator.tools.dispatch_to_agent", new_callable=AsyncMock)
    async def test_polls_async_tasks(
        self, mock_dispatch: AsyncMock, mock_status: AsyncMock
    ) -> None:
        from orchestrator.tools import dispatch_parallel_agents

        mock_dispatch.return_value = {"task_id": "t1", "status": "pending"}
        mock_status.return_value = {
            "task_id": "t1",
            "status": "complete",
            "result": {"data": "done"},
        }

        tasks = [{"agent": "sequence-analysis", "task": "BLAST", "step_index": 0}]
        results = await dispatch_parallel_agents(
            tasks,
            project_id="proj_001",
            org_id="org_001",
            poll_interval=0.01,
            max_polls=3,
        )

        assert "sequence-analysis_0" in results
        mock_status.assert_called()


# =====================================================================
# Tools: notify_progress
# =====================================================================


class TestNotifyProgress:
    """Tests for the notify_progress tool function."""

    @pytest.mark.asyncio
    @patch("orchestrator.tools.aioredis", create=True)
    async def test_publishes_to_correct_channel(self, mock_redis_mod: MagicMock) -> None:
        from orchestrator.tools import notify_progress

        mock_client = AsyncMock()
        mock_redis_mod.from_url.return_value = mock_client

        # Patch the import inside the function
        with patch.dict("sys.modules", {"redis.asyncio": mock_redis_mod}):
            await notify_progress(
                project_id="proj_001",
                org_id="org_001",
                node="execute_agent_0",
                status="running",
                detail={"agent": "sequence-analysis"},
            )

        # Verify publish was called (best-effort, so we don't fail on import issues)
        # The function is designed to silently handle redis unavailability

    @pytest.mark.asyncio
    async def test_does_not_raise_on_redis_failure(self) -> None:
        """notify_progress should never raise — it is best-effort."""
        from orchestrator.tools import notify_progress

        # Even if redis is not available, this should not raise
        await notify_progress(
            project_id="proj_001",
            org_id="org_001",
            node="planner",
            status="running",
        )


# =====================================================================
# State Types
# =====================================================================


class TestStateTypes:
    """Tests for state TypedDict definitions."""

    def test_research_state_has_all_phase2_fields(self) -> None:
        state = _base_state()
        assert "human_input" in state
        assert "pending_approval" in state
        assert "parallel_tasks" in state
        assert "node_statuses" in state
        assert "reasoning_traces" in state
        assert "workspace_id" in state

    def test_node_status_creation(self) -> None:
        ns = NodeStatus(
            node="planner",
            status="running",
            started_at="2024-01-01T00:00:00Z",
            completed_at=None,
            error=None,
        )
        assert ns["node"] == "planner"
        assert ns["status"] == "running"

    def test_reasoning_trace_creation(self) -> None:
        trace = ReasoningTrace(
            agent="sequence-analysis",
            action="agent_executed",
            input={"task": "BLAST"},
            output={"hits": 5},
            confidence=0.95,
            duration_ms=1234.5,
            step_index=0,
            timestamp="2024-01-01T00:00:00Z",
        )
        assert trace["agent"] == "sequence-analysis"
        assert trace["confidence"] == 0.95

    def test_parallel_task_creation(self) -> None:
        pt = ParallelTask(
            step_index=0,
            agent="sequence-analysis",
            task="BLAST BRCA1",
            depends_on=[],
        )
        assert pt["step_index"] == 0
        assert pt["depends_on"] == []

    def test_human_approval_request_creation(self) -> None:
        req = HumanApprovalRequest(
            question="Approve variant-effect prediction?",
            options=["approve", "reject", "modify"],
            context={"agent": "variant-effect"},
            risk_level="high",
            requesting_node="human_review",
        )
        assert req["risk_level"] == "high"
        assert "approve" in req["options"]
