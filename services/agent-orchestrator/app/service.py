"""Agent orchestrator service business logic."""

from __future__ import annotations

import asyncio
import json
import logging
import traceback
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any, TypedDict

import anthropic
import httpx
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, StateGraph
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import OrchestratorSettings
from .schemas import (
    AgentConfig,
    AgentTaskStatus,
    AgentType,
    TaskStatus,
    ToolCallRecord,
    WorkflowCreateRequest,
    WorkflowProgress,
    WorkflowResponse,
    WorkflowResult,
    WorkflowResumeRequest,
    WorkflowStatus,
    WorkflowSummary,
)

logger = logging.getLogger(__name__)


# ── LangGraph state definition for the orchestrator workflow ─────────


class OrchestratorGraphState(TypedDict):
    """State flowing through the orchestrator LangGraph."""

    # Inputs (set at invocation)
    workflow_id: str
    question: str
    project_id: str
    agents_to_use: list[str]
    context: dict | None
    max_iterations: int
    include_report: bool

    # Planner outputs
    plan: list[dict]

    # Router outputs
    next_agent: str | None
    remaining_agents: list[str]
    should_synthesize: bool

    # Agent executor outputs
    current_agent: str | None
    agent_results: dict[str, Any]

    # Result collector outputs
    completed_agents: list[str]
    failed_agents: list[str]

    # Synthesizer outputs
    synthesis: str
    key_findings: list[str]
    confidence_score: float
    citations: list[dict]

    # Workflow tracking
    status: str
    error: str | None
    messages: list[str]

# ── ORM model for workflow persistence ──────────────────────────────

from sqlalchemy import DateTime, Float, Integer, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base


class WorkflowModel(Base):
    """Persisted workflow state."""

    __tablename__ = "agent_workflows"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    agent_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    agent_tasks: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    current_agent: Mapped[str | None] = mapped_column(String(50), nullable=True)
    progress_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    langgraph_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OrchestratorService:
    """Manages LangGraph workflow state graphs and agent execution."""

    def __init__(self, settings: OrchestratorSettings) -> None:
        self.settings = settings

    # ── Internal service calls ──────────────────────────────────────

    async def _call_service(
        self, base_url: str, path: str, method: str = "POST", payload: dict | None = None
    ) -> dict[str, Any]:
        """Call an internal microservice."""
        async with httpx.AsyncClient(timeout=300.0) as client:
            if method == "POST":
                resp = await client.post(f"{base_url}{path}", json=payload)
            else:
                resp = await client.get(f"{base_url}{path}")
            resp.raise_for_status()
            return resp.json()

    def _get_service_url(self, agent_type: AgentType) -> str:
        """Map agent type to its corresponding service URL."""
        mapping = {
            AgentType.SEQUENCE_ANALYSIS: self.settings.sequence_service_url,
            AgentType.STRUCTURE_PREDICTION: self.settings.structure_service_url,
            AgentType.PATHWAY_ANALYSIS: self.settings.pathway_service_url,
            AgentType.LITERATURE_MINING: self.settings.rag_service_url,
            AgentType.REPORT_GENERATION: self.settings.report_service_url,
        }
        return mapping.get(agent_type, self.settings.mcp_gateway_url)

    # ── Workflow creation ───────────────────────────────────────────

    async def create_workflow(
        self, request: WorkflowCreateRequest, db: AsyncSession
    ) -> WorkflowResponse:
        """Create and start a new research workflow.

        Creates a LangGraph state graph with the configured agents and
        begins execution. The workflow runs asynchronously; callers can
        poll for status or use the SSE stream endpoint.
        """
        workflow_id = uuid.uuid4()
        now = datetime.now(UTC)

        # Determine agents to use and create initial task entries
        agents = request.agent_config.agents_to_use
        if AgentType.RESEARCH_ORCHESTRATOR not in agents:
            agents.insert(0, AgentType.RESEARCH_ORCHESTRATOR)

        agent_tasks: list[dict] = []
        for agent in agents:
            task = {
                "task_id": str(uuid.uuid4()),
                "agent_type": agent.value,
                "status": TaskStatus.PENDING.value,
                "started_at": None,
                "completed_at": None,
                "input_summary": None,
                "output_summary": None,
                "error_message": None,
                "tool_calls": [],
                "duration_seconds": None,
            }
            agent_tasks.append(task)

        # Create LangGraph thread for checkpointing
        langgraph_thread_id = str(uuid.uuid4())

        # Persist workflow
        workflow = WorkflowModel(
            id=workflow_id,
            project_id=request.project_id,
            question=request.question,
            status=WorkflowStatus.RUNNING.value,
            agent_config=request.agent_config.model_dump(),
            context=request.context,
            agent_tasks=agent_tasks,
            current_agent=agents[0].value if agents else None,
            progress_percent=0.0,
            total_steps=len(agents),
            completed_steps=0,
            langgraph_thread_id=langgraph_thread_id,
        )
        db.add(workflow)
        await db.flush()

        # Launch the LangGraph execution asynchronously
        # In production, this sends a message to a Celery task or
        # uses LangGraph's async execution with PostgreSQL checkpointing
        await self._start_langgraph_execution(workflow_id, request, langgraph_thread_id)

        return self._workflow_to_response(workflow)

    async def _start_langgraph_execution(
        self,
        workflow_id: uuid.UUID,
        request: WorkflowCreateRequest,
        thread_id: str,
    ) -> None:
        """Initialize and start the LangGraph state graph.

        This creates the orchestrator-worker graph pattern:
        1. Research Orchestrator plans which agents to invoke
        2. Worker agents execute their tasks in parallel where possible
        3. Results flow back to the orchestrator for synthesis

        The execution is scheduled as a background asyncio task so the
        HTTP handler returns immediately.
        """
        asyncio.create_task(
            self._run_langgraph_workflow(workflow_id, request, thread_id),
            name=f"workflow-{workflow_id}",
        )

    async def _run_langgraph_workflow(
        self,
        workflow_id: uuid.UUID,
        request: WorkflowCreateRequest,
        thread_id: str,
    ) -> None:
        """Build and execute the LangGraph StateGraph with PostgreSQL checkpointing.

        Runs entirely in the background. Updates the workflow row in the
        database as the graph progresses through nodes.
        """
        from services.core.database import _session_factory

        if _session_factory is None:
            logger.error("Database session factory not initialised; cannot run workflow %s", workflow_id)
            return

        # Build the connection string for the LangGraph PostgreSQL checkpointer.
        # AsyncPostgresSaver expects a raw postgresql+psycopg or postgresql:// DSN.
        pg_dsn = (
            f"postgresql://{self.settings.postgres_user}:{self.settings.postgres_password}"
            f"@{self.settings.postgres_host}:{self.settings.postgres_port}/{self.settings.postgres_db}"
        )

        try:
            # ── Build the graph ──────────────────────────────────────
            graph = self._build_state_graph()

            # ── Compile with PostgreSQL checkpointer ─────────────────
            async with AsyncPostgresSaver.from_conn_string(pg_dsn) as checkpointer:
                await checkpointer.setup()

                compiled = graph.compile(checkpointer=checkpointer)

                # Prepare initial state
                agents_to_use = [
                    a.value for a in request.agent_config.agents_to_use
                    if a != AgentType.RESEARCH_ORCHESTRATOR
                ]

                initial_state: OrchestratorGraphState = {
                    "workflow_id": str(workflow_id),
                    "question": request.question,
                    "project_id": str(request.project_id),
                    "agents_to_use": agents_to_use,
                    "context": request.context,
                    "max_iterations": request.agent_config.max_iterations,
                    "include_report": request.agent_config.include_report,
                    "plan": [],
                    "next_agent": None,
                    "remaining_agents": [],
                    "should_synthesize": False,
                    "current_agent": None,
                    "agent_results": {},
                    "completed_agents": [],
                    "failed_agents": [],
                    "synthesis": "",
                    "key_findings": [],
                    "confidence_score": 0.0,
                    "citations": [],
                    "status": "planning",
                    "error": None,
                    "messages": [],
                }

                config = {"configurable": {"thread_id": thread_id}}

                # ── Execute the graph ────────────────────────────────
                final_state = await compiled.ainvoke(initial_state, config=config)

            # ── Persist final result ─────────────────────────────────
            async with _session_factory() as db:
                try:
                    if final_state.get("status") == "error":
                        await db.execute(
                            update(WorkflowModel)
                            .where(WorkflowModel.id == workflow_id)
                            .values(
                                status=WorkflowStatus.FAILED.value,
                                error_message=final_state.get("error", "Unknown error"),
                                progress_percent=100.0,
                                updated_at=datetime.now(UTC),
                                completed_at=datetime.now(UTC),
                            )
                        )
                    else:
                        result_data = {
                            "summary": final_state.get("synthesis", ""),
                            "key_findings": final_state.get("key_findings", []),
                            "confidence_score": final_state.get("confidence_score", 0.0),
                            "citations": final_state.get("citations", []),
                            "data": {
                                "agent_results": {
                                    k: v for k, v in final_state.get("agent_results", {}).items()
                                    if not isinstance(v, bytes)
                                },
                                "completed_agents": final_state.get("completed_agents", []),
                                "failed_agents": final_state.get("failed_agents", []),
                            },
                        }
                        await db.execute(
                            update(WorkflowModel)
                            .where(WorkflowModel.id == workflow_id)
                            .values(
                                status=WorkflowStatus.COMPLETED.value,
                                result=result_data,
                                progress_percent=100.0,
                                current_agent=None,
                                completed_steps=len(final_state.get("completed_agents", [])),
                                updated_at=datetime.now(UTC),
                                completed_at=datetime.now(UTC),
                            )
                        )
                    await db.commit()
                except Exception:
                    await db.rollback()
                    logger.exception("Failed to persist final workflow state for %s", workflow_id)

        except Exception:
            logger.exception("LangGraph workflow %s failed with unhandled error", workflow_id)
            # Mark workflow as failed in DB
            try:
                async with _session_factory() as db:
                    try:
                        await db.execute(
                            update(WorkflowModel)
                            .where(WorkflowModel.id == workflow_id)
                            .values(
                                status=WorkflowStatus.FAILED.value,
                                error_message=traceback.format_exc()[-500:],
                                progress_percent=100.0,
                                updated_at=datetime.now(UTC),
                                completed_at=datetime.now(UTC),
                            )
                        )
                        await db.commit()
                    except Exception:
                        await db.rollback()
                        logger.exception("Failed to mark workflow %s as failed", workflow_id)
            except Exception:
                logger.exception("Could not open DB session to mark workflow %s as failed", workflow_id)

    # ── LangGraph StateGraph construction ──────────────────────────────

    def _build_state_graph(self) -> StateGraph:
        """Construct the orchestrator-worker StateGraph.

        Nodes:
            planner         - Uses Claude to decompose the question into an agent execution plan
            router          - Determines which agent to execute next (conditional edges)
            agent_executor  - Dispatches work to the appropriate microservice
            result_collector - Marks the agent complete and advances to the next
            synthesizer     - Uses Claude to synthesize all results into a final answer

        Edges:
            START -> planner -> router --(conditional)--> agent_executor -> result_collector
                                  ^                                              |
                                  |_______ (more agents remaining) ______________|
                                                                                 |
                                  synthesizer <--- (no agents remaining) --------|
                                       |
                                      END
        """
        graph = StateGraph(OrchestratorGraphState)

        # Bind self so node functions can access _call_service and settings
        service = self

        # ── Planner node ─────────────────────────────────────────────

        async def planner_node(state: OrchestratorGraphState) -> dict[str, Any]:
            """Use Claude to create an execution plan from the research question."""
            workflow_id = state["workflow_id"]
            question = state["question"]
            agents_to_use = state["agents_to_use"]
            context = state.get("context")

            await service._update_workflow_status(
                workflow_id, current_agent="research_orchestrator",
                status="running", progress_percent=5.0,
            )

            client = anthropic.AsyncAnthropic(api_key=service.settings.anthropic_api_key)

            agent_descriptions = {
                "sequence_analysis": "BLAST homology, HMMER domain scan, multiple sequence alignment, motif scanning",
                "structure_prediction": "Protein 3D structure prediction (Chai-1, Boltz-2, ESMFold), quality assessment",
                "pathway_analysis": "KEGG/Reactome pathway enrichment, STRING interactions, drug-target identification",
                "literature_mining": "PubMed/bioRxiv search, citation extraction, gene-disease associations",
                "variant_effect": "ClinVar annotation, AlphaMissense/EVE pathogenicity, population frequencies",
                "report_generation": "Compile results into a publication-ready report with figures and citations",
            }

            available_agents_desc = "\n".join(
                f"  - {name}: {desc}" for name, desc in agent_descriptions.items()
                if name in agents_to_use
            )

            system_prompt = (
                "You are the Research Orchestrator for Deep Genome Research, an AI-native "
                "bioinformatics platform. Decompose the user's research question into an "
                "ordered execution plan.\n\n"
                f"Available agents:\n{available_agents_desc}\n\n"
                "Output ONLY a JSON array of objects, each with:\n"
                '  {"agent": "<agent_name>", "task": "<specific task description>", '
                '"priority": <1-10>, "depends_on": [<indices>]}\n\n'
                "Rules:\n"
                "1. Only include agents from the available list.\n"
                "2. Be specific in task descriptions - include gene names, variants, organisms.\n"
                "3. Order by dependency and priority.\n"
                "4. If report_generation is available, include it as the final step.\n"
            )

            context_str = ""
            if context:
                context_str = f"\n\nAdditional context:\n{json.dumps(context, default=str)}"

            try:
                response = await client.messages.create(
                    model=service.settings.anthropic_model,
                    max_tokens=2048,
                    system=system_prompt,
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Research question: {question}\n"
                                f"Available agents: {agents_to_use}"
                                f"{context_str}"
                            ),
                        }
                    ],
                )
                raw_text = response.content[0].text

                # Extract JSON from the response (handle markdown code blocks)
                json_text = raw_text.strip()
                if json_text.startswith("```"):
                    # Strip code fence
                    lines = json_text.split("\n")
                    lines = [l for l in lines if not l.strip().startswith("```")]
                    json_text = "\n".join(lines)

                plan = json.loads(json_text)
                if not isinstance(plan, list):
                    plan = [plan]

                # Filter plan to only include available agents
                valid_plan = [
                    step for step in plan
                    if step.get("agent") in agents_to_use
                ]

                if not valid_plan:
                    # Fallback: create a simple plan with all requested agents
                    valid_plan = [
                        {"agent": agent, "task": f"Analyze: {question}", "priority": i + 1}
                        for i, agent in enumerate(agents_to_use)
                    ]

                remaining = [step["agent"] for step in valid_plan]

                return {
                    "plan": valid_plan,
                    "remaining_agents": remaining,
                    "status": "executing",
                    "messages": [f"Plan created with {len(valid_plan)} steps"],
                }

            except Exception as exc:
                logger.exception("Planner failed for workflow %s", workflow_id)
                # Fallback plan: just run all requested agents in order
                fallback_plan = [
                    {"agent": agent, "task": f"Analyze: {question}", "priority": i + 1}
                    for i, agent in enumerate(agents_to_use)
                ]
                remaining = [step["agent"] for step in fallback_plan]

                return {
                    "plan": fallback_plan,
                    "remaining_agents": remaining,
                    "status": "executing",
                    "messages": [f"Planner fallback due to error: {exc}"],
                }

        # ── Router node ──────────────────────────────────────────────

        async def router_node(state: OrchestratorGraphState) -> dict[str, Any]:
            """Determine which agent to execute next or move to synthesis."""
            remaining = list(state.get("remaining_agents", []))
            completed = list(state.get("completed_agents", []))
            failed = list(state.get("failed_agents", []))
            plan = state.get("plan", [])

            if not remaining:
                return {
                    "should_synthesize": True,
                    "next_agent": None,
                    "messages": state.get("messages", []) + ["All agents completed, moving to synthesis"],
                }

            # Pick the next agent from the remaining list
            next_agent = remaining[0]
            new_remaining = remaining[1:]

            total_agents = len(completed) + len(failed) + len(remaining)
            progress = 10.0 + (len(completed) + len(failed)) / max(total_agents, 1) * 70.0

            await service._update_workflow_status(
                state["workflow_id"],
                current_agent=next_agent,
                status="running",
                progress_percent=progress,
            )

            return {
                "next_agent": next_agent,
                "remaining_agents": new_remaining,
                "should_synthesize": False,
                "current_agent": next_agent,
                "messages": state.get("messages", []) + [f"Routing to agent: {next_agent}"],
            }

        # ── Agent executor node ──────────────────────────────────────

        async def agent_executor_node(state: OrchestratorGraphState) -> dict[str, Any]:
            """Dispatch work to the appropriate microservice via HTTP."""
            next_agent = state.get("next_agent")
            if not next_agent:
                return {
                    "messages": state.get("messages", []) + ["No agent to execute"],
                }

            question = state["question"]
            project_id = state["project_id"]
            context = state.get("context") or {}
            plan = state.get("plan", [])

            # Find the task description from the plan
            task_description = question
            for step in plan:
                if step.get("agent") == next_agent:
                    task_description = step.get("task", question)
                    break

            # Map agent type to service URL and endpoint
            agent_type_enum = AgentType(next_agent)
            base_url = service._get_service_url(agent_type_enum)

            # Build the request payload for the microservice
            payload: dict[str, Any] = {
                "project_id": project_id,
                "question": question,
                "task": task_description,
                "context": context,
            }

            # Agent-specific payload adjustments
            if next_agent == "sequence_analysis":
                payload["sequence"] = context.get("sequence", "")
                payload["sequence_type"] = context.get("sequence_type", "protein")
                payload["analysis_type"] = context.get("analysis_type", "full")

            elif next_agent == "structure_prediction":
                payload["sequence"] = context.get("sequence", "")
                payload["prediction_method"] = context.get("prediction_method", "esmfold")

            elif next_agent == "pathway_analysis":
                payload["gene_list"] = context.get("gene_list", [])
                payload["organism"] = context.get("organism", "human")

            elif next_agent == "literature_mining":
                payload["query"] = task_description
                payload["databases"] = context.get("databases", ["pubmed", "biorxiv"])
                payload["max_results"] = context.get("max_results", 50)

            elif next_agent == "variant_effect":
                payload["variants"] = context.get("variants", [])
                payload["gene"] = context.get("gene", "")

            elif next_agent == "report_generation":
                payload["agent_results"] = state.get("agent_results", {})
                payload["completed_agents"] = state.get("completed_agents", [])

            agent_results = dict(state.get("agent_results", {}))

            try:
                result = await service._call_service(
                    base_url=base_url,
                    path="/api/v1/analyze",
                    method="POST",
                    payload=payload,
                )
                agent_results[next_agent] = result
                return {
                    "agent_results": agent_results,
                    "messages": state.get("messages", []) + [
                        f"Agent {next_agent} completed successfully"
                    ],
                }

            except httpx.HTTPStatusError as exc:
                error_detail = f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"
                logger.error(
                    "Agent %s returned HTTP error for workflow %s: %s",
                    next_agent, state["workflow_id"], error_detail,
                )
                agent_results[next_agent] = {"error": error_detail, "status": "failed"}
                return {
                    "agent_results": agent_results,
                    "messages": state.get("messages", []) + [
                        f"Agent {next_agent} failed: {error_detail}"
                    ],
                }

            except Exception as exc:
                logger.error(
                    "Agent %s failed for workflow %s: %s",
                    next_agent, state["workflow_id"], exc,
                )
                agent_results[next_agent] = {"error": str(exc), "status": "failed"}
                return {
                    "agent_results": agent_results,
                    "messages": state.get("messages", []) + [
                        f"Agent {next_agent} failed: {exc}"
                    ],
                }

        # ── Result collector node ────────────────────────────────────

        async def result_collector_node(state: OrchestratorGraphState) -> dict[str, Any]:
            """Mark the current agent as completed or failed, advance tracking."""
            current_agent = state.get("current_agent")
            agent_results = state.get("agent_results", {})
            completed = list(state.get("completed_agents", []))
            failed = list(state.get("failed_agents", []))

            if current_agent:
                result = agent_results.get(current_agent, {})
                if isinstance(result, dict) and result.get("status") == "failed":
                    if current_agent not in failed:
                        failed.append(current_agent)
                else:
                    if current_agent not in completed:
                        completed.append(current_agent)

                # Update the agent_tasks in the workflow DB row
                await service._update_agent_task_status(
                    state["workflow_id"],
                    current_agent,
                    "failed" if current_agent in failed else "completed",
                )

            total = len(completed) + len(failed) + len(state.get("remaining_agents", []))
            progress = 10.0 + (len(completed) + len(failed)) / max(total, 1) * 70.0

            await service._update_workflow_status(
                state["workflow_id"],
                progress_percent=progress,
                completed_steps=len(completed),
            )

            return {
                "completed_agents": completed,
                "failed_agents": failed,
                "messages": state.get("messages", []) + [
                    f"Collected result for {current_agent}. "
                    f"Completed: {len(completed)}, Failed: {len(failed)}"
                ],
            }

        # ── Synthesizer node ─────────────────────────────────────────

        async def synthesizer_node(state: OrchestratorGraphState) -> dict[str, Any]:
            """Use Claude to synthesize all agent results into a coherent answer."""
            workflow_id = state["workflow_id"]
            question = state["question"]
            agent_results = state.get("agent_results", {})
            completed = state.get("completed_agents", [])
            failed = state.get("failed_agents", [])

            await service._update_workflow_status(
                workflow_id, current_agent="research_orchestrator",
                status="running", progress_percent=85.0,
            )

            # Filter out error-only results for synthesis
            successful_results = {
                k: v for k, v in agent_results.items()
                if not (isinstance(v, dict) and v.get("status") == "failed")
            }

            if not successful_results:
                return {
                    "synthesis": "No agent produced successful results. All agents failed.",
                    "key_findings": [],
                    "confidence_score": 0.0,
                    "citations": [],
                    "status": "error",
                    "error": f"All agents failed: {failed}",
                    "messages": state.get("messages", []) + ["Synthesis skipped: no successful results"],
                }

            results_text = json.dumps(successful_results, indent=2, default=str)
            # Truncate if too large for context window
            if len(results_text) > 80000:
                results_text = results_text[:80000] + "\n... [truncated]"

            system_prompt = (
                "You are the Synthesis Engine for Deep Genome Research. Produce a unified, "
                "scientifically rigorous answer to the user's research question based on "
                "the agent results provided.\n\n"
                "Guidelines:\n"
                "1. Start with a one-paragraph executive summary.\n"
                "2. Organize detailed findings by topic (only for agents that returned results).\n"
                "3. Highlight convergent evidence across agents.\n"
                "4. Note limitations, gaps, or conflicting evidence.\n"
                "5. End with 'Suggested Next Steps'.\n"
                "6. Cite claims with inline numbered references [1], [2].\n"
                "7. Use precise scientific terminology.\n"
                "8. Format in Markdown.\n\n"
                "Additionally, after the main synthesis, output a JSON block fenced with "
                "```json\\n{...}\\n``` containing:\n"
                '  {"key_findings": ["finding1", ...], "confidence_score": 0.0-1.0, '
                '"citations": [{"index": 1, "source": "...", "text": "..."}]}'
            )

            client = anthropic.AsyncAnthropic(api_key=service.settings.anthropic_api_key)

            try:
                response = await client.messages.create(
                    model=service.settings.anthropic_model,
                    max_tokens=8192,
                    system=system_prompt,
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Original research question:\n{question}\n\n"
                                f"Completed agents: {completed}\n"
                                f"Failed agents: {failed}\n\n"
                                f"Agent results:\n{results_text}"
                            ),
                        }
                    ],
                )
                synthesis_text = response.content[0].text

                # Extract structured metadata from the JSON block
                key_findings: list[str] = []
                confidence_score = 0.7  # default
                citations: list[dict] = []

                # Look for ```json block
                if "```json" in synthesis_text:
                    try:
                        json_start = synthesis_text.index("```json") + 7
                        json_end = synthesis_text.index("```", json_start)
                        meta_json = json.loads(synthesis_text[json_start:json_end].strip())
                        key_findings = meta_json.get("key_findings", [])
                        confidence_score = float(meta_json.get("confidence_score", 0.7))
                        citations = meta_json.get("citations", [])
                        # Remove the JSON block from the synthesis text
                        synthesis_text = (
                            synthesis_text[:synthesis_text.index("```json")].rstrip()
                        )
                    except (ValueError, json.JSONDecodeError, IndexError):
                        pass

                # If no key_findings extracted, generate from the synthesis
                if not key_findings:
                    for line in synthesis_text.split("\n"):
                        stripped = line.strip()
                        if stripped.startswith("- **") or stripped.startswith("* **"):
                            finding = stripped.lstrip("-* ").strip()
                            if finding:
                                key_findings.append(finding)
                        if len(key_findings) >= 5:
                            break

                await service._update_workflow_status(
                    workflow_id, progress_percent=95.0,
                )

                return {
                    "synthesis": synthesis_text,
                    "key_findings": key_findings[:10],
                    "confidence_score": min(max(confidence_score, 0.0), 1.0),
                    "citations": citations,
                    "status": "complete",
                    "messages": state.get("messages", []) + ["Synthesis complete"],
                }

            except Exception as exc:
                logger.exception("Synthesizer failed for workflow %s", workflow_id)
                # Produce a basic summary from raw results
                fallback_summary = (
                    f"## Research Results for: {question}\n\n"
                    f"**Completed agents:** {', '.join(completed) if completed else 'None'}\n"
                    f"**Failed agents:** {', '.join(failed) if failed else 'None'}\n\n"
                    "Automated synthesis was unavailable. Raw agent results are preserved "
                    "in the workflow data.\n"
                )
                return {
                    "synthesis": fallback_summary,
                    "key_findings": [],
                    "confidence_score": 0.3,
                    "citations": [],
                    "status": "complete",
                    "error": f"Synthesis failed (fallback used): {exc}",
                    "messages": state.get("messages", []) + [f"Synthesis fallback: {exc}"],
                }

        # ── Conditional edge: after router ───────────────────────────

        def route_after_router(state: OrchestratorGraphState) -> str:
            """After routing, go to agent_executor or synthesizer."""
            if state.get("should_synthesize"):
                return "synthesizer"
            return "agent_executor"

        # ── Conditional edge: after result_collector ─────────────────

        def route_after_collector(state: OrchestratorGraphState) -> str:
            """After collecting, go back to router (more agents) or synthesizer."""
            remaining = state.get("remaining_agents", [])
            if remaining:
                return "router"
            return "synthesizer"

        # ── Assemble the graph ───────────────────────────────────────

        graph = StateGraph(OrchestratorGraphState)

        graph.add_node("planner", planner_node)
        graph.add_node("router", router_node)
        graph.add_node("agent_executor", agent_executor_node)
        graph.add_node("result_collector", result_collector_node)
        graph.add_node("synthesizer", synthesizer_node)

        graph.set_entry_point("planner")

        graph.add_edge("planner", "router")

        graph.add_conditional_edges("router", route_after_router, {
            "agent_executor": "agent_executor",
            "synthesizer": "synthesizer",
        })

        graph.add_edge("agent_executor", "result_collector")

        graph.add_conditional_edges("result_collector", route_after_collector, {
            "router": "router",
            "synthesizer": "synthesizer",
        })

        graph.add_edge("synthesizer", END)

        return graph

    # ── Workflow DB update helpers ──────────────────────────────────────

    async def _update_workflow_status(
        self,
        workflow_id: str,
        *,
        current_agent: str | None = None,
        status: str | None = None,
        progress_percent: float | None = None,
        completed_steps: int | None = None,
    ) -> None:
        """Update workflow status fields in the database.

        Opens its own session so it can be called from background graph nodes.
        """
        from services.core.database import _session_factory

        if _session_factory is None:
            return

        values: dict[str, Any] = {"updated_at": datetime.now(UTC)}
        if current_agent is not None:
            values["current_agent"] = current_agent
        if status is not None:
            values["status"] = status
        if progress_percent is not None:
            values["progress_percent"] = progress_percent
        if completed_steps is not None:
            values["completed_steps"] = completed_steps

        try:
            wf_id = uuid.UUID(workflow_id) if isinstance(workflow_id, str) else workflow_id
            async with _session_factory() as db:
                try:
                    await db.execute(
                        update(WorkflowModel)
                        .where(WorkflowModel.id == wf_id)
                        .values(**values)
                    )
                    await db.commit()
                except Exception:
                    await db.rollback()
                    logger.exception("Failed to update workflow status for %s", workflow_id)
        except Exception:
            logger.exception("Could not open session to update workflow %s", workflow_id)

    async def _update_agent_task_status(
        self,
        workflow_id: str,
        agent_type: str,
        task_status: str,
    ) -> None:
        """Update an individual agent task's status within the workflow's agent_tasks JSONB.

        Opens its own session so it can be called from background graph nodes.
        """
        from services.core.database import _session_factory

        if _session_factory is None:
            return

        try:
            wf_id = uuid.UUID(workflow_id) if isinstance(workflow_id, str) else workflow_id
            async with _session_factory() as db:
                try:
                    result = await db.execute(
                        select(WorkflowModel).where(WorkflowModel.id == wf_id)
                    )
                    workflow = result.scalar_one_or_none()
                    if workflow is None:
                        return

                    agent_tasks = list(workflow.agent_tasks or [])
                    now_iso = datetime.now(UTC).isoformat()

                    for task in agent_tasks:
                        if task.get("agent_type") == agent_type:
                            task["status"] = task_status
                            if task_status == "running" and not task.get("started_at"):
                                task["started_at"] = now_iso
                            if task_status in ("completed", "failed"):
                                task["completed_at"] = now_iso
                                if task.get("started_at"):
                                    try:
                                        started = datetime.fromisoformat(task["started_at"])
                                        task["duration_seconds"] = (
                                            datetime.now(UTC) - started
                                        ).total_seconds()
                                    except (ValueError, TypeError):
                                        pass
                            break

                    await db.execute(
                        update(WorkflowModel)
                        .where(WorkflowModel.id == wf_id)
                        .values(agent_tasks=agent_tasks, updated_at=datetime.now(UTC))
                    )
                    await db.commit()
                except Exception:
                    await db.rollback()
                    logger.exception(
                        "Failed to update agent task status for %s/%s", workflow_id, agent_type
                    )
        except Exception:
            logger.exception(
                "Could not open session to update agent task %s/%s", workflow_id, agent_type
            )

    # ── Workflow status ─────────────────────────────────────────────

    async def get_workflow(
        self, workflow_id: uuid.UUID, db: AsyncSession
    ) -> WorkflowResponse:
        """Get workflow status and results."""
        result = await db.execute(
            select(WorkflowModel).where(WorkflowModel.id == workflow_id)
        )
        workflow = result.scalar_one()
        return self._workflow_to_response(workflow)

    async def list_workflows(
        self, project_id: uuid.UUID, db: AsyncSession
    ) -> list[WorkflowSummary]:
        """List workflows for a project."""
        result = await db.execute(
            select(WorkflowModel)
            .where(WorkflowModel.project_id == project_id)
            .order_by(WorkflowModel.created_at.desc())
        )
        workflows = result.scalars().all()
        return [
            WorkflowSummary(
                id=w.id,
                project_id=w.project_id,
                question=w.question,
                status=WorkflowStatus(w.status),
                created_at=w.created_at,
                updated_at=w.updated_at,
                progress_percent=w.progress_percent,
                current_agent=AgentType(w.current_agent) if w.current_agent else None,
            )
            for w in workflows
        ]

    # ── Workflow control ────────────────────────────────────────────

    async def cancel_workflow(
        self, workflow_id: uuid.UUID, db: AsyncSession
    ) -> WorkflowResponse:
        """Cancel a running workflow."""
        await db.execute(
            update(WorkflowModel)
            .where(WorkflowModel.id == workflow_id)
            .values(
                status=WorkflowStatus.CANCELLED.value,
                updated_at=datetime.now(UTC),
            )
        )
        return await self.get_workflow(workflow_id, db)

    async def resume_workflow(
        self,
        workflow_id: uuid.UUID,
        request: WorkflowResumeRequest,
        db: AsyncSession,
    ) -> WorkflowResponse:
        """Resume a paused workflow with human input.

        Updates the LangGraph checkpoint with the human decision and
        resumes execution from the interrupt point.
        """
        result = await db.execute(
            select(WorkflowModel).where(WorkflowModel.id == workflow_id)
        )
        workflow = result.scalar_one()

        if workflow.status != WorkflowStatus.PAUSED.value:
            raise ValueError(f"Workflow {workflow_id} is not paused (status: {workflow.status})")

        # Update workflow state
        workflow.status = WorkflowStatus.RUNNING.value
        workflow.updated_at = datetime.now(UTC)

        # Resume LangGraph execution with the human decision
        # In production:
        #   compiled.ainvoke(
        #       Command(resume={"approved": request.approved, "feedback": request.feedback}),
        #       config={"configurable": {"thread_id": workflow.langgraph_thread_id}},
        #   )

        return self._workflow_to_response(workflow)

    # ── SSE streaming ───────────────────────────────────────────────

    async def stream_progress(
        self, workflow_id: uuid.UUID, db: AsyncSession
    ) -> AsyncGenerator[str, None]:
        """Stream workflow progress events via SSE.

        Polls the workflow state and emits events as agents start,
        complete, make tool calls, etc.
        """
        last_progress = -1.0
        last_agent: str | None = None

        while True:
            result = await db.execute(
                select(WorkflowModel).where(WorkflowModel.id == workflow_id)
            )
            workflow = result.scalar_one_or_none()
            if workflow is None:
                yield self._sse_event("error", {"message": "Workflow not found"})
                break

            # Emit progress updates
            if workflow.progress_percent != last_progress:
                last_progress = workflow.progress_percent
                progress = WorkflowProgress(
                    workflow_id=workflow_id,
                    event_type="progress",
                    current_agent=AgentType(workflow.current_agent) if workflow.current_agent else None,
                    message=f"Progress: {workflow.progress_percent:.0f}%",
                    progress_percent=workflow.progress_percent,
                )
                yield self._sse_event("progress", progress.model_dump(mode="json"))

            # Emit agent change events
            if workflow.current_agent != last_agent:
                last_agent = workflow.current_agent
                if last_agent:
                    yield self._sse_event(
                        "agent_start",
                        {"agent_type": last_agent, "message": f"Starting {last_agent}"},
                    )

            # Check terminal states
            if workflow.status in (
                WorkflowStatus.COMPLETED.value,
                WorkflowStatus.FAILED.value,
                WorkflowStatus.CANCELLED.value,
            ):
                if workflow.status == WorkflowStatus.COMPLETED.value and workflow.result:
                    yield self._sse_event("done", workflow.result)
                elif workflow.status == WorkflowStatus.FAILED.value:
                    yield self._sse_event(
                        "error",
                        {"message": workflow.error_message or "Workflow failed"},
                    )
                else:
                    yield self._sse_event(
                        "cancelled",
                        {"message": "Workflow was cancelled"},
                    )
                break

            if workflow.status == WorkflowStatus.PAUSED.value:
                yield self._sse_event(
                    "paused",
                    {"message": "Waiting for human approval"},
                )
                break

            # Poll interval — in production use PostgreSQL LISTEN/NOTIFY
            await asyncio.sleep(2)

    @staticmethod
    def _sse_event(event: str, data: dict[str, Any]) -> str:
        """Format an SSE event string."""
        return f"event: {event}\ndata: {json.dumps(data)}\n\n"

    # ── Helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _workflow_to_response(workflow: WorkflowModel) -> WorkflowResponse:
        """Convert a WorkflowModel to a WorkflowResponse."""
        agent_tasks = [
            AgentTaskStatus(
                task_id=t["task_id"],
                agent_type=AgentType(t["agent_type"]),
                status=TaskStatus(t["status"]),
                started_at=datetime.fromisoformat(t["started_at"]) if t.get("started_at") else None,
                completed_at=datetime.fromisoformat(t["completed_at"]) if t.get("completed_at") else None,
                input_summary=t.get("input_summary"),
                output_summary=t.get("output_summary"),
                error_message=t.get("error_message"),
                tool_calls=[ToolCallRecord(**tc) for tc in t.get("tool_calls", [])],
                duration_seconds=t.get("duration_seconds"),
            )
            for t in (workflow.agent_tasks or [])
        ]

        result = None
        if workflow.result:
            result = WorkflowResult(**workflow.result)

        return WorkflowResponse(
            id=workflow.id,
            project_id=workflow.project_id,
            question=workflow.question,
            status=WorkflowStatus(workflow.status),
            created_at=workflow.created_at,
            updated_at=workflow.updated_at,
            completed_at=workflow.completed_at,
            agent_tasks=agent_tasks,
            current_agent=AgentType(workflow.current_agent) if workflow.current_agent else None,
            progress_percent=workflow.progress_percent,
            result=result,
            error_message=workflow.error_message,
            total_steps=workflow.total_steps,
            completed_steps=workflow.completed_steps,
        )
