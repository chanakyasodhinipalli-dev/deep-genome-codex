"""Agent orchestrator service configuration."""

from services.core.config import BaseServiceSettings


class OrchestratorSettings(BaseServiceSettings):
    """Settings specific to the agent orchestrator service."""

    service_name: str = "agent-orchestrator"
    service_port: int = 8006

    # LangGraph checkpointing
    langgraph_checkpoint_table: str = "langgraph_checkpoints"
    langgraph_max_steps: int = 50

    # Agent configuration
    max_concurrent_workflows: int = 10
    workflow_timeout_seconds: int = 3600
    human_in_loop_timeout_seconds: int = 86400

    # MCP gateway
    mcp_gateway_url: str = "http://localhost:8007"

    # Internal service URLs
    sequence_service_url: str = "http://localhost:8002"
    structure_service_url: str = "http://localhost:8003"
    pathway_service_url: str = "http://localhost:8004"
    rag_service_url: str = "http://localhost:8005"
    report_service_url: str = "http://localhost:8009"

    # Available agent types
    available_agents: list[str] = [
        "research_orchestrator",
        "sequence_analysis",
        "structure_prediction",
        "pathway_analysis",
        "literature_mining",
        "variant_effect",
        "report_generation",
    ]


settings = OrchestratorSettings()
